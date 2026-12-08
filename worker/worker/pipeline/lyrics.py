"""Recherche des paroles d'une piste, en cascade (workflow local validé, décision du 5 décembre 2026).

Ordre retenu, entièrement automatique sur le serveur :

1. eLRC (minutage au mot) s'il est trouvé : LRCLIB exact, puis Musixmatch par le
   module facultatif `syncedlyrics` ;
2. .lrc ligne à ligne : LRCLIB exact, puis recherche élargie LRCLIB (doublons
   regroupés, durée la plus proche d'abord), puis sites tiers par `syncedlyrics`
   (NetEase, Megalobiz, Musixmatch) ;
3. texte brut (plainLyrics, ou texte d'un .lrc d'une autre version), aligné
   ensuite sur la voix isolée par Whisper (voir `align.py`).

Aucune panne de source ne fait échouer l'import : la source suivante est essayée.
`fetch_lyrics` (LRCLIB exact seul) est conservé tel quel : le workflow local
d'Arnaud l'appelle directement (version d'interface 7).
"""

import importlib.util
import logging
import re
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout
from dataclasses import dataclass
from pathlib import Path

import requests

log = logging.getLogger("worker.pipeline")

LRCLIB_URL = "https://lrclib.net"
USER_AGENT = "karaoke-ltn (https://github.com/hauf974/karaoke)"
TIMEOUT_SECONDS = 15
# Fournisseurs de syncedlyrics essayés, dans l'ordre (le workflow local fait de même).
OTHER_PROVIDERS = ("NetEase", "Megalobiz", "Musixmatch")
# syncedlyrics n'a pas de délai réglable : au-delà, la source est abandonnée.
OTHER_SOURCE_TIMEOUT_SECONDS = 30
MIN_LINES = 3  # en dessous, un texte n'est pas pris pour un .lrc
SEARCH_LIMIT = 12
# Écart de durée toléré entre la version traitée et un .lrc de la recherche élargie.
MAX_DURATION_GAP_SECONDS = 3
# Dernière ligne tolérée après la fin de la chanson (fin de .lrc parfois approximative).
MAX_LAST_LINE_OVERRUN_SECONDS = 20

_TIMESTAMP = re.compile(r"\[(\d{1,3}):(\d{2}(?:[.:]\d{1,3})?)\]")
# Balise de décalage : le serveur d'affichage la soustrait aux lignes et aux mots.
_OFFSET_TAG = re.compile(r"\[offset:\s*([+-]?\d+)\s*\]", re.IGNORECASE)
# Dernier temps que le serveur sait lire (`[99:59.99]`), en centièmes de seconde.
MAX_LRC_CENTISECONDS = 99 * 6000 + 5999
_WORD_TIMESTAMP = re.compile(r"<(\d{1,3}):(\d{2}(?:[.:]\d{1,3})?)>")
_METADATA = re.compile(r"^\s*\[(ar|ti|al|by|length|la|re|ve|offset|au|id):[^\]]*\]\s*$", re.IGNORECASE)
_SECTION = re.compile(r"^\s*[\[(][^\])]{1,40}[\])]\s*$")  # « [Refrain] », « (x2) » seuls sur la ligne


class LyricsError(Exception):
    """Paroles inutilisables pour cette piste."""


@dataclass(frozen=True)
class LyricsResult:
    path: Path | None
    synced: bool


NO_LYRICS = LyricsResult(path=None, synced=False)


@dataclass(frozen=True)
class TimedWord:
    text: str
    start: float
    end: float


@dataclass(frozen=True)
class ElrcLine:
    time: float
    text: str
    words: tuple[TimedWord, ...]


@dataclass(frozen=True)
class FoundLyrics:
    """Résultat de la cascade. `kind` : elrc, synced, plain ou none."""

    kind: str
    source: str = ""
    lrc: str = ""  # .lrc ligne à ligne (elrc et synced)
    plain: str = ""  # texte brut à aligner (plain)
    elrc: tuple[ElrcLine, ...] = ()


NOTHING_FOUND = FoundLyrics(kind="none")


# --------------------------------------------------------------------------- LRCLIB exact

