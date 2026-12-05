# Les modèles sont partagés avec le worker : worker/Dockerfile copie ce
# dossier tel quel vers /worker/app/models, ce qui permet d'écrire
# `from app.models import ...` dans les deux conteneurs. Ce paquet ne doit
# donc jamais importer autre chose que SQLAlchemy et la bibliothèque standard.
from .agents import LocalAgent
from .announcements import Announcement
from .base import Base
from .evening import Evening, EveningStatus, QueueEntry, QueueStatus, Singer
from .history import SongPlay
from .imports import ImportChannel, ImportJob, ImportStatus
from .settings import KeyValue
from .tags import Tag, track_tags
from .tracks import Track, TrackSource, TrackStatus

__all__ = [
    "Announcement",
    "Base",
    "Evening",
    "EveningStatus",
    "ImportChannel",
    "ImportJob",
    "ImportStatus",
    "KeyValue",
    "LocalAgent",
    "QueueEntry",
    "QueueStatus",
    "Singer",
    "SongPlay",
    "Tag",
    "Track",
    "TrackSource",
    "TrackStatus",
    "track_tags",
]
