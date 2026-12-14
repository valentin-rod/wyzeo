from dataclasses import dataclass
import logging

from wyzeo.analytics import evaluate_alert
from wyzeo.models import utc_now

logger = logging.getLogger(__name__)


def _format_alert_message(route, offer, decision):
    trip_label = (
        f"{route.depart_date.isoformat()} -> {route.return_date.isoformat()}"
        if route.return_date is not None
        else f"{route.depart_date.isoformat()} (One-way)"
    )
    target_line = (
        f"Target: {route.target_price:.2f} {route.currency}\n"
        if route.target_price is not None
        else ""
    )
    return (
        f"Price Alert — Route #{route.id}\n"
        f"{route.origin} -> {route.destination} ({trip_label})\n"
        f"Current best: {offer.price:.2f} {offer.currency} ({offer.airline}, {offer.stops} stop(s))\n"
        f"{target_line}"
        f"Trigger: {decision.reason}"
    )


@dataclass
class RoutePoller:
    db: object
    provider: object
    bot: object
    drop_threshold_pct: float
    cooldown_hours: float
    min_new_drop_pct: float

    async def poll_route(self, route, cached_offers=None):
        now = utc_now()
        offers = cached_offers
        if offers is None:
            offers = await self.provider.search_offers(
                origin=route.origin,
                destination=route.destination,
                depart_date=route.depart_date,
                return_date=route.return_date,
                currency=route.currency,
                as_of=now,
            )

        if not offers:
            logger.warning("No offers found for route %s (%s)", route.id, route.route_key)
            return None

        best_offer = offers[0]
        observation = self.db.record_observation(route.id, best_offer)
        observations = self.db.get_observations(route.id)
        last_alert = self.db.get_last_alert(route.id)

        decision = evaluate_alert(
            route=route,
            observations=observations,
            last_alert=last_alert,
            now=now,
            drop_threshold_pct=self.drop_threshold_pct,
            cooldown_hours=self.cooldown_hours,
            min_new_drop_pct=self.min_new_drop_pct,
        )

        if decision.should_alert and self.bot is not None:
            message = _format_alert_message(route, best_offer, decision)
            try:
                await self.bot.send_message(chat_id=route.chat_id, text=message)
                self.db.log_alert(route.id, best_offer.price, now)
                logger.info("Sent alert for route %s to chat %s", route.id, route.chat_id)
            except Exception as exc:
                logger.error("Failed to send Telegram alert for route %s: %s", route.id, exc)

        return observation

    async def poll_all_routes(self):
        routes = self.db.list_routes(chat_id=None, active_only=True)
        if not routes:
            logger.info("No active routes to poll.")
            return 0

        offers_cache = {}
        polled_count = 0
        for route in routes:
            if route.route_key not in offers_cache:
                offers_cache[route.route_key] = await self.provider.search_offers(
                    origin=route.origin,
                    destination=route.destination,
                    depart_date=route.depart_date,
                    return_date=route.return_date,
                    currency=route.currency,
                    as_of=utc_now(),
                )
            obs = await self.poll_route(route, cached_offers=offers_cache[route.route_key])
            if obs is not None:
                polled_count += 1

        logger.info("Polling cycle finished: %s/%s routes updated.", polled_count, len(routes))
        return polled_count