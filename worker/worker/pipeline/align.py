"""Calage des paroles au mot sur la voix isolée, avec Whisper (stable-ts).

Port de `paroles.py` du workflow local validé : `controler_calage`, `aligner`,
`juger_calage`, `empreinte`, `deviner_langue_sure` et `detecter_langue_audio`.

Produit `words.json`, au format exact du `mots.json` local :
`{"version": 1, "lrc": <empreinte>, "audio", "modele", "langue", "resume": {...},
"lignes": [{"t", "txt", "mots": [{"m", "d", "f"}], "ecart"}]}`. L'écran de chant
ne l'utilise que si `lrc` correspond à l'empreinte du `lyrics.lrc` voisin.

Mémoire : le modèle Whisper est chargé à la demande, une fois par import, et
libéré à la fin (`WhisperSession`), après que le modèle Demucs a été libéré.
"""

import ctypes
import gc
import hashlib
import logging
import os
import re
import statistics
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path

from .lyrics import MIN_LINES, ElrcLine, build_lrc, clean_plain_text, lrc_lines, module_present

log = logging.getLogger("worker.pipeline")

ENGINES = ("openai", "faster-whisper")
DEFAULT_ENGINE = "openai"
DEFAULT_MODEL = "small"
DEFAULT_LANGUAGE = "fr"
LANGUAGES = {"fr": "français", "en": "anglais", "es": "espagnol", "it": "italien", "de": "allemand",
             "pt": "portugais"}
LANGUAGE_CONFIDENCE_MIN = 0.6
SAMPLE_RATE = 16_000

# Whisper retrouve où chaque mot est chanté ; on compare le début de chaque ligne à la balise du .lrc.
LINE_THRESHOLD = 1.0       # écart en secondes au-delà duquel une ligne est jugée mal calée
SHIFT_THRESHOLD = 0.8      # décalage médian au-delà duquel on parle de décalage constant
RELIABLE_SHARE = 0.85      # part de lignes bien calées pour déclarer le calage fiable
MEDIUM_SHARE = 0.65
CONFIDENCE_MIN = {"voix": 0.25, "mix": 0.15}  # en dessous, Whisper n'a pas retrouvé ce texte
LEVEL_LABELS = {"ok": "fiable", "a_verifier": "à vérifier", "decale": "décalé", "douteux": "douteux"}

STOP_WORDS = {
    "fr": "le la les de des du et est je tu il elle nous vous ils que qui pas un une dans pour sur mon ma mes ton ta tes au aux "
          "ce cette avec plus comme mais ne se en y j t l d c s m n qu".split(),
    "en": "the and you i me my to of is in it that on for with are be your we this but not what all just so up like".split(),
    "es": "el la los las de y que en un una es por con para mi tu te lo se no si pero como más yo su al del".split(),
    "it": "il lo la gli le di e che un una è per con mi ti non si ma come più io tu ci del della sono".split(),
    "de": "der die das und ist ich du nicht ein eine zu den mit für auf wir sie es mein dein wie aber auch".split(),
    "pt": "o a os as de e que em um uma é por com para eu tu te não se mas como mais meu seu do da no na".split(),
}


class AlignmentError(Exception):
    """Alignement impossible ou dégénéré : le texte ne correspond pas à la voix."""


@dataclass(frozen=True)
class AlignConfig:
    enabled: bool = True
    engine: str = DEFAULT_ENGINE
    model: str = DEFAULT_MODEL
    root: str | None = None  # dossier des poids openai préchargés dans l'image

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> "AlignConfig":
        """`WORKER_ALIGN` (1/0), `WORKER_WHISPER_ENGINE`, `WORKER_WHISPER_MODEL`, `WORKER_WHISPER_ROOT`.

        Un réglage invalide désactive le calage au lieu de faire échouer les imports.
        """
        env = os.environ if env is None else env
        enabled = env.get("WORKER_ALIGN", "1").strip().lower() not in ("0", "false", "non", "no", "")
        engine = env.get("WORKER_WHISPER_ENGINE", DEFAULT_ENGINE).strip().lower() or DEFAULT_ENGINE
        model = env.get("WORKER_WHISPER_MODEL", DEFAULT_MODEL).strip() or DEFAULT_MODEL
        root = env.get("WORKER_WHISPER_ROOT") or None
        if engine not in ENGINES:
            log.warning("event=align_config_invalid engine=%r action=disabled", engine)
            enabled = False
        return cls(enabled=enabled, engine=engine, model=model, root=root)


