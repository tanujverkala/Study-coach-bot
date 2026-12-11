"""Database layer for persisting and retrieving chat messages via Supabase."""

import logging
from datetime import datetime, timezone, date
from typing import Optional
from supabase import create_client, Client
from src.config import Config

logger = logging.getLogger("StudyCoachBot.Database")

_supabase_client: Optional[Client] = None


def get_supabase_client() -> Client:
    """Lazily initializes and returns the Supabase client."""
    global _supabase_client
    if _supabase_client is None:
        if not Config.SUPABASE_URL or not Config.SUPABASE_SERVICE_ROLE_KEY:
            raise ValueError("SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY must be configured.")
        _supabase_client = create_client(Config.SUPABASE_URL, Config.SUPABASE_SERVICE_ROLE_KEY)
    return _supabase_client


def save_message(chat_id: int, role: str, content: str) -> Optional[dict]:
    """
    Saves a message to the Supabase `messages` table.
    
    Args:
        chat_id: The Telegram chat ID.
        role: Message author role ('user' or 'assistant').
        content: The text content of the message.
        
    Returns:
        The inserted row dictionary or None if failed.
    """
    if not content or not content.strip():
        return None
    try:
        client = get_supabase_client()
        data = {
            "chat_id": chat_id,
            "role": role,
            "content": content.strip(),
        }
        res = client.table("messages").insert(data).execute()
        if res.data and len(res.data) > 0:
            logger.debug("Saved %s message for chat %s (id: %s)", role, chat_id, res.data[0].get("id"))
            return res.data[0]
        return None
    except Exception as e:
        logger.error("Failed to save message to Supabase: %s", e)
        return None


def get_recent_messages(chat_id: int, limit: int = 20) -> list[dict]:
    """
    Retrieves the most recent messages for a chat in chronological order (oldest to newest).
    
    Args:
        chat_id: The Telegram chat ID.
        limit: Max number of messages to fetch (default: 20).
        
    Returns:
        A list of dicts with keys ['id', 'created_at', 'role', 'content', 'chat_id'].
    """
    try:
        client = get_supabase_client()
        # Fetch latest messages descending
        res = (
            client.table("messages")
            .select("id, created_at, role, content, chat_id")
            .eq("chat_id", chat_id)
            .order("created_at", desc=True)
            .limit(limit)
            .execute()
        )
        messages = res.data or []
        # Reverse to chronological order (oldest first)
        messages.reverse()
        return messages
    except Exception as e:
        logger.error("Failed to fetch recent messages from Supabase: %s", e)
        return []


def get_last_user_message_time(chat_id: int) -> Optional[datetime]:
    """
    Fetches the timestamp of the last message sent by the user.
    
    Args:
        chat_id: The Telegram chat ID.
        
    Returns:
        datetime of last user message or None if no record found.
    """
    try:
        client = get_supabase_client()
        res = (
            client.table("messages")
            .select("created_at")
            .eq("chat_id", chat_id)
            .eq("role", "user")
            .order("created_at", desc=True)
            .limit(1)
            .execute()
        )
        if res.data and len(res.data) > 0:
            iso_str = res.data[0].get("created_at")
            if iso_str:
                # Replace trailing 'Z' with '+00:00' for standard fromisoformat
                cleaned = iso_str.replace("Z", "+00:00")
                return datetime.fromisoformat(cleaned)
        return None
    except Exception as e:
        logger.error("Failed to get last user message time: %s", e)
        return None


def db_create_reminder(chat_id: int, title: str, due_at: datetime) -> Optional[dict]:
    """Insert new deadline reminder. due_at must be timezone-aware. Returns inserted row or None."""
    try:
        client = get_supabase_client()
        data = {
            "chat_id": chat_id,
            "title": title.strip(),
            "due_at": due_at.isoformat(),
            "status": "active"
        }
        res = client.table("reminders").insert(data).execute()
        if res.data and len(res.data) > 0:
            return res.data[0]
        return None
    except Exception as e:
        logger.error("Failed to create reminder: %s", e)
        return None


def db_get_active_reminders(chat_id: int) -> list[dict]:
    """Return all reminders with status='active' for this chat_id, ordered by due_at ASC."""
    try:
        client = get_supabase_client()
        res = (
            client.table("reminders")
            .select("*")
            .eq("chat_id", chat_id)
            .eq("status", "active")
            .order("due_at", desc=False)
            .execute()
        )
        return res.data or []
    except Exception as e:
        logger.error("Failed to get active reminders: %s", e)
        return []


