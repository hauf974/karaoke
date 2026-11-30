from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    session_secret: str = Field(min_length=16)

    admin_user: str = Field(min_length=1)
    admin_password_hash: str = Field(min_length=1)

    remote_user: str = Field(min_length=1)
    remote_password_hash: str = Field(min_length=1)

    data_dir: Path = Path("/data")
    static_dir: Path = Path("/app/static")

    @property
    def database_path(self) -> Path:
        return self.data_dir / "karaoke.sqlite"


def get_settings() -> Settings:
    return Settings()
