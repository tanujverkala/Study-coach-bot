"""Unified entrypoint running Telegram polling, HTTP health check server, and Scheduler concurrently."""

import sys
import asyncio
import signal
import logging
from src.config import Config, logger
from src.web import start_web_server
from src.bot import create_bot_app
from src.scheduler import create_scheduler

# Root logger level
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("apscheduler").setLevel(logging.INFO)


async def main() -> None:
    """Initializes and runs all services concurrently on the asyncio event loop."""
    logger.info("==================================================")
    logger.info("Starting Study Coach Bot...")
    logger.info("==================================================")

    # 1. Validate Environment Variables
    missing_vars = Config.validate()
    if missing_vars:
        logger.warning(
            "⚠️ Missing environment variables: %s. Please ensure your .env file is configured properly.",
            ", ".join(missing_vars),
        )

    # 2. Start Web Server (Keep-alive health check for Render / UptimeRobot)
    web_runner = None
    try:
        web_runner = await start_web_server(host="0.0.0.0", port=Config.PORT)
    except Exception as e:
        logger.error("Failed to start keep-alive web server: %s", e)

    # If critical Telegram credentials are not present, keep web server alive for diagnostics
    if not Config.TELEGRAM_BOT_TOKEN:
        logger.error("TELEGRAM_BOT_TOKEN is missing. Bot cannot start. Running web server only.")
        while True:
            await asyncio.sleep(3600)

    # 3. Create Telegram Bot Application
    bot_app = create_bot_app()

    # 4. Create and Start Scheduler
    scheduler = create_scheduler(bot_app)
    scheduler.start()
    logger.info(
        "Nudge Scheduler started (Interval: %d min, Timezone: %s)",
        Config.NUDGE_INTERVAL_MINUTES,
        Config.USER_TIMEZONE_STR,
    )

    # 5. Initialize and Start Telegram Bot Long-Polling
    await bot_app.initialize()
    await bot_app.start()

    # Explicitly drop any existing webhook/polling session from a previous instance.
    # This is critical on Render (zero-downtime deploys) where the old instance may
    # still be polling when the new one starts — causing telegram.error.Conflict.
    try:
        await bot_app.bot.delete_webhook(drop_pending_updates=True)
        logger.info("Cleared any existing webhook/polling session from previous instance.")
    except Exception as e:
        logger.warning("Could not clear previous session (non-fatal): %s", e)

    if bot_app.updater:
        await bot_app.updater.start_polling(drop_pending_updates=True)
        logger.info("Telegram Bot long-polling started successfully.")
    else:
        logger.error("Telegram updater could not be initialized.")

    # 6. Setup Graceful Shutdown Event
    stop_event = asyncio.Event()
    loop = asyncio.get_running_loop()

    def _trigger_shutdown():
        logger.info("Received termination signal. Shutting down gracefully...")
        stop_event.set()

    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, _trigger_shutdown)
        except NotImplementedError:
            # Signal handlers not implemented on Windows for some loops
            pass

    try:
        # Keep running until stop event is triggered
        while not stop_event.is_set():
            await asyncio.sleep(1)
    except (asyncio.CancelledError, KeyboardInterrupt):
        logger.info("Shutdown requested.")
    finally:
        logger.info("Performing cleanup...")
        if scheduler.running:
            scheduler.shutdown(wait=False)
        if bot_app.updater and bot_app.updater.running:
            await bot_app.updater.stop()
        if bot_app.running:
            await bot_app.stop()
            await bot_app.shutdown()
        if web_runner:
            await web_runner.cleanup()
        logger.info("Study Coach Bot terminated cleanly.")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, SystemExit):
        sys.exit(0)
