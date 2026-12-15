"""Page shell: sidebar navigation like the desktop app, plus shared styles."""
from collections.abc import Sequence
from typing import Any

from fasthtml.common import A, Aside, Body, Div, H1, Main, Nav, NotStr, Script, Span, Style, Title

from web.config import APP_NAME
from web.ui.icons import icon

STYLE = Style("""
:root { --brand: #2f5d8a; --bg: #f6f8fb; --line: #dfe4ea; --danger: #c62828; }
html, body { background: var(--bg); }
body { margin: 0; }
.shell { display: flex; min-height: 100vh; }
.sidebar { width: 112px; border-right: 1px solid var(--line); padding: 10px 0; display: flex; flex-direction: column;
  align-items: center; gap: 6px; background: var(--bg); position: sticky; top: 0; height: 100vh; }
.sidebar .brand { font-weight: 700; font-size: .8rem; color: var(--brand); text-align: center; margin: 4px 0 12px; }
.sidebar a { display: flex; flex-direction: column; align-items: center; text-decoration: none; color: #2b2f36;
  font-size: .78rem; gap: 2px; padding: 4px 0; width: 100%; }
.sidebar a .pill { padding: 4px 18px; border-radius: 16px; display: flex; }
.sidebar a.active .pill { background: #d9e5f3; }
.sidebar .spacer { flex: 1; }
.content { flex: 1; padding: 22px 32px; min-width: 0; }
.content > h1 { font-size: 1.45rem; margin: 0 0 14px; padding-bottom: 14px; border-bottom: 1px solid var(--line); }
.content h3 { font-size: 1.1rem; margin: 8px 0 4px; }
.content form button.btn.primary[type=submit] { margin-top: 12px !important; }
.tabs { display: flex; gap: 26px; border-bottom: 1px solid var(--line); margin-bottom: 18px; }
.tabs a, .tabs span { padding: 8px 2px; text-decoration: none; color: #2b2f36; font-size: .95rem; }
.tabs .active { color: var(--brand); border-bottom: 3px solid var(--brand); }
.tabs span.disabled { color: #9aa3ad; }
button.btn, a.btn, form button.btn, [role=button].btn { display: inline-flex !important; width: auto !important;
  background: #eef2f7 !important; color: var(--brand) !important; border: 1px solid var(--line) !important;
  margin: 0 !important; padding: 6px 16px !important; border-radius: 18px !important; box-shadow: none !important;
  font-size: .9rem !important; line-height: 1.6 !important; }
button.btn.primary, a.btn.primary { background: var(--brand) !important; color: #fff !important;
  border-color: var(--brand) !important; }
button.icon-btn, a.icon-btn { background: none !important; border: none !important; box-shadow: none !important;
  padding: 4px !important; margin: 0 !important; width: auto !important; color: var(--brand) !important; }
button.icon-btn.danger { color: var(--danger) !important; }
button.icon-btn[disabled] { opacity: .35; }
.table-wrap { overflow-x: auto; }
td.desc { min-width: 220px; }
.btn { display: inline-flex; align-items: center; gap: 8px; padding: 6px 16px; border-radius: 18px; width: auto;
  border: 1px solid var(--line); background: #eef2f7; color: var(--brand); font-size: .9rem; margin: 0; cursor: pointer;
  text-decoration: none; line-height: 1.6; }
.btn.primary { background: var(--brand); color: #fff; border-color: var(--brand); }
.btn:hover { filter: brightness(.97); }
.icon-btn { background: none; border: none; padding: 4px; margin: 0; width: auto; color: var(--brand); cursor: pointer;
  display: inline-flex; }
.icon-btn.danger { color: var(--danger); }
table.data { background: #fff; border: 1px solid var(--line); border-radius: 6px; border-collapse: separate;
  border-spacing: 0; width: 100%; font-size: .88rem; }
table.data th { font-weight: 600; background: #fff; white-space: nowrap; }
table.data th, table.data td { padding: 8px 12px; border-bottom: 1px solid var(--line); }
table.data tr:last-child td { border-bottom: none; }
table.data td.num, table.data th.num { text-align: right; }
table.data td input[type=checkbox] { margin: 0; }
.toolbar { display: flex; align-items: center; gap: 12px; margin: 10px 0; flex-wrap: wrap; }
.toolbar .grow { flex: 1; }
.search { width: 300px; }
.search input { margin: 0 !important; }
.muted { color: #6b7480; font-style: italic; font-size: .88rem; }
.error { color: var(--danger); }
.ok { color: #2e7d32; }
input.narrow { width: 140px !important; text-align: right; margin: 0 !important; padding: 6px 10px !important;
  height: auto !important; }
.inline-form { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
.inline-form label { margin: 0; }
section.block { margin-bottom: 22px; padding-bottom: 14px; border-bottom: 1px solid var(--line); }
section.block h3 { font-size: 1rem; margin-bottom: 4px; }
.pager { display: inline-flex; align-items: center; gap: 8px; font-size: .85rem; color: #4d5560; }
.pager select { width: auto; margin: 0; padding: 4px 28px 4px 10px; font-size: .85rem; }
.card { background: #fff; border: 1px solid var(--line); border-radius: 8px; padding: 22px; max-width: 760px; }
.auth { max-width: 380px; margin: 9vh auto; }
.auth h1 { font-size: 1.4rem; text-align: center; color: var(--brand); }
.qr { display: flex; justify-content: center; margin: 12px 0; }
.check { color: var(--brand); text-align: center; }
.form-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(160px, 1fr)); gap: 0 16px; }
.switches label { display: block; margin-bottom: 6px; }
details.sum { margin: 8px 0; }
progress { max-width: 520px; }
""")

TOGGLE_PASSWORD_JS = Script("""
function togglePassword(id) {
  const el = document.getElementById(id);
  el.type = el.type === 'password' ? 'text' : 'password';
}
""")

NavItem = tuple[str, str, str]   # (href, label, icon name)

USER_NAV: tuple[NavItem, ...] = (
    ("/", "Process", "process"),
    ("/passwords", "Passwords", "lock"),
    ("/rules", "Business Rules", "rules"),
    ("/records", "Records", "records"),
    ("/account", "Account", "key"),
)
ADMIN_NAV: tuple[NavItem, ...] = (("/admin/users", "Users", "users"), ("/account", "Account", "key"))


def sidebar(items: Sequence[NavItem], active: str) -> Aside:
    links = [A(Span(icon(ico, 22), cls="pill"), Span(label), href=href, cls="active" if href == active else "")
             for href, label, ico in items]
    return Aside(Div(APP_NAME, cls="brand"), Nav(*links), Div(cls="spacer"),
                 A(Span(icon("logout", 20), cls="pill"), Span("Log out"), href="/logout"), cls="sidebar")


def app_page(title: str, *content: Any, active: str, role: str = "user") -> tuple:
    items = ADMIN_NAV if role == "admin" else USER_NAV
    return (Title(f"{title} · {APP_NAME}"), STYLE, TOGGLE_PASSWORD_JS,
            Div(sidebar(items, active), Main(H1(title), *content, cls="content"), cls="shell"))


def auth_page(title: str, *content: Any) -> tuple:
    return (Title(f"{title} · {APP_NAME}"), STYLE,
            Main(Div(H1(APP_NAME), *content, cls="card auth"), cls="container"))
