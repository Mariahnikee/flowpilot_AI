import hashlib
import secrets

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

_hasher = PasswordHasher()  # Argon2id with the library's recommended cost settings.
_UNUSABLE_HASH = _hasher.hash(secrets.token_hex(16))


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, password_hash: str | None) -> bool:
    """Pass None for an unknown user: it takes as long as a real check, then fails.

    Otherwise response time would reveal which email addresses have accounts.
    """
    try:
        return _hasher.verify(password_hash or _UNUSABLE_HASH, password)
    except (VerificationError, InvalidHashError):
        return False


def new_session_token() -> str:
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    # The token is already 256 random bits, so a fast hash is enough.
    return hashlib.sha256(token.encode()).hexdigest()
