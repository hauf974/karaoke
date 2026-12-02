import pytest

from app.models import TrackStatus
from tests.conftest import make_tone, measure_lufs
from worker.pipeline import orchestrator
from worker.pipeline.download import DownloadError, DownloadResult
from worker.pipeline.lyrics import LyricsResult
from worker.pipeline.reliability import ReliabilityCheckFailed
from worker.pipeline.separate import SeparationResult
from worker.pipeline.types import PipelineInput


@pytest.fixture
def stubbed_steps(tmp_path, monkeypatch):
    seen = {}

    def fake_download(pipeline_input, workdir):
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

    def fake_fetch_lyrics(artist, title, duration, destination):
        seen["lyrics_query"] = (artist, title, duration)
        path = destination / "lyrics.lrc"
        path.write_text("[00:01.00] Ligne", encoding="utf-8")
        return LyricsResult(path, synced=True)

    monkeypatch.setattr(orchestrator, "download_audio", fake_download)
    monkeypatch.setattr(orchestrator, "separate", fake_separate)
    monkeypatch.setattr(orchestrator, "fetch_lyrics", fake_fetch_lyrics)
    return seen


def run_job(tmp_path, **fields):
    values = dict(job_id=7, youtube_url="https://exemple.org/v", artist=None, title=None)
    values.update(fields)
    return orchestrator.run(
        PipelineInput(**values), work_root=tmp_path / "tmp", library_dir=tmp_path / "library"
    )


def test_run_stores_stems_in_the_library(tmp_path, stubbed_steps):
    result = run_job(tmp_path)

    assert (result.artist, result.title) == ("Artiste", "Titre")
    assert result.vocal_path == "artiste/titre/vocal.opus"
    assert result.instrumental_path == "artiste/titre/instrumental.opus"
    assert result.duration_seconds == 5.0
    assert result.status is TrackStatus.READY
    assert result.lyrics_path == "artiste/titre/lyrics.lrc"
    assert (tmp_path / "library" / result.lyrics_path).exists()
    assert (tmp_path / "library" / result.vocal_path).read_bytes() == b"voix"
    assert (tmp_path / "library" / result.instrumental_path).read_bytes() == b"musique"


def test_run_separates_the_normalized_audio(tmp_path, stubbed_steps):
    run_job(tmp_path)
    assert abs(stubbed_steps["lufs"] + 12) <= 0.5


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


def test_requested_artist_and_title_win_over_video_metadata(tmp_path, stubbed_steps, monkeypatch):
    def fake_download(pipeline_input, workdir):
        workdir.mkdir(parents=True)
        wav = workdir / "download.wav"
        make_tone(wav)
        return DownloadResult(wav, "Chaîne", "Éric - Ça va (clip officiel)", 200.0)

    monkeypatch.setattr(orchestrator, "download_audio", fake_download)
    result = run_job(tmp_path, youtube_url=None, artist="Éric", title="Ça va")
    assert (result.artist, result.title) == ("Éric", "Ça va")
    assert result.vocal_path == "eric/ca-va/vocal.opus"


def test_reliability_check_blocks_a_search_mismatch(tmp_path, stubbed_steps):
    # `stubbed_steps` renvoie un titre vidéo « Artiste - Titre » et 5 secondes :
    # ne correspond à aucune demande réaliste par recherche (jamais une URL).
    with pytest.raises(ReliabilityCheckFailed):
        run_job(tmp_path, youtube_url=None, artist="Un autre artiste", title="Un autre titre")
    assert not (tmp_path / "tmp" / "import-7").exists()
    assert not (tmp_path / "library").exists() or not any((tmp_path / "library").iterdir())


def test_reliability_check_is_skipped_for_an_explicit_url(tmp_path, stubbed_steps):
    # Même décalage que ci-dessus (titre et durée ne correspondraient pas à une
    # recherche), mais la vidéo a été choisie explicitement par URL : la piste
    # se construit normalement.
    result = run_job(
        tmp_path, youtube_url="https://exemple.org/v", artist="Un autre artiste", title="Un autre titre"
    )
    assert result.status is TrackStatus.READY


def test_reliability_check_is_skipped_when_bypassed(tmp_path, stubbed_steps):
    result = run_job(
        tmp_path,
        youtube_url=None,
        artist="Un autre artiste",
        title="Un autre titre",
        bypass_reliability_check=True,
    )
    assert result.status is TrackStatus.READY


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


def test_plain_lyrics_only_leave_the_track_without_synced_lyrics(tmp_path, stubbed_steps, monkeypatch):
    def plain_only(artist, title, duration, destination):
        path = destination / "lyrics.txt"
        path.write_text("texte brut", encoding="utf-8")
        return LyricsResult(path, synced=False)

    monkeypatch.setattr(orchestrator, "fetch_lyrics", plain_only)
    result = run_job(tmp_path)
    assert result.status is TrackStatus.LYRICS_MISSING
    assert result.lyrics_path == "artiste/titre/lyrics.txt"


def test_no_lyrics_is_not_an_error(tmp_path, stubbed_steps, monkeypatch):
    monkeypatch.setattr(
        orchestrator, "fetch_lyrics", lambda *args: LyricsResult(None, synced=False)
    )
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
        PipelineInput(job_id=7, youtube_url="https://exemple.org/v", artist=None, title=None),
        work_root=tmp_path / "tmp",
        library_dir=tmp_path / "library",
        on_step=on_step,
    )

    assert announced == ["download", "normalize", "separate", "lyrics"]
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
        )

    assert "normalized" not in stubbed_steps
    assert not (tmp_path / "tmp" / "import-7").exists()
