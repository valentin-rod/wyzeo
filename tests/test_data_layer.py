"""
Testing that data layer works correctly
"""


from datetime import date, datetime, timezone
import pytest

from wyzeo.config import load_settings
from wyzeo.db import Database
from wyzeo.models import FlightOffer, TrackedRoute, utc_now


def test_load_settings_from_env_file(tmp_path, monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "secret-token-123")
    env_file = tmp_path / ".env"
    db_file = tmp_path / "nested" / "wyzeo.db"
    env_file.write_text(
        f"TELEGRAM_BOT_TOKEN=secret-token-123\n"
        f"SQLITE_DB_PATH={db_file}\n"
        f"POLL_INTERVAL_SECONDS=1800\n"
        f"ALERT_COOLDOWN_HOURS=6.5\n"
        f"PRICE_DROP_THRESHOLD_PCT=12.0\n"
        f"MIN_NEW_DROP_PCT=3.0\n",
        encoding="utf-8",
    )

    settings = load_settings(env_file)

    assert settings.telegram_bot_token == "secret-token-123"
    assert settings.db_path == db_file
    assert db_file.parent.exists()
    assert settings.poll_interval_seconds == 1800
    assert settings.alert_cooldown_hours == 6.5
    assert settings.price_drop_threshold_pct == 12.0
    assert settings.min_new_drop_pct == 3.0


def test_load_settings_missing_token_raises(tmp_path, monkeypatch):
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)
    env_file = tmp_path / ".env"
    env_file.write_text("TELEGRAM_BOT_TOKEN=\n", encoding="utf-8")

    with pytest.raises(ValueError, match="TELEGRAM_BOT_TOKEN"):
        load_settings(env_file)


def test_models_normalization_and_route_key():
    now = utc_now()
    rt_route = TrackedRoute(
        id=None,
        chat_id=1001,
        origin=" mad ",
        destination=" nyc ",
        depart_date=date(2027, 3, 15),
        return_date=date(2027, 3, 25),
        target_price=480.0,
        currency=" eur ",
        active=True,
        created_at=now,
    )

    assert rt_route.origin == "MAD"
    assert rt_route.destination == "NYC"
    assert rt_route.currency == "EUR"
    assert rt_route.trip_type == "RT"
    assert rt_route.route_key == "MAD-NYC:2027-03-15:2027-03-25:RT"

    ow_route = TrackedRoute(
        id=None,
        chat_id=1001,
        origin="bcn",
        destination="lhr",
        depart_date=date(2027, 4, 10),
        return_date=None,
        target_price=None,
        currency="usd",
        active=True,
        created_at=now,
    )

    assert ow_route.trip_type == "OW"
    assert ow_route.route_key == "BCN-LHR:2027-04-10:NONE:OW"


def test_models_validation_errors():
    now = utc_now()

    with pytest.raises(ValueError):
        # Same origin-destination airports
        TrackedRoute(None, 1, "MAD", "MAD", date(2027, 3, 1), None, None, "EUR", True, now)

    with pytest.raises(ValueError):
        # Departure is after return
        TrackedRoute(None, 1, "MAD", "NYC", date(2027, 3, 20), date(2027, 3, 10), None, "EUR", True, now)

    with pytest.raises(ValueError):
        # Length of IATA airport code is >3
        TrackedRoute(None, 1, "MADRID", "NYC", date(2027, 3, 1), None, None, "EUR", True, now)

    with pytest.raises(ValueError):
        #Negative target price
        TrackedRoute(None, 1, "MAD", "NYC", date(2027, 3, 1), None, -50.0, "EUR", True, now)

    with pytest.raises(ValueError):
        # Non-positive price
        FlightOffer(0.0, "EUR", "IB", 0, 120, "SIG", now)

    with pytest.raises(ValueError):
        # Stops cannot be negative
        FlightOffer(120.0, "EUR", "IB", -1, 120, "SIG", now)

    with pytest.raises(ValueError):
        # Flight duration must be positive
        FlightOffer(120.0, "EUR", "IB", 0, 0, "SIG", now)


def test_database_routes_observations_and_alerts(tmp_path):
    db = Database(tmp_path / "test_wyzeo.db")
    now = utc_now()

    route = db.add_route(
        TrackedRoute(
            id=None,
            chat_id=555,
            origin="MAD",
            destination="JFK",
            depart_date=date(2027, 5, 1),
            return_date=date(2027, 5, 10),
            target_price=450.0,
            currency="EUR",
            active=True,
            created_at=now,
        )
    )
    assert route.id is not None

    fetched = db.get_route(route.id)
    assert fetched is not None
    assert fetched.route_key == route.route_key
    assert fetched.target_price == 450.0

    t1 = datetime(2026, 12, 13, 10, 0, tzinfo=timezone.utc)
    t2 = datetime(2026, 12, 13, 14, 0, tzinfo=timezone.utc)

    db.record_observation(
        route.id,
        FlightOffer(510.0, "EUR", "IB", 0, 470, "MAD-JFK-IB-0-RT", t1),
    )
    db.record_observation(
        route.id,
        FlightOffer(435.0, "EUR", "IB", 0, 470, "MAD-JFK-IB-0-RT", t2),
    )

    observations = db.get_observations(route.id)
    assert len(observations) == 2
    assert [obs.price for obs in observations] == [510.0, 435.0]
    assert [obs.observed_at for obs in observations] == [t1, t2]

    assert db.get_last_alert(route.id) is None
    db.log_alert(route.id, 435.0, t2)
    last_alert = db.get_last_alert(route.id)
    assert last_alert is not None
    assert last_alert.triggered_price == 435.0
    assert last_alert.sent_at == t2

    assert len(db.list_routes(chat_id=555, active_only=True)) == 1
    assert db.deactivate_route(route.id, chat_id=555) is True
    assert db.deactivate_route(route.id, chat_id=555) is False
    assert len(db.list_routes(chat_id=555, active_only=True)) == 0
    assert len(db.list_routes(chat_id=555, active_only=False)) == 1