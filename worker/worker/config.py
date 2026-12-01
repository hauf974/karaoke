from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class WorkerSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    data_dir: Path = Path("/data")
    work_dir: Path = Path("/tmp")
    library_dir: Path = Path("/library")
    torch_threads: int = 1
    poll_seconds: float = 5.0
    local_mode_sleep_seconds: float = 30.0

    @property
    def database_path(self) -> Path:
        return self.data_dir / "karaoke.sqlite"
