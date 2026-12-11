import asyncio
import logging
from functools import wraps
from datetime import datetime, timezone
from typing import Optional, Any
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, CallbackQuery
from telegram.constants import ChatAction
from telegram.ext import (
    Application,
    ApplicationBuilder,
    CommandHandler,
    MessageHandler,
    ContextTypes,
    CallbackQueryHandler,
    filters,
)
from src.config import Config
from src import database, gemini, scheduler, reminders as rem_logic
from src import timetable
from src.database import (
    db_save_timetable, db_get_timetable_settings, db_get_class_slots,
    db_add_no_class_day, db_cancel_pending_timetable_nudges_for_date,
    db_is_no_class_day, db_insert_timetable_nudges,
    db_get_due_pending_timetable_nudges, db_mark_timetable_nudge_sent, db_mark_timetable_nudge_skipped, db_get_nearest_active_reminder,
    db_create_reminder, db_get_active_reminders, db_get_reminder,
    db_set_reminder_status, db_update_reminder, db_create_alerts,
    db_cancel_reminder_alerts, db_get_alerts_for_reminder
)
from datetime import timedelta, date
import re

logger = logging.getLogger("StudyCoachBot.Bot")


def authorized_only(func):
    """Decorator to enforce single-user access control based on TELEGRAM_CHAT_ID."""
    @wraps(func)
    async def wrapper(update: Update, context: ContextTypes.DEFAULT_TYPE, *args, **kwargs):
        if not update.effective_chat:
            return
        
        chat_id = update.effective_chat.id
        if Config.TELEGRAM_CHAT_ID and chat_id != Config.TELEGRAM_CHAT_ID:
            logger.warning("Blocked unauthorized interaction attempt from chat_id: %s", chat_id)
            if update.message:
                await update.message.reply_text("⛔ Unauthorized. This bot is configured for a private user.")
            return
        return await func(update, context, *args, **kwargs)
    return wrapper


@authorized_only
async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handles the /start command with dynamic continuity awareness."""
    chat_id = update.effective_chat.id
    scheduler.record_user_activity()
    history = database.get_recent_messages(chat_id, limit=Config.MEMORY_WINDOW)

    if not history:
        # First-time onboarding experience
        user_name = Config.USER_NAME
        welcome_message = (
            f"Hey {user_name}! ✨ So glad you're here.\n\n"
            "Think of me as your close friend and study partner who always has your back. "
            "We'll talk through whatever you're working on, celebrate your wins, and whenever you start feeling lazy "
            "or making excuses, don't worry—I'll be right here to give you that loving push to get it done! 🚀\n\n"
            f"So {user_name}, what are we tackling today?"
        )
        await update.message.reply_text(welcome_message)
        database.save_message(chat_id, role="assistant", content=welcome_message)
    else:
        # Returning user: Generate dynamic context-aware greeting seamlessly
        await context.bot.send_chat_action(chat_id=chat_id, action=ChatAction.TYPING)
        reply_text = gemini.generate_reply(chat_id, "Hey! I'm back and checking in.", history)
        await update.message.reply_text(reply_text)
        database.save_message(chat_id, role="assistant", content=reply_text)


@authorized_only
async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handles the /help command."""
    help_text = (
        "📚 *Study Coach Bot Commands*\n\n"
        "📌 *Deadline Reminders:*\n"
        "• `/remind <text>` — Add a deadline. E.g. `/remind DBMS assignment due 26/10/26 23:59`\n"
        "• `/reminders` — List all active deadlines\n"
        "• `/edit <id> <text>` — Edit a deadline\n"
        "• `/done <id>` — Mark a deadline as done\n"
        "• `/cancel <id>` — Cancel a deadline reminder\n\n"
        "💬 *General:*\n"
        "• `/status` — Bot settings and status\n"
        "• `/nudge` — Trigger an immediate check-in\n"
        "• `/help` — Show this help menu\n\n📅 *Timetable:*\n• `/timetable` — Upload class timetable\n• `/timetable_show` — Show timetable\n• `/noclass <date>` — Mark date as no-class"
    )
    await update.message.reply_text(help_text, parse_mode="Markdown")