def lrclib_get(
    artist: str, title: str, duration_seconds: float | None, base_url: str = LRCLIB_URL
) -> dict | None:
    """Réponse de `/api/get` (correspondance exacte), None si le titre est inconnu.

    Lève `requests.RequestException` ou `ValueError` en cas de panne.
    """
    params = {"artist_name": artist, "track_name": title}
    if duration_seconds:
        params["duration"] = str(round(duration_seconds))
    response = requests.get(
        f"{base_url}/api/get",
        params=params,
        headers={"User-Agent": USER_AGENT},
        timeout=TIMEOUT_SECONDS,
    )
    if response.status_code == 404:
        return None
    response.raise_for_status()
    return response.json()


def fetch_lyrics(
    artist: str,
    title: str,
    duration_seconds: float | None,
    destination: Path,
    base_url: str = LRCLIB_URL,
) -> LyricsResult:
    """Écrit lyrics.lrc (synchronisées) ou lyrics.txt (brutes) dans `destination`.

    Une absence de paroles ou une panne de LRCLIB ne fait jamais échouer l'import :
    la piste est simplement signalée sans paroles synchronisées.
    """
    try:
        payload = lrclib_get(artist, title, duration_seconds, base_url)
    except (requests.RequestException, ValueError) as exc:
        log.warning("event=lyrics_unavailable artist=%r title=%r error=%s", artist, title, exc)
        return NO_LYRICS
    if payload is None:
        log.info("event=lyrics_not_found artist=%r title=%r", artist, title)
        return NO_LYRICS

    if payload.get("instrumental"):
        return NO_LYRICS
    synced = (payload.get("syncedLyrics") or "").strip()
    if synced:
        path = destination / "lyrics.lrc"
        path.write_text(synced + "\n", encoding="utf-8")
        return LyricsResult(path=path, synced=True)
    plain = (payload.get("plainLyrics") or "").strip()
    if plain:
        path = destination / "lyrics.txt"
        path.write_text(plain + "\n", encoding="utf-8")
        return LyricsResult(path=path, synced=False)
    return NO_LYRICS


def has_exact_synced_lyrics(
    artist: str, title: str, duration_seconds: float | None, base_url: str = LRCLIB_URL
) -> bool:
    """Vrai si LRCLIB a des paroles synchronisées pour cette durée (sert au choix de version)."""
    payload = lrclib_get(artist, title, duration_seconds, base_url)
    return bool(payload and (payload.get("syncedLyrics") or "").strip())


# --------------------------------------------------------------------------- texte et .lrc

def _seconds(match: re.Match) -> float:
    return int(match.group(1)) * 60 + float(match.group(2).replace(":", "."))


def lrc_lines(text: str) -> list[tuple[float, str]]:
    """Lignes horodatées d'un .lrc, comme le serveur les lit (une ligne sans balise est ignorée)."""
    lines = []
    for raw in text.splitlines():
        stamps = list(_TIMESTAMP.finditer(raw))
        if not stamps or _METADATA.match(raw):
            continue
        clean = _TIMESTAMP.sub("", raw).strip()
        lines += [(_seconds(stamp), clean) for stamp in stamps]
    return sorted(lines, key=lambda line: line[0])


def is_lrc(text: str) -> bool:
    return sum(1 for line in text.splitlines() if _TIMESTAMP.match(line.strip())) >= MIN_LINES


def format_time(value: float) -> str:
    centiseconds = round(max(value, 0.0) * 100)  # arrondi d'abord : 59,999 s ne doit pas donner « 60.00 »
    return f"{centiseconds // 6000:02d}:{centiseconds % 6000 / 100:05.2f}"


def offset_seconds(text: str) -> float:
    """Décalage `[offset:±ms]` du fichier en secondes (0 sans balise), comme le serveur le lit."""
    match = _OFFSET_TAG.search(text)
    return int(match.group(1)) / 1000.0 if match else 0.0


def _shifted(value: float, offset: float) -> float:
    """Temps affiché : balise moins décalage, borné à 0 (convention du serveur)."""
    return max(value - offset, 0.0)


def build_lrc(lines: list[tuple[float, str]]) -> str:
    return "\n".join(f"[{format_time(t)}]{text}" for t, text in lines) + "\n"


