"""Sign in (password + Google Authenticator) and sign out."""
import time

from fasthtml.common import A, Button, Div, Form, Input, Label, NotStr, P, RedirectResponse, Small

from web.context import AppContext
from web.repositories import users as users_repo
from web.repositories.users import User
from web.security.totp import provisioning_uri, qr_svg
from web.services import auth as auth_service
from web.ui.layout import auth_page

PENDING_SECONDS: int = 5 * 60
LOCKED_MESSAGE: str = "Too many failed attempts. Try again in 15 minutes."


def home_for(user: User) -> str:
    return "/admin/users" if user.role == "admin" else "/"


def _redirect(url: str) -> RedirectResponse:
    return RedirectResponse(url, status_code=303)


def _code_form(action: str, error: str = "") -> Form:
    return Form(
        P(error, cls="error") if error else None,
        Label("6-digit code from Google Authenticator",
              Input(name="code", inputmode="numeric", autocomplete="one-time-code", pattern="[0-9 ]{6,7}",
                    maxlength="7", required=True, autofocus=True)),
        Button("Verify", type="submit"),
        method="post", action=action)


def register(rt, ctx: AppContext) -> None:

    def pending_user(sess) -> User | None:
        uid, since = sess.get("pending_uid"), sess.get("pending_at", 0)
        if not uid or time.time() - since > PENDING_SECONDS:
            return None
        with ctx.connect() as conn:
            user = users_repo.get_by_id(conn, int(uid))
        return user if user and user.active else None

    def finish_login(sess, user: User) -> RedirectResponse:
        sess.clear()   # new session after login
        sess["uid"], sess["at"] = user.id, time.time()
        return _redirect(home_for(user))

    @rt("/login", methods=["get"])
    def login_form(error: str = ""):
        messages = {"invalid": "Invalid username or password.", "locked": LOCKED_MESSAGE,
                    "expired": "Your sign-in took too long. Please start again."}
        return auth_page(
            "Sign in",
            Form(P(messages.get(error, ""), cls="error") if error else None,
                 Label("Username", Input(name="username", autocomplete="username", required=True, autofocus=True)),
                 Label("Password", Input(type="password", name="password", autocomplete="current-password",
                                         required=True)),
                 Button("Sign in", type="submit"),
                 method="post", action="/login"))

    @rt("/login", methods=["post"])
    def login(username: str, password: str, sess):
        with ctx.connect() as conn:
            result = auth_service.check_password(conn, username, password)
        if result.status != "ok" or result.user is None:
            return _redirect(f"/login?error={result.status}")
        sess.clear()
        sess["pending_uid"], sess["pending_at"] = result.user.id, time.time()
        return _redirect("/login/2fa" if result.user.has_totp else "/login/setup-2fa")

    @rt("/login/2fa", methods=["get"])
    def totp_form(sess, error: str = ""):
        if pending_user(sess) is None:
            return _redirect("/login?error=expired")
        message = {"invalid": "Invalid or already used code.", "locked": LOCKED_MESSAGE}.get(error, "")
        return auth_page("Verify", P("Enter the code shown in your authenticator app."),
                         _code_form("/login/2fa", message), P(A("Back to sign in", href="/login")))

    @rt("/login/2fa", methods=["post"])
    def totp_verify(code: str, sess):
        user = pending_user(sess)
        if user is None or not user.has_totp:
            return _redirect("/login?error=expired")
        with ctx.connect() as conn:
            result = auth_service.check_totp(conn, ctx.cipher, user, code)
        if result.status != "ok":
            return _redirect(f"/login/2fa?error={result.status}")
        return finish_login(sess, user)

    @rt("/login/setup-2fa", methods=["get"])
    def totp_setup(sess, error: str = ""):
        user = pending_user(sess)
        if user is None or user.has_totp:
            return _redirect("/login?error=expired")
        with ctx.connect() as conn:
            secret = auth_service.pending_totp_secret(conn, ctx.cipher, user)
        return auth_page(
            "Set up two-step verification",
            P("Scan this QR code with Google Authenticator, then enter the 6-digit code it shows."),
            Div(NotStr(qr_svg(provisioning_uri(secret, user.username))), cls="qr"),
            P(Small("Can't scan? Enter this key manually: ", NotStr(f"<code>{secret}</code>"))),
            _code_form("/login/setup-2fa", "That code didn't match. Try again." if error else ""))

    @rt("/login/setup-2fa", methods=["post"])
    def totp_setup_confirm(code: str, sess):
        user = pending_user(sess)
        if user is None or user.has_totp:
            return _redirect("/login?error=expired")
        with ctx.connect() as conn:
            ok = auth_service.confirm_totp_setup(conn, ctx.cipher, user, code)
        return finish_login(sess, user) if ok else _redirect("/login/setup-2fa?error=1")

    @rt("/logout", methods=["get"])
    def logout(sess):
        sess.clear()
        return _redirect("/login")
