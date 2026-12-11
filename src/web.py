"""Lightweight aiohttp web server for health checks and keep-alive pings."""

import logging
from datetime import datetime, timezone
from aiohttp import web
from src.config import Config

logger = logging.getLogger("StudyCoachBot.Web")


async def handle_root(request: web.Request) -> web.Response:
    """Root endpoint for status verification."""
    return web.json_response({
        "status": "online",
        "service": "Study Coach Telegram Bot",
        "timestamp": datetime.now(timezone.utc).isoformat(),
    })


async def handle_health(request: web.Request) -> web.Response:
    """Health check endpoint targeted by UptimeRobot."""
    tz = Config.get_timezone()
    now = datetime.now(tz)
    in_quiet = Config.is_in_quiet_hours(now)
    
    return web.json_response({
        "status": "healthy",
        "timestamp": now.isoformat(),
        "timezone": Config.USER_TIMEZONE_STR,
        "in_quiet_hours": in_quiet,
        "nudge_interval_minutes": Config.NUDGE_INTERVAL_MINUTES,
    }, status=200)


def create_web_app() -> web.Application:
    """Creates and configures the aiohttp Application."""
    app = web.Application()
    app.router.add_get("/", handle_root)
    app.router.add_get("/health", handle_health)
    return app


async def start_web_server(host: str = "0.0.0.0", port: int = 8080) -> web.AppRunner:
    """Starts the web server asynchronously."""
    app = create_web_app()
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, host, port)
    await site.start()
    logger.info("Keep-alive HTTP health check server running on http://%s:%d/health", host, port)
    return runner
