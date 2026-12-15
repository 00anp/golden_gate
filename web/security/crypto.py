"""Symmetric encryption (Fernet: AES-128-CBC + HMAC-SHA256) for secrets
stored in SQLite: the file password and each user's authenticator key.
The key lives in a file outside the repository (data dir, mode 0600)."""
import os
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken


def load_or_create_key(path: Path) -> bytes:
    if path.exists():
        return path.read_bytes().strip()
    key = Fernet.generate_key()
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(key)
    return key


def make_cipher(key: bytes) -> Fernet:
    return Fernet(key)


def encrypt_text(cipher: Fernet, text: str) -> str:
    return cipher.encrypt(text.encode("utf-8")).decode("ascii")


def decrypt_text(cipher: Fernet, token: str) -> str | None:
    """Plain text, or None if the token was not made with this key."""
    try:
        return cipher.decrypt(token.encode("ascii")).decode("utf-8")
    except (InvalidToken, ValueError):
        return None
