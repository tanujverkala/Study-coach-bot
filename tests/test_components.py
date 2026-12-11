"""Comprehensive test suite for Study Coach Bot components."""

import unittest
from datetime import datetime, time
import pytz
from aiohttp.test_utils import AioHTTPTestCase, unittest_run_loop
from src.config import Config, _parse_time
from src.web import create_web_app
from src import gemini, scheduler


class TestConfigAndQuietHours(unittest.TestCase):
    """Tests for configuration parsing, timezone handling, and quiet hours logic."""

    def test_parse_time(self):
        self.assertEqual(_parse_time("23:00", time(0, 0)), time(23, 0))
        self.assertEqual(_parse_time("07:30", time(0, 0)), time(7, 30))
        self.assertEqual(_parse_time("invalid", time(12, 0)), time(12, 0))
        self.assertEqual(_parse_time("", time(12, 0)), time(12, 0))

    def test_is_in_quiet_hours_overnight(self):
        """Test overnight quiet window (e.g. 23:00 to 07:30)."""
        tz = pytz.timezone("Asia/Kolkata")
        Config.USER_TIMEZONE_STR = "Asia/Kolkata"
        Config.QUIET_HOURS_START_STR = "23:00"
        Config.QUIET_HOURS_END_STR = "07:30"

        # 14:00 (Afternoon - active)
        dt_active = tz.localize(datetime(2026, 8, 28, 14, 0))
        self.assertFalse(Config.is_in_quiet_hours(dt_active))

        # 23:30 (Late night - quiet)
        dt_quiet_night = tz.localize(datetime(2026, 8, 28, 23, 30))
        self.assertTrue(Config.is_in_quiet_hours(dt_quiet_night))

        # 04:00 (Early morning - quiet)
        dt_quiet_morning = tz.localize(datetime(2026, 8, 28, 4, 0))
        self.assertTrue(Config.is_in_quiet_hours(dt_quiet_morning))

        # 08:00 (Morning - active)
        dt_active_morning = tz.localize(datetime(2026, 8, 28, 8, 0))
        self.assertFalse(Config.is_in_quiet_hours(dt_active_morning))

    def test_is_in_quiet_hours_same_day(self):
        """Test same-day quiet window (e.g. 01:00 to 06:00)."""
        tz = pytz.timezone("UTC")
        Config.USER_TIMEZONE_STR = "UTC"
        Config.QUIET_HOURS_START_STR = "01:00"
        Config.QUIET_HOURS_END_STR = "06:00"

        dt_inside = tz.localize(datetime(2026, 8, 28, 3, 0))
        dt_outside = tz.localize(datetime(2026, 8, 28, 12, 0))

        self.assertTrue(Config.is_in_quiet_hours(dt_inside))
        self.assertFalse(Config.is_in_quiet_hours(dt_outside))


    def test_parse_briefing_times(self):
        Config.MORNING_KICKOFF_TIME_STR = "08:15"
        Config.NIGHTLY_WRAPUP_TIME_STR = "22:45"
        self.assertEqual(Config.get_morning_kickoff_time(), time(8, 15))
        self.assertEqual(Config.get_nightly_wrapup_time(), time(22, 45))


class TestGeminiPersonaFormatting(unittest.TestCase):
    """Tests for prompt formatting and persona rules."""

    def test_persona_rules_present(self):
        # Assert key persona requirements exist in SYSTEM_INSTRUCTION
        self.assertIn("cheerful, warm", gemini.SYSTEM_INSTRUCTION.lower())
        self.assertIn("believe", gemini.SYSTEM_INSTRUCTION.lower())          # Believe & Listen First rule
        self.assertIn("anti-sycophancy", gemini.SYSTEM_INSTRUCTION.lower())
        self.assertIn("2–4", gemini.SYSTEM_INSTRUCTION)
        self.assertIn("not a therapist", gemini.SYSTEM_INSTRUCTION.lower())
        # Assert Zero-Promise policy is explicitly enforced
        self.assertIn("zero-promise", gemini.SYSTEM_INSTRUCTION.lower())
        self.assertNotIn("remind him what he promised", gemini.SYSTEM_INSTRUCTION.lower())
        # Assert accountability mode is NOT triggered by default — only by explicit signals
        self.assertNotIn("making excuses", gemini.SYSTEM_INSTRUCTION.lower())

    def test_format_history_for_legacy_sdk(self):
        sample_history = [
            {"role": "user", "content": "I need to study organic chemistry."},
            {"role": "assistant", "content": "Great! Let's start with reaction mechanisms."},
        ]
        formatted = gemini._format_history_for_legacy_sdk(sample_history, "I got distracted.")
        self.assertEqual(len(formatted), 3)
        self.assertEqual(formatted[0]["role"], "user")
        self.assertEqual(formatted[0]["parts"], ["I need to study organic chemistry."])
        self.assertEqual(formatted[1]["role"], "model")
        self.assertEqual(formatted[2]["role"], "user")
        self.assertEqual(formatted[2]["parts"], ["I got distracted."])


