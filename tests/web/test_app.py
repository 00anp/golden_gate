"""HTTP smoke test: login with authenticator, role separation, processing."""
import importlib
import io
import re
import time
import zipfile

import msoffcrypto
import openpyxl
import pyotp
import pytest
from starlette.testclient import TestClient

from tests.conftest import make_sheet


@pytest.fixture
def client_and_ctx(tmp_path, monkeypatch):
    monkeypatch.setenv("RAZO_DATA_DIR", str(tmp_path / "instance"))
    import web.app as web_app
    web_app = importlib.reload(web_app)
    with TestClient(web_app.app, base_url="http://localhost") as client:
        yield client, web_app.ctx


def _login(client, username, password, secret=None, offset=0):
    r = client.post("/login", data={"username": username, "password": password}, follow_redirects=True)
    if secret is None:
        secret = re.search(r"<code>([A-Z2-7]+)</code>", r.text).group(1)
        url = "/login/setup-2fa"
    else:
        url = "/login/2fa"
    code = pyotp.TOTP(secret).at(time.time() + offset * 30)
    r = client.post(url, data={"code": code}, follow_redirects=True)
    return r, secret


def test_full_flow(client_and_ctx):
    client, ctx = client_and_ctx
    from web.services.auth import create_user
    with ctx.connect() as conn:
        create_user(conn, "admin", "AdminPassword123", "admin")

    assert client.get("/", follow_redirects=False).headers["location"] == "/login"

    r, admin_secret = _login(client, "admin", "AdminPassword123")
    assert r.url.path == "/admin/users"
    assert client.get("/rules", follow_redirects=True).url.path == "/admin/users"   # admin only manages users
    client.post("/admin/users", data={"username": "maria", "password": "UserPassword456"})
    client.get("/logout")

    r, maria_secret = _login(client, "maria", "UserPassword456")
    assert r.url.path == "/account"                                   # temporary password must be changed
    assert client.get("/rules", follow_redirects=True).url.path == "/account"
    r = client.post("/account", data={"current": "UserPassword456", "new": "MariaOwnPass789",
                                      "confirm": "MariaOwnPass789"}, follow_redirects=True)
    assert "Your password was changed." in r.text
    assert client.get("/", follow_redirects=True).url.path == "/"
    assert client.get("/admin/users", follow_redirects=True).url.path == "/"

    client.post("/passwords/file", data={"password": "FileSecret99", "confirm": "FileSecret99"})
    client.post("/passwords/sftp", data={"company": "acme"})

    wb, _ = make_sheet([{"A": "NDR", "Q": "VIL1", "L": 25000, "Z": 0.5, "M": "ACT"},
                        {"A": "ACME", "Q": "OLU1", "L": 50, "Z": 0.4, "M": "ACT"},
                        {"A": "NDR", "Q": "OLU1", "L": 6000, "Z": 0.5, "M": "PDC"}])
    buf = io.BytesIO()
    wb.save(buf)
    r = client.post("/upload", files={"file": ("in.xlsx", buf.getvalue())}, follow_redirects=True)
    job_id = r.url.path.split("/")[2]
    client.post(f"/job/{job_id}/section/pdc_pcc/toggle", data={"row": 4})
    client.post(f"/job/{job_id}/analysis", data={}, follow_redirects=False)
    for _ in range(50):
        if "Download ZIP" in client.get(f"/job/{job_id}/progress").text:
            break
        time.sleep(0.1)
    z = zipfile.ZipFile(io.BytesIO(client.get(f"/job/{job_id}/download").content))
    files = {name.split("_TLC_")[0]: z.read(name) for name in z.namelist()}
    assert openpyxl.load_workbook(io.BytesIO(files["ACME"])).active.max_row == 2    # SFTP: no password
    office = msoffcrypto.OfficeFile(io.BytesIO(files["NDR"]))
    office.load_key(password="FileSecret99")
    out = io.BytesIO()
    office.decrypt(out)
    assert openpyxl.load_workbook(out).active.max_row == 2   # PDC row removed
    assert "in.xlsx" in client.get("/records").text

    client.get("/logout")
    r = client.post("/login", data={"username": "maria", "password": "UserPassword456"}, follow_redirects=True)
    assert "Invalid username or password" in r.text                     # old temporary password is gone
    r, _ = _login(client, "maria", "MariaOwnPass789", maria_secret, offset=1)
    assert r.url.path == "/"
