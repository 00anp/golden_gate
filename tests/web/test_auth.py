import time

import pyotp
import pytest

from web.repositories import users as users_repo
from web.security import throttle
from web.security.totp import STEP_SECONDS, matched_step
from web.services import auth


@pytest.fixture(autouse=True)
def clean_throttle():
    throttle._state.clear()
    yield
    throttle._state.clear()


def test_create_user_validates(connect):
    with connect() as conn:
        assert "at least" in auth.create_user(conn, "maria", "short")
        assert auth.create_user(conn, "maria", "LongEnough123") is None
        assert "exists" in auth.create_user(conn, "MARIA", "LongEnough123")
        assert "Username" in auth.create_user(conn, "a b", "LongEnough123")


def test_password_login_and_lockout(connect):
    with connect() as conn:
        auth.create_user(conn, "maria", "LongEnough123")
        assert auth.check_password(conn, "maria", "LongEnough123").status == "ok"
        assert auth.check_password(conn, "nobody", "LongEnough123").status == "invalid"
        for _ in range(throttle.MAX_FAILURES):
            auth.check_password(conn, "maria", "wrong")
        assert auth.check_password(conn, "maria", "LongEnough123").status == "locked"


def test_disabled_user_cannot_sign_in(connect):
    with connect() as conn:
        auth.create_user(conn, "maria", "LongEnough123")
        user = users_repo.get_by_username(conn, "maria")
        users_repo.set_active(conn, user.id, False)
        assert auth.check_password(conn, "maria", "LongEnough123").status == "invalid"


def test_totp_setup_then_codes_cannot_be_reused(connect, cipher):
    with connect() as conn:
        auth.create_user(conn, "maria", "LongEnough123")
        user = users_repo.get_by_username(conn, "maria")
        secret = auth.pending_totp_secret(conn, cipher, user)
        user = users_repo.get_by_id(conn, user.id)
        assert auth.pending_totp_secret(conn, cipher, user) == secret   # same QR until confirmed
        assert auth.confirm_totp_setup(conn, cipher, user, pyotp.TOTP(secret).now())
        user = users_repo.get_by_id(conn, user.id)
        assert user.has_totp and user.totp_pending_enc is None
        # The code used for setup can't be used again to sign in
        assert auth.check_totp(conn, cipher, user, pyotp.TOTP(secret).now()).status == "invalid"
        later = pyotp.TOTP(secret).at(time.time() + STEP_SECONDS)
        assert auth.check_totp(conn, cipher, users_repo.get_by_id(conn, user.id), later).status == "ok"
        assert auth.check_totp(conn, cipher, users_repo.get_by_id(conn, user.id), later).status == "invalid"


def test_matched_step_window():
    secret = pyotp.random_base32()
    now = 1_700_000_000
    code = pyotp.TOTP(secret).at(now)
    assert matched_step(secret, code, now) == now // STEP_SECONDS
    assert matched_step(secret, code, now + 10 * STEP_SECONDS) is None
    assert matched_step(secret, "12345", now) is None


def test_change_own_password(connect):
    with connect() as conn:
        auth.create_user(conn, "maria", "Temporary12345", temporary=True)
        user = users_repo.get_by_username(conn, "maria")
        assert user.must_change_password
        assert "current password" in auth.change_own_password(conn, user, "wrong", "NewPassword678", "NewPassword678")
        assert "match" in auth.change_own_password(conn, user, "Temporary12345", "NewPassword678", "Other")
        assert "different" in auth.change_own_password(conn, user, "Temporary12345", "Temporary12345",
                                                       "Temporary12345")
        assert "at least" in auth.change_own_password(conn, user, "Temporary12345", "short", "short")
        assert auth.change_own_password(conn, user, "Temporary12345", "NewPassword678", "NewPassword678") is None
        user = users_repo.get_by_id(conn, user.id)
        assert not user.must_change_password
        assert auth.check_password(conn, "maria", "NewPassword678").status == "ok"
        assert auth.check_password(conn, "maria", "Temporary12345").status == "invalid"


def test_admin_reset_makes_password_temporary(connect):
    with connect() as conn:
        auth.create_user(conn, "maria", "LongEnough123")
        user = users_repo.get_by_username(conn, "maria")
        assert auth.reset_password(conn, user.id, "Temporary12345") is None
        assert users_repo.get_by_id(conn, user.id).must_change_password


def test_old_database_gets_new_column(tmp_path):
    import sqlite3
    from web.db import init_db, make_connect
    db = tmp_path / "old.db"
    raw = sqlite3.connect(db)
    raw.execute("CREATE TABLE users (id INTEGER PRIMARY KEY, username TEXT NOT NULL UNIQUE COLLATE NOCASE,"
                " password_hash TEXT NOT NULL, role TEXT NOT NULL, totp_secret_enc TEXT, totp_pending_enc TEXT,"
                " totp_last_step INTEGER NOT NULL DEFAULT 0, active INTEGER NOT NULL DEFAULT 1,"
                " created_at TEXT NOT NULL DEFAULT (datetime('now')))")
    raw.execute("INSERT INTO users (username, password_hash, role) VALUES ('old', 'x', 'user')")
    raw.commit()
    raw.close()
    connect = make_connect(db)
    init_db(connect, db)
    with connect() as conn:
        assert users_repo.get_by_username(conn, "old").must_change_password is False
