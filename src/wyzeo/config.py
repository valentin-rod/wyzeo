from dataclasses import dataclass
import os
from pathlib import Path
from dotenv import load_dotenv

@dataclass
class Settings:
    telegram_bot_token: str
    db_path: Path
    poll_interval_seconds: int = 3600
    alert_cooldown_hours: float = 12.0
    price_drop_threshold_pct: float = 10.0
    min_new_drop_pct: float = 2.0

def load_settings(env_file: str | Path | None = None) -> Settings:
    if env_file is not None:
        load_dotenv(env_file, override=True)
    else:
        load_dotenv(override=True)

    token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    if not token:
        raise ValueError("TELEGRAM_BOT_TOKEN must be initialized in .env")

    raw_db_path = os.getenv("SQLITE_DB_PATH", "data/wyzeo.db").strip()
    db_path = Path(raw_db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)

    return Settings(
        telegram_bot_token=token,
        db_path=db_path,
        poll_interval_seconds=int(os.getenv("POLL_INTERVAL_SECONDS", "3600")),
        alert_cooldown_hours=float(os.getenv("ALERT_COOLDOWN_HOURS", "12.0")),
        price_drop_threshold_pct=float(os.getenv("PRICE_DROP_THRESHOLD_PCT", "10.0")),
        min_new_drop_pct=float(os.getenv("MIN_NEW_DROP_PCT", "2.0")),
    )