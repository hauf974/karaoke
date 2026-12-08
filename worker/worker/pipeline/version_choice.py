"""Choix de la version d'une chanson demandée par artiste et titre (section 5).

Port du module `choix_version.py` du workflow local validé par Arnaud : recherche
YouTube Music, puis deux recherches YouTube orientées « audio » en repli, critères
de conformité et score de qualité de source. Version album par défaut ; live,
remix, reprise ou acoustique seulement si la demande le précise.

Une version est conforme (`status == "ok"`) si l'artiste et le titre
correspondent, si la durée est comprise entre 2 et 8 minutes et si la variante
est exactement celle demandée. Sinon la demande part « à vérifier ».
"""

from __future__ import annotations

import difflib
import logging
import re
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass

from .reliability import ReliabilityCheckFailed

log = logging.getLogger("worker.pipeline")

MIN_DURATION_SECONDS = 120
MAX_DURATION_SECONDS = 480
SEARCH_RESULTS = 8
STATUS_OK = "ok"
STATUS_TO_CHECK = "to_check"

# Catégories de variantes : si l'une apparaît sans avoir été demandée, la version est écartée.
VARIANTS = {
    "live": ["live", "en concert", "en public", "unplugged", "concert", "session"],
    "remix": ["remix", "rmx", "club mix", "extended mix", "dance mix", "mashup",
              "sped up", "slowed", "nightcore"],
    "reprise": ["cover", "reprise", "tribute", "made famous", "in the style of",
                "originally performed"],
    "acoustique": ["acoustic", "acoustique"],
    "karaoké": ["karaoke", "instrumental"],
}

# Ce qu'on cherche pour un karaoké : l'enregistrement du disque ou de la radio, sans
# le décor d'un clip (intro parlée ou jouée, fin tronquée) et sans archive de
# télévision. Expressions déjà normalisées.
GOOD_SOURCES = ["audio officiel", "official audio", "audio only", "provided to youtube",
                "version album", "album version", "version radio", "radio edit", "radio version",
                "single version", "audio", "topic"]
CLIP_SOURCES = ["clip", "clip officiel", "official video", "official music video", "music video",
                "video officielle", "videoclip", "mv", "hd video", "official hd video"]
ARCHIVE_SOURCES = ["ina", "archive", "archives", "extrait", "emission", "television", "interview",
                   "documentaire", "teaser", "bande annonce", "jt", "tv", "replay"]


class VersionSearchError(ReliabilityCheckFailed):
    """Aucune recherche n'a donné de résultat (moteurs en panne ou recherche vide).

    Hérite de `ReliabilityCheckFailed` : la demande part « à vérifier » et l'administrateur
    peut la relancer par URL, au lieu d'une erreur dure."""


@dataclass
class Candidate:
    url: str
    artist: str
    title: str
    album: str = ""
    duration: int = 0
    source: str = "ytm"  # ytm | topic | yt
    score: float = 0.0
    remark: str = ""  # vide si les trois critères sont réunis
    status: str = STATUS_OK  # ok | to_check


def normalize_text(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.lower())
    text = "".join(c for c in text if not unicodedata.combining(c))
    text = re.sub(r"\b(feat|ft|featuring)\b\.?", " ", text)
    text = re.sub(r"[^a-z0-9]+", " ", text)
    text = re.sub(r"\bthe\b", " ", text)
    return " ".join(text.split())


def count_phrase(normalized: str, phrase: str) -> int:
    """Occurrences d'une expression en mots entiers dans un texte normalisé."""
    return len(re.findall(rf"(?<![a-z0-9]){re.escape(phrase)}(?![a-z0-9])", normalized))


def variant_categories(normalized: str) -> set[str]:
    return {name for name, words in VARIANTS.items() if any(count_phrase(normalized, w) for w in words)}


def parse_request(title: str) -> tuple[str, set[str]]:
    """Sépare le titre « nu » des variantes explicitement demandées.

    Un mot comme « live » ou « remix » ne compte comme demande que s'il est entre
    parenthèses ou crochets, après un tiret, ou en dernier mot du titre. « Live and
    Let Die » n'est donc pas une demande de version live.
    """
    requested: set[str] = set()

    def drop_if_variant(match: re.Match) -> str:
        found = variant_categories(normalize_text(match.group(1)))
        requested.update(found)
        return " " if found else match.group(0)

    bare = re.sub(r"[\(\[]([^\)\]]*)[\)\]]", drop_if_variant, title)
    bare = re.sub(r"\s+-\s+(.+)$", drop_if_variant, bare)
    # Expressions de deux mots reconnues telles quelles en fin de titre.
    pairs = {"live version", "version live", "version acoustique", "acoustic version",
             *(w for words in VARIANTS.values() for w in words if len(w.split()) == 2)}
    words = bare.split()
    while len(words) > 1:
        ending = normalize_text(" ".join(words[-2:]))
        if len(words) > 2 and ending in pairs:
            requested.update(variant_categories(ending))
            del words[-2:]
        elif variant_categories(normalize_text(words[-1])):
            requested.update(variant_categories(normalize_text(words[-1])))
            words.pop()
        else:
            break
    return " ".join(words).strip(), requested


