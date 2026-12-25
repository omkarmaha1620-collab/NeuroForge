import hashlib
import secrets
import time
from collections import defaultdict, deque
from datetime import timedelta
from threading import Lock

from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from .config import settings
from .agents.provider import probe
from .db import Login, User, db_session, uid, utc

router = APIRouter(prefix="/api/auth", tags=["Authentication"])
hasher = PasswordHasher()
limits = defaultdict(deque)
lock = Lock()


def throttle(key, limit=30):
    now = time.monotonic()
    with lock:
        hits = limits[key]
        while hits and hits[0] < now - 60:
            hits.popleft()
        if len(hits) >= limit:
            raise HTTPException(429, "Too many requests. Try again in a minute.")
        hits.append(now)


class Credentials(BaseModel):
    email: str = Field(max_length=254, pattern=r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
    password: str = Field(min_length=10, max_length=128, repr=False)

    @field_validator("email")
    @classmethod
    def normalized(cls, value):
        return value.lower()


def digest(key):
    return hashlib.sha256(key.encode()).hexdigest()


def current(request: Request, db=Depends(db_session)):
    record = db.scalar(
        select(Login).where(
            Login.digest == digest(request.cookies.get("nf", "")), Login.expires > utc()
        )
    )
    return db.get(User, record.user_id) if record else None


def authenticated(user=Depends(current)):
    if not user:
        raise HTTPException(401, "Sign in to continue.")
    return user


def profile(user):
    return {
        "email": None if user.guest else user.email,
        "guest": user.guest,
        "id": user.id,
        "model": settings.model_name
        if settings.model_ready and settings.operator_id == user.id and not user.guest
        else None,
        "github": bool(
            settings.github_token and settings.operator_id == user.id and not user.guest
        ),
        "runner": settings.runner_enabled,
        "retries": settings.max_repairs,
        "budget": settings.token_limit,
    }


def session_for(db, user, response):
    token = secrets.token_urlsafe(32)
    db.flush()
    db.add(Login(user_id=user.id, digest=digest(token), expires=utc() + timedelta(days=7)))
    db.commit()
    response.set_cookie(
        "nf", token, max_age=604800, httponly=True, samesite="lax", secure=settings.cookie_secure
    )
    return profile(user)


@router.get("/me")
def me(user=Depends(authenticated)):
    return profile(user)


@router.post("/model/test")
def test_model(request: Request, user=Depends(authenticated)):
    throttle("model-test:" + user.id, limit=5)
    if user.guest or user.id != settings.operator_id or not settings.model_ready:
        raise HTTPException(403, "Model access requires a configured operator account.")
    return probe()


@router.post("/guest")
def guest(request: Request, response: Response, db=Depends(db_session), user=Depends(current)):
    if user:
        return profile(user)
    throttle(request.client.host)
    user = User(email=uid() + "@guest.invalid", guest=True)
    db.add(user)
    return session_for(db, user, response)


@router.post("/register")
def register(
    data: Credentials,
    request: Request,
    response: Response,
    db=Depends(db_session),
    previous=Depends(current),
):
    throttle(request.client.host)
    if data.email.endswith("@guest.invalid"):
        raise HTTPException(422, "Choose a different address.")
    user = previous if previous and previous.guest else User()
    user.email = data.email
    user.password_hash = hasher.hash(data.password)
    user.guest = False
    db.add(user)
    try:
        if previous is user:
            db.query(Login).filter_by(user_id=user.id).delete()
        return session_for(db, user, response)
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "This address is unavailable.") from None


@router.post("/login")
def login(data: Credentials, request: Request, response: Response, db=Depends(db_session)):
    throttle(request.client.host)
    user = db.scalar(select(User).where(User.email == data.email, User.guest.is_(False)))
    try:
        if user and hasher.verify(user.password_hash, data.password):
            return session_for(db, user, response)
    except VerificationError:
        pass
    raise HTTPException(401, "Incorrect email or password.")


@router.post("/logout")
def logout(request: Request, response: Response, db=Depends(db_session)):
    db.query(Login).filter_by(digest=digest(request.cookies.get("nf", ""))).delete()
    db.commit()
    response.delete_cookie("nf")
    return {"signed_out": True}