def fingerprint(text: str) -> str:
    """Identifie un .lrc : une analyse ne vaut que pour le texte sur lequel elle a été faite."""
    clean = text.replace("﻿", "").replace("\r\n", "\n").strip()
    return hashlib.sha1(clean.encode("utf-8")).hexdigest()[:16]


# --------------------------------------------------------------------------- modèle Whisper

def trim_memory() -> None:
    """Rend au système la mémoire libérée par Python et PyTorch (glibc seulement)."""
    gc.collect()
    try:
        ctypes.CDLL("libc.so.6").malloc_trim(0)
    except (OSError, AttributeError):
        pass  # autre libc (Windows, macOS) : rien à faire


def load_whisper(config: AlignConfig, device: str):
    import stable_whisper

    if config.engine == "faster-whisper":
        compute_type = "int8" if device == "cpu" else "float16"
        return stable_whisper.load_faster_whisper(config.model, device=device, compute_type=compute_type)
    return stable_whisper.load_model(config.model, device=device, download_root=config.root)


class WhisperSession:
    """Modèle Whisper chargé au premier besoin, libéré par `close()` (ou en sortie de `with`)."""

    def __init__(self, config: AlignConfig, device: str = "cpu", loader: Callable = load_whisper):
        self.config = config
        self.device = device
        self._loader = loader
        self._model = None

    @property
    def model(self):
        if self._model is None:
            log.info("event=whisper_loading engine=%s model=%s device=%s",
                     self.config.engine, self.config.model, self.device)
            self._model = self._loader(self.config, self.device)
        return self._model

    @property
    def loaded(self) -> bool:
        return self._model is not None

    def close(self) -> None:
        if self._model is not None:
            self._model = None
            trim_memory()

    def __enter__(self) -> "WhisperSession":
        return self

    def __exit__(self, *exc) -> None:
        self.close()


# --------------------------------------------------------------------------- langue

def guess_language(text: str, default: str = DEFAULT_LANGUAGE) -> tuple[str, bool]:
    """Langue chantée d'après les mots courants des paroles, et si le résultat est assez net."""
    words = re.findall(r"[a-zà-ÿ']+", text.lower())
    words = [piece for word in words for piece in word.split("'") if piece]
    counts = sorted(
        ((sum(w in set(stop) for w in words), language) for language, stop in STOP_WORDS.items()),
        reverse=True,
    )
    best, second = counts[0], counts[1]
    if best[0] < 6 or best[0] < 1.3 * second[0]:
        return default, False
    return best[1], True


def loudest_window(samples, sample_rate: int = SAMPLE_RATE, seconds: int = 30, step: int = 5):
    """Passage le plus sonore (`seconds` secondes, pas de `step`) : là où la voix chante."""
    import numpy as np

    window = seconds * sample_rate
    if len(samples) <= window:
        return samples
    energy = np.cumsum(np.concatenate(([0.0], samples.astype("float64") ** 2)))
    starts = range(0, len(samples) - window + 1, step * sample_rate)
    start = max(starts, key=lambda s: energy[s + window] - energy[s])
    return samples[start:start + window]


def detect_language(session: WhisperSession, audio: Path) -> tuple[str, float]:
    """Langue reconnue par Whisper sur le passage le plus sonore de la voix, et sa probabilité."""
    import whisper

    window = loudest_window(whisper.audio.load_audio(str(audio)))
    model = session.model
    if session.config.engine == "faster-whisper":
        language, probability, _ = model.detect_language(window)
        return language, float(probability)
    mel = whisper.audio.log_mel_spectrogram(
        whisper.audio.pad_or_trim(window), model.dims.n_mels
    ).to(model.device)
    _, probabilities = model.detect_language(mel)
    language = max(probabilities, key=probabilities.get)
    return language, float(probabilities[language])


