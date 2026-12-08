import json

import pytest

from app.models import TrackStatus
from tests.conftest import make_tone, measure_lufs
from worker.pipeline import align, orchestrator
from worker.pipeline.align import AlignConfig, AlignmentError
from worker.pipeline.download import DownloadError, DownloadResult
from worker.pipeline.lyrics import FoundLyrics, parse_elrc
from worker.pipeline.reliability import ReliabilityCheckFailed
from worker.pipeline.separate import SeparationResult
from worker.pipeline.types import PipelineInput
from worker.pipeline.version_choice import Candidate

LRC = "[00:01.00]Ligne un\n[00:02.00]Ligne deux\n[00:03.00]Ligne trois\n"
NO_ALIGN = AlignConfig(enabled=False)


@pytest.fixture
def stubbed_steps(tmp_path, monkeypatch):
    seen = {"released": 0}

    def fake_download(pipeline_input, workdir):
        seen["downloaded_url"] = pipeline_input.youtube_url
        workdir.mkdir(parents=True)
        wav = workdir / "download.wav"
        make_tone(wav)
        return DownloadResult(wav, "Chaîne", "Artiste - Titre", 5.0)

    def fake_separate(source, out_dir, torch_threads=1):
        seen["normalized"] = source
        seen["lufs"] = measure_lufs(source)
        out_dir.mkdir(parents=True)
        vocal, instrumental = out_dir / "vocal.opus", out_dir / "instrumental.opus"
        vocal.write_bytes(b"voix")
        instrumental.write_bytes(b"musique")
        return SeparationResult(vocal, instrumental, 0.1)

    def fake_release():
        seen["released"] += 1

    def fake_find_lyrics(artist, title, duration):
        seen["lyrics_query"] = (artist, title, duration)
        seen["released_before_lyrics"] = seen["released"]
        return FoundLyrics(kind="synced", source="lrclib", lrc=LRC)

    def fake_choose_version(artist, title, has_synced_lyrics=None):
        seen["searched"] = (artist, title)
        return seen.get("candidate") or Candidate("https://youtube/choisie", artist, title, duration=200)

    monkeypatch.setattr(orchestrator, "download_audio", fake_download)
    monkeypatch.setattr(orchestrator, "separate", fake_separate)
    monkeypatch.setattr(orchestrator, "release_model", fake_release)
    monkeypatch.setattr(orchestrator, "find_lyrics", fake_find_lyrics)
    monkeypatch.setattr(orchestrator, "choose_version", fake_choose_version)
    return seen


def run_job(tmp_path, align_config=NO_ALIGN, **fields):
    values = dict(job_id=7, youtube_url="https://exemple.org/v", artist=None, title=None)
    values.update(fields)
    return orchestrator.run(
        PipelineInput(**values), work_root=tmp_path / "tmp", library_dir=tmp_path / "library",
        align_config=align_config,
    )


def test_run_stores_stems_in_the_library(tmp_path, stubbed_steps):
    result = run_job(tmp_path)

    assert (result.artist, result.title) == ("Artiste", "Titre")
    assert result.vocal_path == "artiste/titre/vocal.opus"
    assert result.instrumental_path == "artiste/titre/instrumental.opus"
    assert result.duration_seconds == 5.0
    assert result.status is TrackStatus.READY
    assert result.lyrics_path == "artiste/titre/lyrics.lrc"
    assert (tmp_path / "library" / result.lyrics_path).read_text(encoding="utf-8") == LRC
    assert (tmp_path / "library" / result.vocal_path).read_bytes() == b"voix"
    assert (tmp_path / "library" / result.instrumental_path).read_bytes() == b"musique"


def test_run_separates_the_normalized_audio(tmp_path, stubbed_steps):
    run_job(tmp_path)
    assert abs(stubbed_steps["lufs"] + 12) <= 0.5


def test_demucs_is_released_before_the_lyrics_and_whisper(tmp_path, stubbed_steps):
    run_job(tmp_path)
    assert stubbed_steps["released_before_lyrics"] == 1


def test_run_removes_the_work_directory(tmp_path, stubbed_steps):
    run_job(tmp_path)
    assert not (tmp_path / "tmp" / "import-7").exists()


