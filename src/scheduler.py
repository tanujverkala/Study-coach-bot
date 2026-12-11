"""Proactive nudge scheduler using APScheduler."""

import logging
from datetime import datetime, timezone, timedelta
from typing import Optional
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from telegram.ext import Application
from src.config import Config
from src import reminders as rem_logic
from src.database import (
    db_get_due_pending_alerts, db_mark_alert_sent, db_mark_alert_skipped
)
from src import database, gemini
from src.database import db_get_due_pending_timetable_nudges, db_mark_timetable_nudge_skipped, db_get_nearest_active_reminder, db_mark_timetable_nudge_sent, db_is_no_class_day, db_get_timetable_settings, db_get_class_slots, db_insert_timetable_nudges
from src.timetable import compute_daily_nudges, is_timetable_expired, DAY_MAP
from datetime import date

logger = logging.getLogger("StudyCoachBot.Scheduler")

# In-memory record of the last user interaction timestamp (UTC)
_last_user_activity: Optional[datetime] = None


def record_user_activity() -> None:
    """Updates the in-memory timestamp of the last user interaction."""
    global _last_user_activity
    _last_user_activity = datetime.now(timezone.utc)
    logger.debug("Recorded user activity at %s", _last_user_activity.isoformat())


def get_last_user_activity() -> Optional[datetime]:
    """Returns the in-memory timestamp of the last user interaction."""
    return _last_user_activity


async def proactive_nudge_job(bot_app: Application) -> None:
    """
    Scheduled job that checks conditions and sends a proactive study nudge.
    """
    chat_id = Config.TELEGRAM_CHAT_ID
    if not chat_id:
        logger.warning("TELEGRAM_CHAT_ID not configured, skipping proactive nudge.")
        return

    # 1. Check Quiet Hours
    if Config.is_in_quiet_hours():
        logger.info("Quiet hours active in timezone %s; suppressing proactive nudge.", Config.USER_TIMEZONE_STR)
        return

    # 2. Check Inactivity Window
    if Config.RESET_NUDGE_ON_ACTIVITY:
        now_utc = datetime.now(timezone.utc)
        last_time = _last_user_activity

        # If in-memory is not set, check Supabase as backup
        if last_time is None:
            last_time = database.get_last_user_message_time(chat_id)

        if last_time is not None:
            # Ensure last_time has timezone info
            if last_time.tzinfo is None:
                last_time = last_time.replace(tzinfo=timezone.utc)
            
            elapsed = now_utc - last_time
            threshold = timedelta(minutes=Config.NUDGE_INTERVAL_MINUTES)
            
            if elapsed < threshold:
                remaining = int((threshold - elapsed).total_seconds() / 60)
                logger.info(
                    "User was active %d minutes ago (threshold: %d min). Skipping nudge; next check in ~%d min.",
                    int(elapsed.total_seconds() / 60),
                    Config.NUDGE_INTERVAL_MINUTES,
                    remaining,
                )
                return

    # 3. Generate Contextual Nudge
    logger.info("Generating and sending proactive nudge to chat ID %s...", chat_id)
    try:
        history = database.get_recent_messages(chat_id, limit=Config.MEMORY_WINDOW)
        nudge_text = gemini.generate_nudge(chat_id, history)
        
        # Send via Telegram directly
        await bot_app.bot.send_message(chat_id=chat_id, text=nudge_text)
        logger.info("Proactive nudge successfully delivered to %s", chat_id)
        
        # Save to database
        database.save_message(chat_id, role="assistant", content=nudge_text)
    except Exception as e:
        logger.error("Failed to execute proactive nudge: %s", e)



