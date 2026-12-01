import re
import subprocess

import pytest

from app.models import KeyValue
from worker.db import create_db_engine, create_session_factory, initialise_schema


@pytest.fixture
def session_factory():
    # Le traitement serveur est désactivé par défaut : les tests du pipeline l'activent.
    engine = create_db_engine("sqlite:///:memory:")
    initialise_schema(engine)
    factory = create_session_factory(engine)
    with factory() as session:
        session.add(KeyValue(key="processing_location", value="server"))
        session.commit()
    yield factory
    engine.dispose()


def make_tone(path, seconds: float = 5.0, volume: float = 0.03) -> None:
    subprocess.run(
        [
            "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
            "-f", "lavfi", "-i", f"sine=frequency=1000:duration={seconds}",
            "-af", f"volume={volume}", "-ac", "2", "-ar", "44100",
            str(path),
        ],
        check=True,
    )


def measure_lufs(path) -> float:
    completed = subprocess.run(
        ["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-af", "ebur128", "-f", "null", "-"],
        capture_output=True, text=True, check=True,
    )
    summary = completed.stderr.rsplit("Summary:", 1)[1]
    return float(re.search(r"I:\s+(-?[\d.]+) LUFS", summary).group(1))
