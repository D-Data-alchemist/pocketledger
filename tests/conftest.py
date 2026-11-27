import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.base import Base
from app.models.user import User  # noqa: F401  (registers the model)

test_engine = create_engine(
    settings.test_database_url,
    connect_args={"connect_timeout": 5},
)


@pytest.fixture(scope="session", autouse=True)
def create_tables():
    # Runs ONCE for the whole test run: build all tables, then drop them at the end.
    Base.metadata.create_all(test_engine)
    yield
    Base.metadata.drop_all(test_engine)


@pytest.fixture
def db_session():
    # Runs for EACH test: everything happens inside a transaction we roll back.
    connection = test_engine.connect()
    transaction = connection.begin()
    session = Session(bind=connection, join_transaction_mode="create_savepoint")

    yield session

    session.close()
    transaction.rollback()   # undo everything the test did
    connection.close()