def candidate_variants(artist: str, bare_title: str, candidate: Candidate) -> set[str]:
    """Variantes annoncées par le candidat, hors mots qui font partie du nom demandé."""
    wanted = normalize_text(f"{artist} {bare_title}")
    text = normalize_text(candidate.title)
    album = normalize_text(candidate.album)
    found = set()
    for category, words in VARIANTS.items():
        for word in words:
            if count_phrase(text, word) > count_phrase(wanted, word):
                found.add(category)
            # Un nom d'album ne trahit de façon fiable que les enregistrements en public.
            if category == "live" and word in ("live", "unplugged", "en concert", "en public"):
                if count_phrase(album, word) > count_phrase(wanted, word):
                    found.add(category)
    return found


def simplified_title(title: str) -> str:
    title = re.sub(r"[\(\[].*?[\)\]]", " ", title)
    return re.sub(r"\s+-\s+.*\b(remaster\w*|version|edit|mono|stereo|from|bande originale)\b.*$", "",
                  title, flags=re.IGNORECASE)


def similarity(wanted: str, found: str) -> float:
    a, b = normalize_text(wanted), normalize_text(found)
    if not a or not b:
        return 0.0
    if set(a.split()) == set(b.split()):
        return 1.0
    return difflib.SequenceMatcher(None, a, b).ratio()


def coverage(wanted: str, text: str) -> float:
    wanted_words, words = set(normalize_text(wanted).split()), set(normalize_text(text).split())
    return len(wanted_words & words) / len(wanted_words) if wanted_words else 0.0


def source_quality(artist: str, bare_title: str, candidate: Candidate) -> tuple[float, list[str]]:
    """Bonus ou malus selon la nature de la vidéo, et défauts qui la rendent « à vérifier ».

    Les mots qui font partie du nom demandé (un groupe qui s'appelle « Ina ») ne comptent pas.
    """
    wanted = normalize_text(f"{artist} {bare_title}")
    text = normalize_text(f"{candidate.title} {candidate.artist if candidate.source != 'ytm' else ''}")

    def present(words: list[str]) -> list[str]:
        return [w for w in words if count_phrase(text, w) > 2 * count_phrase(wanted, w)]

    quality, defects = 0.0, []
    if candidate.source == "topic" or present(GOOD_SOURCES):
        quality += 0.12
    if present(CLIP_SOURCES):
        quality -= 0.12
    archives = present(ARCHIVE_SOURCES)
    if archives:
        quality -= 0.2
        defects.append("archive ou extrait de télévision (" + ", ".join(archives) + ")")
    if candidate.source == "yt" and coverage(artist, candidate.artist) >= 1.0:
        quality += 0.05  # la chaîne officielle de l'artiste
    return quality, defects


def evaluate(artist: str, title: str, candidate: Candidate) -> Candidate:
    """Note le candidat et renseigne `status` et `remark` (critères de la section 5)."""
    bare_title, requested = parse_request(title)
    problems = []

    if candidate.source in ("ytm", "topic"):
        artist_score = max(similarity(artist, candidate.artist), coverage(artist, candidate.artist))
        title_score = max(similarity(bare_title, simplified_title(candidate.title)),
                          similarity(bare_title, candidate.title))
        if artist_score < 0.8:
            problems.append("artiste différent")
        if title_score < 0.85:
            problems.append("titre différent")
    else:  # vidéo ordinaire : le nom de la vidéo doit contenir l'artiste et le titre
        artist_score = coverage(artist, f"{candidate.title} {candidate.artist}")
        title_score = coverage(bare_title, candidate.title)
        if artist_score < 1.0:
            problems.append("artiste absent du nom de la vidéo")
        if title_score < 1.0:
            problems.append("titre absent du nom de la vidéo")

    if not candidate.duration:
        problems.append("durée inconnue")
    elif not MIN_DURATION_SECONDS <= candidate.duration <= MAX_DURATION_SECONDS:
        problems.append(f"durée hors limites ({candidate.duration} s)")

    found = candidate_variants(artist, bare_title, candidate)
    for category in sorted(found - requested):
        problems.append(f"version {category} non demandée")
    for category in sorted(requested - found):
        problems.append(f"version {category} demandée mais non trouvée")

    bonus = {"ytm": 0.10, "topic": 0.08}.get(candidate.source, 0.0)
    quality, defects = source_quality(artist, bare_title, candidate)
    bonus += quality
    problems += defects
    if "(" in candidate.title and not requested and quality <= 0:
        bonus -= 0.03  # « (Japanese Ver.) » : on préfère la version nue (mais pas « (Audio officiel) »)
    candidate.score = round((artist_score + title_score) / 2 + bonus - 0.5 * len(problems), 3)
    candidate.remark = ", ".join(problems)
    candidate.status = STATUS_TO_CHECK if problems else STATUS_OK
    return candidate


