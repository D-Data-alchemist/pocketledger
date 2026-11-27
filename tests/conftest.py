import uuid
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings
from app.core.database import get_db
from app.main import app
from app.models import Base

if not settings.test_database_url:
    raise RuntimeError("TEST_DATABASE_URL must be set to run the tests.")

test_engine = create_engine(
    settings.test_database_url,
    connect_args={"connect_timeout": 5},
)


@pytest.fixture(scope="session", autouse=True)
def create_tables():
    # Runs ONCE for the whole test run: build all tables, then drop them at the end.
    Base.metadata.drop_all(test_engine)
    Base.metadata.create_all(test_engine)
    yield
    Base.metadata.drop_all(test_engine)


@pytest.fixture
def db_session() -> Iterator[Session]:
    # Runs for EACH test: everything happens inside a transaction we roll back.
    connection = test_engine.connect()
    transaction = connection.begin()
    session = Session(
        bind=connection,
        join_transaction_mode="create_savepoint",
        expire_on_commit=False,
    )

    yield session

    session.close()
    transaction.rollback()  # undo everything the test did
    connection.close()


@pytest.fixture
def client(db_session: Session) -> Iterator[TestClient]:
    """An API client whose requests use the rolled-back test session."""
    app.dependency_overrides[get_db] = lambda: db_session
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture
def committed_sessionmaker() -> Iterator[sessionmaker]:
    """Real commits on separate connections, for concurrency tests. Cleans up afterwards."""
    factory = sessionmaker(bind=test_engine, expire_on_commit=False)
    yield factory
    with test_engine.begin() as connection:
        tables = ", ".join(t.name for t in Base.metadata.sorted_tables)
        connection.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))


# ---------- Helpers ----------


def new_key() -> str:
    return str(uuid.uuid4())


def signup_and_login(client: TestClient, email: str, password: str = "s3cure-pass") -> dict:
    """Create a user and return auth headers for them."""
    response = client.post(
        "/auth/signup",
        json={"email": email, "full_name": email.split("@")[0], "password": password},
    )
    assert response.status_code == 201, response.text
    response = client.post("/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def deposit(client: TestClient, headers: dict, amount_kobo: int) -> None:
    response = client.post(
        "/wallets/me/deposits",
        json={"amount_kobo": amount_kobo},
        headers={**headers, "Idempotency-Key": new_key()},
    )
    assert response.status_code == 201, response.text


def balance(client: TestClient, headers: dict) -> int:
    return client.get("/wallets/me", headers=headers).json()["balance_kobo"]
