from datetime import timedelta

import pytest

from app.db import create_db_engine, create_session_factory, initialise_schema
from app.models import Evening, EveningStatus, QueueStatus, Track, TrackSource, TrackStatus
from app.models.base import utcnow
from app.queue import (
    DuplicateTrackError,
    QueueLimitError,
    QueueChangedError,
    add_to_queue,
    apply_order,
    build_order,
    change_singer,
    end_position,
    find_singer_by_device,
    get_or_create_singer,
    hold,
    mark_done,
    mark_playing,
    ordered_queue,
    pick_next,
    pin,
    pin_first,
    postpone,
    register_client_singer,
    remove,
    restore_pins,
    resume,
    songs_sung_counts,
    unpin_all,
)


@pytest.fixture
def session():
    engine = create_db_engine("sqlite:///:memory:")
    initialise_schema(engine)
    with create_session_factory(engine)() as db_session:
        yield db_session
    engine.dispose()


def make_track(session, **overrides) -> Track:
    values = dict(
        artist="Artiste",
        title="Titre",
        duration_seconds=180.0,
        vocal_path="a/vocal.opus",
        instrumental_path="a/instrumental.opus",
        status=TrackStatus.READY,
        source=TrackSource.SERVER_PIPELINE,
    )
    values.update(overrides)
    track = Track(**values)
    session.add(track)
    session.flush()
    return track


def make_evening(session) -> Evening:
    evening = Evening(session_code="ABCD1234", status=EveningStatus.OPEN)
    session.add(evening)
    session.flush()
    return evening


def test_get_or_create_singer_reuses_existing_name(session):
    evening = make_evening(session)
    first = get_or_create_singer(session, evening, "Kevin")
    second = get_or_create_singer(session, evening, "Kevin")
    assert first.id == second.id


def test_get_or_create_singer_strips_whitespace(session):
    evening = make_evening(session)
    first = get_or_create_singer(session, evening, "Kevin")
    second = get_or_create_singer(session, evening, "  Kevin  ")
    assert first.id == second.id


def test_register_client_singer_creates_distinct_singers_for_same_name(session):
    evening = make_evening(session)
    first = register_client_singer(session, evening, device_id="appareil-1", name="Marie")
    second = register_client_singer(session, evening, device_id="appareil-2", name="Marie")
    assert first.id != second.id
    assert first.device_id == "appareil-1"
    assert second.device_id == "appareil-2"


def test_register_client_singer_reuses_same_device(session):
    evening = make_evening(session)
    first = register_client_singer(session, evening, device_id="appareil-1", name="Marie")
    second = register_client_singer(session, evening, device_id="appareil-1", name="Marie")
    assert first.id == second.id


def test_register_client_singer_renames_on_rejoin(session):
    evening = make_evening(session)
    first = register_client_singer(session, evening, device_id="appareil-1", name="Marie")
    renamed = register_client_singer(session, evening, device_id="appareil-1", name="Marie2")
    assert first.id == renamed.id
    assert renamed.name == "Marie2"


def test_find_singer_by_device_scopes_to_evening(session):
    first_evening = make_evening(session)
    register_client_singer(session, first_evening, device_id="appareil-1", name="Marie")
    second_evening = Evening(session_code="EFGH5678", status=EveningStatus.OPEN)
    session.add(second_evening)
    session.flush()
    assert find_singer_by_device(session, second_evening, "appareil-1") is None


def test_get_or_create_singer_does_not_collide_with_client_singers_of_same_name(session):
    evening = make_evening(session)
    client_one = register_client_singer(session, evening, device_id="appareil-1", name="Marie")
    client_two = register_client_singer(session, evening, device_id="appareil-2", name="Marie")
    # Même nom porté par deux chanteurs d'appareils différents : l'animateur doit
    # pouvoir sélectionner « Marie » sans provoquer de MultipleResultsFound. Un
    # chanteur distinct, sans appareil, est créé plutôt que de réutiliser celui
    # d'un client (leurs rotations ne doivent jamais se mélanger).
    animator_singer = get_or_create_singer(session, evening, "Marie")
    assert animator_singer.id not in (client_one.id, client_two.id)
    assert animator_singer.device_id is None


