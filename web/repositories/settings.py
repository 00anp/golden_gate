"""Key/value settings, the encrypted file password and SFTP companies."""
import sqlite3

from cryptography.fernet import Fernet

from web.security.crypto import decrypt_text, encrypt_text

LOW_BALANCE_KEY: str = "low_balance_threshold"
SIF_CUTOFF_KEY: str = "sif_cutoff"
FILE_PASSWORD_KEY: str = "file_password_enc"

DEFAULT_LOW_BALANCE: float = 100.0
DEFAULT_SIF_CUTOFF: float = 0.45


def get_setting(conn: sqlite3.Connection, key: str) -> str | None:
    row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
    return row["value"] if row else None


def set_setting(conn: sqlite3.Connection, key: str, value: str) -> None:
    conn.execute("INSERT INTO settings (key, value) VALUES (?, ?)"
                 " ON CONFLICT(key) DO UPDATE SET value = excluded.value", (key, value))


def _get_float(conn: sqlite3.Connection, key: str, default: float) -> float:
    raw = get_setting(conn, key)
    try:
        return float(raw) if raw is not None else default
    except ValueError:
        return default


def get_low_balance_threshold(conn: sqlite3.Connection) -> float:
    return _get_float(conn, LOW_BALANCE_KEY, DEFAULT_LOW_BALANCE)


def get_sif_cutoff(conn: sqlite3.Connection) -> float:
    return _get_float(conn, SIF_CUTOFF_KEY, DEFAULT_SIF_CUTOFF)


def get_file_password(conn: sqlite3.Connection, cipher: Fernet) -> str | None:
    token = get_setting(conn, FILE_PASSWORD_KEY)
    return decrypt_text(cipher, token) if token else None


def set_file_password(conn: sqlite3.Connection, cipher: Fernet, password: str) -> None:
    set_setting(conn, FILE_PASSWORD_KEY, encrypt_text(cipher, password))


def list_sftp_companies(conn: sqlite3.Connection) -> list[str]:
    return [r["company"] for r in conn.execute("SELECT company FROM sftp_companies ORDER BY company")]


def add_sftp_company(conn: sqlite3.Connection, company: str) -> None:
    conn.execute("INSERT OR IGNORE INTO sftp_companies (company) VALUES (?)", (company.strip().upper(),))


def remove_sftp_company(conn: sqlite3.Connection, company: str) -> None:
    conn.execute("DELETE FROM sftp_companies WHERE company = ?", (company,))
