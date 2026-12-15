"""Typed configuration, read once from environment variables."""
import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

ROOT_DIR: Path = Path(__file__).resolve().parent.parent
APP_NAME: str = "Razo LLC"


@dataclass(frozen=True)
class AppConfig:
    data_dir: Path        # SQLite database and keys (never committed)
    host: str
    port: int
    max_upload_mb: int
    session_hours: int
    secure_cookies: bool  # True behind HTTPS (production): cookie only sent over HTTPS

    @property
    def db_path(self) -> Path:
        return self.data_dir / "razo.db"

    @property
    def encryption_key_path(self) -> Path:
        return self.data_dir / "encryption.key"

    @property
    def session_key_path(self) -> Path:
        return self.data_dir / "session.key"


def load_config(env: Mapping[str, str] = os.environ) -> AppConfig:
    return AppConfig(
        data_dir=Path(env.get("RAZO_DATA_DIR", str(ROOT_DIR / "instance"))).resolve(),
        host=env.get("HOST", "127.0.0.1"),
        port=int(env.get("PORT", "5001")),
        max_upload_mb=int(env.get("MAX_UPLOAD_MB", "50")),
        session_hours=int(env.get("SESSION_HOURS", "8")),
        secure_cookies=env.get("SECURE_COOKIES", "").strip().lower() in ("1", "true", "yes"),
    )


def ensure_data_dir(config: AppConfig) -> None:
    config.data_dir.mkdir(parents=True, exist_ok=True)
    os.chmod(config.data_dir, 0o700)