def db_get_reminder(reminder_id: int, chat_id: int) -> Optional[dict]:
    """Return single reminder by id AND chat_id (ownership check). Returns None if not found."""
    try:
        client = get_supabase_client()
        res = (
            client.table("reminders")
            .select("*")
            .eq("id", reminder_id)
            .eq("chat_id", chat_id)
            .execute()
        )
        if res.data and len(res.data) > 0:
            return res.data[0]
        return None
    except Exception as e:
        logger.error("Failed to get reminder: %s", e)
        return None


def db_set_reminder_status(reminder_id: int, status: str) -> bool:
    """UPDATE reminders SET status=<status> WHERE id=reminder_id. Returns True if row updated."""
    try:
        client = get_supabase_client()
        res = client.table("reminders").update({"status": status}).eq("id", reminder_id).execute()
        return bool(res.data and len(res.data) > 0)
    except Exception as e:
        logger.error("Failed to set reminder status: %s", e)
        return False


def db_update_reminder(reminder_id: int, chat_id: int, title: str, due_at: datetime) -> bool:
    """UPDATE reminders SET title, due_at WHERE id AND chat_id. Returns True if updated."""
    try:
        client = get_supabase_client()
        data = {
            "title": title.strip(),
            "due_at": due_at.isoformat()
        }
        res = client.table("reminders").update(data).eq("id", reminder_id).eq("chat_id", chat_id).execute()
        return bool(res.data and len(res.data) > 0)
    except Exception as e:
        logger.error("Failed to update reminder: %s", e)
        return False


def db_create_alerts(reminder_id: int, alerts: list[dict]) -> list[dict]:
    """Bulk INSERT into reminder_alerts. Each alert dict has keys:
    {"offset_label": "2d"|"1d"|"6h", "fire_at": datetime (timezone-aware), "status": "pending"|"skipped"}.
    Serialize fire_at as ISO string. Returns list of inserted rows (may be empty on failure)."""
    try:
        if not alerts:
            return []
        client = get_supabase_client()
        data = []
        for alert in alerts:
            fire_at_val = alert["fire_at"]
            if isinstance(fire_at_val, datetime):
                fire_at_val = fire_at_val.isoformat()
            
            data.append({
                "reminder_id": reminder_id,
                "offset_label": alert["offset_label"],
                "fire_at": fire_at_val,
                "status": alert.get("status", "pending")
            })
        res = client.table("reminder_alerts").insert(data).execute()
        return res.data or []
    except Exception as e:
        logger.error("Failed to create alerts: %s", e)
        return []


def db_get_due_pending_alerts() -> list[dict]:
    """SELECT reminder_alerts rows WHERE status='pending' AND fire_at <= now() (UTC).
    Also joins/verifies the parent reminder has status='active'.
    Include reminder fields: title, due_at, chat_id in each returned row (via join or separate query).
    Order by fire_at ASC."""
    try:
        client = get_supabase_client()
        now_iso = datetime.now(timezone.utc).isoformat()
        res = (
            client.table("reminder_alerts")
            .select("*, reminders!inner(title, due_at, chat_id, status)")
            .eq("status", "pending")
            .lte("fire_at", now_iso)
            .eq("reminders.status", "active")
            .order("fire_at", desc=False)
            .execute()
        )
        raw_alerts = res.data or []
        flattened = []
        for item in raw_alerts:
            rem = item.get("reminders") or {}
            item["title"] = rem.get("title")
            item["due_at"] = rem.get("due_at")
            item["chat_id"] = rem.get("chat_id")
            flattened.append(item)
        return flattened
    except Exception as e:
        logger.error("Failed to get due pending alerts: %s", e)
        return []


def db_mark_alert_sent(alert_id: int) -> bool:
    """Atomically UPDATE reminder_alerts SET status='sent', sent_at=now() WHERE id=alert_id AND status='pending'.
    Returns True ONLY if exactly 1 row was updated (prevents double-send on overlapping scheduler runs)."""
    try:
        client = get_supabase_client()
        now_iso = datetime.now(timezone.utc).isoformat()
        res = (
            client.table("reminder_alerts")
            .update({"status": "sent", "sent_at": now_iso})
            .eq("id", alert_id)
            .eq("status", "pending")
            .execute()
        )
        return bool(res.data and len(res.data) == 1)
    except Exception as e:
        logger.error("Failed to mark alert sent: %s", e)
        return False


