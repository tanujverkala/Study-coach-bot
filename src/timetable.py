import logging
from datetime import datetime, timedelta, time, date, timezone
from typing import Optional
from src.config import Config
from src.reminders import adjust_for_quiet_hours

logger = logging.getLogger("StudyCoachBot.Timetable")

DAY_MAP = {"Mon": 0, "Tue": 1, "Wed": 2, "Thu": 3, "Fri": 4, "Sat": 5, "Sun": 6}
DAY_NAMES = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def validate_slots(raw_slots: list[dict]) -> tuple[bool, str, list[dict]]:
    """
    Validates extracted slots from Gemini Vision.
    """
    if not isinstance(raw_slots, list) or len(raw_slots) == 0:
        return False, "Timetable is empty or could not be read.", []
        
    cleaned_slots = []
    
    for item in raw_slots:
        if not isinstance(item, dict):
            return False, "Invalid slot format.", []
            
        day = item.get("day")
        start = item.get("start")
        end = item.get("end")
        name = item.get("name")
        
        if day not in DAY_MAP:
            return False, f"Invalid day format: {day}", []
            
        if not isinstance(start, str) or not isinstance(end, str):
            return False, "Time must be a string.", []
            
        if not isinstance(name, str) or not name.strip():
            return False, "Class name cannot be empty.", []
            
        try:
            start_t = datetime.strptime(start, "%H:%M").time()
            end_t = datetime.strptime(end, "%H:%M").time()
        except ValueError:
            return False, "Time must be in HH:MM format.", []
            
        if start_t >= end_t:
            return False, f"Start time {start} must be strictly before end time {end}.", []
            
        cleaned_slots.append({
            "day_of_week": DAY_MAP[day],
            "day_name": day,
            "start_time": start,
            "end_time": end,
            "name": name.strip()
        })
        
    # Group by day and check for overlaps
    from collections import defaultdict
    slots_by_day = defaultdict(list)
    for slot in cleaned_slots:
        slots_by_day[slot["day_of_week"]].append(slot)
        
    for day_idx, day_slots in slots_by_day.items():
        day_slots.sort(key=lambda x: x["start_time"])
        for i in range(1, len(day_slots)):
            prev = day_slots[i-1]
            curr = day_slots[i]
            if prev["end_time"] > curr["start_time"]:
                return False, f"Overlapping slots found on {prev['day_name']} between {prev['name']} and {curr['name']}.", []
                
    return True, "", cleaned_slots


def is_timetable_expired(uploaded_at: datetime, now: Optional[datetime] = None) -> bool:
    """
    Checks if a timetable has expired (active for 120 days).
    """
    if now is None:
        now = datetime.now(timezone.utc)
    return now >= uploaded_at + timedelta(days=120)


def format_timetable_text(slots: list[dict], uploaded_at: datetime, tz) -> str:
    """
    Formats the timetable into a clear user-facing text message.
    """
    from collections import defaultdict
    slots_by_day = defaultdict(list)
    for slot in slots:
        slots_by_day[slot["day_of_week"]].append(slot)
        
    lines = ["📅 Class Timetable\n"]
    
    for day_idx in range(7):
        if day_idx in slots_by_day:
            day_name = DAY_NAMES[day_idx]
            lines.append(f"{day_name}:")
            
            day_slots = slots_by_day[day_idx]
            day_slots.sort(key=lambda x: x["start_time"])
            
            for slot in day_slots:
                lines.append(f"  • {slot['start_time']} - {slot['end_time']}: {slot['name']}")
            lines.append("")
            
    expiry_dt = uploaded_at.astimezone(tz) + timedelta(days=120)
    expiry_str = expiry_dt.strftime("%d/%m/%y")
    tz_str = tz.zone if hasattr(tz, 'zone') else str(tz)
    # Some basic replacements for common pytz tz zone string format issues, if any, otherwise just use tz_str
    # E.g. Asia/Kolkata -> IST if wanted, but using tz_str is fine as per spec.
    lines.append(f"Active until: {expiry_str} ({tz_str})")
    
    return "\n".join(lines).strip()


def compute_daily_nudges(slots_for_day: list[dict], target_date: date, tz, quiet_start: time, quiet_end: time, now: Optional[datetime] = None) -> list[dict]:
    """
    Computes candidate nudges for a given day according to rules.
    """
    if not slots_for_day:
        return []
        
    if now is None:
        now = datetime.now(timezone.utc)
        
    slots_for_day = sorted(slots_for_day, key=lambda x: x["start_time"])
    is_heavy = len(slots_for_day) >= 4
    
    candidates = []
    
    # Candidate gap nudges
    for i in range(len(slots_for_day) - 1):
        slot_a = slots_for_day[i]
        slot_b = slots_for_day[i+1]
        
        a_end_time = datetime.strptime(slot_a["end_time"], "%H:%M").time()
        b_start_time = datetime.strptime(slot_b["start_time"], "%H:%M").time()
        
        a_end_dt = datetime.combine(target_date, a_end_time).replace(tzinfo=tz)
        b_start_dt = datetime.combine(target_date, b_start_time).replace(tzinfo=tz)
        
        gap_minutes = (b_start_dt - a_end_dt).total_seconds() / 60.0
        
        if gap_minutes > 60:
            nudge_dt = a_end_dt + timedelta(minutes=20)
            candidates.append({
                "kind": "gap",
                "fire_dt": nudge_dt,
                "gap_minutes": gap_minutes
            })
            
    # Candidate after-last-class nudge
    last_slot = slots_for_day[-1]
    l_end_time = datetime.strptime(last_slot["end_time"], "%H:%M").time()
    l_end_dt = datetime.combine(target_date, l_end_time).replace(tzinfo=tz)
    
    delay = 70 if is_heavy else 40
    after_nudge_dt = l_end_dt + timedelta(minutes=delay)
    
    candidates.append({
        "kind": "after_last_class",
        "fire_dt": after_nudge_dt
    })
    
    # Selection & Cap (Max 2 nudges per day)
    if len(candidates) > 2:
        gap_candidates = [c for c in candidates if c["kind"] == "gap"]
        gap_candidates.sort(key=lambda x: x["gap_minutes"], reverse=True)
        selected_candidates = gap_candidates[:2]
    else:
        selected_candidates = candidates
        
    results = []
    for candidate in selected_candidates:
        fire_utc = adjust_for_quiet_hours(candidate["fire_dt"], tz, quiet_start, quiet_end)
        
        status = "skipped" if fire_utc <= now else "pending"
        
        results.append({
            "date": target_date.isoformat(),
            "fire_at": fire_utc,
            "kind": candidate["kind"],
            "status": status
        })
        
    results.sort(key=lambda x: x["fire_at"])
    return results
