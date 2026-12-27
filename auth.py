"""
JWT authentication and password hashing utilities.

Provides:
- Secure bcrypt password hashing and verification.
- JWT access token creation and validation using PyJWT.
- FastAPI OAuth2 bearer dependency (`get_current_user`) to protect
  authenticated event management routes (POST, PUT, DELETE /events).
"""

import os
from datetime import datetime, timedelta, timezone
from typing import Optional

import bcrypt
import jwt
from dotenv import load_dotenv
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from db import get_db
from models import User

load_dotenv()

# JWT configuration loaded from environment variables (with safe dev defaults)
SECRET_KEY: str = os.getenv(
    "SECRET_KEY",
    "dev-only-secret-key-change-in-production-acme-events",
)
ALGORITHM: str = os.getenv("ALGORITHM", "HS256")
ACCESS_TOKEN_EXPIRE_MINUTES: int = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "60"))

# OAuth2 scheme tells Swagger UI where to obtain a Bearer token (`/auth/login`)
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/login")


def hash_password(plain_password: str) -> str:
    """
    Hash a plaintext password using bcrypt with a randomly generated salt.

    Args:
        plain_password: Raw password string supplied during user registration.

    Returns:
        UTF-8 encoded bcrypt hash string suitable for database storage.
    """
    salt = bcrypt.gensalt()
    hashed = bcrypt.hashpw(plain_password.encode("utf-8"), salt)
    return hashed.decode("utf-8")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """
    Verify a plaintext password against a stored bcrypt hash.

    Args:
        plain_password: Candidate password supplied during login.
        hashed_password: Stored bcrypt hash from the database.

    Returns:
        True if the password matches the hash, False otherwise.
    """
    return bcrypt.checkpw(
        plain_password.encode("utf-8"),
        hashed_password.encode("utf-8"),
    )


def create_access_token(
    subject: str,
    expires_delta: Optional[timedelta] = None,
) -> str:
    """
    Create a signed JWT access token for an authenticated user.

    Args:
        subject: Unique identifier for the token subject (user's email).
        expires_delta: Optional custom expiration duration.

    Returns:
        Encoded JWT string signed with `SECRET_KEY`.
    """
    expire = datetime.now(timezone.utc) + (
        expires_delta or timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    )
    payload = {
        "sub": subject,
        "exp": expire,
        "iat": datetime.now(timezone.utc),
    }
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)


async def get_current_user(
    token: str = Depends(oauth2_scheme),
    db: AsyncSession = Depends(get_db),
) -> User:
    """
    FastAPI dependency that validates the Bearer JWT and returns the current user.

    Raises:
        HTTPException (401 Unauthorized): If the token is missing, malformed,
            expired, or does not correspond to an existing user account.
    """
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate authentication credentials.",
        headers={"WWW-Authenticate": "Bearer"},
    )

    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        email: Optional[str] = payload.get("sub")
        if email is None:
            raise credentials_exception
    except jwt.PyJWTError:
        raise credentials_exception

    result = await db.execute(select(User).where(User.email == email))
    user = result.scalar_one_or_none()
    if user is None:
        raise credentials_exception

    return user
