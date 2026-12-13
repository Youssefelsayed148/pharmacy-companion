from pathlib import Path

from pydantic_settings import BaseSettings

_DEFAULT_MAPPING = Path(__file__).resolve().parents[2] / "mappings" / "fake_legacy.yaml"


class Settings(BaseSettings):
    # Companion database (read/write).
    database_url: str = ""
    # Legacy database: READ-ONLY login only. Never an admin login.
    legacy_db_url: str = ""
    mapping_path: str = str(_DEFAULT_MAPPING)
    legacy_timeout_ms: int = 5000
    reports_dir: str = str(Path(__file__).resolve().parents[2] / "reports")

    # Telegram (optional). Token and chat id come from the environment only.
    telegram_bot_token: str = ""
    telegram_chat_id: str = ""
    telegram_api_base: str = "https://api.telegram.org"
    # Language-model assistant (optional, off by default). The API key is read by the SDK from ANTHROPIC_API_KEY.
    ai_enabled: bool = False
    anthropic_model: str = "claude-opus-5-5"

    sync_enabled: bool = False
    sync_poll_seconds: int = 15  # fast polling during opening hours
    sync_night_seconds: int = 300  # slow polling outside opening hours
    sync_open_hour: int = 7
    sync_close_hour: int = 23
    sync_late_seconds: int = 120  # "late" warning threshold for the last good sync
    sync_batch_size: int = 500
    sync_reconcile_hour: int = 2
    reconcile_days: int = 7


settings = Settings()
