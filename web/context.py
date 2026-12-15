"""Dependencies shared by all routes (built once in app.py)."""
from dataclasses import dataclass

from cryptography.fernet import Fernet
from starlette.requests import Request

from web.config import AppConfig
from web.db import Connect
from web.repositories.users import User


@dataclass(frozen=True)
class AppContext:
    config: AppConfig
    connect: Connect
    cipher: Fernet


def current_user(req: Request) -> User:
    """The signed-in user, set by the auth check in app.py."""
    return req.scope["user"]
