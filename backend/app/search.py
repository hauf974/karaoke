from collections.abc import Iterable

from .models import Track

# Rangs de pertinence (section 5), du meilleur au moins bon.
TIER_SPLIT = 0  # mots partagés entre titre et artiste : « cabrel mourir »
TIER_TITLE = 1  # tous les mots dans le titre
TIER_ARTIST = 2  # tous les mots dans l'artiste


def _starts_a_word(term: str, folded: str) -> bool:
    return any(word.startswith(term) for word in folded.split())


def match_tier(terms: list[str], artist_folded: str, title_folded: str) -> int | None:
    """Rang de pertinence d'une piste pour des mots déjà repliés, ou None si un

    mot ne commence aucun mot du titre ni de l'artiste. Le rang « partagé »
    exige un mot propre au titre et un mot propre à l'artiste : sinon « la vie
    en rose » placerait une reprise de Lady Gaga (« la » commence « lady »)
    devant l'originale. Sans mot, toutes les pistes sont au même rang.
    """
    in_title = [_starts_a_word(term, title_folded) for term in terms]
    in_artist = [_starts_a_word(term, artist_folded) for term in terms]
    if not all(title or artist for title, artist in zip(in_title, in_artist)):
        return None
    title_only = any(title and not artist for title, artist in zip(in_title, in_artist))
    artist_only = any(artist and not title for title, artist in zip(in_title, in_artist))
    if not terms or (title_only and artist_only):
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
