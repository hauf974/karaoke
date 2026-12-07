import subprocess

import pytest

from tests.conftest import make_tone
from worker.pipeline import download
from worker.pipeline.download import DownloadError, build_query, download_audio
from worker.pipeline.types import PipelineInput


def pipeline_input(**fields) -> PipelineInput:
    values = dict(job_id=1, youtube_url=None, artist=None, title=None)
    values.update(fields)
    return PipelineInput(**values)


class FakeYoutubeDL:
    queries: list[str] = []
    info: dict = {}
    write_file = True

    def __init__(self, options):
        self.options = options

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def extract_info(self, query, download=True):
        type(self).queries.append(query)
        if self.write_file:
            target = self.options["outtmpl"].replace("%(ext)s", "wav")
            make_tone(target, seconds=2)
            self.info.setdefault("requested_downloads", [{"filepath": target}])
        return self.info


@pytest.fixture
def fake_ytdlp(monkeypatch):
    FakeYoutubeDL.queries = []
    FakeYoutubeDL.write_file = True
    FakeYoutubeDL.info = {"uploader": "Chaîne", "title": "Titre vidéo", "duration": 2}
    monkeypatch.setattr(download, "YoutubeDL", FakeYoutubeDL)
    return FakeYoutubeDL


def test_query_uses_url_when_given():
    query = build_query(pipeline_input(youtube_url="https://exemple.org/v", artist="A", title="T"))
    assert query == "https://exemple.org/v"


def test_query_never_falls_back_to_the_first_search_result():
    # Le choix de la version (version_choice) fournit l'URL : plus de `ytsearch1:`.
    with pytest.raises(DownloadError):
        build_query(pipeline_input(artist="Artiste", title="Titre"))


def test_query_requires_a_reference():
    with pytest.raises(DownloadError):
        build_query(pipeline_input(artist="Artiste"))


def test_download_produces_cd_quality_wav(tmp_path, fake_ytdlp):
    result = download_audio(pipeline_input(youtube_url="https://exemple.org/v"), tmp_path / "job")

    assert result.wav_path.exists()
    assert (result.uploader, result.title, result.duration_seconds) == ("Chaîne", "Titre vidéo", 2)
    probe = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "stream=sample_rate,channels,codec_name",
         "-of", "csv=p=0", str(result.wav_path)],
        capture_output=True, text=True, check=True,
    ).stdout.strip()
    assert probe == "pcm_s16le,44100,2"
    assert fake_ytdlp.queries == ["https://exemple.org/v"]


def test_download_takes_the_first_entry_of_a_playlist_answer(tmp_path, fake_ytdlp):
    fake_ytdlp.info = {
        "entries": [
            {"uploader": "Premier", "title": "Un", "duration": 2,
             "requested_downloads": [{"filepath": str(tmp_path / "job" / "source.wav")}]},
            {"uploader": "Second", "title": "Deux", "duration": 3},
        ]
    }
    result = download_audio(pipeline_input(youtube_url="https://exemple.org/v"), tmp_path / "job")
    assert result.uploader == "Premier"


def test_download_fails_when_nothing_found(tmp_path, fake_ytdlp):
    fake_ytdlp.write_file = False
    fake_ytdlp.info = {"entries": []}
    with pytest.raises(DownloadError):
        download_audio(pipeline_input(youtube_url="https://exemple.org/v"), tmp_path / "job")
