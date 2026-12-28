from datetime import datetime
from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings

_DEFAULT_MAPPING = Path(__file__).resolve().parents[2] / "mappings" / "fake_legacy.yaml"


class Settings(BaseSettings):
    # Companion database (read/write).
    database_url: str = ""
    # Legacy database: READ-ONLY login only. Never an admin login.
    legacy_db_url: str = ""
    mapping_path: str = str(_DEFAULT_MAPPING)
    source_key: str = "main"  # identity of the connected source (installation or branch)
    features_disabled: str = ""  # comma-separated module names switched off for this deployment
    legacy_timeout_ms: int = 5000
    reports_dir: str = str(Path(__file__).resolve().parents[2] / "reports")

    # Telegram (optional). Token and chat id come from the environment only.
    telegram_bot_token: str = ""
    telegram_chat_id: str = ""
    telegram_api_base: str = "https://api.telegram.org"
    # Language-model assistant (optional, off by default). The API key is read by the SDK from ANTHROPIC_API_KEY.
    ai_enabled: bool = False
    anthropic_model: str = "claude-opus-5-5"
    # Models that may answer when the first one declines, comma-separated. Empty = the provider's own default.
    anthropic_fallback_models: str = ""

    # Login. Keep true everywhere except local development and tests.
    auth_required: bool = True
    cookie_secure: bool = False  # set true when served over https (tunnel)
    session_hours: int = 12
    # Failed logins allowed per client address in 15 minutes, over all usernames; 0 = no limit.
    login_max_fails_per_address: int = 30
    trusted_proxy: str = ""  # host name of our own nginx; only then is its X-Real-IP header believed
    # Plan of this installation, set by hand: core | professional. Empty = everything on. See docs/RUNBOOK.md.
    product_plan: Literal["", "core", "professional"] = ""
    # AI allowance per person per day: the owner's own limits cannot go above these; 0 = no ceiling.
    ai_max_daily_questions: int = 0
    ai_max_daily_tokens: int = 0
    ai_max_monthly_tokens: int = 0  # for the whole pharmacy per month; 0 = no ceiling
    # Backups of the companion database. The count and hour are placeholders for the owner to set.
    backups_dir: str = str(Path(__file__).resolve().parents[2] / "backups")
    backup_keep_count: int = 14
    backup_hour: int = 3
    # Phase 7. Empty = off. Recipient is an age PUBLIC key (age1...); the private key never lives on this PC.
    backup_age_recipient: str = ""
    backup_copy_dir: str = ""  # second copy, e.g. a USB drive or network share
    # Assistant caps per user per day; 0 = no cap. Placeholders for the owner (editable in Settings).
    assistant_daily_questions: int = 30
    assistant_daily_tokens: int = 200000

    sync_enabled: bool = False
    sync_poll_seconds: int = 15  # fast polling during opening hours
    sync_night_seconds: int = 300  # slow polling outside opening hours
    sync_open_hour: int = 7
    sync_close_hour: int = 23
    sync_late_seconds: int = 120  # "late" warning threshold for the last good sync
    sync_batch_size: int = 500
    sync_reconcile_hour: int = 2
    reconcile_days: int = 7

    def is_open(self, moment: datetime) -> bool:
        return self.sync_open_hour <= moment.hour < self.sync_close_hour

    def late_after_seconds(self, moment: datetime) -> int:
        """How old the last good sync may be. Outside opening hours the source is read less often."""
        return self.sync_late_seconds if self.is_open(moment) else max(self.sync_late_seconds, 2 * self.sync_night_seconds)


settings = Settings()
