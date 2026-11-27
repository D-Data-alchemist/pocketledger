from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import AuthenticationError, ConflictError
from app.core.security import hash_password, verify_password
from app.models import User, Wallet
from app.schemas.user import UserCreate
from app.services import audit

# Used when the email doesn't exist, so a login takes the same time either way
# (stops attackers discovering which emails are registered by timing responses).
_DUMMY_HASH = hash_password("timing-attack-protection")


def _normalise_email(email: str) -> str:
    return email.strip().lower()


def create_user(db: Session, data: UserCreate) -> User:
    """Create a user and their main wallet in one transaction."""
    user = User(
        email=_normalise_email(data.email),
        full_name=data.full_name.strip(),
        hashed_password=hash_password(data.password),
    )
    db.add(user)
    try:
        db.flush()  # sends the INSERT so the UNIQUE(email) constraint is checked now
    except IntegrityError:
        db.rollback()
        raise ConflictError("An account with this email already exists.") from None

    db.add(Wallet(user_id=user.id, kind="main"))
    audit.record(
        db, actor_user_id=user.id, action="user.signup", entity_type="user", entity_id=user.id
    )
    db.commit()
    return user


def authenticate(db: Session, email: str, password: str) -> User:
    user = db.scalar(select(User).where(User.email == _normalise_email(email)))
    if user is None:
        verify_password(password, _DUMMY_HASH)
        raise AuthenticationError("Incorrect email or password.")
    if not verify_password(password, user.hashed_password):
        audit.record(
            db,
            actor_user_id=user.id,
            action="user.login_failed",
            entity_type="user",
            entity_id=user.id,
        )
        db.commit()
        raise AuthenticationError("Incorrect email or password.")

    audit.record(
        db, actor_user_id=user.id, action="user.login", entity_type="user", entity_id=user.id
    )
    db.commit()
    return user


def get_by_email(db: Session, email: str) -> User | None:
    return db.scalar(select(User).where(User.email == _normalise_email(email)))
