#!/usr/bin/env python3
"""Ajoute à la bibliothèque éphémère de la recette Playwright une piste avec minutage au mot.

Complète `seed_e2e.py` (qu'il ne modifie pas) : envoie par l'API d'administration
une piste synthétique, puis dépose à côté de son `lyrics.lrc` un `words.json`
au format du `mots.json` de l'application de bureau (empreinte du .lrc
comprise). Le dépôt se fait directement sur le disque de la bibliothèque,
monté en lecture et écriture dans le service `seed-words` de compose.e2e.yml :
l'envoi par paquet ne transporte pas encore ce fichier.

Les paroles sont réglées pour que le scénario `screen-mots.spec.ts` puisse
attendre chaque comportement de l'écran sans dépendre d'une horloge précise :
mots colorés un par un, ligne remplie à l'estime, ligne de silence, décompte
avant la reprise.
"""

import hashlib
import json
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import make_demo_track as demo  # noqa: E402

WORDS_ARTIST = "Recette écran"
WORDS_TITLE = "Mots colorés"
# Assez longue pour enchaîner les quatre résolutions du scénario.
WORDS_DURATION = 300.0

WORDS_LYRICS: tuple[tuple[float, str], ...] = (
    (2.0, "Chaque mot se colore quand il commence"),
    (10.0, "Cette ligne se remplit de gauche à droite"),
    (14.0, ""),
    # Passage instrumental de 12,8 s après la ligne de silence : décompte de 25 s à 28 s.
    (28.0, "Reprise après un long passage instrumental"),
    (34.0, "Dernière ligne de la recette"),
    (290.0, "Fin"),
)

# Lignes minutées au mot : texte de la ligne, début du premier mot, écart entre
# deux débuts de mots, durée de chaque mot. Les autres lignes du .lrc ont une
# liste de mots vide : l'écran les remplit à l'estime.
TIMED_LINES: dict[str, tuple[float, float, float]] = {
    "Chaque mot se colore quand il commence": (2.5, 1.0, 0.4),
    "Reprise après un long passage instrumental": (28.2, 0.7, 0.4),
    "Dernière ligne de la recette": (34.3, 0.6, 0.4),
}


def lyrics_fingerprint(raw: str) -> str:
    """Empreinte du .lrc, identique à celle du worker et du serveur."""
    text = raw.replace("﻿", "").replace("\r\n", "\n").strip()
    return hashlib.sha1(text.encode("utf-8")).hexdigest()[:16]


def build_words_document(
    lrc_text: str,
    lyrics: tuple[tuple[float, str], ...] = WORDS_LYRICS,
    timed: dict[str, tuple[float, float, float]] = TIMED_LINES,
) -> dict:
    """Document `words.json` pour `lrc_text` ; les lignes vides n'y figurent pas."""
    lines = []
    for time, text in lyrics:
        if not text.strip():
            continue
        words = []
        if text in timed:
            first, step, length = timed[text]
            for rank, word in enumerate(text.split()):
                start = round(first + rank * step, 2)
                words.append({"m": word, "d": start, "f": round(start + length, 2)})
        lines.append({"t": time, "txt": text, "mots": words, "ecart": 0.0})
    return {
        "version": 1,
        "lrc": lyrics_fingerprint(lrc_text),
        "audio": "voix",
        "modele": "small",
        "langue": "fr",
        "resume": {"niveau": "ok"},
        "lignes": lines,
    }


def find_lyrics_file(library: Path, title: str) -> Path | None:
    """Premier `lyrics.lrc` de la bibliothèque dont l'étiquette `[ti:]` est `title`."""
    for candidate in sorted(library.rglob("lyrics.lrc")):
        if f"[ti:{title}]" in candidate.read_text(encoding="utf-8"):
            return candidate
    return None


def write_words_file(lyrics_file: Path) -> Path:
    """Dépose `words.json` à côté de `lyrics_file` ; renvoie son chemin."""
    document = build_words_document(lyrics_file.read_text(encoding="utf-8"))
    destination = lyrics_file.with_name("words.json")
    destination.write_text(json.dumps(document, ensure_ascii=False), encoding="utf-8")
    return destination


def seed(client, server: str, password: str, library: Path, scratch: Path) -> Path:
    """Envoie la piste (sans effet si elle existe déjà) puis dépose son `words.json`."""
    demo.login(client, server, password)
    bundle = demo.make_demo_bundle(
        scratch / "bundle.zip",
        artist=WORDS_ARTIST,
        title=WORDS_TITLE,
        duration=WORDS_DURATION,
        lyrics_lines=WORDS_LYRICS,
    )
    demo.upload_bundle(client, server, bundle)
    lyrics_file = find_lyrics_file(library, WORDS_TITLE)
    if lyrics_file is None:
        raise demo.ServerRefused("Paroles de la piste de recette introuvables dans la bibliothèque.")
    return write_words_file(lyrics_file)


def main() -> int:
    server = os.environ.get("SERVER_URL", "http://web:8000").rstrip("/")
    password = os.environ.get("E2E_ADMIN_PASSWORD")
    library = Path(os.environ.get("LIBRARY_DIR", "/library"))
    if not password:
        print("La variable d'environnement E2E_ADMIN_PASSWORD est requise.", file=sys.stderr)
        return 2
    import httpx

    with tempfile.TemporaryDirectory(prefix="karaoke-e2e-words-") as scratch, httpx.Client() as client:
        try:
            destination = seed(client, server, password, library, Path(scratch))
        except demo.ServerRefused as refusal:
            print(refusal, file=sys.stderr)
            return 1
    print(f"Minutage au mot déposé : {destination}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
