"""Account: every signed-in user can change their own password."""
from urllib.parse import quote

from fasthtml.common import Form, Label, P, RedirectResponse

from web.context import AppContext, current_user
from web.security.passwords import MIN_PASSWORD_LENGTH
from web.services import auth as auth_service
from web.ui.components import button, password_input
from web.ui.layout import app_page


def register(rt, ctx: AppContext) -> None:

    @rt("/account", methods=["get"])
    def account(req, msg: str = "", error: str = ""):
        user = current_user(req)
        return app_page(
            "Account",
            P(f"Signed in as {user.username}.", cls="muted"),
            P("You are using a temporary password. Choose your own password to continue.", cls="error")
            if user.must_change_password else None,
            P(msg, cls="ok") if msg else None,
            P(error, cls="error") if error else None,
            Form(Label("Current password", fr="current"),
                 password_input("current", input_id="current", required=True, autocomplete="current-password"),
                 Label(f"New password (min. {MIN_PASSWORD_LENGTH} characters)", fr="new"),
                 password_input("new", input_id="new", required=True, minlength=str(MIN_PASSWORD_LENGTH)),
                 Label("Repeat new password", fr="confirm"),
                 password_input("confirm", input_id="confirm", required=True),
                 button("Change password", "save", primary=True, type="submit"),
                 method="post", action="/account", cls="card", style="max-width:420px"),
            active="/account", role=user.role)

    @rt("/account", methods=["post"])
    def change_password(req, current: str, new: str, confirm: str):
        user = current_user(req)
        with ctx.connect() as conn:
            error = auth_service.change_own_password(conn, user, current, new, confirm)
        if error:
            return RedirectResponse("/account?error=" + quote(error), status_code=303)
        return RedirectResponse("/account?msg=" + quote("Your password was changed."), status_code=303)