class TestSchedulerActivityTracking(unittest.TestCase):
    """Tests for in-memory user activity tracking."""

    def test_record_user_activity(self):
        scheduler.record_user_activity()
        last = scheduler.get_last_user_activity()
        self.assertIsNotNone(last)


class TestWebServerEndpoints(AioHTTPTestCase):
    """Tests for the keep-alive aiohttp web server endpoints."""

    async def get_application(self):
        return create_web_app()

    @unittest_run_loop
    async def test_root_endpoint(self):
        resp = await self.client.request("GET", "/")
        self.assertEqual(resp.status, 200)
        data = await resp.json()
        self.assertEqual(data.get("status"), "online")
        self.assertEqual(data.get("service"), "Study Coach Telegram Bot")

    @unittest_run_loop
    async def test_health_endpoint(self):
        resp = await self.client.request("GET", "/health")
        self.assertEqual(resp.status, 200)
        data = await resp.json()
        self.assertEqual(data.get("status"), "healthy")
        self.assertIn("timestamp", data)
        self.assertIn("in_quiet_hours", data)
        self.assertIn("timezone", data)


class TestReminderExtraction(unittest.TestCase):
    """Tests for deadline reminder extraction via Gemini."""

    def test_non_deadline_returns_none_or_dict(self):
        # Casual messages should return None (no clear deadline info)
        res = gemini.extract_deadline_info("I am reading a book on computer networks.")
        # May return None or a dict with missing fields — should not raise
        self.assertTrue(res is None or isinstance(res, dict))

    def test_deadline_extraction_live(self):
        # Verify deadline parsing returns correct structure
        res = gemini.extract_deadline_info("DBMS assignment due 26/10/26 23:59")
        if res:  # If API key is active and model responds
            self.assertIn("title", res)
            self.assertIn("date", res)
            self.assertIn("time", res)
            # Date should be in DD/MM/YY format
            if res["date"]:
                parts = res["date"].split("/")
                self.assertEqual(len(parts), 3)


class TestTimetableLogic(unittest.TestCase):
    """Tests for class timetable validation, expiry calculation, and nudge rules."""

    def test_validate_slots_success(self):
        from src import timetable
        raw = [
            {"day": "Mon", "start": "09:00", "end": "10:00", "name": "DBMS"},
            {"day": "Mon", "start": "11:30", "end": "12:30", "name": "OS"}
        ]
        valid, msg, cleaned = timetable.validate_slots(raw)
        self.assertTrue(valid)
        self.assertEqual(len(cleaned), 2)
        self.assertEqual(cleaned[0]["day_of_week"], 0)

    def test_validate_slots_overlap_failure(self):
        from src import timetable
        raw = [
            {"day": "Mon", "start": "09:00", "end": "10:30", "name": "DBMS"},
            {"day": "Mon", "start": "10:00", "end": "11:30", "name": "OS"}
        ]
        valid, msg, cleaned = timetable.validate_slots(raw)
        self.assertFalse(valid)
        self.assertIn("Overlapping", msg)

    def test_is_timetable_expired(self):
        from datetime import datetime, timezone, timedelta
        from src import timetable
        now = datetime.now(timezone.utc)
        recent = now - timedelta(days=30)
        old = now - timedelta(days=121)
        self.assertFalse(timetable.is_timetable_expired(recent, now))
        self.assertTrue(timetable.is_timetable_expired(old, now))

    def test_compute_daily_nudges(self):
        from datetime import date, time, datetime, timezone
        import pytz
        from src import timetable
        tz = pytz.timezone("Asia/Kolkata")
        slots = [
            {"day_of_week": 0, "start_time": "09:00", "end_time": "10:00", "name": "DBMS"},
            {"day_of_week": 0, "start_time": "12:00", "end_time": "13:00", "name": "OS"}
        ]
        target_date = date(2026, 10, 26)
        quiet_start = time(1, 0)
        quiet_end = time(9, 0)
        future_now = datetime(2026, 10, 25, 0, 0, tzinfo=timezone.utc)
        nudges = timetable.compute_daily_nudges(slots, target_date, tz, quiet_start, quiet_end, now=future_now)
        self.assertTrue(len(nudges) <= 2)
        # Gap is 2 hours (> 1hr), so gap nudge should exist
        gap_nudges = [n for n in nudges if n["kind"] == "gap"]
        self.assertEqual(len(gap_nudges), 1)


if __name__ == "__main__":
    unittest.main()
