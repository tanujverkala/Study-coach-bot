"""Configuration and environment management for Study Coach Bot."""

import os
import logging
from datetime import datetime, time
from typing import Optional
from dotenv import load_dotenv
import pytz

# Configure basic logging
logging.basicConfig(
    format="%(asctime)s - [%(levelname)s] - %(name)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger("StudyCoachBot")

# Load variables from .env if present
load_dotenv()


def _parse_time(time_str: str, default: time) -> time:
    """Parses HH:MM string to datetime.time."""
    if not time_str:
        return default
    try:
        parts = [int(p.strip()) for p in time_str.split(":")]
        return time(hour=parts[0], minute=parts[1])
    except Exception as e:
        logger.warning("Failed to parse time '%s' (%s), using default %s", time_str, e, default)
        return default


class Config:
    """Application configuration loaded from environment variables."""

    # Telegram
    TELEGRAM_BOT_TOKEN: str = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    TELEGRAM_CHAT_ID: Optional[int] = (
        int(os.getenv("TELEGRAM_CHAT_ID").strip())
        if os.getenv("TELEGRAM_CHAT_ID") and os.getenv("TELEGRAM_CHAT_ID").strip().lstrip("-").isdigit()
        else None
    )

    # Supabase
    SUPABASE_URL: str = os.getenv("SUPABASE_URL", "").strip()
    SUPABASE_SERVICE_ROLE_KEY: str = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "").strip()

    # Gemini
    GEMINI_API_KEY: str = os.getenv("GEMINI_API_KEY", "").strip()
    GEMINI_MODEL: str = os.getenv("GEMINI_MODEL", "gemini-3.1-flash-lite").strip()

    # Reminder alert scheduler interval (minutes)
    REMINDER_CHECK_INTERVAL_MINUTES: int = int(os.getenv("REMINDER_CHECK_INTERVAL_MINUTES", "2"))

    # Nudge & Memory settings
    USER_NAME: str = os.getenv("USER_NAME", "Friend").strip() or "Friend"
    NUDGE_INTERVAL_MINUTES: int = int(os.getenv("NUDGE_INTERVAL_MINUTES", "75"))
    MEMORY_WINDOW: int = int(os.getenv("MEMORY_WINDOW", "20"))
    RESET_NUDGE_ON_ACTIVITY: bool = os.getenv("RESET_NUDGE_ON_ACTIVITY", "true").lower() in ("1", "true", "yes")

    # Timezone & Quiet Hours
    USER_TIMEZONE_STR: str = os.getenv("USER_TIMEZONE", "Asia/Kolkata").strip()
    QUIET_HOURS_START_STR: str = os.getenv("QUIET_HOURS_START", "23:00").strip()
    QUIET_HOURS_END_STR: str = os.getenv("QUIET_HOURS_END", "07:30").strip()

    # Daily Briefing settings (Morning Kickoff & Nightly Wrap-up)
    ENABLE_DAILY_BRIEFINGS: bool = os.getenv("ENABLE_DAILY_BRIEFINGS", "true").lower() in ("1", "true", "yes")
    MORNING_KICKOFF_TIME_STR: str = os.getenv("MORNING_KICKOFF_TIME", "08:30").strip()
    NIGHTLY_WRAPUP_TIME_STR: str = os.getenv("NIGHTLY_WRAPUP_TIME", "22:30").strip()

    # Web server
    PORT: int = int(os.getenv("PORT", "8080"))

    @classmethod
    def get_timezone(cls) -> pytz.BaseTzInfo:
        """Returns the configured pytz timezone."""
        try:
            return pytz.timezone(cls.USER_TIMEZONE_STR)
        except Exception:
            logger.warning("Invalid timezone '%s', defaulting to UTC", cls.USER_TIMEZONE_STR)
            return pytz.UTC

    @classmethod
    def get_quiet_hours(cls) -> tuple[time, time]:
        """Returns parsed start and end quiet hours."""
        start = _parse_time(cls.QUIET_HOURS_START_STR, time(23, 0))
        end = _parse_time(cls.QUIET_HOURS_END_STR, time(7, 30))
        return start, end

    @classmethod
    def get_morning_kickoff_time(cls) -> time:
        """Returns parsed morning kickoff time."""
        return _parse_time(cls.MORNING_KICKOFF_TIME_STR, time(8, 30))

    @classmethod
    def get_nightly_wrapup_time(cls) -> time:
        """Returns parsed nightly wrap-up time."""
        return _parse_time(cls.NIGHTLY_WRAPUP_TIME_STR, time(22, 30))

    @classmethod
    def is_in_quiet_hours(cls, dt: Optional[datetime] = None) -> bool:
        """Checks if a given timestamp (or current time in user timezone) falls in quiet hours."""
        tz = cls.get_timezone()
        if dt is None:
            now = datetime.now(tz)
        else:
            now = dt.astimezone(tz) if dt.tzinfo else tz.localize(dt)

        current_time = now.time()
        start, end = cls.get_quiet_hours()

        if start <= end:
            # e.g., 01:00 to 06:00
            return start <= current_time <= end
        else:
            # e.g., 23:00 to 07:30 (crosses midnight)
            return current_time >= start or current_time <= end

    @classmethod
    def validate(cls) -> list[str]:
        """Validates that required configuration is present and returns any missing keys."""
        missing = []
        if not cls.TELEGRAM_BOT_TOKEN:
            missing.append("TELEGRAM_BOT_TOKEN")
        if cls.TELEGRAM_CHAT_ID is None:
            missing.append("TELEGRAM_CHAT_ID")
        if not cls.SUPABASE_URL:
            missing.append("SUPABASE_URL")
        if not cls.SUPABASE_SERVICE_ROLE_KEY:
            missing.append("SUPABASE_SERVICE_ROLE_KEY")
        if not cls.GEMINI_API_KEY:
            missing.append("GEMINI_API_KEY")
        return missing
