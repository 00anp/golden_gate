# Razo LLC web app (FastHTML)

Processes the collections export: review flagged rows, apply the business
rules, split per company, protect the files and download them as one ZIP.

## Layers

| Folder | What it holds |
| --- | --- |
| `core/` | Business logic. Pure, typed functions (`core/settlement.py`, `rules_engine.py`, `filter_engine.py`, `splitter.py`). No web, no database. |
| `web/services/` | Use cases: sign-in and 2FA, processing jobs, review pagination, form parsing. |
| `web/repositories/`, `web/db.py` | SQLite storage (users, rules, tiers, settings, SFTP companies, history). |
| `web/security/` | Argon2 password hashing, Fernet encryption, Google Authenticator codes, login lockout. |
| `web/routes/` | HTTP endpoints. |
| `web/ui/` | Layout, icons and small components. |

## First run

```bash
pip install -r requirements.txt
python -m web.cli create-admin admin      # asks for the admin password (min. 12 characters)
python -m web.app                         # open http://127.0.0.1:5001
```

1. Sign in as the admin and scan the QR code with Google Authenticator.
   The admin account only sees the **Users** page: create the users there.
2. Each user signs in with the temporary password, scans their own QR code and
   must choose their own password. Users can change it any time on **Account**.
3. A user sets the file password on **Passwords** (and the SFTP companies)
   before processing the first file.

Lost phone: `python -m web.cli reset-2fa <username>`, or the admin resets it
from the Users page.

## Data and secrets

Everything is stored in `instance/` (git-ignored, or `RAZO_DATA_DIR`):

* `razo.db`: SQLite database. On first run it imports rules, tiers, the low
  balance threshold, the SIF cutoff and the SFTP companies from `data/*.json`.
* `encryption.key`: encrypts the file password and authenticator keys.
  **Back it up together with `razo.db`**; without it they can't be read.
* `session.key`: signs the login cookie.

## Settings

`HOST` (default `127.0.0.1`), `PORT` (5001), `MAX_UPLOAD_MB` (50),
`SESSION_HOURS` (8), `RAZO_DATA_DIR`, `SECURE_COOKIES` (true behind HTTPS).

Production deploy (DigitalOcean + Docker + HTTPS): see [DEPLOY.md](../DEPLOY.md). To open it from other computers on the
local network use `HOST=0.0.0.0`; every user still needs password + code.

## Tests

```bash
pip install -r requirements-dev.txt
python -m pytest
```
