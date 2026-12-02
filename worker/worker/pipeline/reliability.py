from app.models.tracks import fold

# Durée acceptée (section 5) : 2 à 8 minutes.
MIN_DURATION_SECONDS = 120.0
MAX_DURATION_SECONDS = 480.0

# Si l'un de ces mots apparaît dans le titre de la vidéo sans avoir été demandé
# explicitement (section 5), la vidéo n'est probablement pas celle attendue.
_VERSION_KEYWORDS = ("live", "remix", "cover", "reprise")


class ReliabilityCheckFailed(Exception):
    """La vidéo téléchargée ne correspond probablement pas à la demande (section 5)."""


def _without_version_keywords(text: str) -> str:
    """Retire les mots clés de version pour la comparaison de correspondance.

    Sans ça, une demande tapée « La Vie en rose live » ne correspondrait jamais
    au titre vidéo « Édith Piaf - La Vie en rose (Live) » : le mot clé lui-même
    est vérifié séparément, pas comme partie du titre de base.
    """
    for keyword in _VERSION_KEYWORDS:
        text = text.replace(keyword, " ")
    return " ".join(text.split())


def check_reliability(
    *, video_title: str, duration_seconds: float, requested_artist: str, requested_title: str
) -> None:
    """Lève `ReliabilityCheckFailed` si l'un des critères de la section 5 échoue.

    Ne s'applique qu'aux demandes résolues par recherche (artiste et titre),
    jamais à un import par URL explicite : voir l'appel dans `orchestrator.py`.
    """
    folded_video_title = fold(video_title)
    folded_artist = fold(requested_artist)
    folded_title = fold(requested_title)
    core_artist = _without_version_keywords(folded_artist)
    core_title = _without_version_keywords(folded_title)
    if core_artist not in folded_video_title or core_title not in folded_video_title:
        raise ReliabilityCheckFailed(
            f"Le titre de la vidéo ({video_title!r}) ne contient pas l'artiste et le titre "
            "demandés"
        )
    if not (MIN_DURATION_SECONDS <= duration_seconds <= MAX_DURATION_SECONDS):
        raise ReliabilityCheckFailed(
            f"Durée de {duration_seconds:.0f} s hors de la fourchette 2 à 8 minutes"
        )
    requested_text = f"{folded_artist} {folded_title}"
    for keyword in _VERSION_KEYWORDS:
        if keyword in folded_video_title and keyword not in requested_text:
            raise ReliabilityCheckFailed(
                f"Le titre de la vidéo contient « {keyword} », non demandé explicitement"
            )
