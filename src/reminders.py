"""Core business logic for deadline reminders: alert time computation and message formatting."""

import logging
from datetime import datetime, timedelta, time, timezone
from typing import Optional
from telegram import InlineKeyboardButton, InlineKeyboardMarkup
from src.config import Config

logger = logging.getLogger("StudyCoachBot.Reminders")

def adjust_for_quiet_hours(fire_at: datetime, tz, quiet_start: time, quiet_end: time) -> datetime:
    """
    Adjusts the alert time if it falls within the quiet hours window.
    Assumes quiet_start < quiet_end (same day window).
    Moves time to 60 minutes before quiet_start on the same day.
    """
    local_dt = fire_at.astimezone(tz)
    local_time = local_dt.time()
    
    if quiet_start <= local_time <= quiet_end:
        # Move to same day at (quiet_start - 60 minutes)
        # Since quiet_start is typically 01:00, quiet_start - 60 mins = 00:00
        # To handle any time, we'll combine with today's date and subtract timedelta
        dt_start = datetime.combine(local_dt.date(), quiet_start)
        adjusted_local_dt = tz.localize(dt_start) - timedelta(minutes=60) if dt_start.tzinfo is None else dt_start - timedelta(minutes=60)
        # Assuming pytz or zoneinfo for timezone localization
        if hasattr(tz, 'localize'):
            adjusted_local_dt = tz.localize(dt_start) - timedelta(minutes=60)
        else:
            adjusted_local_dt = dt_start.replace(tzinfo=tz) - timedelta(minutes=60)
            
        return adjusted_local_dt.astimezone(timezone.utc)
        
    return fire_at.astimezone(timezone.utc)


def compute_alert_times(due_at: datetime, tz, quiet_start: time, quiet_end: time, now: Optional[datetime] = None) -> list[dict]:
    """
    Computes scheduled alert times for a deadline, adjusting for quiet hours.
    """
    if now is None:
        now = datetime.now(timezone.utc)
        
    offsets = [
        {"label": "2d", "delta": timedelta(days=2)},
        {"label": "1d", "delta": timedelta(days=1)},
        {"label": "6h", "delta": timedelta(hours=6)},
    ]
    
    alerts = []
    for offset in offsets:
        raw_fire_at = due_at - offset["delta"]
        adjusted_fire_at = adjust_for_quiet_hours(raw_fire_at, tz, quiet_start, quiet_end)
        
        status = "skipped" if adjusted_fire_at <= now else "pending"
        
        alerts.append({
            "offset_label": offset["label"],
            "fire_at": adjusted_fire_at,
            "status": status
        })
        
    return alerts


def parse_deadline_input(date_str: str, time_str: str, tz) -> Optional[datetime]:
    """
    Parses DD/MM/YY and HH:MM strings into a UTC datetime.
    """
    try:
        dt_naive = datetime.strptime(f"{date_str} {time_str}", "%d/%m/%y %H:%M")
        
        if hasattr(tz, 'localize'):
            dt_aware = tz.localize(dt_naive)
        else:
            dt_aware = dt_naive.replace(tzinfo=tz)
            
        return dt_aware.astimezone(timezone.utc)
    except ValueError as e:
        logger.error(f"Failed to parse deadline input: {e}")
        return None


def build_confirm_text(title: str, due_at: datetime, alerts: list[dict], tz) -> str:
    """
    Builds the confirmation message showing scheduled alerts.
    """
    due_at_local = due_at.astimezone(tz).strftime('%d/%m/%y %H:%M')
    
    msg_parts = [
        "📅 Deadline Reminder\n",
        f"Assignment: {title}",
        f"Due: {due_at_local} IST\n",
        "Scheduled alerts:"
    ]
    
    label_map = {
        "2d": "2 days before",
        "1d": "1 day before",
        "6h": "6 hrs before"
    }
    
    for alert in alerts:
        label = label_map.get(alert["offset_label"], alert["offset_label"])
        fire_local = alert["fire_at"].astimezone(tz).strftime('%d/%m/%y %H:%M')
        
        if alert["status"] == "skipped":
            msg_parts.append(f"  • {label:<13} → ~~{fire_local} IST~~ (already past, skipped)")
        else:
            msg_parts.append(f"  • {label:<13} → {fire_local} IST")
            
    msg_parts.append("\nConfirm?")
    
    return "\n".join(msg_parts)


def build_confirm_keyboard(action_prefix: str = "remind") -> InlineKeyboardMarkup:
    """
    Returns inline keyboard for confirming a reminder.
    """
    keyboard = [
        [
            InlineKeyboardButton("✅ Confirm", callback_data=f"{action_prefix}_confirm"),
            InlineKeyboardButton("❌ Cancel", callback_data=f"{action_prefix}_cancel")
        ]
    ]
    return InlineKeyboardMarkup(keyboard)


def build_alert_message(title: str, due_at: datetime, offset_label: str, reminder_id: int, tz) -> tuple[str, InlineKeyboardMarkup]:
    """
    Builds the message sent when an alert fires.
    """
    due_at_local = due_at.astimezone(tz).strftime('%d/%m/%y %H:%M')
    
    label_map = {
        "2d": "Due in 2 days",
        "1d": "Due tomorrow",
        "6h": "Due in 6 hours"
    }
    
    time_remaining_label = label_map.get(offset_label, f"Due in {offset_label}")
    
    msg = (
        "⏰ Deadline Alert!\n\n"
        f"📌 {title}\n"
        f"⏳ {time_remaining_label} — {due_at_local} IST\n\n"
        f"Stay on track, {Config.USER_NAME}!"
    )
    
    keyboard = InlineKeyboardMarkup([
        [
            InlineKeyboardButton("✅ Done", callback_data=f"done_{reminder_id}"),
            InlineKeyboardButton("⏰ Snooze 1hr", callback_data=f"snooze_{reminder_id}")
        ]
    ])
    
    return msg, keyboard
