from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    session_secret: str = Field(min_length=16)

    admin_password_hash: str = Field(min_length=1)
    remote_password_hash: str = Field(min_length=1)

    # Canal d'alerte (section 6.4, jalon 6) : toujours lu depuis l'environnement,
    # jamais depuis un réglage d'administration stocké en base (voir la section
    # Secrets de CLAUDE.md). Seul le choix du canal actif est un réglage normal.
    telegram_bot_token: str | None = None
    telegram_chat_id: str | None = None
    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_user: str | None = None
    smtp_password: str | None = None
    alert_email_to: str | None = None

    data_dir: Path = Path("/data")
    library_dir: Path = Path("/library")
    static_dir: Path = Path("/app/static")

    @property
    def database_path(self) -> Path:
        return self.data_dir / "karaoke.sqlite"


def get_settings() -> Settings:
    return Settings()
