import pytest
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError

from app.db import create_db_engine, create_session_factory, initialise_schema
from app.models import Tag, Track, TrackSource, TrackStatus, track_tags
from app.scripts.tag_track import add_tag, find_track, remove_tag, run


@pytest.fixture
def factory():
    engine = create_db_engine("sqlite:///:memory:")
    initialise_schema(engine)
    yield create_session_factory(engine)
    engine.dispose()


@pytest.fixture
def session(factory):
    with factory() as db_session:
        yield db_session


def make_track(session, artist: str, title: str) -> Track:
    track = Track(
        artist=artist,
        title=title,
        duration_seconds=180.0,
        vocal_path=f"{artist}/{title}/vocal.opus",
        instrumental_path=f"{artist}/{title}/instrumental.opus",
        status=TrackStatus.READY,
        source=TrackSource.SERVER_PIPELINE,
    )
    session.add(track)
    session.commit()
    return track


def tag_names(session, track: Track) -> list[str]:
    return list(
        session.scalars(
            select(Tag.name)
            .join(track_tags, track_tags.c.tag_id == Tag.id)
            .where(track_tags.c.track_id == track.id)
            .order_by(Tag.name)
        )
    )


def test_tag_name_is_unique_ignoring_accents_and_case(session):
    session.add(Tag(name="Années 80"))
    session.commit()
    session.add(Tag(name="ANNEES 80"))
    with pytest.raises(IntegrityError):
        session.commit()


def test_find_track_by_id_or_artist_and_title(session):
    cabrel = make_track(session, "Francis Cabrel", "Je l'aime à mourir")
    dashed = make_track(session, "AC-DC", "Back - In Black")

    assert find_track(session, str(cabrel.id)) is cabrel
    assert find_track(session, "francis cabrel - je l'aime a mourir") is cabrel
    assert find_track(session, "AC-DC - Back - In Black") is dashed
    assert find_track(session, "Inconnu - Rien") is None
    assert find_track(session, "999") is None


def test_add_tag_creates_tag_once_and_is_idempotent(session):
    track = make_track(session, "Francis Cabrel", "Je l'aime à mourir")
    other = make_track(session, "Édith Piaf", "La Vie en rose")

    add_tag(session, track, "Années 80")
    add_tag(session, track, "annees 80")
    add_tag(session, other, "Années 80")
    add_tag(session, track, "Français")

    assert tag_names(session, track) == ["Années 80", "Français"]
    assert tag_names(session, other) == ["Années 80"]
    assert len(session.scalars(select(Tag)).all()) == 2


def test_remove_tag(session):
    track = make_track(session, "Francis Cabrel", "Je l'aime à mourir")
    add_tag(session, track, "Rock")

    assert remove_tag(session, track, "ROCK") is True
    assert remove_tag(session, track, "Rock") is False
    assert remove_tag(session, track, "Inconnu") is False
    assert tag_names(session, track) == []


def test_tags_disappear_with_their_track(session):
    track = make_track(session, "Francis Cabrel", "Je l'aime à mourir")
    add_tag(session, track, "Rock")
    session.commit()

    session.execute(delete(Track))
    session.commit()

    assert session.execute(select(track_tags)).all() == []


def test_run_adds_and_removes(factory, session):
    track = make_track(session, "Francis Cabrel", "Je l'aime à mourir")

    message = run(["add", "Best of LTN", "Francis Cabrel - Je l'aime à mourir"], factory)
    assert message == "Tag « Best of LTN » affecté à Francis Cabrel - Je l'aime à mourir."
    assert tag_names(session, track) == ["Best of LTN"]

    message = run(["remove", "best of ltn", str(track.id)], factory)
    assert message == "Tag « best of ltn » retiré de Francis Cabrel - Je l'aime à mourir."
    assert tag_names(session, track) == []


@pytest.mark.parametrize(
    "argv", [[], ["add", "Rock"], ["rename", "Rock", "1"], ["add", "  ", "1"]]
)
def test_run_rejects_bad_usage(factory, argv):
    with pytest.raises(SystemExit, match="Usage"):
        run(argv, factory)


def test_run_rejects_unknown_track(factory):
    with pytest.raises(SystemExit, match="Piste introuvable"):
        run(["add", "Rock", "42"], factory)