def test_run_removes_the_work_directory_on_failure(tmp_path, monkeypatch):
    def failing_download(pipeline_input, workdir):
        workdir.mkdir(parents=True)
        (workdir / "partial.webm").write_bytes(b"x")
        raise DownloadError("introuvable")

    monkeypatch.setattr(orchestrator, "download_audio", failing_download)
    with pytest.raises(DownloadError):
        run_job(tmp_path)
    assert not (tmp_path / "tmp" / "import-7").exists()


def test_search_request_downloads_the_chosen_version(tmp_path, stubbed_steps):
    result = run_job(tmp_path, youtube_url=None, artist="Éric", title="Ça va")
    assert stubbed_steps["searched"] == ("Éric", "Ça va")
    assert stubbed_steps["downloaded_url"] == "https://youtube/choisie"
    assert (result.artist, result.title) == ("Éric", "Ça va")
    assert result.vocal_path == "eric/ca-va/vocal.opus"


def test_explicit_url_skips_the_version_search(tmp_path, stubbed_steps):
    run_job(tmp_path, artist="Un autre artiste", title="Un autre titre")
    assert "searched" not in stubbed_steps
    assert stubbed_steps["downloaded_url"] == "https://exemple.org/v"


def test_no_conforming_version_sends_the_request_to_check(tmp_path, stubbed_steps):
    stubbed_steps["candidate"] = Candidate("https://youtube/live", "A", "T (Live)", status="to_check",
                                           remark="version live non demandée")
    with pytest.raises(ReliabilityCheckFailed, match="version live non demandée"):
        run_job(tmp_path, youtube_url=None, artist="A", title="T")
    assert "downloaded_url" not in stubbed_steps
    assert not (tmp_path / "tmp" / "import-7").exists()
    assert not (tmp_path / "library").exists() or not any((tmp_path / "library").iterdir())


def test_bypass_downloads_the_best_non_conforming_version(tmp_path, stubbed_steps):
    stubbed_steps["candidate"] = Candidate("https://youtube/live", "A", "T (Live)", status="to_check")
    result = run_job(tmp_path, youtube_url=None, artist="A", title="T", bypass_reliability_check=True)
    assert stubbed_steps["downloaded_url"] == "https://youtube/live"
    assert result.status is TrackStatus.READY


def test_search_request_needs_artist_and_title(tmp_path, stubbed_steps):
    with pytest.raises(DownloadError):
        run_job(tmp_path, youtube_url=None, artist="Seul")


def test_pick_version_probes_lrclib_for_the_duration(monkeypatch):
    seen = {}

    def fake_choose(artist, title, has_synced_lyrics=None):
        seen["probe"] = has_synced_lyrics
        return Candidate("u", artist, title)

    monkeypatch.setattr(orchestrator, "choose_version", fake_choose)
    assert orchestrator.pick_version(PipelineInput(1, None, "A", "T")).url == "u"
    assert seen["probe"] is orchestrator.has_exact_synced_lyrics


def test_existing_library_entry_is_not_overwritten(tmp_path, stubbed_steps):
    first = run_job(tmp_path, job_id=1)
    second = run_job(tmp_path, job_id=2)
    assert first.vocal_path == "artiste/titre/vocal.opus"
    assert second.vocal_path == "artiste/titre-2/vocal.opus"


@pytest.mark.parametrize(
    "downloaded, expected",
    [
        (DownloadResult(None, "Chaîne", "Rien à découper", 1, artist="Vrai Artiste", track="Vraie Piste"),
         ("Vrai Artiste", "Vraie Piste")),
        (DownloadResult(None, "Chaîne", "Titre seul", 1), ("Chaîne", "Titre seul")),
        (DownloadResult(None, None, None, None), ("Artiste inconnu", "Titre inconnu")),
    ],
)
def test_metadata_fallbacks(downloaded, expected):
    pipeline_input = PipelineInput(1, "https://exemple.org/v", None, None)
    assert orchestrator.resolve_metadata(pipeline_input, downloaded) == expected


def test_lyrics_are_searched_with_resolved_metadata(tmp_path, stubbed_steps):
    run_job(tmp_path)
    assert stubbed_steps["lyrics_query"] == ("Artiste", "Titre", 5.0)


