import sys
import types
from dataclasses import dataclass, field

import numpy as np
import pytest

from worker.pipeline import align
from worker.pipeline.align import AlignConfig, AlignmentError, WhisperSession
from worker.pipeline.lyrics import parse_elrc

LRC = "[00:10.00]Première ligne\n[00:20.00]Deuxième ligne\n[00:30.00]Troisième ligne\n"
FRENCH = "je ne sais pas ce que tu veux mais elle est dans la maison et nous avons un chat pour le jardin"
ENGLISH = "you and i are in the night and the song is just like that but not for me"


@dataclass
class Word:
    word: str
    start: float
    end: float
    probability: float = 0.9


@dataclass
class Segment:
    text: str
    start: float
    words: list = field(default_factory=list)


@dataclass
class Result:
    segments: list


def segment(text, start, step=0.4, probability=0.9):
    words = [Word(f" {w}", round(start + i * step, 2), round(start + (i + 1) * step, 2), probability)
             for i, w in enumerate(text.split())]
    return Segment(text, start, words)


class FakeModel:
    def __init__(self, result=None, error=None):
        self.result, self.error, self.calls = result, error, []

    def align(self, audio, text, **options):
        self.calls.append((audio, text, options))
        if self.error:
            raise self.error
        return self.result


def session_with(model, model_name="small"):
    return WhisperSession(AlignConfig(model=model_name), loader=lambda config, device: model)


class TestAlignConfig:
    def test_defaults(self):
        assert AlignConfig.from_env({}) == AlignConfig(True, "openai", "small", None)

    def test_reads_the_environment(self):
        config = AlignConfig.from_env({"WORKER_ALIGN": "0", "WORKER_WHISPER_ENGINE": "Faster-Whisper",
                                       "WORKER_WHISPER_MODEL": "base", "WORKER_WHISPER_ROOT": "/opt/w"})
        assert config == AlignConfig(False, "faster-whisper", "base", "/opt/w")

    def test_unknown_engine_disables_alignment(self):
        assert AlignConfig.from_env({"WORKER_WHISPER_ENGINE": "autre"}).enabled is False


def test_fingerprint_ignores_bom_line_endings_and_outer_spaces():
    assert align.fingerprint(LRC) == align.fingerprint("﻿" + LRC.replace("\n", "\r\n") + "  ")
    assert len(align.fingerprint(LRC)) == 16
    assert align.fingerprint(LRC) != align.fingerprint(LRC + "x")


def test_trim_memory_never_raises():
    align.trim_memory()


class TestLoadWhisper:
    def fake_stable_whisper(self, monkeypatch):
        calls = []
        module = types.SimpleNamespace(
            load_model=lambda name, **o: calls.append(("openai", name, o)) or "openai-model",
            load_faster_whisper=lambda name, **o: calls.append(("faster", name, o)) or "faster-model",
        )
        monkeypatch.setitem(sys.modules, "stable_whisper", module)
        return calls

    def test_openai_engine_uses_the_preloaded_weights(self, monkeypatch):
        calls = self.fake_stable_whisper(monkeypatch)
        assert align.load_whisper(AlignConfig(model="base", root="/opt/w"), "cpu") == "openai-model"
        assert calls == [("openai", "base", {"device": "cpu", "download_root": "/opt/w"})]

    def test_faster_whisper_uses_int8_on_cpu(self, monkeypatch):
        calls = self.fake_stable_whisper(monkeypatch)
        align.load_whisper(AlignConfig(engine="faster-whisper"), "cpu")
        align.load_whisper(AlignConfig(engine="faster-whisper"), "cuda")
        assert [c[2]["compute_type"] for c in calls] == ["int8", "float16"]


class TestWhisperSession:
    def test_loads_lazily_once_and_releases(self):
        loads = []
        session = WhisperSession(AlignConfig(), "cpu", loader=lambda c, d: loads.append(d) or object())
        assert not session.loaded and loads == []
        model = session.model
        assert session.model is model and loads == ["cpu"]
        session.close()
        assert not session.loaded

    def test_context_manager_closes(self):
        with WhisperSession(AlignConfig(), loader=lambda c, d: object()) as session:
            session.model
        assert not session.loaded


