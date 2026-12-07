"""Password hashing, JWT handling, and authenticated-user lookup."""

import os
from datetime import datetime, timedelta, timezone
from typing import Literal

import bcrypt
import jwt
from dotenv import load_dotenv
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from pydantic import BaseModel
from psycopg import Error as PsycopgError

from app.db import get_conn

load_dotenv()

JWT_ALGORITHM = "HS256"
ACCESS_TOKEN_MINUTES = 30
MAX_BCRYPT_PASSWORD_BYTES = 72
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/login")


class CurrentUser(BaseModel):
    id: int
    username: str
    tenant_id: int
    role: Literal["admin", "member"]
    group_ids: list[int]


def hash_password(password: str) -> str:
    """Hash a password with bcrypt; bcrypt only accepts up to 72 input bytes."""
    if not isinstance(password, str) or not password:
        raise ValueError("Password must not be empty.")
    encoded = password.encode("utf-8")
    if len(encoded) > MAX_BCRYPT_PASSWORD_BYTES:
        raise ValueError("Password must be no longer than 72 UTF-8 bytes.")
    return bcrypt.hashpw(encoded, bcrypt.gensalt(rounds=12)).decode("ascii")


def verify_password(password: str, password_hash: str) -> bool:
    if not isinstance(password, str) or not isinstance(password_hash, str):
        return False
    encoded = password.encode("utf-8")
    if not encoded or len(encoded) > MAX_BCRYPT_PASSWORD_BYTES:
        return False
    try:
        return bcrypt.checkpw(encoded, password_hash.encode("ascii"))
    except (ValueError, TypeError, UnicodeEncodeError):
        return False


def _jwt_secret() -> str:
    secret = os.getenv("JWT_SECRET", "").strip()
    if (
        len(secret.encode("utf-8")) < 32
        or secret.lower().startswith("change_me")
        or secret.lower() in {"secret", "changeme", "development"}
    ):
        raise RuntimeError("Set JWT_SECRET to a private random value of at least 32 bytes.")
    return secret


def create_access_token(
    user_id: int,
    expires_delta: timedelta | None = None,
) -> str:
    if not isinstance(user_id, int) or user_id <= 0:
        raise ValueError("User ID must be a positive integer.")
    now = datetime.now(timezone.utc)
    expires = now + (expires_delta or timedelta(minutes=ACCESS_TOKEN_MINUTES))
    return jwt.encode(
        {"sub": str(user_id), "iat": now, "exp": expires},
        _jwt_secret(),
        algorithm=JWT_ALGORITHM,
    )


def authenticate_user(username: str, password: str) -> dict | None:
    """Return the account if credentials match; otherwise return None."""
    if not username or not password:
        return None
    with get_conn() as conn:
        row = conn.execute(
            "SELECT id, email, password_hash, tenant_id, role FROM users WHERE email = %s",
            (username.strip(),),
        ).fetchone()
    if row is None or not verify_password(password, row[2]):
        return None
    return {
        "id": row[0],
        "username": row[1],
        "tenant_id": row[3],
        "role": row[4],
    }


def _unauthorized() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials.",
        headers={"WWW-Authenticate": "Bearer"},
    )


def get_current_user(token: str = Depends(oauth2_scheme)) -> CurrentUser:
    """Validate the token and reload current tenant/group membership from the DB."""
    try:
        secret = _jwt_secret()
    except RuntimeError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authentication service is not configured.",
        ) from None
    try:
        claims = jwt.decode(
            token,
            secret,
            algorithms=[JWT_ALGORITHM],
            options={"require": ["sub", "iat", "exp"]},
        )
        subject = claims.get("sub")
        if not isinstance(subject, str) or not subject.isdecimal():
            raise _unauthorized()
        user_id = int(subject)
    except HTTPException:
        raise
    except (jwt.PyJWTError, ValueError):
        raise _unauthorized() from None

    try:
        with get_conn() as conn:
            row = conn.execute(
                "SELECT id, email, tenant_id, role FROM users WHERE id = %s",
                (user_id,),
            ).fetchone()
            if row is None:
                raise _unauthorized()

            if row[3] == "admin":
                groups = conn.execute(
                    "SELECT id FROM groups WHERE tenant_id = %s ORDER BY id",
                    (row[2],),
                ).fetchall()
            else:
                groups = conn.execute(
                    """
                    SELECT g.id
                    FROM user_groups AS ug
                    JOIN groups AS g ON g.id = ug.group_id
                    WHERE ug.user_id = %s AND g.tenant_id = %s
                    ORDER BY g.id
                    """,
                    (row[0], row[2]),
                ).fetchall()
    except HTTPException:
        raise
    except PsycopgError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authentication service is temporarily unavailable.",
        ) from None

    if row[3] not in {"admin", "member"}:
        raise _unauthorized()
    return CurrentUser(
        id=row[0],
        username=row[1],
        tenant_id=row[2],
        role=row[3],
        group_ids=[group[0] for group in groups],
    )