def choose_language(
    text: str, session: WhisperSession | None, audio: Path | None,
    detect: Callable[[WhisperSession, Path], tuple[str, float]] = detect_language,
) -> tuple[str, str]:
    """(langue, origine) : devinée sur les paroles, sinon détectée sur la voix, sinon français."""
    language, sure = guess_language(text)
    if sure:
        return language, "devinée sur les paroles"
    if session is not None and audio is not None:
        try:
            detected, probability = detect(session, audio)
        except Exception as error:
            log.warning("event=language_detection_failed error=%s", error)
        else:
            if probability >= LANGUAGE_CONFIDENCE_MIN and detected in LANGUAGES:
                return detected, "détectée sur la voix"
    return DEFAULT_LANGUAGE, "par défaut"


# --------------------------------------------------------------------------- calage

def judge_timing(offsets: list[float]) -> dict:
    """Niveau de confiance d'après l'écart de chaque ligne (début chanté moins balise du .lrc)."""
    count = len(offsets)
    median = statistics.median(offsets)
    close = sum(abs(e) <= LINE_THRESHOLD for e in offsets) / count
    close_corrected = sum(abs(e - median) <= LINE_THRESHOLD for e in offsets) / count
    if abs(median) <= SHIFT_THRESHOLD and close >= RELIABLE_SHARE:
        level, reason = "ok", "les lignes démarrent au bon moment"
    elif abs(median) > SHIFT_THRESHOLD and close_corrected >= 0.75:
        level = "decale"
        reason = (f"décalage constant d'environ {abs(median):.1f} s, paroles "
                  f"{'trop tôt' if median > 0 else 'trop tard'}")
    elif abs(median) <= SHIFT_THRESHOLD and close >= MEDIUM_SHARE:
        level, reason = "a_verifier", f"{count - round(close * count)} ligne(s) sur {count} à plus d'une seconde"
    else:
        level, reason = "douteux", f"seulement {round(close * 100)} % des lignes à moins d'une seconde"
    return {"niveau": level, "raison": reason, "decalage": round(median, 2),
            "part_proche": round(close, 2), "lignes": count}


def run_alignment(model, audio: Path, lines: list[str], language: str):
    """Alignement stable-ts, une ligne du texte par segment (réglages du workflow local)."""
    return model.align(str(audio), "\n".join(lines), language=language, original_split=True,
                       failure_threshold=0.5, verbose=None)


def doubtful(base: dict, reason: str, line_count: int) -> dict:
    return {**base, "resume": {"niveau": "douteux", "raison": reason, "decalage": None,
                               "part_proche": 0.0, "lignes": line_count}, "lignes": []}


def words_document(result, lines: list[tuple[float, str]], base: dict, audio_source: str = "voix") -> dict:
    """`words.json` à partir d'un résultat stable-ts et des lignes (balise, texte) du .lrc."""
    segments = [s for s in result.segments if (s.text or "").strip()]
    if len(segments) != len(lines):
        return doubtful(base, f"{len(segments)} lignes alignées pour {len(lines)} dans le .lrc", len(lines))
    output, offsets, probabilities = [], [], []
    for (time, text), segment in zip(lines, segments):
        words = [{"m": w.word.strip(), "d": round(float(w.start), 2), "f": round(float(w.end), 2)}
                 for w in (segment.words or []) if w.word.strip()]
        probabilities += [float(w.probability) for w in (segment.words or [])
                          if getattr(w, "probability", None) is not None]
        if words and "".join(w["m"] for w in words).replace(" ", "") != text.replace(" ", ""):
            words = []  # le découpage de Whisper ne redonne pas la ligne : pas de mot à mot
        start = words[0]["d"] if words else float(segment.start)
        offsets.append(start - time)
        output.append({"t": round(time, 2), "txt": text, "mots": words, "ecart": round(start - time, 2)})
    summary = judge_timing(offsets)
    summary["confiance"] = round(sum(probabilities) / len(probabilities), 2) if probabilities else None
    if summary["confiance"] is not None and summary["confiance"] < CONFIDENCE_MIN.get(audio_source, 0.25):
        summary["niveau"] = "douteux"
        summary["raison"] = (f"le texte est mal retrouvé dans la voix (confiance "
                             f"{round(summary['confiance'] * 100)} %) : ce n'est peut-être pas le bon "
                             "texte, ni la bonne version")
    summary["pires"] = [{"i": i, "t": round(lines[i][0], 2), "ecart": e} for i, e in
                        sorted(((i, round(e, 2)) for i, e in enumerate(offsets)), key=lambda x: -abs(x[1]))[:3]
                        if abs(e) > LINE_THRESHOLD]
    return {**base, "resume": summary, "lignes": output}


