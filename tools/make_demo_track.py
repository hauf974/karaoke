#!/usr/bin/env python3
"""Construit une piste de démonstration synthétique et l'envoie à la bibliothèque.

La bibliothèque de développement est vide et une séparation Demucs réelle est
impraticable sur le serveur de dev (voir CLAUDE.md, jalon 2). Cet outil fabrique
avec ffmpeg seul (sans YouTube ni Demucs) un bundle conforme au format attendu
par `POST /api/admin/library/upload` : un instrumental (nappe d'accords), une
voix faite de sons purs à des fréquences connues, des paroles synchronisées et
les métadonnées. La voix en sons purs permet de vérifier objectivement un futur
décalage de tonalité (plus 2 demi-tons doit multiplier la fréquence par 1,1225).

Les paroles couvrent volontairement des cas pénibles de la vraie vie : un grand
intervalle entre deux lignes, une ligne vide, une ligne très longue, et un
silence après la dernière ligne.

Prérequis : ffmpeg dans le PATH (présent dans les images web et worker du projet).

Utilisation, depuis la racine du dépôt, en s'appuyant sur l'image worker qui a
à la fois ffmpeg et `requests` (le mot de passe est lu dans ADMIN_PASSWORD,
jamais stocké) :

  docker compose --profile server-processing run --rm --no-deps -T \\
    -v "$PWD":/repo:ro -e ADMIN_PASSWORD=... \\
    worker python /repo/tools/make_demo_track.py --server http://web:8000

Avec --no-upload, le bundle est seulement construit (utile avec --keep-bundle
pour l'inspecter, ou en test).
"""

import argparse
import json
import os
import subprocess
import sys
import tempfile
import zipfile
from dataclasses import dataclass
from pathlib import Path

DEFAULT_ARTIST = "Démo LTN"
DEFAULT_TITLE = "Gamme ascendante"
SAMPLE_RATE = 48000


@dataclass(frozen=True)
class Note:
    start: float
    duration: float
    frequency: float


# Mélodie en deux phrases séparées par un grand silence (voir docstring du module).
NOTES: tuple[Note, ...] = (
    Note(2.0, 1.0, 261.63),  # do
    Note(4.0, 1.0, 293.66),  # ré
    Note(6.0, 1.0, 329.63),  # mi
    Note(8.0, 1.0, 349.23),  # fa
    Note(10.0, 1.0, 392.00),  # sol
    Note(25.0, 1.0, 440.00),  # la
    Note(27.0, 1.0, 493.88),  # si
    Note(29.0, 1.5, 523.25),  # do aigu
)

# Accord de do majeur, tenu en fond pendant tout le morceau.
CHORD: tuple[float, ...] = (261.63, 329.63, 392.00)

TRACK_DURATION = 40.0

LONG_LINE = "La " * 60

LYRICS_LINES: tuple[tuple[float, str], ...] = (
    (2.0, "Do ré mi fa sol"),
    (12.0, ""),  # ligne vide : silence pendant le grand intervalle qui suit
    (25.0, LONG_LINE.strip()),  # ligne volontairement très longue
    (27.0, "Si la fin approche"),
    # Rien après 27 s : la chanson se termine à 40 s, silence final de treize secondes.
)


class FfmpegError(RuntimeError):
    """ffmpeg a échoué à produire un fichier ; le message contient sa sortie d'erreur."""


def run_ffmpeg(arguments: list[str]) -> None:
    completed = subprocess.run(["ffmpeg", "-y", *arguments], capture_output=True, text=True)
    if completed.returncode != 0:
        raise FfmpegError(completed.stderr[-4000:])


def build_instrumental(destination: Path, duration: float = TRACK_DURATION) -> None:
    inputs: list[str] = []
    labels: list[str] = []
    filters: list[str] = []
    fade_out_start = max(duration - 3.0, 0.0)
    for index, frequency in enumerate(CHORD):
        inputs += ["-f", "lavfi", "-i", f"sine=frequency={frequency}:sample_rate={SAMPLE_RATE}:duration={duration}"]
        filters.append(
            f"[{index}:a]afade=t=in:d=2,afade=t=out:st={fade_out_start}:d=3,volume=0.18[c{index}]"
        )
        labels.append(f"[c{index}]")
    mix = f"{''.join(labels)}amix=inputs={len(CHORD)}:duration=longest:normalize=0,aformat=channel_layouts=stereo,volume=0.9[out]"
    run_ffmpeg([
        *inputs,
        "-filter_complex", ";".join([*filters, mix]),
        "-map", "[out]",
        "-t", str(duration),
        "-c:a", "libopus", "-b:a", "96k",
        str(destination),
    ])


def build_vocal(destination: Path, notes: tuple[Note, ...] = NOTES, duration: float = TRACK_DURATION) -> None:
    inputs: list[str] = []
    labels: list[str] = []
    filters: list[str] = []
    for index, note in enumerate(notes):
        inputs += [
            "-f", "lavfi", "-i",
            f"sine=frequency={note.frequency}:sample_rate={SAMPLE_RATE}:duration={note.duration}",
        ]
        fade = min(0.03, note.duration / 4)
        fade_out_start = max(note.duration - fade, 0.0)
        delay_ms = round(note.start * 1000)
        filters.append(
            f"[{index}:a]afade=t=in:d={fade},afade=t=out:st={fade_out_start}:d={fade},"
            f"aformat=channel_layouts=stereo,adelay=delays={delay_ms}|{delay_ms},volume=0.55[n{index}]"
        )
        labels.append(f"[n{index}]")
    base_index = len(notes)
    inputs += [
        "-f", "lavfi", "-i",
        f"anullsrc=channel_layout=stereo:sample_rate={SAMPLE_RATE}:duration={duration}",
    ]
    labels.append(f"[{base_index}:a]")
    mix = f"{''.join(labels)}amix=inputs={len(notes) + 1}:duration=longest:normalize=0,volume=0.9[out]"
    run_ffmpeg([
        *inputs,
        "-filter_complex", ";".join([*filters, mix]),
        "-map", "[out]",
        "-t", str(duration),
        "-c:a", "libopus", "-b:a", "96k",
        str(destination),
    ])


