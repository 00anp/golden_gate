"""Command line tools.

    python -m web.cli create-admin <username>     # creates the admin account
    python -m web.cli reset-2fa <username>        # if someone loses their phone
    python -m web.cli backup <folder> [--keep N]  # copy of the database + keys
"""
import argparse
import getpass
import os
import shutil
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

from web.config import AppConfig

from web.config import ensure_data_dir, load_config
from web.db import init_db, make_connect
from web.repositories import users as users_repo
from web.services.auth import create_user


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="python -m web.cli")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("create-admin").add_argument("username")
    sub.add_parser("reset-2fa").add_argument("username")
    backup_parser = sub.add_parser("backup")
    backup_parser.add_argument("folder")
    backup_parser.add_argument("--keep", type=int, default=14, help="backups to keep (default 14)")
    args = parser.parse_args(argv)

    config = load_config()
    ensure_data_dir(config)
    connect = make_connect(config.db_path)
    init_db(connect, config.db_path)

    if args.command == "backup":
        target = backup(config, Path(args.folder), args.keep)
        print(f"Backup written to {target}")
        return 0

    with connect() as conn:
        if args.command == "create-admin":
            password = getpass.getpass("Admin password: ")
            if password != getpass.getpass("Repeat password: "):
                print("Passwords don't match.")
                return 1
            error = create_user(conn, args.username, password, "admin")
            print(error or f"Admin '{args.username}' created. Sign in and scan the QR code with Google Authenticator.")
            return 1 if error else 0
        user = users_repo.get_by_username(conn, args.username)
        if user is None:
            print("No such user.")
            return 1
        users_repo.reset_totp(conn, user.id)
        print(f"Two-step verification reset for '{user.username}'.")
        return 0


def backup(config: AppConfig, folder: Path, keep: int) -> Path:
    """Consistent copy of the database (SQLite backup API, safe while the app
    runs) plus the encryption and session keys. Old backups beyond `keep`
    are deleted. The folder holds secrets: it is created with mode 0700."""
    folder.mkdir(parents=True, exist_ok=True)
    os.chmod(folder, 0o700)
    target = folder / datetime.now().strftime("razo_%Y%m%d_%H%M%S")
    target.mkdir(mode=0o700)
    source = sqlite3.connect(config.db_path)
    dest = sqlite3.connect(target / "razo.db")
    with dest:
        source.backup(dest)
    source.close()
    dest.close()
    for key in (config.encryption_key_path, config.session_key_path):
        if key.exists():
            shutil.copy2(key, target / key.name)
    for path in target.iterdir():
        os.chmod(path, 0o600)
    old = sorted(p for p in folder.iterdir() if p.is_dir() and p.name.startswith("razo_"))
    for stale in old[:-keep] if keep > 0 else []:
        shutil.rmtree(stale)
    return target


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