async def timetable_nudge_check_job(bot_app: Application) -> None:
    try:
        due_nudges = db_get_due_pending_timetable_nudges()
        tz = Config.get_timezone()
        now_utc = datetime.now(timezone.utc)
        
        for nudge in due_nudges:
            chat_id = nudge["chat_id"]
            
            last_time = _last_user_activity
            if last_time is None:
                last_time = database.get_last_user_message_time(chat_id)
            if last_time:
                if last_time.tzinfo is None:
                    last_time = last_time.replace(tzinfo=timezone.utc)
                if (now_utc - last_time).total_seconds() <= 1800:
                    db_mark_timetable_nudge_skipped(nudge["id"])
                    logger.info("Skipped timetable nudge %s due to recent activity", nudge["id"])
                    continue
                    
            reminder = db_get_nearest_active_reminder(chat_id)
            if not reminder:
                db_mark_timetable_nudge_skipped(nudge["id"])
                logger.info("Skipped timetable nudge %s as no active reminder", nudge["id"])
                continue
                
            sent = db_mark_timetable_nudge_sent(nudge["id"])
            if sent:
                due_dt = datetime.fromisoformat(reminder['due_at'].replace("Z", "+00:00")).astimezone(tz)
                due_str = due_dt.strftime("%d/%m/%y %H:%M %Z")
                msg = f"⏰ *Timetable Study Nudge!*\n\nHey {Config.USER_NAME}! Perfect time to make progress on **{reminder['title']}** (Due: {due_str})! 🚀\n\nLet's get a focused session in right now!"
                
                from telegram import InlineKeyboardMarkup, InlineKeyboardButton
                keyboard = InlineKeyboardMarkup([
                    [
                        InlineKeyboardButton("✅ Done", callback_data=f"done_{reminder['id']}"),
                        InlineKeyboardButton("⏰ Snooze 1 hr", callback_data=f"snooze_{reminder['id']}")
                    ]
                ])
                await bot_app.bot.send_message(chat_id=chat_id, text=msg, reply_markup=keyboard, parse_mode="Markdown")
                database.save_message(chat_id, "assistant", msg)
    except Exception as e:
        logger.error(f"Error in timetable_nudge_check_job: {e}", exc_info=True)

def generate_today_timetable_nudges(chat_id: int):
    try:
        tz = Config.get_timezone()
        today = datetime.now(tz).date()
        if db_is_no_class_day(chat_id, today):
            return
            
        settings = db_get_timetable_settings(chat_id)
        if not settings:
            return
            
        uploaded_at = datetime.fromisoformat(settings["uploaded_at"].replace("Z", "+00:00"))
        if is_timetable_expired(uploaded_at):
            return
            
        class_slots = db_get_class_slots(chat_id)
        today_day_str = today.strftime('%A')
        today_day_idx = DAY_MAP.get(today_day_str)
        today_slots = [s for s in class_slots if s['day_of_week'] == today_day_idx]
        
        quiet_start, quiet_end = Config.get_quiet_hours()
        nudges = compute_daily_nudges(today_slots, today, tz, quiet_start, quiet_end)
        if nudges:
            db_insert_timetable_nudges(chat_id, nudges)
    except Exception as e:
        logger.error(f"Error generating timetable nudges: {e}", exc_info=True)

async def morning_kickoff_job(bot_app: Application) -> None:
    """
    Scheduled morning briefing job to set daily study goals with the user.
    """
    chat_id = Config.TELEGRAM_CHAT_ID
    if not chat_id:
        return

    if not Config.ENABLE_DAILY_BRIEFINGS:
        logger.info("Daily briefings disabled, skipping morning kickoff.")
        return

    if Config.is_in_quiet_hours():
        logger.info("Quiet hours active, skipping morning kickoff.")
        return

    logger.info("Delivering morning kickoff to %s...", chat_id)
    try:
        history = database.get_recent_messages(chat_id, limit=Config.MEMORY_WINDOW)
        kickoff_text = gemini.generate_morning_kickoff(chat_id, history)
        
        await bot_app.bot.send_message(chat_id=chat_id, text=kickoff_text)
        database.save_message(chat_id, role="assistant", content=kickoff_text)
        generate_today_timetable_nudges(chat_id)
        logger.info("Morning kickoff successfully delivered to %s", chat_id)
    except Exception as e:
        logger.error("Failed to execute morning kickoff job: %s", e)


async def nightly_wrapup_job(bot_app: Application) -> None:
    """
    Scheduled nightly reflection job to check on daily study progress and wind down.
    """
    chat_id = Config.TELEGRAM_CHAT_ID
    if not chat_id:
        return

    if not Config.ENABLE_DAILY_BRIEFINGS:
        logger.info("Daily briefings disabled, skipping nightly wrap-up.")
        return

    if Config.is_in_quiet_hours():
        logger.info("Quiet hours active, skipping nightly wrap-up.")
        return

    logger.info("Delivering nightly wrap-up to %s...", chat_id)
    try:
        history = database.get_recent_messages(chat_id, limit=Config.MEMORY_WINDOW)
        wrapup_text = gemini.generate_nightly_wrapup(chat_id, history)
        
        await bot_app.bot.send_message(chat_id=chat_id, text=wrapup_text)
        database.save_message(chat_id, role="assistant", content=wrapup_text)
        logger.info("Nightly wrap-up successfully delivered to %s", chat_id)
    except Exception as e:
        logger.error("Failed to execute nightly wrap-up job: %s", e)


