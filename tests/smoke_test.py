"""End-to-end smoke test verifying initialization and shutdown lifecycle."""

import asyncio
import unittest
from unittest.mock import patch, MagicMock
from src.config import Config
from src.web import start_web_server
from src.scheduler import create_scheduler


class TestSmokeLifecycle(unittest.IsolatedAsyncioTestCase):
    """Smoke test for application lifecycle components."""

    async def test_web_server_startup_and_cleanup(self):
        """Test that the keep-alive web server binds and cleans up properly."""
        runner = await start_web_server(host="127.0.0.1", port=8888)
        self.assertIsNotNone(runner)
        await runner.cleanup()

    @patch("src.database.get_recent_messages")
    @patch("src.gemini.generate_nudge")
    async def test_scheduler_lifecycle(self, mock_gemini, mock_db):
        """Test scheduler initialization, job registration, and shutdown."""
        mock_db.return_value = [{"role": "user", "content": "studying math"}]
        mock_gemini.return_value = "Keep going with math!"

        mock_bot_app = MagicMock()
        scheduler = create_scheduler(mock_bot_app)
        job_ids = [j.id for j in scheduler.get_jobs()]
        self.assertIn("study_nudge_job", job_ids)
        self.assertIn("morning_kickoff_job", job_ids)
        self.assertIn("nightly_wrapup_job", job_ids)
        self.assertIn("deadline_alert_check_job", job_ids)
        self.assertIn("timetable_nudge_check_job", job_ids)
        self.assertEqual(len(job_ids), 5)

        scheduler.start()
        self.assertTrue(scheduler.running)
        scheduler.shutdown(wait=False)
        self.assertFalse(scheduler.running)


if __name__ == "__main__":
    unittest.main()
