from fastapi import APIRouter, status

from app.api.deps import CurrentUser, DbSession
from app.core.security import create_access_token
from app.schemas.user import Token, UserCreate, UserLogin, UserRead
from app.services import users

router = APIRouter(tags=["auth"])


@router.post(
    "/auth/signup", response_model=UserRead, status_code=status.HTTP_201_CREATED
)
def signup(data: UserCreate, db: DbSession):
    """Create an account and its NGN main wallet."""
    return users.create_user(db, data)


@router.post("/auth/login", response_model=Token)
def login(data: UserLogin, db: DbSession):
    user = users.authenticate(db, data.email, data.password)
    return Token(access_token=create_access_token(user.id))


@router.get("/users/me", response_model=UserRead)
def read_me(user: CurrentUser):
    return user