# Global scheduler instance
_scheduler_instance: Optional[AsyncIOScheduler] = None


def get_scheduler() -> Optional[AsyncIOScheduler]:
    """Returns the global scheduler instance."""
    return _scheduler_instance



async def deadline_alert_check_job(bot_app: Application) -> None:
    """
    Runs every 2 minutes. Checks for pending deadline alerts that are due and sends them.
    Implements atomic send (mark_alert_sent atomicity) and catch-up on wake.
    """
    try:
        alerts = db_get_due_pending_alerts()
        now_utc = datetime.now(timezone.utc)
        
        for alert in alerts:
            try:
                rem = alert.get("reminders") or {}
                due_at = alert.get("due_at") or rem.get("due_at")
                title = alert.get("title") or rem.get("title")
                chat_id = alert.get("chat_id") or rem.get("chat_id")
                
                if not due_at or not title or not chat_id:
                    logger.warning(f"Incomplete alert payload for alert {alert.get('id')}: {alert}")
                    continue

                if isinstance(due_at, str):
                    due_at = datetime.fromisoformat(due_at.replace("Z", "+00:00"))
                if due_at.tzinfo is None:
                    due_at = due_at.replace(tzinfo=timezone.utc)
                
                if due_at <= now_utc:
                    db_mark_alert_skipped(alert["id"])
                    logger.info(f"Skipped alert {alert['id']} as deadline passed.")
                    continue
                
                if db_mark_alert_sent(alert["id"]):
                    tz = Config.get_timezone()
                    msg, keyboard = rem_logic.build_alert_message(
                        title, due_at, alert["offset_label"], alert["reminder_id"], tz
                    )
                    await bot_app.bot.send_message(
                        chat_id=chat_id, 
                        text=msg, 
                        reply_markup=keyboard, 
                        parse_mode="Markdown"
                    )
                    database.save_message(chat_id, "assistant", msg)
                    logger.info(f"Sent alert {alert['id']} for reminder {alert['reminder_id']}")
            except Exception as e:
                logger.error(f"Error processing alert {alert.get('id')}: {e}", exc_info=True)
    except Exception as e:
        logger.error(f"Error in deadline_alert_check_job: {e}", exc_info=True)


def create_scheduler(bot_app: Application) -> AsyncIOScheduler:
    """
    Initializes and starts the AsyncIOScheduler for proactive nudges, daily briefings, and reminders.
    """
    global _scheduler_instance
    tz = Config.get_timezone()
    scheduler = AsyncIOScheduler(timezone=tz)
    
    # 1. Proactive Nudge interval job
    scheduler.add_job(
        proactive_nudge_job,
        trigger="interval",
        minutes=Config.NUDGE_INTERVAL_MINUTES,
        args=[bot_app],
        id="study_nudge_job",
        name="Study Proactive Nudge",
        replace_existing=True,
    )

    # 2. Morning Kickoff daily cron job
    morning_time = Config.get_morning_kickoff_time()
    scheduler.add_job(
        morning_kickoff_job,
        trigger="cron",
        hour=morning_time.hour,
        minute=morning_time.minute,
        timezone=tz,
        args=[bot_app],
        id="morning_kickoff_job",
        name="Morning Kickoff Briefing",
        replace_existing=True,
    )

    # 3. Nightly Wrap-up daily cron job
    nightly_time = Config.get_nightly_wrapup_time()
    scheduler.add_job(
        nightly_wrapup_job,
        trigger="cron",
        hour=nightly_time.hour,
        minute=nightly_time.minute,
        timezone=tz,
        args=[bot_app],
        id="nightly_wrapup_job",
        name="Nightly Wrap-up Reflection",
        replace_existing=True,
    )
    
    _scheduler_instance = scheduler
    
    # 4. Deadline Alert Check (every 2 minutes, DB-driven)
    scheduler.add_job(
        deadline_alert_check_job,
        trigger="interval",
        minutes=Config.REMINDER_CHECK_INTERVAL_MINUTES,
        args=[bot_app],
        id="deadline_alert_check_job",
        name="Deadline Alert Checker",
        replace_existing=True,
        next_run_time=datetime.now(tz),  # Run immediately on start for catch-up
    )
    

    # 5. Timetable Nudge Check
    scheduler.add_job(
        timetable_nudge_check_job,
        trigger="interval",
        minutes=30,
        args=[bot_app],
        id="timetable_nudge_check_job",
        name="Timetable Nudge Checker",
        replace_existing=True,
    )
    
    return scheduler