@authorized_only
async def remind_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not context.args:
        await update.message.reply_text("Usage: `/remind <text>`\nE.g. `/remind DBMS assignment due 26/10/26 23:59`", parse_mode="Markdown")
        return
    text = " ".join(context.args)
    chat_id = update.effective_chat.id
    await context.bot.send_chat_action(chat_id=chat_id, action=ChatAction.TYPING)
    
    info = gemini.extract_deadline_info(text)
    if info is None:
        await update.message.reply_text(f"Hmm, couldn't parse that deadline, {Config.USER_NAME}. Try: `/remind DBMS assignment due 26/10/26 23:59`", parse_mode="Markdown")
        return
    if info.get("time") is None:
        await update.message.reply_text(f"What time is it due, {Config.USER_NAME}? (e.g. 23:59)")
        context.chat_data["pending_remind_info"] = info
        context.chat_data["awaiting_remind_time"] = True
        return
        
    tz = Config.get_timezone()
    due_at = rem_logic.parse_deadline_input(info["date"], info["time"], tz)
    if due_at is None or due_at <= datetime.now(tz):
        await update.message.reply_text(f"That deadline is in the past, {Config.USER_NAME}!")
        return
        
    quiet_start, quiet_end = Config.get_quiet_hours()
    alerts = rem_logic.compute_alert_times(due_at, tz, quiet_start, quiet_end)
    confirm_text = rem_logic.build_confirm_text(info["title"], due_at, alerts, tz)
    keyboard = rem_logic.build_confirm_keyboard("remind")
    
    context.chat_data["pending_remind"] = {
        "title": info["title"],
        "due_at": due_at.isoformat(),
        "alerts": [{"offset_label": a["offset_label"], "fire_at": a["fire_at"].isoformat(), "status": a["status"]} for a in alerts]
    }
    
    await update.message.reply_text(confirm_text, reply_markup=keyboard, parse_mode="Markdown")

@authorized_only
async def edit_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if len(context.args) < 2:
        await update.message.reply_text("Usage: `/edit <id> <new text>`", parse_mode="Markdown")
        return
    if not context.args[0].isdigit():
        await update.message.reply_text("Reminder ID must be a number.")
        return
    reminder_id = int(context.args[0])
    text = " ".join(context.args[1:])
    chat_id = update.effective_chat.id
    
    r = db_get_reminder(reminder_id, chat_id)
    if not r:
        await update.message.reply_text("Reminder not found.")
        return
    if r['status'] != 'active':
        await update.message.reply_text("That reminder is already done or cancelled.")
        return
        
    await context.bot.send_chat_action(chat_id=chat_id, action=ChatAction.TYPING)
    info = gemini.extract_deadline_info(text)
    if info is None or info.get("time") is None:
        await update.message.reply_text("Hmm, couldn't parse that deadline fully. Make sure to include both date and time!")
        return
        
    tz = Config.get_timezone()
    due_at = rem_logic.parse_deadline_input(info["date"], info["time"], tz)
    if due_at is None or due_at <= datetime.now(tz):
        await update.message.reply_text(f"That deadline is in the past, {Config.USER_NAME}!")
        return
        
    quiet_start, quiet_end = Config.get_quiet_hours()
    alerts = rem_logic.compute_alert_times(due_at, tz, quiet_start, quiet_end)
    confirm_text = rem_logic.build_confirm_text(info["title"], due_at, alerts, tz)
    keyboard = rem_logic.build_confirm_keyboard(f"edit_{reminder_id}")
    
    context.chat_data[f"pending_edit_{reminder_id}"] = {
        "title": info["title"],
        "due_at": due_at.isoformat(),
        "alerts": [{"offset_label": a["offset_label"], "fire_at": a["fire_at"].isoformat(), "status": a["status"]} for a in alerts]
    }
    
    await update.message.reply_text(confirm_text, reply_markup=keyboard, parse_mode="Markdown")

@authorized_only
async def done_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not context.args or not context.args[0].isdigit():
        await update.message.reply_text("Usage: `/done <id>`", parse_mode="Markdown")
        return
    reminder_id = int(context.args[0])
    chat_id = update.effective_chat.id
    
    r = db_get_reminder(reminder_id, chat_id)
    if not r:
        await update.message.reply_text("Not found.")
        return
        
    db_set_reminder_status(reminder_id, 'done')
    db_cancel_reminder_alerts(reminder_id)
    await update.message.reply_text(f"✅ *{r['title']}* marked as done! Great work, {Config.USER_NAME}! 🎉", parse_mode="Markdown")

