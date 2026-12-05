from collections.abc import Iterable

from .models import Track

# Rangs de pertinence (section 5), du meilleur au moins bon.
TIER_SPLIT = 0  # mots partagés entre titre et artiste : « cabrel mourir »
TIER_TITLE = 1  # tous les mots dans le titre
TIER_ARTIST = 2  # tous les mots dans l'artiste


def match_tier(terms: list[str], artist_folded: str, title_folded: str) -> int | None:
    """Rang de pertinence d'une piste pour des mots déjà repliés, ou None si un

    mot n'apparaît ni dans le titre ni dans l'artiste. Sans mot, toutes les
    pistes sont au même rang.
    """
    in_title = [term in title_folded for term in terms]
    in_artist = [term in artist_folded for term in terms]
    if not all(title or artist for title, artist in zip(in_title, in_artist)):
        return None
    if not terms or (any(in_title) and any(in_artist)):
        return TIER_SPLIT
    return TIER_TITLE if all(in_title) else TIER_ARTIST


def rank_tracks(
    tracks: Iterable[Track], terms: list[str], play_counts: dict[int, int]
) -> list[Track]:
    """Classe par rang, puis passages décroissants, puis ordre alphabétique stable."""
    ranked = []
    for track in tracks:
        tier = match_tier(terms, track.artist_folded, track.title_folded)
        if tier is not None:
            ranked.append((tier, track))
    ranked.sort(
        key=lambda pair: (
            pair[0],
            -play_counts.get(pair[1].id, 0),
            pair[1].artist_folded,
            pair[1].title_folded,
            pair[1].id,
        )
    )
    return [track for _, track in ranked]