def db_mark_alert_skipped(alert_id: int) -> bool:
    """UPDATE reminder_alerts SET status='skipped' WHERE id=alert_id. Returns True if updated."""
    try:
        client = get_supabase_client()
        res = client.table("reminder_alerts").update({"status": "skipped"}).eq("id", alert_id).execute()
        return bool(res.data and len(res.data) > 0)
    except Exception as e:
        logger.error("Failed to mark alert skipped: %s", e)
        return False


def db_cancel_reminder_alerts(reminder_id: int) -> bool:
    """UPDATE reminder_alerts SET status='cancelled' WHERE reminder_id=X AND status='pending'.
    Returns True if any rows updated."""
    try:
        client = get_supabase_client()
        res = (
            client.table("reminder_alerts")
            .update({"status": "cancelled"})
            .eq("reminder_id", reminder_id)
            .eq("status", "pending")
            .execute()
        )
        return bool(res.data and len(res.data) > 0)
    except Exception as e:
        logger.error("Failed to cancel reminder alerts: %s", e)
        return False


def db_get_alerts_for_reminder(reminder_id: int) -> list[dict]:
    """SELECT all reminder_alerts for a reminder_id, ordered by fire_at ASC."""
    try:
        client = get_supabase_client()
        res = (
            client.table("reminder_alerts")
            .select("*")
            .eq("reminder_id", reminder_id)
            .order("fire_at", desc=False)
            .execute()
        )
        return res.data or []
    except Exception as e:
        logger.error("Failed to get alerts for reminder: %s", e)
        return []


def db_save_timetable(chat_id: int, slots: list[dict]) -> bool:
    """Upsert timetable_settings, delete existing class_slots, insert new ones."""
    try:
        client = get_supabase_client()
        # Upsert timetable_settings
        settings_data = {
            "chat_id": chat_id,
            "uploaded_at": datetime.now(timezone.utc).isoformat()
        }
        client.table("timetable_settings").upsert(settings_data).execute()
        
        # Delete existing class_slots
        client.table("class_slots").delete().eq("chat_id", chat_id).execute()
        
        # Insert new slots
        if slots:
            new_slots = []
            for slot in slots:
                new_slots.append({
                    "chat_id": chat_id,
                    "day_of_week": int(slot["day_of_week"]),
                    "start_time": str(slot["start_time"]),
                    "end_time": str(slot["end_time"]),
                    "name": str(slot["name"])
                })
            client.table("class_slots").insert(new_slots).execute()
        return True
    except Exception as e:
        logger.error("Failed to save timetable: %s", e)
        return False


def db_get_timetable_settings(chat_id: int) -> Optional[dict]:
    """Query timetable_settings by chat_id. Return row dict or None."""
    try:
        client = get_supabase_client()
        res = client.table("timetable_settings").select("*").eq("chat_id", chat_id).execute()
        if res.data and len(res.data) > 0:
            return res.data[0]
        return None
    except Exception as e:
        logger.error("Failed to get timetable settings: %s", e)
        return None


def db_get_class_slots(chat_id: int) -> list[dict]:
    """Query class_slots for chat_id, ordered by day_of_week ASC, start_time ASC."""
    try:
        client = get_supabase_client()
        res = (
            client.table("class_slots")
            .select("*")
            .eq("chat_id", chat_id)
            .order("day_of_week", desc=False)
            .order("start_time", desc=False)
            .execute()
        )
        return res.data or []
    except Exception as e:
        logger.error("Failed to get class slots: %s", e)
        return []


def db_add_no_class_day(chat_id: int, target_date: date) -> bool:
    """Insert into no_class_days table. Return True on success."""
    try:
        client = get_supabase_client()
        date_str = target_date.strftime("%Y-%m-%d") if isinstance(target_date, date) else str(target_date)
        data = {
            "chat_id": chat_id,
            "date": date_str
        }
        client.table("no_class_days").insert(data).execute()
        return True
    except Exception as e:
        logger.error("Failed to add no class day: %s", e)
        return False


