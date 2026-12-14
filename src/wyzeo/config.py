from dataclasses import dataclass
import os
from pathlib import Path
from dotenv import load_dotenv

@dataclass
class Settings:
    telegram_bot_token: str
    db_path: Path
    poll_interval_seconds: int
    alert_cooldown_hours: float
    price_drop_threshold_pct: float
    min_new_drop_pct: float
    enable_mock_fallback: bool


def load_settings(env_file=None):
    if env_file is not None:
        load_dotenv(env_file, override=True)
    else:
        load_dotenv(override=True)

    token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    if not token:
        raise ValueError("TELEGRAM_BOT_TOKEN is required in environment or .env")

    raw_db_path = os.getenv("SQLITE_DB_PATH", "data/wyzeo.db").strip()
    db_path = Path(raw_db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)

    raw_fallback = os.getenv("ENABLE_MOCK_FALLBACK", "false").strip().lower()
    enable_mock_fallback = raw_fallback in ("1", "true", "yes", "on")

    return Settings(
        telegram_bot_token=token,
        db_path=db_path,
        poll_interval_seconds=int(os.getenv("POLL_INTERVAL_SECONDS", "3600")),
        alert_cooldown_hours=float(os.getenv("ALERT_COOLDOWN_HOURS", "12.0")),
        price_drop_threshold_pct=float(os.getenv("PRICE_DROP_THRESHOLD_PCT", "10.0")),
        min_new_drop_pct=float(os.getenv("MIN_NEW_DROP_PCT", "2.0")),
        enable_mock_fallback=enable_mock_fallback,
    )