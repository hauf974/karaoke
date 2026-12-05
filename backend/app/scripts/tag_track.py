"""Affecte ou retire un tag à une piste (section 5 : stockage seul, sans interface).

Lancer :
    docker compose exec web python -m app.scripts.tag_track add "Best of LTN" 12
    docker compose exec web python -m app.scripts.tag_track remove "Années 80" "Francis Cabrel - Je l'aime à mourir"

La piste est désignée par son identifiant ou par « Artiste - Titre » (comparés
sans accent ni casse). Le tag est créé à la première affectation ; son nom est
comparé sans accent ni casse, donc « annees 80 » retrouve « Années 80 ».
"""

import sys
from collections.abc import Callable

from sqlalchemy import delete, select
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.orm import Session

from app.models import Tag, Track, track_tags
from app.models.tracks import fold

USAGE = 'Usage : tag_track <add|remove> "<tag>" <identifiant | "Artiste - Titre">'


def find_track(session: Session, reference: str) -> Track | None:
    if reference.strip().isdigit():
        return session.get(Track, int(reference))
    # Un artiste ou un titre peut lui-même contenir « - » : on essaie chaque coupure.
    parts = reference.split(" - ")
    for cut in range(1, len(parts)):
        track = session.scalars(
            select(Track).where(
                Track.artist_folded == fold(" - ".join(parts[:cut])),
                Track.title_folded == fold(" - ".join(parts[cut:])),
            )
        ).first()
        if track is not None:
            return track
    return None


def _find_tag(session: Session, name: str) -> Tag | None:
    return session.scalars(select(Tag).where(Tag.name_folded == fold(name))).first()


def add_tag(session: Session, track: Track, name: str) -> None:
    tag = _find_tag(session, name)
    if tag is None:
        tag = Tag(name=name.strip())
        session.add(tag)
        session.flush()
    session.execute(
        insert(track_tags).values(track_id=track.id, tag_id=tag.id).on_conflict_do_nothing()
    )


def remove_tag(session: Session, track: Track, name: str) -> bool:
    """Renvoie faux si la piste ne portait pas ce tag. Le tag lui-même est conservé."""
    tag = _find_tag(session, name)
    if tag is None:
        return False
    result = session.execute(
        delete(track_tags).where(track_tags.c.track_id == track.id, track_tags.c.tag_id == tag.id)
    )
    return result.rowcount > 0


def run(argv: list[str], session_factory: Callable[[], Session]) -> str:
    if len(argv) != 3 or argv[0] not in ("add", "remove") or not fold(argv[1]):
        raise SystemExit(USAGE)
    action, name, reference = argv
    with session_factory() as session:
        track = find_track(session, reference)
        if track is None:
            raise SystemExit(f"Piste introuvable : {reference}")
        label = f"{track.artist} - {track.title}"
        if action == "add":
            add_tag(session, track, name)
            message = f"Tag « {name} » affecté à {label}."
        elif remove_tag(session, track, name):
            message = f"Tag « {name} » retiré de {label}."
        else:
            message = f"{label} ne portait pas le tag « {name} »."
        session.commit()
    return message


def main() -> None:
    from app.config import get_settings
    from app.db import create_db_engine, create_session_factory, initialise_schema

    engine = create_db_engine(get_settings().database_path)
    initialise_schema(engine)
    print(run(sys.argv[1:], create_session_factory(engine)))


if __name__ == "__main__":
    main()
