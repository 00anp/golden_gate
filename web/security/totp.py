"""Time-based one-time codes (Google Authenticator compatible, RFC 6238)."""
import hmac
import time

import pyotp
import segno

from web.config import APP_NAME

STEP_SECONDS: int = 30


def new_secret() -> str:
    return pyotp.random_base32()


def provisioning_uri(secret: str, username: str) -> str:
    return pyotp.TOTP(secret).provisioning_uri(name=username, issuer_name=APP_NAME)


def qr_svg(uri: str) -> str:
    """QR code for the authenticator app, as inline SVG markup."""
    return segno.make(uri, error="m").svg_inline(scale=5, dark="#1f2a37", light="#ffffff")


def matched_step(secret: str, code: str, now: float | None = None, window: int = 1) -> int | None:
    """Time step whose code equals `code` (allowing +-window steps of clock
    drift), or None. The step is stored so the same code can't be reused."""
    clean = "".join(ch for ch in code if ch.isdigit())
    if len(clean) != 6:
        return None
    totp = pyotp.TOTP(secret)
    current = int((now if now is not None else time.time()) // STEP_SECONDS)
    for step in range(current - window, current + window + 1):
        if hmac.compare_digest(totp.at(step * STEP_SECONDS), clean):
            return step
    return None
