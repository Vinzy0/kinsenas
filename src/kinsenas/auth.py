"""Signup, login, refresh, logout, and the "who is calling?" dependencies.

- Passwords: Argon2 hashes only.
- Access token: a signed JWT that lives 15 minutes, sent as "Authorization: Bearer ...".
- Refresh token: random, lives 14 days, stored only as a SHA-256 hash, sent in an HttpOnly
  cookie. Every refresh replaces it. Reusing an old one revokes all of that user's sessions,
  because it means the token was probably stolen.
"""

import hashlib
import re
import secrets
import time
import uuid
from collections import defaultdict, deque
from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
from fastapi import APIRouter, Depends, Request, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from kinsenas import config
from kinsenas.db import get_session
from kinsenas.errors import ApiError
from kinsenas.models import Business, RefreshToken, User

router = APIRouter(prefix="/api/v1/auth")
ACCESS_TTL = timedelta(minutes=15)
REFRESH_TTL = timedelta(days=14)
COOKIE = "kinsenas_refresh"
_hasher = PasswordHasher()
# Login checks a password even for unknown emails, so response time doesn't reveal who exists.
_DUMMY_HASH = _hasher.hash("not-a-real-password")

DbSession = Annotated[Session, Depends(get_session)]


def now() -> datetime:
    return datetime.now(UTC)


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def password_matches(password_hash: str, password: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except VerificationError:
        return False


def sha256(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


# --- rate limiting -------------------------------------------------------------------------


class RateLimit:
    """At most `limit` calls per `window` seconds per client IP and route.

    shortcut: in-memory, so it only works with one app process (our setup). Behind Caddy, uvicorn
    must run with --proxy-headers so request.client is the visitor, not Caddy.
    """

    def __init__(self, limit: int, window_seconds: int):
        self.limit, self.window_ns = limit, window_seconds * 1_000_000_000
        self.hits: dict[tuple[str, str], deque[int]] = defaultdict(deque)

    def __call__(self, request: Request) -> None:
        host = request.client.host if request.client else "unknown"
        key = (request.url.path, host)
        hits = self.hits[key]
        t = time.monotonic_ns()
        while hits and hits[0] <= t - self.window_ns:
            hits.popleft()
        if not hits:  # forget idle visitors so memory doesn't keep growing
            del self.hits[key]
            hits = self.hits[key]
        if len(hits) >= self.limit:
            raise ApiError(429, "rate_limited", "too many attempts, try again in a minute")
        hits.append(t)


limit_auth = RateLimit(limit=10, window_seconds=60)


# --- tokens --------------------------------------------------------------------------------


def access_token(user: User) -> str:
    issued = now()
    claims = {"sub": str(user.id), "role": user.role, "iat": issued, "exp": issued + ACCESS_TTL}
    return jwt.encode(claims, config.JWT_SECRET, algorithm="HS256")


def _new_refresh_token(session: Session, user_id: uuid.UUID) -> tuple[str, RefreshToken]:
    raw = secrets.token_urlsafe(32)
    row = RefreshToken(user_id=user_id, token_hash=sha256(raw), expires_at=now() + REFRESH_TTL)
    session.add(row)
    session.flush()
    return raw, row


def _set_cookie(response: Response, raw: str) -> None:
    response.set_cookie(
        COOKIE,
        raw,
        max_age=int(REFRESH_TTL.total_seconds()),
        httponly=True,  # JavaScript can't read it, so an XSS bug can't steal it
        secure=config.SECURE_COOKIES,
        samesite="strict",  # never sent from other sites' pages
        path="/api/v1/auth",  # only sent to the auth routes
    )


class TokenOut(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"  # noqa: S105 (not a secret)
    expires_in: int = int(ACCESS_TTL.total_seconds())


def log_in(session: Session, response: Response, user: User) -> TokenOut:
    raw, _ = _new_refresh_token(session, user.id)
    session.commit()
    _set_cookie(response, raw)
    return TokenOut(access_token=access_token(user))


# --- who is calling ------------------------------------------------------------------------

_bearer = HTTPBearer(auto_error=False)


def current_user(
    session: DbSession,
    creds: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> User:
    if creds is None:
        raise ApiError(401, "unauthorized", "missing access token")
    try:
        claims = jwt.decode(
            creds.credentials,
            config.JWT_SECRET,
            algorithms=["HS256"],  # fixed list: never trust the token's own "alg"
            options={"require": ["exp", "sub"]},
        )
        user = session.get(User, uuid.UUID(claims["sub"]))
    except (jwt.PyJWTError, ValueError):
        raise ApiError(401, "unauthorized", "invalid or expired access token") from None
    if user is None or not user.is_active:
        raise ApiError(401, "unauthorized", "invalid or expired access token")
    return user


def require(role: Literal["owner", "employee"]):
    def dependency(user: Annotated[User, Depends(current_user)]) -> User:
        if user.role != role:
            raise ApiError(403, "forbidden", f"only an {role} can do this")
        return user

    return dependency


Owner = Annotated[User, Depends(require("owner"))]
Employee = Annotated[User, Depends(require("employee"))]
AnyUser = Annotated[User, Depends(current_user)]


# --- routes --------------------------------------------------------------------------------

Password = Annotated[str, Field(min_length=10, max_length=128)]
_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class Credentials(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: Annotated[str, Field(max_length=320)]
    password: Password

    @field_validator("email")
    @classmethod
    def _email(cls, v: str) -> str:
        if not _EMAIL.match(v):
            raise ValueError("not a valid email address")
        return v.strip().lower()


class SignupIn(Credentials):
    business_name: Annotated[str, Field(min_length=1, max_length=200)]
    pay_frequency: Literal["monthly", "semi_monthly"]


@router.post("/signup", status_code=201, dependencies=[Depends(limit_auth)])
def signup(body: SignupIn, session: DbSession, response: Response) -> TokenOut:
    if session.scalar(select(User.id).where(User.email == body.email)):
        raise ApiError(409, "email_taken", "an account with this email already exists")
    business = Business(name=body.business_name.strip(), pay_frequency=body.pay_frequency)
    session.add(business)
    session.flush()
    user = User(
        email=body.email,
        password_hash=hash_password(body.password),
        role="owner",
        business_id=business.id,
    )
    session.add(user)
    try:
        session.flush()
    except IntegrityError:  # two signups with the same email at the same moment
        session.rollback()
        raise ApiError(409, "email_taken", "an account with this email already exists") from None
    return log_in(session, response, user)


class LoginIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: Annotated[str, Field(max_length=320)]
    password: Annotated[str, Field(max_length=128)]


@router.post("/login", dependencies=[Depends(limit_auth)])
def login(body: LoginIn, session: DbSession, response: Response) -> TokenOut:
    user = session.scalar(select(User).where(User.email == body.email.strip().lower()))
    ok = password_matches(user.password_hash if user else _DUMMY_HASH, body.password)
    if not (user and ok and user.is_active):
        raise ApiError(401, "invalid_credentials", "wrong email or password")
    return log_in(session, response, user)


@router.post("/refresh")
def refresh(request: Request, session: DbSession, response: Response) -> TokenOut:
    raw = request.cookies.get(COOKIE)
    row = raw and session.scalar(
        select(RefreshToken).where(RefreshToken.token_hash == sha256(raw)).with_for_update()
    )
    if not row:
        raise ApiError(401, "unauthorized", "not logged in")
    if row.revoked_at is not None:
        # An already-used token came back: someone else may have it. End every session.
        session.execute(
            update(RefreshToken)
            .where(RefreshToken.user_id == row.user_id, RefreshToken.revoked_at.is_(None))
            .values(revoked_at=now())
        )
        session.commit()
        raise ApiError(401, "unauthorized", "session ended, please log in again")
    user = session.get(User, row.user_id)
    if row.expires_at <= now() or not user.is_active:
        raise ApiError(401, "unauthorized", "session expired, please log in again")
    new_raw, new_row = _new_refresh_token(session, user.id)
    row.revoked_at, row.replaced_by = now(), new_row.id
    session.commit()
    _set_cookie(response, new_raw)
    return TokenOut(access_token=access_token(user))


@router.post("/logout", status_code=204)
def logout(request: Request, session: DbSession, response: Response) -> None:
    raw = request.cookies.get(COOKIE)
    if raw:
        session.execute(
            update(RefreshToken)
            .where(RefreshToken.token_hash == sha256(raw), RefreshToken.revoked_at.is_(None))
            .values(revoked_at=now())
        )
        session.commit()
    response.delete_cookie(COOKIE, path="/api/v1/auth")