def test_plain_lyrics_without_alignment_leave_the_track_without_synced_lyrics(tmp_path, stubbed_steps, monkeypatch):
    monkeypatch.setattr(orchestrator, "find_lyrics",
                        lambda *a: FoundLyrics(kind="plain", source="lrclib_plain", plain="a\nb\nc\n"))
    result = run_job(tmp_path)
    assert result.status is TrackStatus.LYRICS_MISSING
    assert result.lyrics_path == "artiste/titre/lyrics.txt"


def test_no_lyrics_is_not_an_error(tmp_path, stubbed_steps, monkeypatch):
    monkeypatch.setattr(orchestrator, "find_lyrics", lambda *a: FoundLyrics(kind="none"))
    result = run_job(tmp_path)
    assert result.status is TrackStatus.LYRICS_MISSING
    assert result.lyrics_path is None


def test_on_step_is_called_before_each_step_in_order(tmp_path, stubbed_steps):
    announced = []

    def on_step(step):
        announced.append(step)
        # L'annonce précède l'exécution : le répertoire de travail n'existe pas encore.
        stubbed_steps.setdefault("before_download", not (tmp_path / "tmp" / "import-7").exists())

    orchestrator.run(
        PipelineInput(job_id=7, youtube_url=None, artist="A", title="T"),
        work_root=tmp_path / "tmp",
        library_dir=tmp_path / "library",
        on_step=on_step,
        align_config=NO_ALIGN,
    )

    assert announced == ["search", "download", "normalize", "separate", "lyrics"]
    assert stubbed_steps["before_download"] is True


def test_on_step_can_abort_the_run_and_cleans_up(tmp_path, stubbed_steps):
    class Abort(Exception):
        pass

    def on_step(step):
        if step == "separate":
            raise Abort

    with pytest.raises(Abort):
        orchestrator.run(
            PipelineInput(job_id=7, youtube_url="https://exemple.org/v", artist=None, title=None),
            work_root=tmp_path / "tmp",
            library_dir=tmp_path / "library",
            on_step=on_step,
            align_config=NO_ALIGN,
        )

    assert "normalized" not in stubbed_steps
    assert not (tmp_path / "tmp" / "import-7").exists()


# --------------------------------------------------------------------------- attach_lyrics

class FakeSession:
    instances = []

    def __init__(self, config, device):
        self.config, self.device, self.closed = config, device, False
        type(self).instances.append(self)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.closed = True


@pytest.fixture
def whisper(monkeypatch):
    FakeSession.instances = []
    monkeypatch.setattr(align, "whisper_available", lambda: True)
    monkeypatch.setattr(align, "choose_language", lambda text, session, audio: ("fr", "devinée sur les paroles"))
    monkeypatch.setattr(orchestrator, "select_device", lambda: "cpu")
    return FakeSession


def attach(tmp_path, found, config=AlignConfig(), steps=None):
    return orchestrator.attach_lyrics(found, tmp_path, tmp_path / "vocal.opus", 200.0, config, 7,
                                      on_step=(steps.append if steps is not None else None),
                                      session_factory=FakeSession)


def read_words(tmp_path):
    return json.loads((tmp_path / "words.json").read_text(encoding="utf-8"))


def test_attach_nothing(tmp_path, whisper):
    assert attach(tmp_path, FoundLyrics(kind="none")).path is None
    assert list(tmp_path.iterdir()) == []


def test_attach_elrc_writes_words_without_whisper(tmp_path, whisper):
    lines = parse_elrc("[00:01.00] <00:01.00> Ligne <00:01.50> un\n[00:02.00] <00:02.00> deux\n"
                       "[00:03.00] <00:03.00> trois")
    found = FoundLyrics(kind="elrc", source="musixmatch_elrc", lrc=LRC, elrc=tuple(lines))
    result = attach(tmp_path, found)
    assert result.synced and (tmp_path / "lyrics.lrc").read_text(encoding="utf-8") == LRC
    assert read_words(tmp_path)["modele"] == "elrc"
    assert whisper.instances == []


