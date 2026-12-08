"""Tests lents : vrais poids Whisper préchargés dans l'image (aucun téléchargement)."""

import json
import subprocess

import pytest

from worker.pipeline import align
from worker.pipeline.align import AlignConfig, AlignmentError, WhisperSession

pytestmark = pytest.mark.slow

LRC = "[00:01.00]Bonjour tout le monde\n[00:04.00]Je chante une chanson\n[00:07.00]Et puis je m'en vais\n"


@pytest.fixture(scope="module")
def tone(tmp_path_factory):
    path = tmp_path_factory.mktemp("audio") / "vocal.opus"
    subprocess.run(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi",
         "-i", "sine=frequency=220:duration=12", "-c:a", "libopus", str(path)],
        check=True,
    )
    return path


@pytest.mark.parametrize("engine", ["openai", "faster-whisper"])
def test_real_model_never_crashes_on_a_voiceless_track(tone, engine):
    config = AlignConfig.from_env({"WORKER_WHISPER_ENGINE": engine, "WORKER_WHISPER_ROOT": "/opt/whisper"})
    with WhisperSession(config, "cpu") as session:
        try:
            session.model
        except Exception as error:  # poids de ce moteur non préchargés dans l'image
            pytest.skip(f"modèle {engine} indisponible : {error}")
        language, probability = align.detect_language(session, tone)
        assert isinstance(language, str) and 0.0 <= probability <= 1.0
        document = align.check_timing(tone, LRC, "fr", session)
        json.dumps(document)
        assert document["lrc"] == align.fingerprint(LRC)
        assert document["resume"]["niveau"] in align.LEVEL_LABELS
        try:
            lrc, words = align.align_plain_text(tone, "un\ndeux\ntrois", "fr", session, 12.0)
        except AlignmentError:
            pass  # attendu le plus souvent : aucune voix
        else:
            assert words["lrc"] == align.fingerprint(lrc)
    assert not session.loaded
