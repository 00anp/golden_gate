"""Admin area: the admin account can only manage users."""
from urllib.parse import quote

from fasthtml.common import Button, Div, Form, H3, Input, Label, P, RedirectResponse, Table, Tbody, Td, Th, Thead, Tr

from web.context import AppContext, current_user
from web.repositories import users as users_repo
from web.security.passwords import MIN_PASSWORD_LENGTH
from web.services import auth as auth_service
from web.ui.components import button, icon_button
from web.ui.layout import app_page

MESSAGES: dict[str, str] = {
    "created": "User created. Give them the temporary password; at first sign-in they set up Google Authenticator "
               "and choose their own password.",
    "password": "Temporary password set. The user must change it at next sign-in.",
    "2fa": "Two-step verification reset. The user will scan a new QR code at next sign-in.",
    "active": "User status updated.",
}


def register(rt, ctx: AppContext) -> None:

    @rt("/admin/users", methods=["get"])
    def users_page(req, msg: str = "", error: str = ""):
        me = current_user(req)
        with ctx.connect() as conn:
            users = users_repo.list_users(conn)
        rows = [Tr(
            Td(u.username), Td(u.role.title()), Td("Active" if u.active else "Disabled"),
            Td("Temporary" if u.must_change_password else "Set by user"),
            Td("Set up" if u.has_totp else "Pending"), Td(u.created_at[:16]),
            Td(Div(
                Form(Input(type="password", name="password", placeholder="New password", required=True,
                           minlength=str(MIN_PASSWORD_LENGTH), autocomplete="new-password",
                           style="margin:0;width:170px"),
                     icon_button("key", "Set new password", type="submit"),
                     method="post", action=f"/admin/users/{u.id}/password", cls="inline-form"),
                Form(icon_button("shield", "Reset two-step verification", type="submit",
                                 onclick="return confirm('Reset two-step verification for this user?')"),
                     method="post", action=f"/admin/users/{u.id}/2fa"),
                Form(icon_button("power", "Disable" if u.active else "Enable", danger=u.active, type="submit"),
                     method="post", action=f"/admin/users/{u.id}/active") if u.id != me.id else None,
                cls="inline-form")),
        ) for u in users]
        return app_page(
            "Users",
            P(MESSAGES.get(msg, ""), cls="ok") if msg else None,
            P(error, cls="error") if error else None,
            Table(Thead(Tr(Th("Username"), Th("Role"), Th("Status"), Th("Password"), Th("Authenticator"), Th("Created"),
                           Th("Actions"))), Tbody(*rows), cls="data"),
            H3("Create user", style="margin-top:24px"),
            Form(Div(Label("Username", Input(name="username", required=True, autocomplete="off")),
                     Label(f"Temporary password (min. {MIN_PASSWORD_LENGTH} characters)",
                           Input(type="password", name="password", required=True, autocomplete="new-password",
                                 minlength=str(MIN_PASSWORD_LENGTH))),
                     cls="form-grid"),
                 button("Create user", "plus", primary=True, type="submit"),
                 method="post", action="/admin/users", cls="card"),
            active="/admin/users", role="admin")

    @rt("/admin/users", methods=["post"])
    def create(username: str, password: str):
        with ctx.connect() as conn:
            error = auth_service.create_user(conn, username, password, "user", temporary=True)
        return RedirectResponse(f"/admin/users?error={quote(error)}" if error else "/admin/users?msg=created",
                                status_code=303)

    @rt("/admin/users/{user_id}/password", methods=["post"])
    def set_password(user_id: int, password: str):
        with ctx.connect() as conn:
            error = auth_service.reset_password(conn, user_id, password)
        return RedirectResponse(f"/admin/users?error={quote(error)}" if error else "/admin/users?msg=password",
                                status_code=303)

    @rt("/admin/users/{user_id}/2fa", methods=["post"])
    def reset_2fa(user_id: int):
        with ctx.connect() as conn:
            users_repo.reset_totp(conn, user_id)
        return RedirectResponse("/admin/users?msg=2fa", status_code=303)

    @rt("/admin/users/{user_id}/active", methods=["post"])
    def toggle_active(req, user_id: int):
        if user_id != current_user(req).id:
            with ctx.connect() as conn:
                user = users_repo.get_by_id(conn, user_id)
                if user:
                    users_repo.set_active(conn, user_id, not user.active)
        return RedirectResponse("/admin/users?msg=active", status_code=303)
