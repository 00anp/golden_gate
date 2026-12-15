import pytest

from web.db import init_db, make_connect
from web.security.crypto import make_cipher
from cryptography.fernet import Fernet


@pytest.fixture
def connect(tmp_path):
    db_path = tmp_path / "test.db"
    conn_factory = make_connect(db_path)
    init_db(conn_factory, db_path)
    return conn_factory


@pytest.fixture
def cipher():
    return make_cipher(Fernet.generate_key())
