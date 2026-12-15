"""Razo LLC web app (FastHTML) — composition root.

Layers:
  core/          business logic (pure functions, no web, no database)
  web/services/  use cases (login, processing jobs, form parsing)
  web/repositories/ + web/db.py   SQLite storage
  web/security/  hashing, encryption, authenticator codes, lockout
  web/routes/    HTTP endpoints;  web/ui/  page building blocks

Run from the repo root:   python -m web.app
"""
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from fasthtml.common import Beforeware, Link, Meta, RedirectResponse, Script, fast_app  # noqa: E402
from starlette.middleware import Middleware  # noqa: E402
from starlette.middleware.base import BaseHTTPMiddleware  # noqa: E402
from starlette.requests import Request  # noqa: E402

from web.config import APP_NAME, ensure_data_dir, load_config  # noqa: E402
from web.context import AppContext  # noqa: E402
from web.db import init_db, make_connect  # noqa: E402
from web.repositories import users as users_repo  # noqa: E402
from web.routes import account, admin, auth, passwords, process, records, rules  # noqa: E402
from web.security.crypto import load_or_create_key, make_cipher  # noqa: E402

PUBLIC_PATHS: tuple[str, ...] = (r"/login", r"/login/2fa", r"/login/setup-2fa", r"/favicon\.ico",
                                 r"/[\w.-]+\.(js|css)")

config = load_config()
ensure_data_dir(config)
connect = make_connect(config.db_path)
init_db(connect, config.db_path)
ctx = AppContext(config=config, connect=connect,
                 cipher=make_cipher(load_or_create_key(config.encryption_key_path)))


def require_login(req: Request, sess) -> RedirectResponse | None:
    """Runs before every non-public route: signed-in user, session age, role."""
    uid, since = sess.get("uid"), sess.get("at", 0)
    if not uid or time.time() - since > config.session_hours * 3600:
        sess.clear()
        return RedirectResponse("/login", status_code=303)
    with connect() as conn:
        user = users_repo.get_by_id(conn, int(uid))
    if user is None or not user.active:
        sess.clear()
        return RedirectResponse("/login", status_code=303)
    req.scope["user"] = user
    path = req.url.path
    if path in ("/logout", "/account"):
        return None
    if user.must_change_password:   # temporary password from the admin
        return RedirectResponse("/account", status_code=303)
    if user.role == "admin" and not path.startswith("/admin"):
        return RedirectResponse("/admin/users", status_code=303)
    if user.role != "admin" and path.startswith("/admin"):
        return RedirectResponse("/", status_code=303)
    return None


class SecurityHeaders(BaseHTTPMiddleware):
    async def dispatch(self, request, call_next):
        response = await call_next(request)
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("Referrer-Policy", "same-origin")
        response.headers.setdefault("Content-Security-Policy",
                                    "default-src 'self'; script-src 'self' 'unsafe-inline'; "
                                    "style-src 'self' 'unsafe-inline'; img-src 'self' data:; frame-ancestors 'none'")
        if request.url.path.startswith(("/login", "/account", "/admin", "/passwords")):
            response.headers.setdefault("Cache-Control", "no-store")
        return response


def _session_key() -> str:
    path = config.session_key_path
    if not path.exists():
        return load_or_create_key(path).decode()
    return path.read_text().strip()


app, rt = fast_app(
    before=Beforeware(require_login, skip=list(PUBLIC_PATHS)),
    # Everything is served from web/static: works offline, no third-party CDN.
    default_hdrs=False,
    hdrs=(Meta(charset="utf-8"), Meta(name="viewport", content="width=device-width, initial-scale=1"),
          Link(rel="stylesheet", href="/pico.min.css"), Script(src="/htmx.min.js")),
    static_path=os.path.join(os.path.dirname(os.path.abspath(__file__)), "static"),
    secret_key=_session_key(),
    max_age=config.session_hours * 3600,
    same_site="strict",
    sess_https_only=config.secure_cookies,
    session_cookie="razo_session",
    title=APP_NAME,
    middleware=(Middleware(SecurityHeaders),),
)

for module in (auth, account, admin, process, rules, passwords, records):
    module.register(rt, ctx)


if __name__ == "__main__":
    import uvicorn
    # One process: jobs and login lockouts are kept in memory.
    uvicorn.run("web.app:app", host=config.host, port=config.port, reload=False, workers=1,
                proxy_headers=True, forwarded_allow_ips=os.environ.get("FORWARDED_ALLOW_IPS", "127.0.0.1"))
