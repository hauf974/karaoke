import logging
from dataclasses import dataclass
from pathlib import Path

import requests

log = logging.getLogger("worker.pipeline")

LRCLIB_URL = "https://lrclib.net"
USER_AGENT = "karaoke-ltn (https://github.com/hauf974/karaoke)"
TIMEOUT_SECONDS = 15


@dataclass(frozen=True)
class LyricsResult:
    path: Path | None
    synced: bool


NO_LYRICS = LyricsResult(path=None, synced=False)


def fetch_lyrics(
    artist: str,
    title: str,
    duration_seconds: float | None,
    destination: Path,
    base_url: str = LRCLIB_URL,
) -> LyricsResult:
    """Écrit lyrics.lrc (synchronisées) ou lyrics.txt (brutes) dans `destination`.

    Une absence de paroles ou une panne de LRCLIB ne fait jamais échouer l'import :
    la piste est simplement signalée sans paroles synchronisées.
    """
    params = {"artist_name": artist, "track_name": title}
    if duration_seconds:
        params["duration"] = str(round(duration_seconds))
    try:
        response = requests.get(
            f"{base_url}/api/get",
            params=params,
            headers={"User-Agent": USER_AGENT},
            timeout=TIMEOUT_SECONDS,
        )
        if response.status_code == 404:
            log.info("event=lyrics_not_found artist=%r title=%r", artist, title)
            return NO_LYRICS
        response.raise_for_status()
        payload = response.json()
    except (requests.RequestException, ValueError) as exc:
        log.warning("event=lyrics_unavailable artist=%r title=%r error=%s", artist, title, exc)
        return NO_LYRICS

    if payload.get("instrumental"):
        return NO_LYRICS
    synced = (payload.get("syncedLyrics") or "").strip()
    if synced:
        path = destination / "lyrics.lrc"
        path.write_text(synced + "\n", encoding="utf-8")
        return LyricsResult(path=path, synced=True)
    plain = (payload.get("plainLyrics") or "").strip()
    if plain:
        path = destination / "lyrics.txt"
        path.write_text(plain + "\n", encoding="utf-8")
        return LyricsResult(path=path, synced=False)
    return NO_LYRICS
