#!/usr/bin/env python3
"""Remplit la bibliothèque éphémère de la recette Playwright (compose.e2e.yml).

Fabrique avec `make_demo_track` des pistes synthétiques aux paroles choisies
pour la recette, puis les envoie par l'API d'administration, exactement comme
le ferait un agent local : aucune écriture directe en base, aucune route
réservée aux tests dans l'application.

Lancé par le service `seed` de compose.e2e.yml, dans l'image web (ffmpeg et
httpx y sont déjà). Le mot de passe d'administration, fictif et propre à la
recette, est lu dans E2E_ADMIN_PASSWORD (déclaré une seule fois dans
compose.e2e.yml, partagé avec le serveur et le scénario).
"""

import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import make_demo_track as demo  # noqa: E402

LONG_LINES_ARTIST = "Recette écran"
LONG_LINES_TITLE = "Lignes très longues"
# Assez longue pour enchaîner les quatre résolutions du scénario sans que la
# chanson se termine (l'écran demanderait alors l'enchaînement suivant).
LONG_LINES_DURATION = 300.0

# Trois lignes affichées en même temps (précédente, en cours, suivante) entre
# 1 s et 280 s : toutes volontairement très longues, l'une contenant un mot
# qui ne tient sur aucune largeur d'écran sans césure, pour éprouver la
# réduction de taille et le retour à la ligne.
LONG_LINES_LYRICS: tuple[tuple[float, str], ...] = (
    (
        0.0,
        "Quand la nuit tombe sur la ville et que les lumières du bar s'allument "
        "une à une, on chante à tue-tête des refrains que tout le monde connaît",
    ),
    (
        1.0,
        "Et voici la ligne la plus longue de toute la soirée, celle qui ne tient "
        "jamais sur une seule ligne de l'écran, même en très grand, avec un mot "
        "interminable : anticonstitutionnellementanticonstitutionnellement, "
        "pour vérifier que rien n'est jamais coupé ni caché",
    ),
    (
        280.0,
        "Puis la chanson suivante arrive déjà avec ses paroles interminables "
        "qu'il faudra afficher entièrement sans jamais en couper un seul mot",
    ),
)


# Catalogue de la recherche de la télécommande (sprint 3). Artistes réels pour
# l'acceptation du cahier (« cabrel mourir », section 5), paroles inventées.
# « mourir » doit donner d'abord les titres (Cabrel, Dalida, Les Imitateurs),
# puis l'artiste (Mourir Demain) ; « cabrel mourir » doit donner Cabrel avant
# « Mourir comme Cabrel », dont seul le titre contient les deux mots.
LYRICS_ONLY_WORD = "funambule"
CATALOG_DURATION = 30.0
LIST_ARTIST = "Recette liste"
LIST_SIZE = 24  # bien plus que la hauteur d'un téléphone : l'onglet défile

CatalogEntry = tuple[str, str, tuple[tuple[float, str], ...]]


def _lines(*texts: str) -> tuple[tuple[float, str], ...]:
    return tuple((2.0 + 4.0 * index, text) for index, text in enumerate(texts))


CATALOG: tuple[CatalogEntry, ...] = (
    ("Francis Cabrel", "Je l'aime à mourir", _lines("Une mélodie de recette", "Rien que pour tester")),
    ("Dalida", "Mourir sur scène", _lines("Les projecteurs de la recette", "Une dernière chanson")),
    ("Les Imitateurs", "Mourir comme Cabrel", _lines("Une imitation de recette", "Pour départager")),
    ("Mourir Demain", "Rien à perdre", _lines("Un groupe au nom trompeur", "Classé après les titres")),
    (
        "Recette paroles",
        "Chanson cachée",
        _lines(f"Un {LYRICS_ONLY_WORD} sur son fil", "Ce mot ne se trouve que dans les paroles"),
    ),
    *(
        (LIST_ARTIST, f"Refrain {number:02d}", _lines(f"Refrain numéro {number}"))
        for number in range(1, LIST_SIZE + 1)
    ),
)


def seed(client, server: str, password: str, scratch: Path) -> list[dict | None]:
    """Envoie la piste aux lignes longues, puis le catalogue ; une entrée par
    piste, `None` si elle existe déjà (409)."""
    demo.login(client, server, password)
    bundle = demo.make_demo_bundle(
        scratch / "bundle.zip",
        artist=LONG_LINES_ARTIST,
        title=LONG_LINES_TITLE,
        duration=LONG_LINES_DURATION,
        lyrics_lines=LONG_LINES_LYRICS,
    )
    results = [demo.upload_bundle(client, server, bundle)]

    # Un seul audio pour tout le catalogue : seuls le nom et les paroles
    # comptent pour la recherche, et ffmpeg est le poste le plus lent.
    vocal = scratch / "catalog-vocal.opus"
    instrumental = scratch / "catalog-instrumental.opus"
    demo.build_vocal(vocal, duration=CATALOG_DURATION)
    demo.build_instrumental(instrumental, duration=CATALOG_DURATION)
    for index, (artist, title, lines) in enumerate(CATALOG):
        bundle = demo.build_bundle(
            scratch / f"catalog-{index}.zip",
            vocal=vocal,
            instrumental=instrumental,
            lyrics=demo.build_lyrics(artist, title, lines),
            metadata=demo.build_metadata(artist, title, CATALOG_DURATION),
        )
        results.append(demo.upload_bundle(client, server, bundle))
    return results


def main() -> int:
    server = os.environ.get("SERVER_URL", "http://web:8000").rstrip("/")
    password = os.environ.get("E2E_ADMIN_PASSWORD")
    if not password:
        print("La variable d'environnement E2E_ADMIN_PASSWORD est requise.", file=sys.stderr)
        return 2
    # httpx.Client a l'interface de requests.Session dont se servent
    # `login` et `upload_bundle` : l'image web n'embarque que httpx (import
    # local, l'image worker qui exécute les tests de tools/ ne l'a pas).
    import httpx

    with tempfile.TemporaryDirectory(prefix="karaoke-e2e-") as scratch, httpx.Client() as client:
        try:
            tracks = seed(client, server, password, Path(scratch))
        except demo.ServerRefused as refusal:
            print(refusal, file=sys.stderr)
            return 1
    sent = sum(track is not None for track in tracks)
    print(f"{sent} piste(s) envoyée(s), {len(tracks) - sent} déjà présente(s).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