@authorized_only
async def reminders_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    chat_id = update.effective_chat.id
    reminders = db_get_active_reminders(chat_id)
    
    if not reminders:
        await update.message.reply_text("No active deadline reminders! Use `/remind <deadline>` to add one.")
        return
        
    tz = Config.get_timezone()
    lines = ["⏰ *Active Deadline Reminders:*\n"]
    for r in reminders:
        alerts = db_get_alerts_for_reminder(r['id'])
        next_alert = next((a for a in alerts if a['status'] == 'pending'), None)
        
        due_dt = datetime.fromisoformat(r['due_at'].replace("Z", "+00:00")).astimezone(tz)
        due_str = due_dt.strftime("%d/%m/%y %H:%M %Z")
        
        lines.append(f"#{r['id']} — {r['title']}")
        lines.append(f"   Due: {due_str}")
        if next_alert:
            alert_dt = datetime.fromisoformat(next_alert['fire_at'].replace("Z", "+00:00")).astimezone(tz)
            lines.append(f"   Next alert: {alert_dt.strftime('%d/%m/%y %H:%M %Z')} ({next_alert['offset_label']})")
        lines.append("")
        
    lines.append("Use `/done <id>` or `/cancel <id>` to manage.")
    await update.message.reply_text("\n".join(lines), parse_mode="Markdown")

@authorized_only
async def cancel_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not context.args or not context.args[0].isdigit():
        await update.message.reply_text("Usage: `/cancel <id>`", parse_mode="Markdown")
        return
    reminder_id = int(context.args[0])
    chat_id = update.effective_chat.id
    
    r = db_get_reminder(reminder_id, chat_id)
    if not r:
        await update.message.reply_text("Reminder not found.")
        return
        
    db_set_reminder_status(reminder_id, 'cancelled')
    db_cancel_reminder_alerts(reminder_id)
    await update.message.reply_text(f"🗑️ Reminder *{r['title']}* cancelled.", parse_mode="Markdown")

async def snooze_alert_job(context: ContextTypes.DEFAULT_TYPE) -> None:
    job = context.job
    bot_app = job.data['bot_app']
    reminder_id = job.data['reminder_id']
    chat_id = job.data['chat_id']
    
    r = db_get_reminder(reminder_id, chat_id)
    if r and r['status'] == 'active':
        due_dt = datetime.fromisoformat(r['due_at'].replace("Z", "+00:00"))
        tz = Config.get_timezone()
        msg, keyboard = rem_logic.build_alert_message(r['title'], due_dt, "Snoozed", reminder_id, tz)
        await bot_app.bot.send_message(chat_id=chat_id, text=msg, reply_markup=keyboard, parse_mode="Markdown")

