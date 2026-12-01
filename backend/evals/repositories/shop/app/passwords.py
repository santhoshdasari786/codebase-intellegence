import hashlib
import hmac
import os

SALT_BYTES = 16


def hash_password(password: str, salt: bytes | None = None) -> bytes:
    """Return the salt followed by the scrypt hash of the password."""

    salt = salt or os.urandom(SALT_BYTES)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1)
    return salt + digest


def verify_password(password: str, stored: bytes) -> bool:
    """Compare in constant time, so timing does not leak how much matched."""

    return hmac.compare_digest(hash_password(password, stored[:SALT_BYTES]), stored)
