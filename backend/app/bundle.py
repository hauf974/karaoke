import json
import shutil
import subprocess
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO

REQUIRED_FILES = {"vocal.opus", "instrumental.opus", "metadata.json"}
# `words.json` : minutage au mot facultatif (format `mots.json` du workflow local),
# accepté seulement à côté d'un `lyrics.lrc`.
OPTIONAL_FILES = {"lyrics.lrc", "words.json"}
MAX_UNCOMPRESSED_BYTES = 200 * 1024 * 1024
DURATION_TOLERANCE_SECONDS = 2.0


class BundleError(Exception):
    """Bundle refusé : le message est destiné à l'administrateur."""


@dataclass(frozen=True)
class BundleMetadata:
    artist: str
    title: str
    duration_seconds: float


def parse_metadata(raw: bytes) -> BundleMetadata:
    try:
        data = json.loads(raw)
    except (ValueError, UnicodeDecodeError):
        raise BundleError("metadata.json n'est pas un JSON valide")
    if not isinstance(data, dict):
        raise BundleError("metadata.json doit contenir un objet")

    artist, title = data.get("artist"), data.get("title")
    duration = data.get("duration_seconds")
    if not (isinstance(artist, str) and artist.strip() and isinstance(title, str) and title.strip()):
        raise BundleError("metadata.json : artist et title sont obligatoires")
    if isinstance(duration, bool) or not isinstance(duration, (int, float)) or duration <= 0:
        raise BundleError("metadata.json : duration_seconds doit être un nombre positif")
    if data.get("source") != "local_bundle":
        raise BundleError('metadata.json : source doit valoir "local_bundle"')
    return BundleMetadata(artist.strip(), title.strip(), float(duration))


def check_words(directory: Path) -> bool:
    """Valide le `words.json` facultatif d'un bundle extrait. Retourne sa présence.

    Seule la forme est contrôlée ici : l'écran de chant n'utilise le fichier que
    si son empreinte `lrc` correspond au `lyrics.lrc` voisin.
    """
    path = directory / "words.json"
    if not path.exists():
        return False
    if not (directory / "lyrics.lrc").exists():
        raise BundleError("words.json n'est accepté qu'avec lyrics.lrc")
    try:
        data = json.loads(path.read_bytes())
    except (ValueError, UnicodeDecodeError):
        raise BundleError("words.json n'est pas un JSON valide")
    if not (isinstance(data, dict) and isinstance(data.get("lrc"), str)
            and isinstance(data.get("lignes"), list)):
        raise BundleError("words.json : objet avec lrc et lignes attendu")
    return True


def extract_bundle(upload: BinaryIO, destination: Path) -> tuple[BundleMetadata, bool]:
    """Extrait le zip dans `destination` sous des noms fixes. Retourne (métadonnées, paroles ?)."""
    try:
        archive = zipfile.ZipFile(upload)
    except zipfile.BadZipFile:
        raise BundleError("Le fichier envoyé n'est pas une archive zip valide")

    with archive:
        members = {info.filename: info for info in archive.infolist() if not info.is_dir()}
        unknown = set(members) - REQUIRED_FILES - OPTIONAL_FILES
        if unknown:
            raise BundleError(f"Fichiers inattendus dans le bundle : {', '.join(sorted(unknown))}")
        missing = REQUIRED_FILES - set(members)
        if missing:
            raise BundleError(f"Fichiers manquants dans le bundle : {', '.join(sorted(missing))}")
        if sum(info.file_size for info in members.values()) > MAX_UNCOMPRESSED_BYTES:
            raise BundleError("Le bundle est trop volumineux")

        try:
            destination.mkdir(parents=True)
            for name in members:
                with archive.open(name) as source, open(destination / name, "wb") as target:
                    shutil.copyfileobj(source, target)
        except (zipfile.BadZipFile, OSError, EOFError, RuntimeError) as exc:
            raise BundleError(f"Archive corrompue : {exc}")

    metadata = parse_metadata((destination / "metadata.json").read_bytes())
    check_words(destination)
    return metadata, "lyrics.lrc" in members


def probe_audio(path: Path) -> tuple[str, float]:
    """Retourne (codec, durée en secondes) d'un fichier audio, via ffprobe."""
    completed = subprocess.run(
        [
            "ffprobe", "-v", "error", "-select_streams", "a:0",
            "-show_entries", "stream=codec_name:format=duration", "-of", "json", str(path),
        ],
        capture_output=True, text=True,
    )
    try:
        data = json.loads(completed.stdout)
        return data["streams"][0]["codec_name"], float(data["format"]["duration"])
    except (ValueError, KeyError, IndexError):
        raise BundleError(f"{path.name} n'est pas un fichier audio lisible")


def check_audio(directory: Path, metadata: BundleMetadata) -> float:
    durations = []
    for name in ("vocal.opus", "instrumental.opus"):
        codec, duration = probe_audio(directory / name)
        if codec != "opus":
            raise BundleError(f"{name} doit être au format opus (trouvé : {codec})")
        durations.append(duration)
    if abs(durations[0] - durations[1]) > DURATION_TOLERANCE_SECONDS:
        raise BundleError("Les pistes voix et instrumental n'ont pas la même durée")
    measured = max(durations)
    if abs(measured - metadata.duration_seconds) > DURATION_TOLERANCE_SECONDS:
        raise BundleError(
            f"Durée annoncée ({metadata.duration_seconds:.0f} s) différente de la durée "
            f"mesurée ({measured:.0f} s)"
        )
    return measured
