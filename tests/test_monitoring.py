import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from app.monitoring import (
    append_monitor_log,
    clear_hls_state,
    cleanup_monitor_logs,
    configure_monitoring,
    get_hls_states,
    list_monitor_log_dates,
    monitor_log_path,
    update_hls_state,
)


class MonitoringTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        configure_monitoring(Path(self.temp_dir.name), "UTC")

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_hls_state_can_be_updated_and_cleared(self):
        update_hls_state("recording-1", channel="Test channel", active_downloads=2)
        update_hls_state("recording-1", lost_segments=1)
        state = get_hls_states()
        self.assertEqual(len(state), 1)
        self.assertEqual(state[0]["channel"], "Test channel")
        self.assertEqual(state[0]["active_downloads"], 2)
        self.assertEqual(state[0]["lost_segments"], 1)
        cleared = clear_hls_state("recording-1")
        self.assertEqual(cleared["recording_id"], "recording-1")
        self.assertEqual(get_hls_states(), [])

    def test_monitor_log_is_jsonl_and_date_indexed(self):
        append_monitor_log("snapshot", {"active_recordings": 1, "channel": "央视综合"})
        dates = list_monitor_log_dates()
        self.assertEqual(len(dates), 1)
        path = monitor_log_path(dates[0])
        entries = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0]["type"], "snapshot")
        self.assertEqual(entries[0]["data"]["active_recordings"], 1)
        self.assertEqual(entries[0]["data"]["channel"], "央视综合")

    def test_invalid_log_date_is_rejected(self):
        with self.assertRaises(ValueError):
            monitor_log_path("../2026-12-13")

    def test_monitor_logs_older_than_seven_days_are_removed(self):
        today = datetime.now(timezone.utc).date()
        old_day = today - timedelta(days=7)
        retained_day = today - timedelta(days=6)
        old_path = Path(self.temp_dir.name) / f"hls-monitor-{old_day:%Y-%m-%d}.jsonl"
        retained_path = Path(self.temp_dir.name) / f"hls-monitor-{retained_day:%Y-%m-%d}.jsonl"
        old_path.write_text("{}\\n", encoding="utf-8")
        retained_path.write_text("{}\\n", encoding="utf-8")
        cleanup_monitor_logs(7)
        self.assertFalse(old_path.exists())
        self.assertTrue(retained_path.exists())
        self.assertEqual(list_monitor_log_dates(), [f"{retained_day:%Y-%m-%d}"])


if __name__ == "__main__":
    unittest.main()