def _rewrite_stamps(text: str) -> str:
    """Applique `[offset:]` aux balises, les réécrit en `[mm:ss.xx]` (le seul format que le serveur lit)
    et écarte les temps au-delà de 99 minutes ; la ligne `[offset:]` disparaît."""
    offset = offset_seconds(text)
    out = []
    for raw in text.split("\n"):
        if _OFFSET_TAG.search(raw):
            continue
        stamps = list(_TIMESTAMP.finditer(raw))
        if not stamps or _METADATA.match(raw):
            out.append(raw)
            continue
        times = [_shifted(_seconds(stamp), offset) for stamp in stamps]
        kept = [t for t in times if round(t * 100) <= MAX_LRC_CENTISECONDS]
        if kept:
            out.append("".join(f"[{format_time(t)}]" for t in kept) + _TIMESTAMP.sub("", raw))
    return "\n".join(out)


def normalize_lrc(text: str, duration: float | None = None) -> str:
    """Retourne un .lrc propre, ou lève `LyricsError` s'il ne convient pas à cette version."""
    text = text.replace("﻿", "").replace("\r\n", "\n").replace("\r", "\n").strip()
    text = _rewrite_stamps(text)
    with_text = [line for line in lrc_lines(text) if line[1]]
    if len(with_text) < MIN_LINES:
        raise LyricsError("pas assez de lignes minutées")
    if duration and with_text[0][0] > duration:
        raise LyricsError("les minutages commencent après la fin de la chanson")
    if duration and with_text[-1][0] > duration + MAX_LAST_LINE_OVERRUN_SECONDS:
        raise LyricsError("la dernière ligne dépasse la fin de la chanson (autre version)")
    return text + "\n"


def clean_plain_text(text: str) -> list[str]:
    """Lignes à chanter : sans lignes vides, sans titres de section ni balises de métadonnées."""
    lines = []
    for raw in text.replace("﻿", "").replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        line = raw.strip()
        if not line or _SECTION.match(line) or _METADATA.match(line):
            continue
        lines.append(_WORD_TIMESTAMP.sub("", _TIMESTAMP.sub("", line)).strip())
    return [" ".join(line.split()) for line in lines if line]


# --------------------------------------------------------------------------- eLRC

def is_elrc(text: str) -> bool:
    """Vrai si au moins trois lignes horodatées portent des balises de mot `<mm:ss.xx>`."""
    count = 0
    for line in text.splitlines():
        if _TIMESTAMP.match(line.strip()) and _WORD_TIMESTAMP.search(line):
            count += 1
    return count >= MIN_LINES


def parse_elrc(text: str) -> list[ElrcLine]:
    """Lignes d'un eLRC (`[00:12.00] <00:12.00> mot <00:12.40> mot ...`) avec le minutage de chaque mot.

    La fin d'un mot est le début du suivant ; celle du dernier mot est la balise finale
    si la ligne en a une, sinon le début de la ligne suivante (une seconde au plus).
    """
    parsed: list[tuple[float, list[tuple[float, str]], float | None, str]] = []
    offset = offset_seconds(text)
    for raw in text.splitlines():
        stamp = _TIMESTAMP.match(raw.strip())
        if not stamp or _METADATA.match(raw):
            continue
        body = raw.strip()[stamp.end():]
        pieces = _WORD_TIMESTAMP.split(body)
        # split avec deux groupes : [avant, min, sec, texte, min, sec, texte, ...]
        timed: list[tuple[float, str]] = []
        trailing_end = None
        for index in range(1, len(pieces) - 1, 3):
            start = _shifted(int(pieces[index]) * 60 + float(pieces[index + 1].replace(":", ".")), offset)
            word = pieces[index + 2].strip()
            if word:
                timed.append((start, word))
            else:
                trailing_end = start
        plain = " ".join(_WORD_TIMESTAMP.sub(" ", body).split())
        line_time = _shifted(_seconds(stamp), offset)
        if round(line_time * 100) <= MAX_LRC_CENTISECONDS:
            parsed.append((line_time, timed, trailing_end, plain))
    parsed.sort(key=lambda entry: entry[0])  # tri stable, comme le serveur

    lines: list[ElrcLine] = []
    for position, (line_time, timed, trailing_end, plain) in enumerate(parsed):
        next_line = parsed[position + 1][0] if position + 1 < len(parsed) else None
        words = []
        for index, (start, word) in enumerate(timed):
            if index + 1 < len(timed):
                end = timed[index + 1][0]
            elif trailing_end is not None:
                end = trailing_end
            else:
                end = min(next_line, start + 1.0) if next_line is not None else start + 1.0
            words.append(TimedWord(word, round(start, 2), round(max(end, start), 2)))
        # Ligne sans balise de mot : gardée, sans minutage au mot.
        text_line = " ".join(w.text for w in words) if words else plain
        lines.append(ElrcLine(round(line_time, 2), text_line, tuple(words)))
    return [line for line in lines if line.text]


