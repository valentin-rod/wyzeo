import logging

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from telegram.ext import ApplicationBuilder, CommandHandler

from wyzeo.bot import (
    chart_command,
    check_command,
    help_command,
    list_command,
    start_command,
    track_command,
    untrack_command,
)
from wyzeo.config import load_settings
from wyzeo.db import Database
from wyzeo.provider import FastFlightsProvider, MockFlightProvider
from wyzeo.scheduler import RoutePoller


def build_application(env_file=None):
    settings = load_settings(env_file)
    db = Database(settings.db_path)

    fallback = (
        MockFlightProvider(base_price=450.0, currency="EUR")
        if settings.enable_mock_fallback
        else None
    )
    provider = FastFlightsProvider(timeout_seconds=25.0, fallback_provider=fallback)

    scheduler = AsyncIOScheduler(timezone="UTC")

    async def post_init(application):
        poller = application.bot_data["poller"]
        scheduler.add_job(
            poller.poll_all_routes,
            trigger="interval",
            seconds=settings.poll_interval_seconds,
            id="poll_all_routes",
            replace_existing=True,
            coalesce=True,
            max_instances=1,
        )
        scheduler.start()

    async def post_shutdown(application):
        if scheduler.running:
            scheduler.shutdown(wait=False)

    application = (
        ApplicationBuilder()
        .token(settings.telegram_bot_token)
        .post_init(post_init)
        .post_shutdown(post_shutdown)
        .build()
    )

    poller = RoutePoller(
        db=db,
        provider=provider,
        bot=application.bot,
        drop_threshold_pct=settings.price_drop_threshold_pct,
        cooldown_hours=settings.alert_cooldown_hours,
        min_new_drop_pct=settings.min_new_drop_pct,
    )

    application.bot_data["settings"] = settings
    application.bot_data["db"] = db
    application.bot_data["provider"] = provider
    application.bot_data["poller"] = poller
    application.bot_data["scheduler"] = scheduler

    application.add_handler(CommandHandler("start", start_command))
    application.add_handler(CommandHandler("help", help_command))
    application.add_handler(CommandHandler("track", track_command))
    application.add_handler(CommandHandler("list", list_command))
    application.add_handler(CommandHandler("check", check_command))
    application.add_handler(CommandHandler("chart", chart_command))
    application.add_handler(CommandHandler("untrack", untrack_command))

    return application


def main():
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    app = build_application()
    app.run_polling()


if __name__ == "__main__":
    main()