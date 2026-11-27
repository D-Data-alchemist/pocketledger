import pytest

from sqlalchemy.exc import IntegrityError
from app.models.user import User


def test_create_user(db_session):
    user = User(email="ada@example.com", full_name="Ada Lovelace", hashed_password="fakehash")
    db_session.add(user)
    db_session.commit()
    assert user.id is not None


def test_create_user_duplicate_email(db_session):
    first = User(email="ada@example.com", full_name="Ada Lovelace", hashed_password="fakehash")
    db_session.add(first)
    db_session.commit()

    second = User(email="ada@example.com", full_name="Another Ada", hashed_password="anotherfakehash")
    db_session.add(second)

    with pytest.raises(IntegrityError):
        db_session.commit()