def elrc_to_lrc(lines: list[ElrcLine]) -> str:
    """.lrc ligne à ligne (balises de mot retirées), lisible par l'écran de chant."""
    return build_lrc([(line.time, line.text) for line in sorted(lines, key=lambda line: line.time)])


# --------------------------------------------------------------------------- recherches

def module_present(name: str) -> bool:
    return importlib.util.find_spec(name) is not None


def _candidate(source: str, duration: float | None, lrc: str, reference: float | None) -> dict:
    lines = [line for line in lrc_lines(lrc) if line[1]]
    return {
        "source": source,
        "duration": round(duration) if duration else None,
        "gap": round(duration - reference) if duration and reference else None,
        "lines": len(lines),
        "lrc": lrc,
    }


def without_copies(candidates: list[dict]) -> list[dict]:
    """Le même .lrc est souvent publié pour plusieurs albums : n'en garder qu'un."""
    unique: dict[str, dict] = {}
    for candidate in candidates:
        key = re.sub(r"\s+", " ", candidate["lrc"]).strip().lower()
        if key in unique:
            unique[key]["copies"] += 1
        else:
            unique[key] = {**candidate, "copies": 1}
    return list(unique.values())


def by_duration(candidates: list[dict]) -> list[dict]:
    """Les durées les plus proches de la version traitée d'abord."""
    return sorted(
        candidates,
        key=lambda c: (abs(c["gap"]) if c["gap"] is not None else 10_000, -c["lines"]),
    )


def lrclib_search(
    artist: str, title: str, reference: float | None, base_url: str = LRCLIB_URL
) -> tuple[list[dict], list[str]]:
    """Recherche élargie de LRCLIB : .lrc candidats triés par durée, et textes bruts trouvés.

    Lève `requests.RequestException` ou `ValueError` en cas de panne.
    """
    results: dict = {}
    for params in ({"artist_name": artist, "track_name": title}, {"q": f"{artist} {title}"}):
        response = requests.get(
            f"{base_url}/api/search", params=params,
            headers={"User-Agent": USER_AGENT}, timeout=TIMEOUT_SECONDS,
        )
        response.raise_for_status()
        for element in response.json():
            results.setdefault(element.get("id"), element)
        if len(results) >= SEARCH_LIMIT:
            break
    synced, plain = [], []
    for element in results.values():
        if element.get("instrumental"):
            continue
        lrc = (element.get("syncedLyrics") or "").strip()
        if lrc:
            synced.append(_candidate("lrclib_search", element.get("duration"), lrc + "\n", reference))
        elif (element.get("plainLyrics") or "").strip():
            gap = abs(element["duration"] - reference) if element.get("duration") and reference else 10_000
            plain.append((gap, element["plainLyrics"].strip()))
    return by_duration(without_copies(synced))[:SEARCH_LIMIT], [text for _, text in sorted(plain, key=lambda p: p[0])]


def call_with_timeout(function: Callable, timeout: float, *args, **kwargs):
    """Appelle `function` dans un fil séparé ; lève TimeoutError au-delà de `timeout` secondes."""
    executor = ThreadPoolExecutor(max_workers=1)
    try:
        return executor.submit(function, *args, **kwargs).result(timeout=timeout)
    except FutureTimeout:
        raise TimeoutError(f"pas de réponse en {timeout:.0f} s")
    finally:
        executor.shutdown(wait=False)


def syncedlyrics_search(term: str, provider: str, **options) -> str | None:
    import syncedlyrics

    return call_with_timeout(
        syncedlyrics.search, OTHER_SOURCE_TIMEOUT_SECONDS, term, providers=[provider], **options
    )


