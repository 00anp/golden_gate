"""SQLite access: connection factory, schema and first-run import."""
import json
import os
import sqlite3
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import ContextManager

from core.filter_settings import load_filter_settings
from core.rules_engine import load_rules
from core.settlement_settings import load_settlement_settings
from web.config import ROOT_DIR

Connect = Callable[[], ContextManager[sqlite3.Connection]]

SCHEMA: str = """
CREATE TABLE IF NOT EXISTS users (
    id               INTEGER PRIMARY KEY,
    username         TEXT NOT NULL UNIQUE COLLATE NOCASE,
    password_hash    TEXT NOT NULL,
    role             TEXT NOT NULL CHECK (role IN ('admin', 'user')),
    totp_secret_enc  TEXT,
    totp_pending_enc TEXT,
    totp_last_step   INTEGER NOT NULL DEFAULT 0,
    active           INTEGER NOT NULL DEFAULT 1,
    must_change_password INTEGER NOT NULL DEFAULT 0,
    created_at       TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS settlement_rules (
    id                       INTEGER PRIMARY KEY,
    prefix                   TEXT NOT NULL,
    balance_threshold        REAL NOT NULL DEFAULT 0,
    z_high                   REAL NOT NULL DEFAULT 0,
    ak_high                  REAL NOT NULL DEFAULT 0,
    z_low                    REAL NOT NULL DEFAULT 0,
    ak_low                   REAL NOT NULL DEFAULT 0,
    review_column            INTEGER,
    value_to_review          TEXT NOT NULL DEFAULT '',
    z_greater_than_threshold INTEGER NOT NULL DEFAULT 0,
    z_lower_than_threshold   INTEGER NOT NULL DEFAULT 0,
    mark_am                  INTEGER NOT NULL DEFAULT 0,
    mark_aq                  INTEGER NOT NULL DEFAULT 0,
    copy_z_to_ak             INTEGER NOT NULL DEFAULT 0,
    enabled                  INTEGER NOT NULL DEFAULT 1,
    description              TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS payment_tiers (
    id               INTEGER PRIMARY KEY,
    min_settlement   REAL NOT NULL,
    max_settlement   REAL,            -- NULL = no upper limit
    min_payment      REAL NOT NULL,
    max_term_default INTEGER NOT NULL,
    max_term_lpl     INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS sftp_companies (
    company TEXT PRIMARY KEY COLLATE NOCASE
);
CREATE TABLE IF NOT EXISTS settings (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS history (
    id               INTEGER PRIMARY KEY,
    created_at       TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    username         TEXT NOT NULL,
    source_file      TEXT NOT NULL,
    total_rows       INTEGER NOT NULL,
    rows_removed     INTEGER NOT NULL,
    files_created    INTEGER NOT NULL,
    companies        TEXT NOT NULL,   -- JSON list
    rules_applied    TEXT NOT NULL,   -- JSON object
    duration_seconds REAL NOT NULL
);
"""


def make_connect(db_path: Path) -> Connect:
    @contextmanager
    def connect() -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(db_path, timeout=10)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()
    return connect


def _is_empty(conn: sqlite3.Connection, table: str) -> bool:
    return conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] == 0


def _import_legacy_json(conn: sqlite3.Connection) -> None:
    """First run only: copy the desktop app's JSON settings into SQLite.
    Per-company passwords are not imported (one file password now);
    companies delivered by SFTP are."""
    from web.repositories import rules as rules_repo, settings as settings_repo

    if _is_empty(conn, "settlement_rules") and _is_empty(conn, "payment_tiers"):
        rules, tiers = load_rules()
        for rule in rules:
            rules_repo.insert_rule(conn, rule)
        for tier in tiers:
            rules_repo.insert_tier(conn, tier)

    if settings_repo.get_setting(conn, settings_repo.LOW_BALANCE_KEY) is None:
        settings_repo.set_setting(conn, settings_repo.LOW_BALANCE_KEY,
                                  str(load_filter_settings().low_balance_threshold))
    if settings_repo.get_setting(conn, settings_repo.SIF_CUTOFF_KEY) is None:
        settings_repo.set_setting(conn, settings_repo.SIF_CUTOFF_KEY,
                                  str(load_settlement_settings().sif_cutoff))

    passwords_path = ROOT_DIR / "data" / "passwords.json"
    if _is_empty(conn, "sftp_companies") and passwords_path.exists() and os.path.getsize(passwords_path) > 0:
        try:
            entries = json.loads(passwords_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            entries = []
        for entry in entries:
            if entry.get("delivery_method") == "sftp" and entry.get("company"):
                conn.execute("INSERT OR IGNORE INTO sftp_companies (company) VALUES (?)",
                             (str(entry["company"]).strip().upper(),))


def _migrate(conn: sqlite3.Connection) -> None:
    """Adds columns introduced after a database was created."""
    user_columns = {row["name"] for row in conn.execute("PRAGMA table_info(users)")}
    if "must_change_password" not in user_columns:
        conn.execute("ALTER TABLE users ADD COLUMN must_change_password INTEGER NOT NULL DEFAULT 0")


def init_db(connect: Connect, db_path: Path) -> None:
    is_new = not db_path.exists()
    with connect() as conn:
        conn.executescript(SCHEMA)
        _migrate(conn)
        conn.execute("PRAGMA journal_mode = WAL")
        _import_legacy_json(conn)
    if is_new:
        os.chmod(db_path, 0o600)