def test_get_or_create_singer_prefers_singer_without_device(session):
    evening = make_evening(session)
    register_client_singer(session, evening, device_id="appareil-1", name="Marie")
    animator_singer = get_or_create_singer(session, evening, "Marie")
    # Sans chanteur animateur déjà nommé « Marie », un nouveau est créé plutôt
    # que de réutiliser celui d'un client : la file comptabilise séparément la
    # rotation du client et celle d'un éventuel animateur portant le même nom.
    assert animator_singer.device_id is None
    second_call = get_or_create_singer(session, evening, "Marie")
    assert second_call.id == animator_singer.id


def test_add_to_queue_creates_waiting_entry(session):
    evening = make_evening(session)
    track = make_track(session)
    singer = get_or_create_singer(session, evening, "Kevin")

    entry = add_to_queue(session, evening, track_id=track.id, singer=singer)

    assert entry.status is QueueStatus.WAITING
    assert entry.manual_position is None
    assert entry.waiting_since == entry.requested_at


def test_add_to_queue_rejects_duplicate_track_already_waiting(session):
    evening = make_evening(session)
    track = make_track(session)
    singer = get_or_create_singer(session, evening, "Kevin")
    add_to_queue(session, evening, track_id=track.id, singer=singer)

    other_singer = get_or_create_singer(session, evening, "Julie")
    with pytest.raises(DuplicateTrackError):
        add_to_queue(session, evening, track_id=track.id, singer=other_singer)


def test_add_to_queue_rejects_duplicate_track_already_sung(session):
    evening = make_evening(session)
    track = make_track(session)
    singer = get_or_create_singer(session, evening, "Kevin")
    entry = add_to_queue(session, evening, track_id=track.id, singer=singer)
    mark_playing(entry)
    mark_done(entry)

    with pytest.raises(DuplicateTrackError):
        add_to_queue(session, evening, track_id=track.id, singer=singer)


def test_add_to_queue_allows_same_track_after_removal(session):
    evening = make_evening(session)
    track = make_track(session)
    singer = get_or_create_singer(session, evening, "Kevin")
    entry = add_to_queue(session, evening, track_id=track.id, singer=singer)
    remove(entry)
    session.flush()

    second = add_to_queue(session, evening, track_id=track.id, singer=singer)
    assert second.id != entry.id


def test_add_to_queue_enforces_limit_per_singer(session):
    evening = make_evening(session)
    singer = get_or_create_singer(session, evening, "Kevin")
    for _ in range(3):
        add_to_queue(
            session, evening, track_id=make_track(session).id, singer=singer, limit=3
        )

    with pytest.raises(QueueLimitError):
        add_to_queue(
            session, evening, track_id=make_track(session).id, singer=singer, limit=3
        )


def test_add_to_queue_on_hold_entries_count_toward_limit(session):
    evening = make_evening(session)
    singer = get_or_create_singer(session, evening, "Kevin")
    entry = add_to_queue(
        session, evening, track_id=make_track(session).id, singer=singer, limit=1
    )
    hold(entry)
    session.flush()

    with pytest.raises(QueueLimitError):
        add_to_queue(
            session, evening, track_id=make_track(session).id, singer=singer, limit=1
        )


def test_build_order_prioritizes_never_sung_over_sung(session):
    evening = make_evening(session)
    veteran = get_or_create_singer(session, evening, "Veteran")
    newcomer = get_or_create_singer(session, evening, "Nouveau")

    veteran_entry = add_to_queue(
        session, evening, track_id=make_track(session).id, singer=veteran
    )
    mark_playing(veteran_entry)
    mark_done(veteran_entry)

    veteran_next = add_to_queue(
        session, evening, track_id=make_track(session).id, singer=veteran
    )
    newcomer_entry = add_to_queue(
        session, evening, track_id=make_track(session).id, singer=newcomer
    )

    order = ordered_queue(session, evening)
    assert order == [newcomer_entry, veteran_next]


def test_build_order_breaks_ties_by_waiting_time(session):
    evening = make_evening(session)
    first_singer = get_or_create_singer(session, evening, "Premier")
    second_singer = get_or_create_singer(session, evening, "Second")

    first_entry = add_to_queue(
        session, evening, track_id=make_track(session).id, singer=first_singer
    )
    first_entry.waiting_since = utcnow() - timedelta(minutes=5)
    second_entry = add_to_queue(
        session, evening, track_id=make_track(session).id, singer=second_singer
    )

    order = ordered_queue(session, evening)
    assert order == [first_entry, second_entry]


