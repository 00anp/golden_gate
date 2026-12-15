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
