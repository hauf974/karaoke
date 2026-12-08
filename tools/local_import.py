#!/usr/bin/env python3
"""Import local : exécute le pipeline complet sur ce PC puis envoie le résultat au serveur.

À utiliser quand le paramètre « lieu de traitement » de l'administration vaut « local »,
depuis un PC plus puissant que le serveur.

Prérequis système :
  - Python 3.12
  - ffmpeg et ffprobe dans le PATH
  - 4 Go de RAM libres au minimum pour la séparation Demucs (modèle mdx_extra_q)
  - Connexion internet (YouTube, LRCLIB, premier téléchargement du modèle Demucs)

Installation, depuis la racine du dépôt, Linux ou macOS (PyTorch CPU) :
  python3.12 -m venv .venv-import && . .venv-import/bin/activate
  pip install torch torchaudio --index-url https://download.pytorch.org/whl/cpu
  pip install -r tools/requirements.txt

Installation sous Windows avec une carte graphique NVIDIA (CUDA, nettement plus
rapide que le CPU pour la séparation) :
  py -3.12 -m venv .venv-import
  .venv-import/Scripts/Activate.ps1
  pip install torch==2.6.0 torchaudio==2.6.0 --index-url https://download.pytorch.org/whl/cu124
  pip install -r tools/requirements.txt

Sous Windows, `tools/requirements.txt` installe `diffq-fixed` à la place de `diffq`
(même module, mais fourni précompilé : `diffq` seul exige les outils C++ de Visual
Studio pour se compiler avec Python 3.12).

Le périphérique de calcul de la séparation se choisit automatiquement (`cuda` si
PyTorch le détecte, sinon `cpu`) ; la variable `KARAOKE_DEVICE` (`cpu` ou `cuda`)
force la valeur si besoin. Le serveur garde PyTorch CPU dans tous les cas (image
du worker inchangée) : cette variable ne concerne que l'exécution sur ce PC.

Utilisation (le mot de passe d'administration est lu dans ADMIN_PASSWORD, jamais stocké) :

  Linux ou macOS (bash) :
    ADMIN_PASSWORD=... python tools/local_import.py --server https://... "https://www.youtube.com/watch?v=..."
    ADMIN_PASSWORD=... python tools/local_import.py --server https://... --artist "Artiste" --title "Titre"

  Windows (PowerShell, la syntaxe ci-dessus ne fonctionne pas) :
    $env:ADMIN_PASSWORD = "..."
    python tools/local_import.py --server https://... "https://www.youtube.com/watch?v=..."

Le paquet envoyé (zip) contient vocal.opus, instrumental.opus, metadata.json et, si des
paroles synchronisées existent, lyrics.lrc, accompagné de words.json (minutage au mot) quand
le calage Whisper l'a produit. Des paroles brutes seules ne sont pas envoyées.
"""

import argparse
import json
import os
import shutil
import sys
import tempfile
import time
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
for candidate in (ROOT / "worker", ROOT / "backend"):
    if candidate.is_dir():
        sys.path.insert(0, str(candidate))

from app.models import TrackStatus  # noqa: E402
from worker.pipeline import orchestrator  # noqa: E402
from worker.pipeline.types import PipelineInput, PipelineResult  # noqa: E402


def build_bundle(result: PipelineResult, library_dir: Path, destination: Path) -> Path:
    metadata = {
        "artist": result.artist,
        "title": result.title,
        "duration_seconds": result.duration_seconds,
        "source": "local_bundle",
    }
    with zipfile.ZipFile(destination, "w", zipfile.ZIP_STORED) as archive:
        archive.write(library_dir / result.vocal_path, "vocal.opus")
        archive.write(library_dir / result.instrumental_path, "instrumental.opus")
        if result.lyrics_path and result.lyrics_path.endswith(".lrc"):
            archive.write(library_dir / result.lyrics_path, "lyrics.lrc")
            words = (library_dir / result.lyrics_path).with_name("words.json")
            if words.is_file():
                archive.write(words, "words.json")
        archive.writestr("metadata.json", json.dumps(metadata, ensure_ascii=False))
    return destination


class ServerRefused(Exception):
    """Le serveur a refusé la connexion ou le bundle ; le message est destiné à l'administrateur."""


def login(session, server: str, password: str) -> None:
    response = session.post(f"{server}/api/admin/login", json={"password": password}, timeout=30)
    if response.status_code == 401:
        raise ServerRefused("Mot de passe d'administration refusé par le serveur.")
    response.raise_for_status()


def post_bundle(session, server: str, bundle: Path, job_id: int | None = None) -> dict:
    with bundle.open("rb") as handle:
        response = session.post(
            f"{server}/api/admin/library/upload",
            files={"bundle": (bundle.name, handle, "application/zip")},
            data={} if job_id is None else {"job_id": str(job_id)},
            timeout=600,
        )
    if response.status_code != 201:
        raise ServerRefused(f"Envoi refusé ({response.status_code}) : {response.text}")
    return response.json()


def upload_bundle(server: str, password: str, bundle: Path) -> dict:
    import requests

    session = requests.Session()
    try:
        login(session, server, password)
        return post_bundle(session, server, bundle)
    except ServerRefused as refusal:
        raise SystemExit(str(refusal))


def main() -> int:
    parser = argparse.ArgumentParser(description="Import local d'une chanson puis envoi au serveur.")
    parser.add_argument("url", nargs="?", help="Adresse de la vidéo")
    parser.add_argument("--artist")
    parser.add_argument("--title")
    parser.add_argument("--server", required=True, help="Adresse du serveur, par exemple https://karaoke.example.org")
    parser.add_argument("--threads", type=int, default=os.cpu_count() or 1, help="Threads de calcul pour Demucs")
    parser.add_argument("--keep-bundle", type=Path, help="Copier aussi le zip à cet emplacement")
    parser.add_argument("--no-upload", action="store_true", help="Produire le bundle sans l'envoyer")
    args = parser.parse_args()

    if not args.url and not (args.artist and args.title):
        parser.error("indiquer une URL, ou à la fois --artist et --title")
    password = os.environ.get("ADMIN_PASSWORD")
    if not password and not args.no_upload:
        print("La variable d'environnement ADMIN_PASSWORD est requise.", file=sys.stderr)
        return 2

    import logging

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    server = args.server.rstrip("/")
    pipeline_input = PipelineInput(
        job_id=int(time.time()), youtube_url=args.url, artist=args.artist, title=args.title
    )

    with tempfile.TemporaryDirectory(prefix="karaoke-import-") as scratch:
        work_root, library_dir = Path(scratch, "work"), Path(scratch, "library")
        work_root.mkdir()
        library_dir.mkdir()
        result = orchestrator.run(
            pipeline_input, work_root=work_root, library_dir=library_dir, torch_threads=args.threads
        )
        print(f"Traité : {result.artist} : {result.title} ({result.duration_seconds:.0f} s)", file=sys.stderr)
        if result.status == TrackStatus.LYRICS_MISSING and not (result.lyrics_path or "").endswith(".lrc"):
            print("Attention : pas de paroles synchronisées, la piste sera à compléter.", file=sys.stderr)

        bundle = build_bundle(result, library_dir, Path(scratch, "bundle.zip"))
        if args.keep_bundle:
            shutil.copyfile(bundle, args.keep_bundle)
            print(f"Bundle copié vers {args.keep_bundle}", file=sys.stderr)
        if args.no_upload:
            return 0
        track = upload_bundle(server, password, bundle)
    print(f"Envoyé : piste n° {track['id']}, statut {track['status']}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