def test_build_order_keeps_pinned_entry_in_place():
    class Fake:
        def __init__(self, singer_id, waiting_since, manual_position=None):
            self.singer_id = singer_id
            self.waiting_since = waiting_since
            self.manual_position = manual_position

    now = utcnow()
    a = Fake(1, now)
    b = Fake(2, now + timedelta(seconds=1))
    c = Fake(3, now + timedelta(seconds=2), manual_position=0)

    order = build_order([a, b, c], {})
    assert order == [c, a, b]


def test_pick_next_skips_on_hold_entries(session):
    evening = make_evening(session)
    singer = get_or_create_singer(session, evening, "Kevin")
    held = add_to_queue(session, evening, track_id=make_track(session).id, singer=singer)
    hold(held)
    waiting = add_to_queue(session, evening, track_id=make_track(session).id, singer=singer)

    assert pick_next(session, evening) == waiting


def test_hold_and_resume_resets_waiting_since(session):
    evening = make_evening(session)
    singer = get_or_create_singer(session, evening, "Kevin")
    entry = add_to_queue(session, evening, track_id=make_track(session).id, singer=singer)
    entry.waiting_since = utcnow() - timedelta(minutes=10)
    original_waiting_since = entry.waiting_since

    hold(entry)
    assert entry.status is QueueStatus.ON_HOLD
    assert entry.waiting_since == original_waiting_since

    resume(entry)
    assert entry.status is QueueStatus.WAITING
    assert entry.waiting_since > original_waiting_since


def test_postpone_resets_waiting_since_without_changing_status(session):
    evening = make_evening(session)
    singer = get_or_create_singer(session, evening, "Kevin")
    entry = add_to_queue(session, evening, track_id=make_track(session).id, singer=singer)
    original_waiting_since = entry.waiting_since

    postpone(entry)
    assert entry.status is QueueStatus.WAITING
    assert entry.waiting_since > original_waiting_since


def test_mark_done_feeds_the_song_count_used_by_sort(session):
    evening = make_evening(session)
    singer = get_or_create_singer(session, evening, "Kevin")
    entry = add_to_queue(session, evening, track_id=make_track(session).id, singer=singer)
    mark_playing(entry)
    mark_done(entry)

    assert songs_sung_counts(session, evening) == {singer.id: 1}
    assert entry.status is QueueStatus.DONE
    assert entry.played_at is not None
    assert entry.done_at is not None


def test_pin(session):
    evening = make_evening(session)
    singer = get_or_create_singer(session, evening, "Kevin")
    entry = add_to_queue(session, evening, track_id=make_track(session).id, singer=singer)

    pin(entry, 0)
    assert entry.manual_position == 0


class Pinned:
    def __init__(self, entry_id, manual_position=None):
        self.id = entry_id
        self.manual_position = manual_position


def test_end_position_is_after_entries_and_after_every_pin():
    assert end_position([]) == 0
    assert end_position([Pinned(1), Pinned(2)]) == 2
    # Une file raccourcie garde un épinglage lointain : on se place après lui.
    assert end_position([Pinned(1, 5), Pinned(2)]) == 6


def test_add_without_auto_sort_pins_at_the_end(session):
    evening = make_evening(session)
    kevin = get_or_create_singer(session, evening, "Kevin")
    julie = get_or_create_singer(session, evening, "Julie")
    first = add_to_queue(session, evening, track_id=make_track(session).id, singer=kevin)
    second = add_to_queue(session, evening, track_id=make_track(session).id, singer=kevin)
    # Julie n'a jamais chanté : le tri automatique la placerait en tête.
    third = add_to_queue(
        session, evening, track_id=make_track(session).id, singer=julie, auto_sort=False
    )

    assert third.manual_position == 2
    assert ordered_queue(session, evening) == [first, second, third]


def test_pin_first_shifts_other_pins():
    head, pinned, floating = Pinned(1, 3), Pinned(2, 0), Pinned(3)
    pin_first([head, pinned, floating], head)
    assert (head.manual_position, pinned.manual_position, floating.manual_position) == (0, 1, None)


