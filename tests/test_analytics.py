from datetime import date, datetime, timezone

from wyzeo.analytics import compute_price_stats, evaluate_alert, render_price_chart
from wyzeo.models import AlertRecord, PriceObservation, TrackedRoute


def test_stats_alert_cooldown_and_chart():
    t0 = datetime(2026, 12, 13, 0, 0, tzinfo=timezone.utc)
    t1 = datetime(2026, 12, 13, 2, 0, tzinfo=timezone.utc)
    t2 = datetime(2026, 12, 13, 4, 0, tzinfo=timezone.utc)

    route = TrackedRoute(
        id=1,
        chat_id=123,
        origin="MAD",
        destination="NYC",
        depart_date=date(2027, 5, 1),
        return_date=date(2027, 5, 10),
        target_price=450.0,
        currency="EUR",
        active=True,
        created_at=t0,
    )

    obs = [
        PriceObservation(1, 1, t0, 600.0, "EUR", "IB", 0, 460, "SIG"),
        PriceObservation(2, 1, t1, 590.0, "EUR", "IB", 0, 460, "SIG"),
        PriceObservation(3, 1, t2, 440.0, "EUR", "IB", 0, 460, "SIG"),
    ]

    stats = compute_price_stats(obs)
    assert stats is not None
    assert stats.min_price == 440.0
    assert stats.max_price == 600.0
    assert stats.latest_price == 440.0

    d1 = evaluate_alert(
        route=route,
        observations=obs,
        last_alert=None,
        now=t2,
        drop_threshold_pct=10.0,
        cooldown_hours=12.0,
        min_new_drop_pct=2.0,
    )
    assert d1.should_alert is True

    recent_alert = AlertRecord(id=1, route_id=1, triggered_price=440.0, sent_at=t2)
    obs_slightly_lower = obs + [PriceObservation(4, 1, t2, 438.0, "EUR", "IB", 0, 460, "SIG")]
    d2 = evaluate_alert(
        route=route,
        observations=obs_slightly_lower,
        last_alert=recent_alert,
        now=t2,
        drop_threshold_pct=10.0,
        cooldown_hours=12.0,
        min_new_drop_pct=2.0,
    )
    assert d2.should_alert is False
    assert d2.reason == "cooldown_and_no_meaningful_drop"

    buf = render_price_chart(route, obs)
    png_bytes = buf.getvalue()
    assert png_bytes.startswith(b"\x89PNG\r\n\x1a\n")