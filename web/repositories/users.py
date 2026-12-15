"""User accounts."""
import sqlite3
from dataclasses import dataclass
from typing import Literal

Role = Literal["admin", "user"]


@dataclass(frozen=True)
class User:
    id: int
    username: str
    password_hash: str
    role: Role
    totp_secret_enc: str | None
    totp_pending_enc: str | None
    totp_last_step: int
    active: bool
    must_change_password: bool
    created_at: str

    @property
    def has_totp(self) -> bool:
        return self.totp_secret_enc is not None


def _row_to_user(row: sqlite3.Row) -> User:
    return User(id=row["id"], username=row["username"], password_hash=row["password_hash"], role=row["role"],
                totp_secret_enc=row["totp_secret_enc"], totp_pending_enc=row["totp_pending_enc"],
                totp_last_step=row["totp_last_step"], active=bool(row["active"]),
                must_change_password=bool(row["must_change_password"]), created_at=row["created_at"])


def get_by_id(conn: sqlite3.Connection, user_id: int) -> User | None:
    row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    return _row_to_user(row) if row else None


def get_by_username(conn: sqlite3.Connection, username: str) -> User | None:
    row = conn.execute("SELECT * FROM users WHERE username = ?", (username.strip(),)).fetchone()
    return _row_to_user(row) if row else None


def list_users(conn: sqlite3.Connection) -> list[User]:
    return [_row_to_user(r) for r in conn.execute("SELECT * FROM users ORDER BY role, username")]


def insert_user(conn: sqlite3.Connection, username: str, password_hash: str, role: Role,
                must_change_password: bool = False) -> int:
    cur = conn.execute("INSERT INTO users (username, password_hash, role, must_change_password) VALUES (?, ?, ?, ?)",
                       (username.strip(), password_hash, role, int(must_change_password)))
    return int(cur.lastrowid)


def set_password_hash(conn: sqlite3.Connection, user_id: int, password_hash: str,
                      must_change_password: bool = False) -> None:
    """must_change_password=True for temporary passwords set by the admin."""
    conn.execute("UPDATE users SET password_hash = ?, must_change_password = ? WHERE id = ?",
                 (password_hash, int(must_change_password), user_id))


def set_pending_totp(conn: sqlite3.Connection, user_id: int, secret_enc: str) -> None:
    conn.execute("UPDATE users SET totp_pending_enc = ? WHERE id = ?", (secret_enc, user_id))


def activate_totp(conn: sqlite3.Connection, user_id: int, secret_enc: str, step: int) -> None:
    conn.execute("UPDATE users SET totp_secret_enc = ?, totp_pending_enc = NULL, totp_last_step = ? WHERE id = ?",
                 (secret_enc, step, user_id))


def set_totp_last_step(conn: sqlite3.Connection, user_id: int, step: int) -> None:
    conn.execute("UPDATE users SET totp_last_step = ? WHERE id = ?", (step, user_id))


def reset_totp(conn: sqlite3.Connection, user_id: int) -> None:
    conn.execute("UPDATE users SET totp_secret_enc = NULL, totp_pending_enc = NULL, totp_last_step = 0 WHERE id = ?",
                 (user_id,))


def set_active(conn: sqlite3.Connection, user_id: int, active: bool) -> None:
    conn.execute("UPDATE users SET active = ? WHERE id = ?", (int(active), user_id))