def test_unpin_all_then_restore_pins():
    a, b, c = Pinned(1, 0), Pinned(2), Pinned(3, 2)

    previous = unpin_all([a, b, c])
    assert previous == [(1, 0), (3, 2)]
    assert [entry.manual_position for entry in (a, b, c)] == [None, None, None]

    # Épinglages posés après le tri : conservés, même si l'entrée en avait un avant.
    b.manual_position = 4
    c.manual_position = 0
    restore_pins([a, b, c], previous + [(99, 1)])
    assert [entry.manual_position for entry in (a, b, c)] == [0, 4, 0]


def test_change_singer_reassigns_entry_and_keeps_waiting_since(session):
    evening = make_evening(session)
    kevin = get_or_create_singer(session, evening, "Kevin")
    julie = get_or_create_singer(session, evening, "Julie")
    entry = add_to_queue(session, evening, track_id=make_track(session).id, singer=kevin)
    since = entry.waiting_since

    change_singer(session, evening, entry, julie)

    assert entry.singer_id == julie.id
    assert entry.waiting_since == since


def test_change_singer_enforces_limit_of_the_new_singer(session):
    evening = make_evening(session)
    kevin = get_or_create_singer(session, evening, "Kevin")
    julie = get_or_create_singer(session, evening, "Julie")
    add_to_queue(session, evening, track_id=make_track(session).id, singer=julie, limit=1)
    entry = add_to_queue(session, evening, track_id=make_track(session).id, singer=kevin)

    with pytest.raises(QueueLimitError):
        change_singer(session, evening, entry, julie, limit=1)
    assert entry.singer_id == kevin.id


def test_change_singer_to_same_singer_ignores_the_limit(session):
    evening = make_evening(session)
    kevin = get_or_create_singer(session, evening, "Kevin")
    entry = add_to_queue(session, evening, track_id=make_track(session).id, singer=kevin, limit=1)

    change_singer(session, evening, entry, kevin, limit=1)

    assert entry.singer_id == kevin.id


def test_change_singer_of_playing_entry_ignores_the_limit(session):
    evening = make_evening(session)
    kevin = get_or_create_singer(session, evening, "Kevin")
    julie = get_or_create_singer(session, evening, "Julie")
    add_to_queue(session, evening, track_id=make_track(session).id, singer=julie, limit=1)
    entry = add_to_queue(session, evening, track_id=make_track(session).id, singer=kevin)
    mark_playing(entry)

    change_singer(session, evening, entry, julie, limit=1)

    assert entry.singer_id == julie.id


def test_apply_order_renormalizes_stale_pins(session):
    evening = make_evening(session)
    entries = []
    for name in "CDE":
        singer = get_or_create_singer(session, evening, name)
        entries.append(
            add_to_queue(
                session, evening, track_id=make_track(session).id, singer=singer, auto_sort=False
            )
        )
    c, d, e = entries
    # Épinglages périmés : rangs 2, 3 et 4 pour une file de trois entrées.
    for entry, position in zip(entries, (2, 3, 4)):
        entry.manual_position = position

    ids = [entry.id for entry in entries]
    order = apply_order(entries, ids, [(c.id, 0), (e.id, 1), (d.id, 2)], {})

    assert order == [c, e, d]
    assert [entry.manual_position for entry in order] == [0, 1, 2]


def test_apply_order_pins_shift_floating_entries_and_renumber(session):
    evening = make_evening(session)
    a, b, c = (
        add_to_queue(
            session,
            evening,
            track_id=make_track(session).id,
            singer=get_or_create_singer(session, evening, name),
        )
        for name in "ABC"
    )
    c.manual_position = 7  # rang trop grand : affichée en dernier

    order = apply_order([a, b, c], [a.id, b.id, c.id], [(a.id, 1)], {})

    assert order == [b, a, c]
    assert (a.manual_position, b.manual_position, c.manual_position) == (1, None, 2)


def test_apply_order_refuses_a_queue_that_changed(session):
    evening = make_evening(session)
    a, b = (
        add_to_queue(
            session,
            evening,
            track_id=make_track(session).id,
            singer=get_or_create_singer(session, evening, name),
        )
        for name in "AB"
    )
    for expected in ([a.id], [b.id, a.id], [a.id, b.id, 42]):
        with pytest.raises(QueueChangedError):
            apply_order([a, b], expected, [(b.id, 0)], {})
    assert (a.manual_position, b.manual_position) == (None, None)