def test_attach_synced_checks_the_timing(tmp_path, whisper, monkeypatch, caplog):
    def fake_check(audio, lrc, language, session):
        return {"version": 1, "lrc": align.fingerprint(lrc), "audio": "voix", "modele": "small",
                "langue": language, "resume": {"niveau": "decale", "raison": "r"}, "lignes": []}

    monkeypatch.setattr(align, "check_timing", fake_check)
    steps = []
    with caplog.at_level("INFO", logger="worker.pipeline"):
        result = attach(tmp_path, FoundLyrics(kind="synced", source="lrclib", lrc=LRC), steps=steps)
    assert result.synced and read_words(tmp_path)["lrc"] == align.fingerprint(LRC)
    assert steps == ["align"]
    assert whisper.instances[0].closed and whisper.instances[0].device == "cpu"
    assert "event=calage job_id=7 niveau=decale" in caplog.text


def test_attach_synced_keeps_the_lrc_when_the_check_crashes(tmp_path, whisper, monkeypatch):
    def crash(*args):
        raise MemoryError

    monkeypatch.setattr(align, "check_timing", crash)
    result = attach(tmp_path, FoundLyrics(kind="synced", source="lrclib", lrc=LRC))
    assert result.synced and not (tmp_path / "words.json").exists()


def test_attach_plain_text_aligned_becomes_ready(tmp_path, whisper, monkeypatch):
    monkeypatch.setattr(align, "align_plain_text", lambda audio, text, language, session, duration: (
        LRC, {"version": 1, "lrc": align.fingerprint(LRC), "audio": "voix", "modele": "small",
              "langue": language, "resume": {"niveau": "ok", "raison": "r"}, "lignes": []}))
    result = attach(tmp_path, FoundLyrics(kind="plain", source="lrclib_plain", plain="a\nb\nc\n"))
    assert result.synced and result.path.name == "lyrics.lrc"
    assert read_words(tmp_path)["lrc"] == align.fingerprint((tmp_path / "lyrics.lrc").read_text(encoding="utf-8"))
    assert not (tmp_path / "lyrics.txt").exists()


def test_attach_plain_text_alignment_failure_keeps_the_text(tmp_path, whisper, monkeypatch):
    def refuse(*args):
        raise AlignmentError("dégénéré")

    monkeypatch.setattr(align, "align_plain_text", refuse)
    result = attach(tmp_path, FoundLyrics(kind="plain", source="lrclib_plain", plain="a\nb\nc\n"))
    assert not result.synced and result.path.name == "lyrics.txt"
    assert not (tmp_path / "lyrics.lrc").exists()


@pytest.mark.parametrize("config, available", [(AlignConfig(enabled=False), True), (AlignConfig(), False)])
def test_attach_without_whisper(tmp_path, whisper, monkeypatch, config, available):
    monkeypatch.setattr(align, "whisper_available", lambda: available)
    result = attach(tmp_path, FoundLyrics(kind="synced", source="lrclib", lrc=LRC), config=config)
    assert result.synced and not (tmp_path / "words.json").exists()
    assert whisper.instances == []


def test_unexpected_lyrics_failure_does_not_fail_the_import(tmp_path, stubbed_steps, monkeypatch, caplog):
    def broken(artist, title, duration):
        raise KeyError("forme inattendue")

    monkeypatch.setattr(orchestrator, "find_lyrics", broken)
    with caplog.at_level("INFO", logger="worker.pipeline"):
        result = run_job(tmp_path)
    assert result.status is TrackStatus.LYRICS_MISSING and result.lyrics_path is None
    assert (tmp_path / "library" / result.vocal_path).exists()
    assert "event=lyrics_failed job_id=7" in caplog.text


def test_device_selection_failure_does_not_fail_the_import(tmp_path, whisper, monkeypatch, caplog):
    from worker.pipeline.separate import SeparationError

    def no_device():
        raise SeparationError("périphérique indisponible")

    monkeypatch.setattr(orchestrator, "select_device", no_device)
    with caplog.at_level("INFO", logger="worker.pipeline"):
        result = attach(tmp_path, FoundLyrics(kind="synced", source="lrclib", lrc=LRC))
    assert result.synced and (tmp_path / "lyrics.lrc").read_text(encoding="utf-8") == LRC
    assert "event=calage_failed job_id=7" in caplog.text