def search_other_source(
    artist: str,
    title: str,
    provider: str,
    search: Callable[..., str | None] = syncedlyrics_search,
    **options,
) -> str | None:
    """Texte d'un site tiers (None si absent, en panne ou module manquant). Jamais d'exception."""
    if search is syncedlyrics_search and not module_present("syncedlyrics"):
        return None
    try:
        text = search(f"{title} {artist}", provider, **options)
    except Exception as error:  # un site tiers en panne ne doit pas bloquer les autres
        log.info("event=lyrics_source_failed provider=%s error=%s", provider, type(error).__name__)
        return None
    return text.strip() if text and text.strip() else None


def acceptable_lrc(lrc: str, duration: float | None) -> str | None:
    try:
        return normalize_lrc(lrc, duration)
    except LyricsError:
        return None


def find_lyrics(
    artist: str,
    title: str,
    duration: float | None,
    base_url: str = LRCLIB_URL,
    other_search: Callable[..., str | None] = syncedlyrics_search,
    providers: tuple[str, ...] = OTHER_PROVIDERS,
) -> FoundLyrics:
    """Cascade complète (voir l'en-tête du module). Ne lève jamais d'exception."""
    plain_texts: list[tuple[str, str]] = []  # (source, texte), dans l'ordre de préférence
    exact_lrc = ""

    try:
        payload = lrclib_get(artist, title, duration, base_url)
    except (requests.RequestException, ValueError) as error:
        log.warning("event=lyrics_unavailable source=lrclib error=%s", error)
        payload = None
    if payload and payload.get("instrumental"):
        return NOTHING_FOUND
    if payload:
        exact_lrc = (payload.get("syncedLyrics") or "").strip()
        if (payload.get("plainLyrics") or "").strip():
            plain_texts.append(("lrclib_plain", payload["plainLyrics"].strip()))

    # 1. eLRC : minutage au mot fourni par la source.
    def enhanced_lyrics():
        if exact_lrc and is_elrc(exact_lrc):
            yield "lrclib_elrc", exact_lrc
        text = search_other_source(artist, title, "Musixmatch", other_search, enhanced=True)
        if text and is_elrc(text):
            yield "musixmatch_elrc", text

    for source, text in enhanced_lyrics():
        lines = parse_elrc(text)
        lrc = acceptable_lrc(elrc_to_lrc(lines), duration) if lines else None
        if lrc:
            return FoundLyrics(kind="elrc", source=source, lrc=lrc, elrc=tuple(lines))

    # 2. .lrc ligne à ligne.
    if exact_lrc:
        lrc = acceptable_lrc(_WORD_TIMESTAMP.sub("", exact_lrc), duration)
        if lrc:
            return FoundLyrics(kind="synced", source="lrclib", lrc=lrc)
        plain_texts.append(("lrclib_other_version", exact_lrc))
    try:
        candidates, search_plain = lrclib_search(artist, title, duration, base_url)
    except (requests.RequestException, ValueError) as error:
        log.warning("event=lyrics_unavailable source=lrclib_search error=%s", error)
        candidates, search_plain = [], []
    for candidate in candidates:
        gap = candidate["gap"]
        lrc = None
        if gap is None or abs(gap) <= MAX_DURATION_GAP_SECONDS:
            lrc = acceptable_lrc(candidate["lrc"], duration)
        if lrc:
            return FoundLyrics(kind="synced", source="lrclib_search", lrc=lrc)
        # Autre version : le texte reste bon à aligner sur la voix.
        plain_texts.append(("lrclib_other_version", candidate["lrc"]))
    plain_texts += [("lrclib_search_plain", text) for text in search_plain]
    for provider in providers:
        text = search_other_source(artist, title, provider, other_search)
        if not text:
            continue
        if is_lrc(text):
            lrc = acceptable_lrc(_WORD_TIMESTAMP.sub("", text), duration)
            if lrc:
                return FoundLyrics(kind="synced", source=provider.lower(), lrc=lrc)
        plain_texts.append((f"{provider.lower()}_plain", text))

    # 3. Texte brut, à aligner sur la voix isolée.
    for source, text in plain_texts:
        lines = clean_plain_text(text)
        if len(lines) >= MIN_LINES:
            return FoundLyrics(kind="plain", source=source, plain="\n".join(lines) + "\n")
    return NOTHING_FOUND
