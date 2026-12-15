"""Passwords: one file password for every company, except SFTP companies."""
from urllib.parse import quote

from fasthtml.common import Div, Form, H3, Input, Label, P, RedirectResponse, Table, Tbody, Td, Th, Thead, Tr

from web.context import AppContext
from web.repositories import settings as settings_repo
from web.ui.components import button, icon_button, password_input
from web.ui.layout import app_page

MIN_FILE_PASSWORD: int = 8


def register(rt, ctx: AppContext) -> None:

    @rt("/passwords", methods=["get"])
    def passwords_page(msg: str = "", error: str = ""):
        with ctx.connect() as conn:
            has_password = settings_repo.get_file_password(conn, ctx.cipher) is not None
            companies = settings_repo.list_sftp_companies(conn)
        return app_page(
            "Passwords",
            P(msg, cls="ok") if msg else None,
            P(error, cls="error") if error else None,
            Div(
                H3("File Password"),
                P("Every file is protected with this password, except companies delivered by SFTP. "
                  "It is stored encrypted.", cls="muted"),
                P("Not set yet: files can't be processed until you set it.", cls="error") if not has_password
                else P("A password is set. Enter a new one to replace it.", cls="muted"),
                Form(Label("New file password", fr="file_password"),
                     password_input("password", input_id="file_password", required=True,
                                    minlength=str(MIN_FILE_PASSWORD)),
                     Label("Repeat password", fr="file_password2"),
                     password_input("confirm", input_id="file_password2", required=True),
                     button("Save", "save", primary=True, type="submit"),
                     method="post", action="/passwords/file", style="max-width:360px"),
                cls="block"),
            Div(
                H3("SFTP Companies"),
                P("Files for these companies (col A) are delivered by SFTP and are not password-protected.",
                  cls="muted"),
                Form(Input(name="company", placeholder="Company (e.g. NDR)", required=True,
                           style="margin:0;width:220px"),
                     button("Add Company", "plus", type="submit"),
                     method="post", action="/passwords/sftp", cls="inline-form"),
                Table(Thead(Tr(Th("Company"), Th("Delivery Method"), Th("Actions"))),
                      Tbody(*[Tr(Td(c), Td("SFTP (no password)"),
                                 Td(Form(Input(type="hidden", name="company", value=c),
                                         icon_button("trash", f"Remove {c}", danger=True, type="submit",
                                                     onclick="return confirm('Remove this company from SFTP?')"),
                                         method="post", action="/passwords/sftp/delete")))
                              for c in companies]) if companies else
                      Tbody(Tr(Td("No SFTP companies. All files get the password.", colspan="3", cls="muted"))),
                      cls="data", style="max-width:640px;margin-top:12px"),
                cls="block"),
            active="/passwords")

    @rt("/passwords/file", methods=["post"])
    def save_file_password(password: str, confirm: str):
        if password != confirm:
            return RedirectResponse("/passwords?error=" + quote("The passwords don't match."), status_code=303)
        if len(password) < MIN_FILE_PASSWORD:
            return RedirectResponse(
                "/passwords?error=" + quote(f"Use at least {MIN_FILE_PASSWORD} characters."), status_code=303)
        with ctx.connect() as conn:
            settings_repo.set_file_password(conn, ctx.cipher, password)
        return RedirectResponse("/passwords?msg=" + quote("File password saved."), status_code=303)

    @rt("/passwords/sftp", methods=["post"])
    def add_sftp(company: str):
        if company.strip():
            with ctx.connect() as conn:
                settings_repo.add_sftp_company(conn, company)
        return RedirectResponse("/passwords", status_code=303)

    @rt("/passwords/sftp/delete", methods=["post"])
    def remove_sftp(company: str):
        with ctx.connect() as conn:
            settings_repo.remove_sftp_company(conn, company)
        return RedirectResponse("/passwords", status_code=303)
