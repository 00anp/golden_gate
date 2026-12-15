"""Login, two-factor setup and user management use cases."""
import sqlite3
from dataclasses import dataclass
from typing import Literal

from cryptography.fernet import Fernet

from web.repositories import users as users_repo
from web.repositories.users import Role, User
from web.security import throttle
from web.security.crypto import decrypt_text, encrypt_text
from web.security.passwords import DUMMY_HASH, hash_password, password_problem, verify_password
from web.security.totp import matched_step, new_secret

LoginStatus = Literal["ok", "invalid", "locked"]


@dataclass(frozen=True)
class LoginResult:
    status: LoginStatus
    user: User | None = None


def check_password(conn: sqlite3.Connection, username: str, password: str) -> LoginResult:
    """First login step. Same answer for unknown user and wrong password."""
    if throttle.is_locked(username):
        return LoginResult("locked")
    user = users_repo.get_by_username(conn, username)
    valid = verify_password(user.password_hash if user else DUMMY_HASH, password)
    if not (user and valid and user.active):
        throttle.record_failure(username)
        return LoginResult("invalid")
    return LoginResult("ok", user)


def check_totp(conn: sqlite3.Connection, cipher: Fernet, user: User, code: str) -> LoginResult:
    """Second login step for users who already set up the authenticator."""
    if throttle.is_locked(user.username):
        return LoginResult("locked")
    secret = decrypt_text(cipher, user.totp_secret_enc) if user.totp_secret_enc else None
    step = matched_step(secret, code) if secret else None
    if step is None or step <= user.totp_last_step:   # wrong or already used code
        throttle.record_failure(user.username)
        return LoginResult("invalid")
    users_repo.set_totp_last_step(conn, user.id, step)
    throttle.record_success(user.username)
    return LoginResult("ok", user)


def pending_totp_secret(conn: sqlite3.Connection, cipher: Fernet, user: User) -> str:
    """Secret shown as a QR code during setup; created once and kept until confirmed."""
    existing = decrypt_text(cipher, user.totp_pending_enc) if user.totp_pending_enc else None
    if existing:
        return existing
    secret = new_secret()
    users_repo.set_pending_totp(conn, user.id, encrypt_text(cipher, secret))
    return secret


def confirm_totp_setup(conn: sqlite3.Connection, cipher: Fernet, user: User, code: str) -> bool:
    secret = decrypt_text(cipher, user.totp_pending_enc) if user.totp_pending_enc else None
    step = matched_step(secret, code) if secret else None
    if step is None:
        throttle.record_failure(user.username)
        return False
    users_repo.activate_totp(conn, user.id, encrypt_text(cipher, secret), step)
    throttle.record_success(user.username)
    return True


def username_problem(conn: sqlite3.Connection, username: str) -> str | None:
    name = username.strip()
    if not (3 <= len(name) <= 40) or not all(ch.isalnum() or ch in "._-@" for ch in name):
        return "Username must be 3-40 characters: letters, numbers, . _ - @"
    if users_repo.get_by_username(conn, name):
        return "That username already exists."
    return None


def create_user(conn: sqlite3.Connection, username: str, password: str, role: Role = "user",
                temporary: bool = False) -> str | None:
    """Creates an account. Returns an error message, or None on success.
    temporary=True makes the user choose a new password at first sign-in."""
    problem = username_problem(conn, username) or password_problem(password)
    if problem:
        return problem
    users_repo.insert_user(conn, username, hash_password(password), role, must_change_password=temporary)
    return None


def reset_password(conn: sqlite3.Connection, user_id: int, password: str) -> str | None:
    """Admin sets a temporary password; the user must change it at next sign-in."""
    problem = password_problem(password)
    if problem:
        return problem
    users_repo.set_password_hash(conn, user_id, hash_password(password), must_change_password=True)
    return None


def change_own_password(conn: sqlite3.Connection, user: User, current: str, new: str, confirm: str) -> str | None:
    """A signed-in user changes their password. Returns an error message, or None."""
    if not verify_password(user.password_hash, current):
        return "Your current password is not correct."
    if new != confirm:
        return "The new passwords don't match."
    if new == current:
        return "The new password must be different from the current one."
    problem = password_problem(new)
    if problem:
        return problem
    users_repo.set_password_hash(conn, user.id, hash_password(new), must_change_password=False)
    return None
