
import os
from datetime import datetime, timedelta, timezone

import jwt
from dotenv import load_dotenv
from pwdlib import PasswordHash

load_dotenv()

password_hash = PasswordHash.recommended()

SECRET_KEY = os.getenv("AUTH_SECRET_KEY", "")

if len(SECRET_KEY) < 32:
    raise RuntimeError(
        "AUTH_SECRET_KEY must be configured with at least "
        "32 characters before starting the backend."
    )

ALGORITHM = "HS256"
ACCESS_TOKEN_MINUTES = 30


def hash_password(password: str) -> str:
    """Return a secure hash of a password."""
    return password_hash.hash(password)


def verify_password(password: str, hashed_password: str) -> bool:
    """Verify a password against its stored hash."""
    return password_hash.verify(password, hashed_password)


def create_access_token(subject: str, remembered: bool = False) -> str:
    """Create a signed access token for a user."""
    expires_at = datetime.now(timezone.utc) + timedelta(
        minutes=7 * 24 * 60 if remembered else ACCESS_TOKEN_MINUTES
    )

    payload = {
        "sub": subject,
        "remembered": remembered,
        "exp": int(expires_at.timestamp()),
    }

    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)


def decode_access_token(token: str) -> dict:
    """Verify a token and return its payload."""
    return jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
