from dataclasses import dataclass
from datetime import timedelta, timezone
import io
from statistics import fmean

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt


@dataclass
class PriceStats:
    count: int
    latest_price: float
    min_price: float
    max_price: float
    avg_price: float
    drop_vs_avg_pct: float
    currency: str


@dataclass
class AlertDecision:
    should_alert: bool
    reason: str
    drop_pct: float


def compute_price_stats(observations):
    if not observations:
        return None

    prices = [obs.price for obs in observations]
    latest = prices[-1]
    avg = fmean(prices)
    drop_vs_avg_pct = ((avg - latest) / avg * 100.0) if avg > 0 else 0.0

    return PriceStats(
        count=len(prices),
        latest_price=round(latest, 2),
        min_price=round(min(prices), 2),
        max_price=round(max(prices), 2),
        avg_price=round(avg, 2),
        drop_vs_avg_pct=round(drop_vs_avg_pct, 2),
        currency=observations[-1].currency,
    )


def evaluate_alert(
    route,
    observations,
    last_alert,
    now,
    drop_threshold_pct,
    cooldown_hours,
    min_new_drop_pct,
):
    if not observations:
        return AlertDecision(should_alert=False, reason="no_observations", drop_pct=0.0)

    latest_price = observations[-1].price
    historical = observations[:-1]
    baseline_prices = [obs.price for obs in historical] if historical else [latest_price]
    baseline_avg = fmean(baseline_prices)
    drop_pct = ((baseline_avg - latest_price) / baseline_avg * 100.0) if baseline_avg > 0 else 0.0

    target_hit = route.target_price is not None and latest_price <= route.target_price
    drop_hit = len(historical) >= 2 and drop_pct >= drop_threshold_pct

    if not (target_hit or drop_hit):
        return AlertDecision(
            should_alert=False,
            reason="threshold_not_met",
            drop_pct=round(drop_pct, 2),
        )

    if last_alert is not None:
        now_utc = now.astimezone(timezone.utc) if now.tzinfo else now.replace(tzinfo=timezone.utc)
        last_utc = (
            last_alert.sent_at.astimezone(timezone.utc)
            if last_alert.sent_at.tzinfo
            else last_alert.sent_at.replace(tzinfo=timezone.utc)
        )
        elapsed = now_utc - last_utc
        in_cooldown = elapsed < timedelta(hours=cooldown_hours)
        required_cheaper_price = last_alert.triggered_price * (1.0 - min_new_drop_pct / 100.0)
        not_cheaper_enough = latest_price > required_cheaper_price

        if in_cooldown and not_cheaper_enough:
            return AlertDecision(
                should_alert=False,
                reason="cooldown_and_no_meaningful_drop",
                drop_pct=round(drop_pct, 2),
            )

    if target_hit and drop_hit:
        reason = f"target_and_drop ({latest_price:.2f} <= {route.target_price:.2f}, -{drop_pct:.1f}% vs avg)"
    elif target_hit:
        reason = f"target_price_reached ({latest_price:.2f} <= {route.target_price:.2f})"
    else:
        reason = f"price_drop_vs_avg (-{drop_pct:.1f}% vs {baseline_avg:.2f})"

    return AlertDecision(
        should_alert=True,
        reason=reason,
        drop_pct=round(drop_pct, 2),
    )


def render_price_chart(route, observations):
    timestamps = [obs.observed_at for obs in observations]
    prices = [obs.price for obs in observations]
    currency = observations[-1].currency if observations else route.currency

    fig, ax = plt.subplots(figsize=(8, 4.2), dpi=150)
    ax.plot(timestamps, prices, marker="o", linewidth=2, label="Observed price")

    if route.target_price is not None:
        ax.axhline(
            route.target_price,
            linestyle="--",
            linewidth=1.5,
            label=f"Target ({route.target_price:.2f} {currency})",
        )

    title_ret = f" -> {route.return_date.isoformat()}" if route.return_date is not None else " (One-way)"
    ax.set_title(f"{route.origin} -> {route.destination} ({route.depart_date.isoformat()}{title_ret})")
    ax.set_ylabel(f"Price ({currency})")
    ax.set_xlabel("Observation time (UTC)")
    ax.grid(True, linestyle=":", alpha=0.6)
    ax.legend()
    fig.autofmt_xdate()
    fig.tight_layout()

    buf = io.BytesIO()
    fig.savefig(buf, format="png")
    plt.close(fig)
    buf.seek(0)
    return buf