def db_is_no_class_day(chat_id: int, target_date: date) -> bool:
    """Check if row exists in no_class_days for chat_id and date."""
    try:
        client = get_supabase_client()
        date_str = target_date.strftime("%Y-%m-%d") if isinstance(target_date, date) else str(target_date)
        res = (
            client.table("no_class_days")
            .select("id")
            .eq("chat_id", chat_id)
            .eq("date", date_str)
            .execute()
        )
        return bool(res.data and len(res.data) > 0)
    except Exception as e:
        logger.error("Failed to check no class day: %s", e)
        return False


def db_insert_timetable_nudges(chat_id: int, nudges: list[dict]) -> list[dict]:
    """Insert list of nudge dicts into timetable_nudges."""
    try:
        if not nudges:
            return []
        client = get_supabase_client()
        data = []
        for nudge in nudges:
            data.append({
                "chat_id": chat_id,
                "date": nudge["date"],
                "fire_at": nudge["fire_at"],
                "kind": nudge["kind"],
                "status": nudge.get("status", "pending")
            })
        res = client.table("timetable_nudges").insert(data).execute()
        return res.data or []
    except Exception as e:
        logger.error("Failed to insert timetable nudges: %s", e)
        return []


def db_get_due_pending_timetable_nudges() -> list[dict]:
    """SELECT from timetable_nudges WHERE status = 'pending' AND fire_at <= now()."""
    try:
        client = get_supabase_client()
        now_iso = datetime.now(timezone.utc).isoformat()
        res = (
            client.table("timetable_nudges")
            .select("*")
            .eq("status", "pending")
            .lte("fire_at", now_iso)
            .order("fire_at", desc=False)
            .execute()
        )
        return res.data or []
    except Exception as e:
        logger.error("Failed to get due pending timetable nudges: %s", e)
        return []


def db_mark_timetable_nudge_sent(nudge_id: int) -> bool:
    """Atomically UPDATE timetable_nudges SET status = 'sent', sent_at = now() WHERE id = nudge_id AND status = 'pending'."""
    try:
        client = get_supabase_client()
        now_iso = datetime.now(timezone.utc).isoformat()
        res = (
            client.table("timetable_nudges")
            .update({"status": "sent", "sent_at": now_iso})
            .eq("id", nudge_id)
            .eq("status", "pending")
            .execute()
        )
        return bool(res.data and len(res.data) == 1)
    except Exception as e:
        logger.error("Failed to mark timetable nudge sent: %s", e)
        return False


def db_mark_timetable_nudge_skipped(nudge_id: int) -> bool:
    """UPDATE timetable_nudges SET status = 'skipped' WHERE id = nudge_id."""
    try:
        client = get_supabase_client()
        res = client.table("timetable_nudges").update({"status": "skipped"}).eq("id", nudge_id).execute()
        return bool(res.data and len(res.data) > 0)
    except Exception as e:
        logger.error("Failed to mark timetable nudge skipped: %s", e)
        return False


def db_cancel_pending_timetable_nudges_for_date(chat_id: int, target_date: date) -> bool:
    """UPDATE timetable_nudges SET status = 'cancelled' WHERE chat_id = chat_id AND date = target_date AND status = 'pending'."""
    try:
        client = get_supabase_client()
        date_str = target_date.strftime("%Y-%m-%d") if isinstance(target_date, date) else str(target_date)
        res = (
            client.table("timetable_nudges")
            .update({"status": "cancelled"})
            .eq("chat_id", chat_id)
            .eq("date", date_str)
            .eq("status", "pending")
            .execute()
        )
        return bool(res.data and len(res.data) > 0)
    except Exception as e:
        logger.error("Failed to cancel pending timetable nudges: %s", e)
        return False


def db_get_nearest_active_reminder(chat_id: int) -> Optional[dict]:
    """SELECT * FROM reminders WHERE chat_id = chat_id AND status = 'active' ORDER BY due_at ASC LIMIT 1."""
    try:
        client = get_supabase_client()
        res = (
            client.table("reminders")
            .select("*")
            .eq("chat_id", chat_id)
            .eq("status", "active")
            .order("due_at", desc=False)
            .limit(1)
            .execute()
        )
        if res.data and len(res.data) > 0:
            return res.data[0]
        return None
    except Exception as e:
        logger.error("Failed to get nearest active reminder: %s", e)
        return None

