"""Sign-up, sign-in, and the check that every trip request goes through."""
from dataclasses import dataclass
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field

from app.db import database as db
from app.db.database import User
from app.services import auth as auth_service

router = APIRouter(prefix="/auth", tags=["auth"])
bearer = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class CurrentUser:
    id: str
    email: str


class Credentials(BaseModel):
    email: str = Field(min_length=5, max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    password: str = Field(min_length=8, max_length=200)


def get_current_user(creds: HTTPAuthorizationCredentials | None = Depends(bearer)) -> CurrentUser:
    """Every trip endpoint depends on this. No valid sign-in means no access."""
    unauthorised = HTTPException(status_code=401, detail="Please sign in to continue.", headers={"WWW-Authenticate": "Bearer"})
    if creds is None:
        raise unauthorised
    user_id = auth_service.read_token(creds.credentials)
    if not user_id:
        raise unauthorised
    with db.session() as s:
        user = s.get(User, user_id)
        if user is None:
            raise unauthorised
        return CurrentUser(id=user.id, email=user.email)


@router.post("/register", status_code=201)
def register(body: Credentials):
    email = body.email.strip().lower()
    with db.session() as s:
        if s.query(User).filter(User.email == email).first() is not None:
            raise HTTPException(status_code=409, detail="An account with this email already exists. Try signing in.")
        user = User(id=uuid4().hex, email=email, password_hash=auth_service.hash_password(body.password))
        s.add(user)
        s.commit()
        user_id, user_email = user.id, user.email
    return {"token": auth_service.create_token(user_id), "user": {"id": user_id, "email": user_email}}


@router.post("/login")
def login(body: Credentials):
    email = body.email.strip().lower()
    with db.session() as s:
        user = s.query(User).filter(User.email == email).first()
        if user is None or not auth_service.verify_password(body.password, user.password_hash):
            # The same message whether the email or the password is wrong, so attackers cannot tell which.
            raise HTTPException(status_code=401, detail="Email or password is incorrect.")
        user_id, user_email = user.id, user.email
    return {"token": auth_service.create_token(user_id), "user": {"id": user_id, "email": user_email}}


@router.get("/me")
def me(user: CurrentUser = Depends(get_current_user)):
    return {"id": user.id, "email": user.email}
