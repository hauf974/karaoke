import pytest

from tests.conftest import make_tone, measure_lufs
from worker.pipeline import orchestrator
from worker.pipeline.download import DownloadResult
from worker.pipeline.orchestrator import PipelineIncomplete
from worker.pipeline.types import PipelineInput


def test_run_leaves_a_normalized_wav_in_the_job_directory(tmp_path, monkeypatch):
    def fake_download(pipeline_input, workdir):
        workdir.mkdir(parents=True)
        wav = workdir / "download.wav"
        make_tone(wav)
        return DownloadResult(wav, "Chaîne", "Titre", 5.0)

    monkeypatch.setattr(orchestrator, "download_audio", fake_download)

    with pytest.raises(PipelineIncomplete):
        orchestrator.run(PipelineInput(7, "https://exemple.org/v", None, None), work_root=tmp_path)

    normalized = tmp_path / "import-7" / "normalized.wav"
    assert normalized.exists()
    assert abs(measure_lufs(normalized) + 12) <= 0.5