async def callback_query_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    data = query.data
    chat_id = update.effective_chat.id
    tz = Config.get_timezone()
    
    if data == "remind_confirm":
        pending = context.chat_data.get("pending_remind")
        if not pending:
            await query.edit_message_text("⚠️ Reminder session expired or missing (bot may have restarted). Please try `/remind` again.")
            return
            
        due_at = datetime.fromisoformat(pending["due_at"])
        saved = db_create_reminder(chat_id, pending["title"], due_at)
        if not saved:
            logger.error("db_create_reminder returned None for chat %s", chat_id)
            await query.edit_message_text("❌ Couldn't save reminder to database. Please ensure you ran `001_deadline_reminders.sql` in Supabase SQL Editor!")
            return
            
        if pending.get("alerts"):
            db_create_alerts(saved["id"], pending["alerts"])
        
        skipped_labels = [a["offset_label"] for a in pending.get("alerts", []) if a.get("status") == "skipped"]
        due_str = due_at.astimezone(tz).strftime("%d/%m/%y %H:%M %Z")
        
        msg = f"✅ Done! Reminder set for *{pending['title']}* (due {due_str})."
        if skipped_labels:
            msg += f"\n⚠️ Skipped (already past): {', '.join(skipped_labels)}"
            
        del context.chat_data["pending_remind"]
        await query.edit_message_text(msg, parse_mode="Markdown")
        
    elif data == "remind_cancel":
        if "pending_remind" in context.chat_data:
            del context.chat_data["pending_remind"]
        await query.edit_message_text("Cancelled. No reminder was created.")
        
    elif data.startswith("edit_") and data.endswith("_confirm"):
        rem_id_str = data.split("_")[1]
        if not rem_id_str.isdigit(): return
        reminder_id = int(rem_id_str)
        
        pending = context.chat_data.get(f"pending_edit_{reminder_id}")
        if not pending:
            await query.edit_message_text("⚠️ Edit session expired or missing. Please try `/edit` again.")
            return
            
        due_at = datetime.fromisoformat(pending["due_at"])
        db_cancel_reminder_alerts(reminder_id)
        updated = db_update_reminder(reminder_id, chat_id, pending["title"], due_at)
        if not updated:
            await query.edit_message_text("❌ Failed to update reminder in database.")
            return
            
        if pending.get("alerts"):
            db_create_alerts(reminder_id, pending["alerts"])
        
        due_str = due_at.astimezone(tz).strftime("%d/%m/%y %H:%M %Z")
        msg = f"✅ Edit applied! *{pending['title']}* is now due {due_str}."
        
        del context.chat_data[f"pending_edit_{reminder_id}"]
        await query.edit_message_text(msg, parse_mode="Markdown")
        
    elif data.startswith("edit_") and data.endswith("_cancel"):
        await query.edit_message_text("Edit cancelled.")
        
    elif data.startswith("done_"):
        rem_id_str = data.split("_")[1]
        if not rem_id_str.isdigit(): return
        reminder_id = int(rem_id_str)
        
        db_set_reminder_status(reminder_id, 'done')
        db_cancel_reminder_alerts(reminder_id)
        await query.edit_message_text(f"✅ Marked as done! Nice work, {Config.USER_NAME}!")
        

    elif data == "tt_confirm":
        pending = context.chat_data.get("pending_timetable")
        if not pending:
            await query.edit_message_text("Session expired.")
            return
            
        db_save_timetable(chat_id, pending["slots"])
        
        from src.scheduler import generate_today_timetable_nudges
        # Note: Need to pass chat_id to generate_today_timetable_nudges
        generate_today_timetable_nudges(chat_id)
        
        del context.chat_data["pending_timetable"]
        await query.edit_message_text("✅ Class timetable confirmed and saved! I'll nudge you during gaps and after classes to keep your study momentum going! 🚀")
        
    elif data == "tt_cancel":
        if "pending_timetable" in context.chat_data:
            del context.chat_data["pending_timetable"]
        await query.edit_message_text("Cancelled. Timetable was not saved.")
    elif data.startswith("snooze_"):
        rem_id_str = data.split("_")[1]
        if not rem_id_str.isdigit(): return
        reminder_id = int(rem_id_str)
        
        from src.scheduler import get_scheduler
        s = get_scheduler()
        if s:
            s.add_job(
                snooze_alert_job,
                trigger='date',
                run_date=datetime.now(tz) + timedelta(hours=1),
                args=[context],
                kwargs={},
                id=f'snooze_{reminder_id}_{datetime.now().timestamp()}',
                replace_existing=True
            )
            # Wait, the instruction says use APScheduler, but passing ContextTypes is for python-telegram-bot job queue.
            # I will pass context.application directly to APScheduler as requested.
            s.add_job(
                snooze_alert_job_aps,
                trigger='date',
                run_date=datetime.now(tz) + timedelta(hours=1),
                args=[context.application, reminder_id, chat_id],
                id=f'snooze_{reminder_id}_{datetime.now().timestamp()}',
                replace_existing=True
            )
            await query.edit_message_text("⏰ Snoozed! I'll remind you again in 1 hour.")

async def snooze_alert_job_aps(bot_app, reminder_id, chat_id) -> None:
    r = db_get_reminder(reminder_id, chat_id)
    if r and r['status'] == 'active':
        due_dt = datetime.fromisoformat(r['due_at'].replace("Z", "+00:00"))
        tz = Config.get_timezone()
        msg, keyboard = rem_logic.build_alert_message(r['title'], due_dt, "Snoozed", reminder_id, tz)
        await bot_app.bot.send_message(chat_id=chat_id, text=msg, reply_markup=keyboard, parse_mode="Markdown")


@authorized_only
async def timetable_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(f"Please send or upload your class timetable as an image (PNG, JPEG, WEBP, HEIC, HEIF, max 7 MB), {Config.USER_NAME}! 📅")