def check_timing(audio: Path, lrc: str, language: str, session: WhisperSession) -> dict:
    """Aligne les lignes d'un .lrc sur la voix isolée : minutage de chaque mot et indice de doute."""
    lines = [(t, text) for t, text in lrc_lines(lrc) if text]
    base = {"version": 1, "lrc": fingerprint(lrc), "audio": "voix",
            "modele": session.config.model, "langue": language}
    if len(lines) < MIN_LINES:
        return doubtful(base, "pas assez de lignes minutées", len(lines))
    try:
        result = run_alignment(session.model, audio, [text for _, text in lines], language)
    except Exception:  # stable-ts lève une exception quand trop de mots ne sont pas retrouvés
        return doubtful(base, "la voix n'a pas été retrouvée avec ce texte", len(lines))
    return words_document(result, lines, base)


def check_alignment(starts: list[float], duration: float | None) -> None:
    """Refuse un alignement dégénéré (toutes les lignes au même instant, ou tassées au début)."""
    if len(starts) < MIN_LINES:
        raise AlignmentError("trop peu de lignes alignées")
    rounded = [round(start, 1) for start in starts]
    if len(set(rounded)) < 0.8 * len(rounded):
        raise AlignmentError("lignes alignées au même instant")
    if duration and (rounded[-1] - rounded[0]) < 0.2 * min(duration, 120):
        raise AlignmentError("lignes tassées au début de la chanson")
    if duration and starts[-1] > duration + 5:
        raise AlignmentError("l'alignement dépasse la durée de la chanson")


def align_plain_text(
    audio: Path, text: str, language: str, session: WhisperSession, duration: float | None
) -> tuple[str, dict]:
    """Aligne un texte brut sur la voix isolée : (.lrc, words.json) en un seul passage de Whisper."""
    lines = clean_plain_text(text)
    if len(lines) < MIN_LINES:
        raise AlignmentError("il faut au moins trois lignes de paroles")
    try:
        result = run_alignment(session.model, audio, lines, language)
    except Exception as error:
        raise AlignmentError(f"alignement refusé par Whisper ({type(error).__name__})") from error
    segments = [(float(s.start), (s.text or "").strip()) for s in result.segments if (s.text or "").strip()]
    check_alignment([start for start, _ in segments], duration)
    lrc = build_lrc(segments)
    base = {"version": 1, "lrc": fingerprint(lrc), "audio": "voix",
            "modele": session.config.model, "langue": language}
    return lrc, words_document(result, lrc_lines(lrc), base)


def elrc_document(lines: list[ElrcLine], lrc: str, language: str) -> dict:
    """`words.json` à partir d'un eLRC : le minutage au mot vient de la source, sans Whisper."""
    output = [{"t": line.time, "txt": line.text,
               "mots": [{"m": w.text, "d": w.start, "f": w.end} for w in line.words],
               "ecart": round(line.words[0].start - line.time, 2) if line.words else 0.0}
              for line in lines]
    summary = {"niveau": "ok", "raison": "minutage au mot fourni par la source (eLRC)",
               "decalage": 0.0, "part_proche": 1.0, "lignes": len(output),
               "confiance": None, "pires": []}
    return {"version": 1, "lrc": fingerprint(lrc), "audio": "aucun", "modele": "elrc",
            "langue": language, "resume": summary, "lignes": output}


def whisper_available() -> bool:
    return module_present("stable_whisper")