class TestLanguage:
    def test_guess_language(self):
        assert align.guess_language(FRENCH) == ("fr", True)
        assert align.guess_language(ENGLISH) == ("en", True)
        assert align.guess_language("la la la") == ("fr", False)

    def test_loudest_window(self):
        samples = np.zeros(100 * align.SAMPLE_RATE, dtype="float32")
        samples[60 * align.SAMPLE_RATE:62 * align.SAMPLE_RATE] = 1.0
        window = align.loudest_window(samples)
        assert len(window) == 30 * align.SAMPLE_RATE and window.max() == 1.0
        short = np.ones(10)
        assert align.loudest_window(short) is short

    def test_choose_language_trusts_clear_lyrics(self):
        assert align.choose_language(ENGLISH, None, None) == ("en", "devinée sur les paroles")

    @pytest.mark.parametrize("detected, expected", [
        (("es", 0.9), ("es", "détectée sur la voix")),
        (("es", 0.4), ("fr", "par défaut")),
        (("ja", 0.99), ("fr", "par défaut")),
    ])
    def test_choose_language_listens_to_the_voice_when_unsure(self, tmp_path, detected, expected):
        result = align.choose_language("la la la", object(), tmp_path / "v.opus", detect=lambda s, a: detected)
        assert result == expected

    def test_choose_language_survives_a_detection_failure(self, tmp_path):
        def broken(session, audio):
            raise RuntimeError("ffmpeg absent")

        assert align.choose_language("la", object(), tmp_path, detect=broken) == ("fr", "par défaut")

    def test_detect_language_openai_and_faster(self, monkeypatch, tmp_path):
        class Tensor:
            def to(self, device):
                return self

        audio_module = types.SimpleNamespace(
            load_audio=lambda path: np.zeros(10, dtype="float32"),
            pad_or_trim=lambda x: x,
            log_mel_spectrogram=lambda x, n: Tensor(),
        )
        monkeypatch.setitem(sys.modules, "whisper", types.SimpleNamespace(audio=audio_module))

        openai_model = types.SimpleNamespace(dims=types.SimpleNamespace(n_mels=80), device="cpu",
                                             detect_language=lambda mel: (None, {"fr": 0.2, "en": 0.7}))
        assert align.detect_language(session_with(openai_model), tmp_path) == ("en", 0.7)

        faster_model = types.SimpleNamespace(detect_language=lambda window: ("de", 0.8, []))
        faster = WhisperSession(AlignConfig(engine="faster-whisper"), loader=lambda c, d: faster_model)
        assert align.detect_language(faster, tmp_path) == ("de", 0.8)


class TestJudgeTiming:
    def test_reliable(self):
        assert align.judge_timing([0.1, -0.2, 0.0, 0.3])["niveau"] == "ok"

    def test_constant_shift(self):
        summary = align.judge_timing([2.0, 2.1, 1.9, 2.2])
        assert summary["niveau"] == "decale" and "trop tôt" in summary["raison"]

    def test_to_check(self):
        assert align.judge_timing([0.1, 0.0, 0.2, 3.0])["niveau"] == "a_verifier"

    def test_doubtful(self):
        assert align.judge_timing([0.1, 3.0, -4.0, 5.0])["niveau"] == "douteux"


BASE = {"version": 1, "lrc": "x", "audio": "voix", "modele": "small", "langue": "fr"}
LINES = [(10.0, "Première ligne"), (20.0, "Deuxième ligne"), (30.0, "Troisième ligne")]


class TestWordsDocument:
    def test_gives_word_timings_and_level(self):
        result = Result([segment(text, t + 0.1) for t, text in LINES])
        document = align.words_document(result, LINES, BASE)
        assert set(document) == {"version", "lrc", "audio", "modele", "langue", "resume", "lignes"}
        first = document["lignes"][0]
        assert first == {"t": 10.0, "txt": "Première ligne", "ecart": 0.1,
                         "mots": [{"m": "Première", "d": 10.1, "f": 10.5}, {"m": "ligne", "d": 10.5, "f": 10.9}]}
        assert document["resume"]["niveau"] == "ok" and document["resume"]["confiance"] == 0.9
        assert document["resume"]["pires"] == []

    def test_segment_count_mismatch_is_doubtful(self):
        document = align.words_document(Result([segment("Première ligne", 10)]), LINES, BASE)
        assert document["resume"]["niveau"] == "douteux" and document["lignes"] == []

    def test_low_confidence_is_doubtful(self):
        result = Result([segment(text, t, probability=0.1) for t, text in LINES])
        assert align.words_document(result, LINES, BASE)["resume"]["niveau"] == "douteux"

    def test_words_that_do_not_rebuild_the_line_are_dropped(self):
        result = Result([segment("Autre chose", 10.0), segment(LINES[1][1], 20), segment(LINES[2][1], 30)])
        document = align.words_document(result, LINES, BASE)
        assert document["lignes"][0]["mots"] == []


