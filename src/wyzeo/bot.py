from datetime import date
from telegram import InputFile

from wyzeo.analytics import compute_price_stats, render_price_chart
from wyzeo.models import TrackedRoute, utc_now

_HELP_TEXT = (
    "wyzeo Flight Price Tracker\n\n"
    "Commands:\n"
    "/track ORIGIN DEST DEPART [RETURN] [TARGET] [CURRENCY]\n"
    "  Examples:\n"
    "  /track MAD LHR 2027-03-15 2027-03-22 140 EUR\n"
    "  /track MAD BCN 2027-03-15 65\n"
    "/list - List your active tracked routes\n"
    "/check ROUTE_ID - Fetch latest price and show stats\n"
    "/chart ROUTE_ID - Send price history chart\n"
    "/untrack ROUTE_ID - Stop tracking a route\n"
    "/help - Show this message"
)


def _parse_track_args(args):
    if len(args) < 3:
        raise ValueError(
            "Usage: /track ORIGIN DEST DEPART [RETURN] [TARGET] [CURRENCY]\n"
            "Example: /track MAD LHR 2027-03-15 2027-03-22 140 EUR"
        )

    origin = args[0]
    destination = args[1]
    depart_date = date.fromisoformat(args[2])

    return_date = None
    target_price = None
    currency = "EUR"

    for token in args[3:]:
        if "-" in token and len(token) == 10:
            if return_date is not None:
                raise ValueError("Only one return date may be provided.")
            return_date = date.fromisoformat(token)
        elif token.isalpha() and len(token) == 3:
            currency = token.upper()
        else:
            if target_price is not None:
                raise ValueError(f"Unexpected argument '{token}'.")
            target_price = float(token)

    return origin, destination, depart_date, return_date, target_price, currency


def _parse_route_id(args):
    if len(args) != 1 or not args[0].isdigit():
        raise ValueError("Please provide a single numeric ROUTE_ID (e.g., /check 1).")
    return int(args[0])


async def start_command(update, context):
    if update.message is not None:
        await update.message.reply_text(_HELP_TEXT)


async def help_command(update, context):
    if update.message is not None:
        await update.message.reply_text(_HELP_TEXT)


async def track_command(update, context):
    if update.message is None or update.effective_chat is None:
        return

    db = context.application.bot_data["db"]
    poller = context.application.bot_data["poller"]

    try:
        origin, destination, depart_date, return_date, target_price, currency = _parse_track_args(
            context.args or []
        )
        route = TrackedRoute(
            id=None,
            chat_id=update.effective_chat.id,
            origin=origin,
            destination=destination,
            depart_date=depart_date,
            return_date=return_date,
            target_price=target_price,
            currency=currency,
            active=True,
            created_at=utc_now(),
        )
        saved = db.add_route(route)
    except ValueError as exc:
        await update.message.reply_text(f"Invalid route: {exc}")
        return

    obs = await poller.poll_route(saved)
    trip_desc = (
        f"{saved.depart_date.isoformat()} -> {saved.return_date.isoformat()}"
        if saved.return_date is not None
        else f"{saved.depart_date.isoformat()} (One-way)"
    )
    target_desc = f"{saved.target_price:.2f} {saved.currency}" if saved.target_price is not None else "None"
    price_desc = (
        f"{obs.price:.2f} {obs.currency} ({obs.airline}, {obs.stops} stop(s))"
        if obs is not None
        else "No offers available yet (will retry on next poll)"
    )

    await update.message.reply_text(
        f"Tracking Route #{saved.id}: {saved.origin} -> {saved.destination}\n"
        f"Dates: {trip_desc}\n"
        f"Target price: {target_desc}\n"
        f"Initial best price: {price_desc}"
    )


async def list_command(update, context):
    if update.message is None or update.effective_chat is None:
        return

    db = context.application.bot_data["db"]
    routes = db.list_routes(chat_id=update.effective_chat.id, active_only=True)
    if not routes:
        await update.message.reply_text("You have no active tracked routes. Use /track to add one.")
        return

    lines = ["Your active tracked routes:"]
    for route in routes:
        obs_list = db.get_observations(route.id)
        latest_str = f"{obs_list[-1].price:.2f} {obs_list[-1].currency}" if obs_list else "N/A"
        target_str = f"{route.target_price:.2f} {route.currency}" if route.target_price is not None else "None"
        ret_str = f" -> {route.return_date.isoformat()}" if route.return_date is not None else " (OW)"
        lines.append(
            f"#{route.id} | {route.origin}->{route.destination} ({route.depart_date.isoformat()}{ret_str}) "
            f"| Latest: {latest_str} | Target: {target_str}"
        )

    await update.message.reply_text("\n".join(lines))


async def check_command(update, context):
    if update.message is None or update.effective_chat is None:
        return

    db = context.application.bot_data["db"]
    poller = context.application.bot_data["poller"]

    try:
        route_id = _parse_route_id(context.args or [])
    except ValueError as exc:
        await update.message.reply_text(str(exc))
        return

    route = db.get_route(route_id)
    if route is None or not route.active or route.chat_id != update.effective_chat.id:
        await update.message.reply_text(f"Active route #{route_id} not found for this chat.")
        return

    await poller.poll_route(route)
    observations = db.get_observations(route.id)
    stats = compute_price_stats(observations)
    if stats is None:
        await update.message.reply_text(f"No observations recorded yet for route #{route.id}.")
        return

    await update.message.reply_text(
        f"Route #{route.id} ({route.origin} -> {route.destination})\n"
        f"Samples: {stats.count}\n"
        f"Latest: {stats.latest_price:.2f} {stats.currency}\n"
        f"Min: {stats.min_price:.2f} {stats.currency} | Max: {stats.max_price:.2f} {stats.currency}\n"
        f"Average: {stats.avg_price:.2f} {stats.currency} ({stats.drop_vs_avg_pct:+.1f}% vs avg)"
    )


async def chart_command(update, context):
    if update.message is None or update.effective_chat is None:
        return

    db = context.application.bot_data["db"]

    try:
        route_id = _parse_route_id(context.args or [])
    except ValueError as exc:
        await update.message.reply_text(str(exc))
        return

    route = db.get_route(route_id)
    if route is None or not route.active or route.chat_id != update.effective_chat.id:
        await update.message.reply_text(f"Active route #{route_id} not found for this chat.")
        return

    observations = db.get_observations(route.id)
    if not observations:
        await update.message.reply_text(f"No price history yet for route #{route.id}. Run /check {route.id} first.")
        return

    chart_buf = render_price_chart(route, observations)
    await update.message.reply_photo(
        photo=InputFile(chart_buf, filename=f"wyzeo_route_{route.id}.png"),
        caption=f"Price history for Route #{route.id}: {route.origin} -> {route.destination}",
    )


async def untrack_command(update, context):
    if update.message is None or update.effective_chat is None:
        return

    db = context.application.bot_data["db"]

    try:
        route_id = _parse_route_id(context.args or [])
    except ValueError as exc:
        await update.message.reply_text(str(exc))
        return

    removed = db.deactivate_route(route_id=route_id, chat_id=update.effective_chat.id)
    if removed:
        await update.message.reply_text(f"Stopped tracking route #{route_id}.")
    else:
        await update.message.reply_text(f"Active route #{route_id} not found for this chat.")