def format_lrc_timestamp(seconds: float) -> str:
    minutes, remainder = divmod(seconds, 60.0)
    return f"[{int(minutes):02d}:{remainder:05.2f}]"


def build_lyrics(artist: str, title: str, lines: tuple[tuple[float, str], ...] = LYRICS_LINES) -> str:
    header = [f"[ar:{artist}]", f"[ti:{title}]", ""]
    body = [f"{format_lrc_timestamp(time)}{text}" for time, text in lines]
    return "\n".join([*header, *body]) + "\n"


def build_metadata(artist: str, title: str, duration: float) -> str:
    return json.dumps(
        {"artist": artist, "title": title, "duration_seconds": duration, "source": "local_bundle"},
        ensure_ascii=False,
    )


def build_bundle(destination: Path, *, vocal: Path, instrumental: Path, lyrics: str, metadata: str) -> Path:
    with zipfile.ZipFile(destination, "w", zipfile.ZIP_STORED) as archive:
        archive.write(vocal, "vocal.opus")
        archive.write(instrumental, "instrumental.opus")
        archive.writestr("lyrics.lrc", lyrics)
        archive.writestr("metadata.json", metadata)
    return destination


def make_demo_bundle(
    destination: Path,
    *,
    artist: str = DEFAULT_ARTIST,
    title: str = DEFAULT_TITLE,
    duration: float = TRACK_DURATION,
    lyrics_lines: tuple[tuple[float, str], ...] = LYRICS_LINES,
) -> Path:
    vocal_path = destination.parent / "vocal.opus"
    instrumental_path = destination.parent / "instrumental.opus"
    build_vocal(vocal_path, duration=duration)
    build_instrumental(instrumental_path, duration=duration)
    return build_bundle(
        destination,
        vocal=vocal_path,
        instrumental=instrumental_path,
        lyrics=build_lyrics(artist, title, lyrics_lines),
        metadata=build_metadata(artist, title, duration),
    )


class ServerRefused(Exception):
    """Le serveur a refusé la connexion ou le bundle ; le message est destiné à l'administrateur."""


def login(session, server: str, password: str) -> None:
    response = session.post(f"{server}/api/admin/login", json={"password": password}, timeout=30)
    if response.status_code == 401:
        raise ServerRefused("Mot de passe d'administration refusé par le serveur.")
    response.raise_for_status()


def upload_bundle(session, server: str, bundle: Path) -> dict | None:
    with bundle.open("rb") as handle:
        response = session.post(
            f"{server}/api/admin/library/upload",
            files={"bundle": (bundle.name, handle, "application/zip")},
            timeout=120,
        )
    if response.status_code == 409:
        return None
    if response.status_code != 201:
        raise ServerRefused(f"Envoi refusé ({response.status_code}) : {response.text}")
    return response.json()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--server", help="Adresse du serveur, par exemple http://web:8000")
    parser.add_argument("--artist", default=DEFAULT_ARTIST)
    parser.add_argument("--title", default=DEFAULT_TITLE)
    parser.add_argument("--duration", type=float, default=TRACK_DURATION)
    parser.add_argument("--keep-bundle", type=Path, help="Copier aussi le zip à cet emplacement")
    parser.add_argument("--no-upload", action="store_true", help="Construire le bundle sans l'envoyer")
    args = parser.parse_args()

    if not args.no_upload and not args.server:
        parser.error("--server est requis, sauf avec --no-upload")
    password = os.environ.get("ADMIN_PASSWORD")
    if not args.no_upload and not password:
        print("La variable d'environnement ADMIN_PASSWORD est requise.", file=sys.stderr)
        return 2

    with tempfile.TemporaryDirectory(prefix="karaoke-demo-") as scratch:
        try:
            bundle = make_demo_bundle(
                Path(scratch, "bundle.zip"), artist=args.artist, title=args.title, duration=args.duration
            )
        except FfmpegError as error:
            print(f"ffmpeg a échoué :\n{error}", file=sys.stderr)
            return 1

        if args.keep_bundle:
            import shutil

            shutil.copyfile(bundle, args.keep_bundle)
            print(f"Bundle copié vers {args.keep_bundle}", file=sys.stderr)
        if args.no_upload:
            return 0

        import requests

        session = requests.Session()
        server = args.server.rstrip("/")
        try:
            login(session, server, password)
            track = upload_bundle(session, server, bundle)
        except ServerRefused as refusal:
            print(refusal, file=sys.stderr)
            return 1

    if track is None:
        print("La piste de démonstration existe déjà dans la bibliothèque.", file=sys.stderr)
        return 0
    print(f"Envoyé : piste n° {track['id']}, statut {track['status']}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
