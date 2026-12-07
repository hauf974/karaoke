import hashlib
import json
import math
import re
from dataclasses import dataclass
from pathlib import Path

# `[mm:ss]`, `[mm:ss.x]`, `[mm:ss.xx]` ou `[mm:ss.xxx]`.
_TIMESTAMP = re.compile(r"\[(\d{1,2}):(\d{2}(?:\.\d{1,3})?)\]")
_OFFSET_TAG = re.compile(r"\[offset:\s*(-?\d+)\s*\]", re.IGNORECASE)
# Balises de métadonnées LRC usuelles, ignorées pour l'affichage.
_METADATA_TAG = re.compile(r"\[(ar|ti|al|by|length|la|re|ve):[^\]]*\]", re.IGNORECASE)


@dataclass(frozen=True)
class LyricsLine:
    time: float
    text: str


def parse_lrc(raw: str) -> list[LyricsLine]:
    """Analyse un fichier .lrc. Tolérant : une ligne incomprise est simplement ignorée.

    Une balise `[offset:±ms]` retarde (valeur positive) ou avance (valeur négative)
    toutes les lignes du fichier : on la retire du temps lu en secondes.
    """
    offset_match = _OFFSET_TAG.search(raw)
    offset_seconds = int(offset_match.group(1)) / 1000.0 if offset_match else 0.0

    lines: list[LyricsLine] = []
    for raw_line in raw.splitlines():
        if _OFFSET_TAG.search(raw_line) or _METADATA_TAG.match(raw_line):
            continue
        timestamps = list(_TIMESTAMP.finditer(raw_line))
        if not timestamps:
            continue  # ligne non horodatée : ignorée
        text = _TIMESTAMP.sub("", raw_line).strip()
        for match in timestamps:
            minutes, seconds = int(match.group(1)), float(match.group(2))
            time = max(minutes * 60 + seconds - offset_seconds, 0.0)
            lines.append(LyricsLine(time=time, text=text))

    lines.sort(key=lambda line: line.time)
    return lines


def lrc_offset_seconds(raw: str) -> float:
    """Valeur de la balise `[offset:±ms]` d'un fichier .lrc, en secondes (0 si absente)."""
    match = _OFFSET_TAG.search(raw)
    return int(match.group(1)) / 1000.0 if match else 0.0


# Minutage au mot facultatif, déposé à côté de `lyrics.lrc` par le worker ou
# par un paquet envoyé depuis le PC (même format que le `mots.json` local).
WORDS_FILE_NAME = "words.json"
_WORDS_FORMAT_VERSION = 1


@dataclass(frozen=True)
class WordTiming:
    text: str
    start: float
    end: float


def lyrics_fingerprint(raw: str) -> str:
    """Empreinte du contenu d'un `lyrics.lrc`, identique à celle du worker.

    Le BOM et les fins de ligne Windows sont ignorés, pour qu'un même texte
    donne la même empreinte quel que soit l'outil qui l'a écrit.
    """
    text = raw.replace("﻿", "").replace("\r\n", "\n").strip()
    return hashlib.sha1(text.encode("utf-8")).hexdigest()[:16]


def _collapse_spaces(text: str) -> str:
    return " ".join(text.split())


def _is_number(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _parse_words(entries: object, offset_seconds: float) -> list[WordTiming] | None:
    """Mots d'une ligne, décalés comme les lignes ; `None` si la liste est vide ou douteuse."""
    if not isinstance(entries, list) or not entries:
        return None
    words: list[WordTiming] = []
    for entry in entries:
        if not isinstance(entry, dict):
            return None
        text, start, end = entry.get("m"), entry.get("d"), entry.get("f")
        if not isinstance(text, str) or not text.strip() or not _is_number(start) or not _is_number(end):
            return None
        if end < start:
            return None
        shifted_start = max(start - offset_seconds, 0.0)
        words.append(
            WordTiming(
                text=text.strip(),
                start=shifted_start,
                end=max(end - offset_seconds, shifted_start),
            )
        )
    return words


def load_word_timings(
    raw_lrc: str, words_path: Path, lines: list[LyricsLine]
) -> list[list[WordTiming] | None] | None:
    """Minutage au mot de `words_path`, une entrée par ligne de `lines` (None si la ligne n'en a pas).

    Renvoie `None`, sans erreur, quand le fichier est absent ou illisible, qu'il
    ne correspond pas au `lyrics.lrc` courant (empreinte) ou que ses lignes ne
    sont pas celles de `parse_lrc` (même nombre, même texte, lignes vides
    exclues des deux côtés comme le fait la fenêtre Lecture de l'application
    de bureau). Un minutage décalé ferait colorer des mots à contretemps : mieux
    vaut le remplissage de ligne.
    """
    try:
        data = json.loads(words_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict) or data.get("version") != _WORDS_FORMAT_VERSION:
        return None
    if data.get("lrc") != lyrics_fingerprint(raw_lrc):
        return None
    entries = data.get("lignes")
    if not isinstance(entries, list):
        return None

    sung_indexes = [index for index, line in enumerate(lines) if _collapse_spaces(line.text)]
    measured = [
        entry
        for entry in entries
        if isinstance(entry, dict) and isinstance(entry.get("txt"), str) and _collapse_spaces(entry["txt"])
    ]
    if len(measured) != len(sung_indexes):
        return None
    offset_seconds = lrc_offset_seconds(raw_lrc)
    result: list[list[WordTiming] | None] = [None] * len(lines)
    for index, entry in zip(sung_indexes, measured):
        if _collapse_spaces(entry["txt"]) != _collapse_spaces(lines[index].text):
            return None
        result[index] = _parse_words(entry.get("mots"), offset_seconds)
    return result if any(words is not None for words in result) else None
