"""Golden Gate web app (FastHTML).

Reuses the business logic in core/ and the JSON-backed services in
ui/services/ (same data/ folder as the desktop app).

Run from the repo root:
    python -m web.app                      # http://127.0.0.1:5001
    APP_PASSWORD=... HOST=0.0.0.0 python -m web.app   # share on the local network
"""
import hmac
import os
import sys

# Allow `python web/app.py` as well as `python -m web.app`.
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from fasthtml.common import *  # noqa: E402,F403

from web.layout import page  # noqa: E402

APP_PASSWORD = os.environ.get("APP_PASSWORD", "")
HOST = os.environ.get("HOST", "127.0.0.1")
PORT = int(os.environ.get("PORT", "5001"))
MAX_UPLOAD_MB = int(os.environ.get("MAX_UPLOAD_MB", "50"))

if HOST not in ("127.0.0.1", "localhost") and not APP_PASSWORD:
    raise SystemExit("Refusing to listen on the network without APP_PASSWORD. "
                     "Set APP_PASSWORD or use HOST=127.0.0.1.")


def auth_before(req, sess):
    if not APP_PASSWORD:
        return
    if not sess.get("auth"):
        return RedirectResponse("/login", status_code=303)


app, rt = fast_app(
    before=Beforeware(auth_before, skip=[r"/login", r"/favicon\.ico", r"/[\w.-]+\.(js|css)"]),
    # Everything is served locally (web/static) so the app works offline
    # and no third-party CDN sees the pages.
    default_hdrs=False,
    hdrs=(Meta(charset="utf-8"), Meta(name="viewport", content="width=device-width, initial-scale=1"),
          Link(rel="stylesheet", href="/pico.min.css"), Script(src="/htmx.min.js")),
    static_path=os.path.join(os.path.dirname(os.path.abspath(__file__)), "static"),
    key_fname=os.path.join(ROOT, ".sesskey"),
    title="Golden Gate",
)


@rt("/login")
def get(error: str = ""):
    if not APP_PASSWORD:
        return RedirectResponse("/", status_code=303)
    return page(
        "Sign in",
        Form(
            P("Wrong password.", cls="error") if error else None,
            Input(type="password", name="password", placeholder="Password", autofocus=True, required=True),
            Button("Sign in", type="submit"),
            method="post", action="/login",
        ),
        nav=False,
    )


@rt("/login")
def post(password: str, sess):
    if APP_PASSWORD and hmac.compare_digest(password.encode(), APP_PASSWORD.encode()):
        sess["auth"] = True
        return RedirectResponse("/", status_code=303)
    return RedirectResponse("/login?error=1", status_code=303)


@rt("/logout")
def get(sess):
    sess.clear()
    return RedirectResponse("/login" if APP_PASSWORD else "/", status_code=303)


from web import routes_process, routes_settings  # noqa: E402

routes_process.register(rt, max_upload_mb=MAX_UPLOAD_MB)
routes_settings.register(rt)


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("web.app:app", host=HOST, port=PORT, reload=False)
