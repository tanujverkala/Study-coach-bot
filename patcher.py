import os

def patch_scheduler():
    with open("src/scheduler.py", "r", encoding="utf-8") as f:
        sched_content = f.read()

    # Add imports
    sched_content = sched_content.replace(
        "from src import database, gemini",
        "from src import database, gemini\nfrom src.database import db_get_due_pending_timetable_nudges, db_mark_timetable_nudge_skipped, db_get_nearest_active_reminder, db_mark_timetable_nudge_sent, db_is_no_class_day, db_get_timetable_settings, db_get_class_slots, db_insert_timetable_nudges\nfrom src.timetable import compute_daily_nudges, is_timetable_expired, DAY_MAP\nfrom datetime import date"
    )

    new_jobs = """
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
                msg = f"⏰ *Timetable Study Nudge!*\\n\\nHey {Config.USER_NAME}! Perfect time to make progress on **{reminder['title']}** (Due: {due_str})! 🚀\\n\\nLet's get a focused session in right now!"
                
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
"""

    sched_content = sched_content.replace(
        "async def morning_kickoff_job(bot_app: Application) -> None:",
        new_jobs + "\nasync def morning_kickoff_job(bot_app: Application) -> None:"
    )

    sched_content = sched_content.replace(
        "database.save_message(chat_id, role=\"assistant\", content=kickoff_text)",
        "database.save_message(chat_id, role=\"assistant\", content=kickoff_text)\n        generate_today_timetable_nudges(chat_id)"
    )

    job_registration = """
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
"""
    sched_content = sched_content.replace("    return scheduler", job_registration)

    with open("src/scheduler.py", "w", encoding="utf-8") as f:
        f.write(sched_content)

def patch_bot():
    with open("src/bot.py", "r", encoding="utf-8") as f:
        bot_content = f.read()

    # Imports
    bot_content = bot_content.replace(
        "from src.database import (",
        "from src.database import (\n    db_save_timetable, db_get_timetable_settings, db_get_class_slots,\n    db_add_no_class_day, db_cancel_pending_timetable_nudges_for_date,\n    db_is_no_class_day, db_insert_timetable_nudges,\n    db_get_due_pending_timetable_nudges, db_mark_timetable_nudge_sent, db_mark_timetable_nudge_skipped, db_get_nearest_active_reminder,"
    )
    bot_content = bot_content.replace(
        "from src import database, gemini, scheduler, reminders as rem_logic",
        "from src import database, gemini, scheduler, reminders as rem_logic\nfrom src import timetable"
    )
    bot_content = bot_content.replace(
        "from datetime import timedelta",
        "from datetime import timedelta, date\nimport re"
    )

    # Help command text
    bot_content = bot_content.replace(
        "• `/help` — Show this help menu",
        "• `/help` — Show this help menu\\n\\n📅 *Timetable:*\\n• `/timetable` — Upload class timetable\\n• `/timetable_show` — Show timetable\\n• `/noclass <date>` — Mark date as no-class"
    )

    # Handlers
    new_handlers = """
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
"""

    bot_content = bot_content.replace(
        "@authorized_only\nasync def status_command",
        new_handlers + "\n@authorized_only\nasync def status_command"
    )

    # Callback handlers
    callbacks = """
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
"""
    bot_content = bot_content.replace(
        "    elif data.startswith(\"snooze_\"):",
        callbacks + "    elif data.startswith(\"snooze_\"):"
    )

    # Register handlers
    handler_reg = """    app.add_handler(CommandHandler("timetable", timetable_command))
    app.add_handler(CommandHandler("timetable_show", timetable_show_command))
    app.add_handler(CommandHandler("noclass", noclass_command))
    app.add_handler(MessageHandler(filters.PHOTO | filters.Document.IMAGE, handle_timetable_image))
    
    app.add_handler(CommandHandler("start", start_command))"""
    
    bot_content = bot_content.replace(
        "    app.add_handler(CommandHandler(\"start\", start_command))",
        handler_reg
    )

    with open("src/bot.py", "w", encoding="utf-8") as f:
        f.write(bot_content)

if __name__ == "__main__":
    patch_scheduler()
    patch_bot()