# --------------------------------------------------------------------------- recherche

def search_ytmusic(artist: str, title: str, client_factory: Callable | None = None) -> list[Candidate]:
    if client_factory is None:
        from ytmusicapi import YTMusic

        client_factory = YTMusic
    results = client_factory().search(
        f"{artist} {title}", filter="songs", limit=SEARCH_RESULTS, ignore_spelling=True
    )
    return [
        Candidate(
            url=f"https://www.youtube.com/watch?v={r['videoId']}",
            artist=", ".join(a["name"] for a in r.get("artists") or []),
            title=r.get("title", ""),
            album=(r.get("album") or {}).get("name", ""),
            duration=int(r.get("duration_seconds") or 0),
            source="ytm",
        )
        for r in results
        if r.get("videoId")
    ]


def youtube_flat_search(query: str) -> dict:
    """Résultats d'une recherche YouTube sans téléchargement (équivalent de `yt-dlp -J --flat-playlist`)."""
    from yt_dlp import YoutubeDL

    options = {"quiet": True, "no_warnings": True, "extract_flat": "in_playlist", "skip_download": True}
    with YoutubeDL(options) as downloader:
        return downloader.extract_info(f"ytsearch{SEARCH_RESULTS}:{query}", download=False) or {}


def search_youtube(
    artist: str, title: str, flat_search: Callable[[str], dict] = youtube_flat_search
) -> list[Candidate]:
    """Repli quand YouTube Music ne donne rien de conforme : deux recherches orientées
    « audio », pour que l'enregistrement du disque passe avant les clips et les archives."""
    candidates: dict[str, Candidate] = {}
    errors: list[str] = []
    for query in (f"{artist} {title} audio officiel", f"{artist} {title} topic"):
        try:
            data = flat_search(query)
        except Exception as error:
            errors.append(str(error))
            continue
        for entry in data.get("entries") or []:
            if not entry or not entry.get("id") or entry["id"] in candidates:
                continue
            channel = entry.get("channel") or entry.get("uploader") or ""
            topic = channel.endswith(" - Topic")
            candidates[entry["id"]] = Candidate(
                url=f"https://www.youtube.com/watch?v={entry['id']}",
                artist=channel[:-8] if topic else channel,
                title=entry.get("title") or "",
                duration=int(entry.get("duration") or 0),
                source="topic" if topic else "yt",
            )
    if not candidates and errors:
        raise VersionSearchError(f"recherche YouTube en échec ({errors[-1]})")
    return list(candidates.values())


def ranked_candidates(
    artist: str,
    title: str,
    ytmusic: Callable[[str, str], list[Candidate]] = search_ytmusic,
    youtube: Callable[[str, str], list[Candidate]] = search_youtube,
) -> list[Candidate]:
    """Candidats évalués, du meilleur au moins bon. YouTube Music d'abord, YouTube en repli."""
    errors: list[str] = []
    candidates: list[Candidate] = []
    try:
        candidates += [evaluate(artist, title, c) for c in ytmusic(artist, title)]
    except Exception as error:  # ytmusicapi peut casser : on bascule sur yt-dlp
        errors.append(f"YouTube Music : {error}")
    if not any(c.status == STATUS_OK for c in candidates):
        try:
            candidates += [evaluate(artist, title, c) for c in youtube(artist, title)]
        except Exception as error:
            errors.append(f"YouTube : {error}")
    if not candidates:
        raise VersionSearchError(
            "aucun résultat de recherche pour cette demande (" + " ; ".join(errors or ["recherche vide"]) + ")"
        )
    return sorted(candidates, key=lambda c: (c.status == STATUS_OK, c.score), reverse=True)


def choose_version(
    artist: str,
    title: str,
    has_synced_lyrics: Callable[[str, str, int], bool] | None = None,
    rank: Callable[[str, str], list[Candidate]] = ranked_candidates,
) -> Candidate:
    """Meilleure version ; parmi les quatre premières conformes, celle dont la durée
    donne des paroles synchronisées sur LRCLIB est préférée (comme le workflow local)."""
    ranked = rank(artist, title)
    conforming = [c for c in ranked if c.status == STATUS_OK]
    if not conforming or has_synced_lyrics is None:
        return ranked[0]
    for candidate in conforming[:4]:
        try:
            if has_synced_lyrics(artist, title, candidate.duration):
                return candidate
        except Exception as error:  # LRCLIB en panne : le classement seul décide
            log.warning("event=version_lyrics_probe_failed error=%s", error)
            break
    return conforming[0]
