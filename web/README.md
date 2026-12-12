# Golden Gate web app (FastHTML)

Web version of the desktop app. It reuses `core/` (business rules, filters,
split and password protection) and `ui/services/` (rules, passwords, history),
and reads/writes the same `data/` folder as the desktop app.

## Run

```bash
pip install -r requirements.txt
python -m web.app            # open http://127.0.0.1:5001
```

Only this computer can open it by default. To use it from other computers on
the local network, set a login password:

```bash
APP_PASSWORD='choose-a-password' HOST=0.0.0.0 python -m web.app
```

The app refuses to listen on the network without `APP_PASSWORD`.
Other settings: `PORT` (default 5001), `MAX_UPLOAD_MB` (default 50).

## Flow

1. **File**: upload the `.xlsx` export.
2. **Review**: tick PDC/PCC, recent PRM/PPA and low-balance rows to remove.
3. **Analysis**: see prefixes (col Q) without a rule, exclude prefixes or add rules.
4. **Process**: rules are applied, the sheet is split per company and protected;
   download everything as one ZIP.

Uploaded files live in a private temp folder and are deleted after the ZIP is
downloaded or after 1 hour. Nothing is written inside the repo except the
same `data/*.json` files the desktop app uses (`data/passwords.json` is
git-ignored). htmx and Pico CSS are served from `web/static`, so no CDN is used.