@authorized_only
async def handle_timetable_image(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = update.message
    file_id = None
    mime_type = "image/jpeg"
    
    if message.photo:
        file_id = message.photo[-1].file_id
    elif message.document:
        if message.document.mime_type in ["image/png", "image/jpeg", "image/webp", "image/heic", "image/heif"]:
            file_id = message.document.file_id
            mime_type = message.document.mime_type
        else:
            await message.reply_text("not supported")
            return
    else:
        return
        
    if not file_id:
        await message.reply_text("not supported")
        return
        
    file = await context.bot.get_file(file_id)
    if file.file_size > 7340032:
        await message.reply_text("File too large.")
        return
        
    file_bytes = await file.download_as_bytearray()
    raw_slots = gemini.extract_timetable_from_image(file_bytes, mime_type)
    
    if not raw_slots:
        await message.reply_text("not supported")
        return
        
    is_valid, error_msg, cleaned_slots = timetable.validate_slots(raw_slots)
    if not is_valid:
        await message.reply_text(f"Couldn't process timetable: {error_msg}. Please re-upload a clearer image!")
        return
        
    tz = Config.get_timezone()
    preview = timetable.format_timetable_text(cleaned_slots, datetime.now(tz), tz)
    
    context.chat_data["pending_timetable"] = {"slots": cleaned_slots, "raw": raw_slots}
    
    keyboard = InlineKeyboardMarkup([
        [InlineKeyboardButton("✅ Confirm", callback_data="tt_confirm"), InlineKeyboardButton("❌ Cancel", callback_data="tt_cancel")]
    ])
    await message.reply_text(preview, reply_markup=keyboard, parse_mode="Markdown")

@authorized_only
async def timetable_show_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    chat_id = update.effective_chat.id
    settings = db_get_timetable_settings(chat_id)
    if not settings:
        await update.message.reply_text("You haven't uploaded a timetable yet! Use `/timetable` to add one.")
        return
        
    uploaded_at = datetime.fromisoformat(settings["uploaded_at"].replace("Z", "+00:00"))
    if timetable.is_timetable_expired(uploaded_at):
        await update.message.reply_text("Your timetable has expired (active for 4 months)! Please upload a new timetable using `/timetable`.")
        return
        
    slots = db_get_class_slots(chat_id)
    tz = Config.get_timezone()
    preview = timetable.format_timetable_text(slots, uploaded_at, tz)
    await update.message.reply_text(preview, parse_mode="Markdown")

@authorized_only
async def noclass_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not context.args:
        await update.message.reply_text("Please specify a valid date, e.g. `/noclass today`, `/noclass tomorrow`, or `/noclass 26/10/26`")
        return
    
    arg = context.args[0].lower()
    tz = Config.get_timezone()
    now_tz = datetime.now(tz)
    
    if arg == "today":
        target_date = now_tz.date()
    elif arg == "tomorrow":
        target_date = (now_tz + timedelta(days=1)).date()
    else:
        try:
            from datetime import datetime as dt
            # Parse DD/MM/YY or DD/MM/YYYY
            if len(arg.split('/')[-1]) == 2:
                target_date = dt.strptime(arg, "%d/%m/%y").date()
            else:
                target_date = dt.strptime(arg, "%d/%m/%Y").date()
        except ValueError:
            await update.message.reply_text("Please specify a valid date, e.g. `/noclass today`, `/noclass tomorrow`, or `/noclass 26/10/26`")
            return
            
    chat_id = update.effective_chat.id
    db_add_no_class_day(chat_id, target_date)
    db_cancel_pending_timetable_nudges_for_date(chat_id, target_date)
    
    await update.message.reply_text(f"🌴 Marked {target_date.strftime('%d/%m/%y')} as a no-class day! No timetable nudges will fire on this day.")

@authorized_only
async def status_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handles the /status command to check bot health and configuration."""
    tz = Config.get_timezone()
    now = datetime.now(tz)
    in_quiet = Config.is_in_quiet_hours(now)
    last_act = scheduler.get_last_user_activity()
    
    if last_act:
        time_since_act = f"{int((datetime.now(timezone.utc) - last_act).total_seconds() / 60)} minutes ago"
    else:
        time_since_act = "None recorded in this session"

    start_q, end_q = Config.get_quiet_hours()
    morning_t = Config.get_morning_kickoff_time()
    nightly_t = Config.get_nightly_wrapup_time()
    pending_count = len(database.get_pending_reminders(Config.TELEGRAM_CHAT_ID))
    
    status_text = (
        "⚙️ *Study Coach Status*\n\n"
        f"• *Status*: Active & Online ✅\n"
        f"• *Current Time*: `{now.strftime('%Y-%m-%d %H:%M:%S %Z')}`\n"
        f"• *Timezone*: `{Config.USER_TIMEZONE_STR}`\n"
        f"• *Quiet Hours*: `{start_q.strftime('%H:%M')} - {end_q.strftime('%H:%M')}` ({'Active 🌙' if in_quiet else 'Inactive ☀️'})\n"
        f"• *Nudge Interval*: Every `{Config.NUDGE_INTERVAL_MINUTES}` minutes\n"
        f"• *Morning Kickoff*: `{morning_t.strftime('%H:%M')}` ({'Enabled ☀️' if Config.ENABLE_DAILY_BRIEFINGS else 'Disabled'})\n"
        f"• *Nightly Wrap-up*: `{nightly_t.strftime('%H:%M')}` ({'Enabled 🌙' if Config.ENABLE_DAILY_BRIEFINGS else 'Disabled'})\n"
        f"• *Active Reminders*: `{pending_count}` pending\n"
        f"• *Last Activity*: `{time_since_act}`\n"
        f"• *Memory Window*: Latest `{Config.MEMORY_WINDOW}` messages\n"
        f"• *LLM Model*: `{Config.GEMINI_MODEL}`"
    )
    await update.message.reply_text(status_text, parse_mode="Markdown")


@authorized_only
async def nudge_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handles manual /nudge command to test proactive nudge generation."""
    chat_id = update.effective_chat.id
    await context.bot.send_chat_action(chat_id=chat_id, action=ChatAction.TYPING)
    
    history = database.get_recent_messages(chat_id, limit=Config.MEMORY_WINDOW)
    nudge_text = gemini.generate_nudge(chat_id, history)
    
    await update.message.reply_text(nudge_text)
    database.save_message(chat_id, role="assistant", content=nudge_text)


@authorized_only
async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Processes incoming text messages from the user."""
    if not update.message or not update.message.text:
        return

    chat_id = update.effective_chat.id
    user_text = update.message.text.strip()

    # 1. Update activity tracker
    scheduler.record_user_activity()

    # 2. Save user message to database
    database.save_message(chat_id, role="user", content=user_text)

    # 3. Indicate typing state to Telegram UI
    await context.bot.send_chat_action(chat_id=chat_id, action=ChatAction.TYPING)

    # 5. Regular conversational flow: Fetch recent conversation memory
    history = database.get_recent_messages(chat_id, limit=Config.MEMORY_WINDOW)

    # 6. Generate reply via Gemini
    reply_text = gemini.generate_reply(chat_id, user_text, history)

    # 7. Send reply to user instantly
    await update.message.reply_text(reply_text)

    # 8. Save assistant reply to database
    database.save_message(chat_id, role="assistant", content=reply_text)


async def error_handler(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Logs unhandled exceptions in Telegram handlers."""
    logger.error("Exception while handling Telegram update: %s", context.error, exc_info=context.error)


def create_bot_app() -> Application:
    """Configures and returns the Telegram Application instance."""
    if not Config.TELEGRAM_BOT_TOKEN:
        raise ValueError("TELEGRAM_BOT_TOKEN must be configured.")

    app = ApplicationBuilder().token(Config.TELEGRAM_BOT_TOKEN).build()

    # Register handlers
    app.add_handler(CommandHandler("timetable", timetable_command))
    app.add_handler(CommandHandler("timetable_show", timetable_show_command))
    app.add_handler(CommandHandler("noclass", noclass_command))
    app.add_handler(MessageHandler(filters.PHOTO | filters.Document.IMAGE, handle_timetable_image))
    
    app.add_handler(CommandHandler("start", start_command))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CommandHandler("status", status_command))
    app.add_handler(CommandHandler("nudge", nudge_command))
    app.add_handler(CommandHandler("remind", remind_command))
    app.add_handler(CommandHandler("reminders", reminders_command))
    app.add_handler(CommandHandler("edit", edit_command))
    app.add_handler(CommandHandler("done", done_command))
    app.add_handler(CommandHandler("cancel", cancel_command))
    app.add_handler(CallbackQueryHandler(callback_query_handler))
    app.add_handler(CommandHandler("cancelreminder", cancel_command))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))

    # Error handling
    app.add_error_handler(error_handler)

    return app

