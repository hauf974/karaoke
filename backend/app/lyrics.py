import re
from dataclasses import dataclass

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
