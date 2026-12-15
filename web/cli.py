"""Command line tools.

    python -m web.cli create-admin <username>     # creates the admin account
    python -m web.cli reset-2fa <username>        # if someone loses their phone
"""
import argparse
import getpass
import sys

from web.config import ensure_data_dir, load_config
from web.db import init_db, make_connect
from web.repositories import users as users_repo
from web.services.auth import create_user


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="python -m web.cli")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("create-admin").add_argument("username")
    sub.add_parser("reset-2fa").add_argument("username")
    args = parser.parse_args(argv)

    config = load_config()
    ensure_data_dir(config)
    connect = make_connect(config.db_path)
    init_db(connect, config.db_path)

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


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