class TestCheckTiming:
    def test_aligns_the_lrc_lines(self, tmp_path):
        model = FakeModel(Result([segment(text, t) for t, text in LINES]))
        document = align.check_timing(tmp_path / "vocal.opus", LRC, "fr", session_with(model))
        assert document["lrc"] == align.fingerprint(LRC) and document["modele"] == "small"
        assert document["resume"]["niveau"] == "ok"
        audio, text, options = model.calls[0]
        assert text == "Première ligne\nDeuxième ligne\nTroisième ligne"
        assert options == {"language": "fr", "original_split": True, "failure_threshold": 0.5, "verbose": None}

    def test_whisper_failure_is_doubtful_not_an_error(self, tmp_path):
        document = align.check_timing(tmp_path, LRC, "fr", session_with(FakeModel(error=RuntimeError("raté"))))
        assert document["resume"]["niveau"] == "douteux"

    def test_too_few_lines(self, tmp_path):
        document = align.check_timing(tmp_path, "[00:01.00]seule", "fr", session_with(FakeModel()))
        assert document["resume"]["niveau"] == "douteux"


class TestCheckAlignment:
    def test_accepts_spread_lines(self):
        align.check_alignment([10.0, 20.0, 30.0, 60.0], 200)

    @pytest.mark.parametrize("starts, duration", [
        ([10.0, 20.0], 200),
        ([5.0, 5.0, 5.0, 5.0, 6.0], 200),
        ([1.0, 2.0, 3.0, 4.0], 200),
        ([10.0, 100.0, 220.0], 200),
    ])
    def test_rejects_degenerate_alignments(self, starts, duration):
        with pytest.raises(AlignmentError):
            align.check_alignment(starts, duration)


class TestAlignPlainText:
    def test_builds_lrc_and_words_in_one_pass(self, tmp_path):
        model = FakeModel(Result([segment(text, t) for t, text in LINES]))
        lrc, document = align.align_plain_text(tmp_path, "[Refrain]\n" + "\n".join(t for _, t in LINES),
                                               "fr", session_with(model), 100)
        assert lrc == "[00:10.00]Première ligne\n[00:20.00]Deuxième ligne\n[00:30.00]Troisième ligne\n"
        assert document["lrc"] == align.fingerprint(lrc)
        assert len(model.calls) == 1 and document["resume"]["niveau"] == "ok"

    def test_rejects_short_text(self, tmp_path):
        with pytest.raises(AlignmentError):
            align.align_plain_text(tmp_path, "une\ndeux", "fr", session_with(FakeModel()), 200)

    def test_whisper_refusal_becomes_an_alignment_error(self, tmp_path):
        with pytest.raises(AlignmentError):
            align.align_plain_text(tmp_path, "a\nb\nc", "fr", session_with(FakeModel(error=RuntimeError())), 200)

    def test_degenerate_result_is_refused(self, tmp_path):
        model = FakeModel(Result([segment(text, 1.0) for _, text in LINES]))
        with pytest.raises(AlignmentError):
            align.align_plain_text(tmp_path, "a\nb\nc", "fr", session_with(model), 200)


def test_elrc_document():
    lines = parse_elrc("[00:10.00] <00:10.20> Un <00:10.60> mot\n[00:20.00] <00:20.00> deux\n[00:30.00] trois")
    document = align.elrc_document(lines, LRC, "fr")
    assert document["lrc"] == align.fingerprint(LRC)
    assert (document["audio"], document["modele"], document["resume"]["niveau"]) == ("aucun", "elrc", "ok")
    assert document["lignes"][0] == {"t": 10.0, "txt": "Un mot", "ecart": 0.2,
                                     "mots": [{"m": "Un", "d": 10.2, "f": 10.6}, {"m": "mot", "d": 10.6, "f": 11.6}]}
    assert document["lignes"][2] == {"t": 30.0, "txt": "trois", "mots": [], "ecart": 0.0}


def test_whisper_available(monkeypatch):
    monkeypatch.setattr(align, "module_present", lambda name: name == "stable_whisper")
    assert align.whisper_available() is True
