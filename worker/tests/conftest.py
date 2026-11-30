import pytest

from worker.db import create_db_engine, create_session_factory, initialise_schema


@pytest.fixture
def session_factory():
    engine = create_db_engine("sqlite:///:memory:")
    initialise_schema(engine)
    yield create_session_factory(engine)
    engine.dispose()
