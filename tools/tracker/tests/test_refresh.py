import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from tools.tracker.refresh import begin_refresh, read_state, season_is_idle


NOW = datetime(2026, 12, 31, 18, 0, tzinfo=timezone.utc)


class RefreshGuardTests(unittest.TestCase):
    def test_first_attempt_records_time_and_allows_a_fetch(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "refresh-state.json"
            path.write_text(json.dumps({"lastAttemptAt": None}))
            self.assertEqual(begin_refresh(path, NOW), "run")
            self.assertEqual(read_state(path)["lastAttemptAt"], "2026-12-31T18:00:00Z")

    def test_second_trigger_within_24_hours_skips_before_any_fetch(self):
        fetches = {"count": 0}

        def fake_fetch():
            fetches["count"] += 1

        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "refresh-state.json"
            path.write_text(json.dumps({"lastAttemptAt": None}))
            if begin_refresh(path, NOW) == "run":
                fake_fetch()
            later = NOW + timedelta(hours=3)
            if begin_refresh(path, later) == "run":
                fake_fetch()
            self.assertEqual(fetches["count"], 1)
            self.assertEqual(read_state(path)["lastAttemptAt"], "2026-12-31T18:00:00Z")

    def test_failed_attempt_still_blocks_the_next_trigger(self):
        fetches = {"count": 0}

        def failing_fetch():
            fetches["count"] += 1
            raise RuntimeError("api failed")

        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "refresh-state.json"
            path.write_text(json.dumps({"lastAttemptAt": None}))
            self.assertEqual(begin_refresh(path, NOW), "run")
            with self.assertRaises(RuntimeError):
                failing_fetch()
            later = NOW + timedelta(hours=2)
            if begin_refresh(path, later) == "run":
                failing_fetch()
            self.assertEqual(fetches["count"], 1)

    def test_refresh_is_allowed_again_after_24_hours(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "refresh-state.json"
            path.write_text(json.dumps({"lastAttemptAt": "2026-12-30T18:00:00Z"}))
            self.assertEqual(begin_refresh(path, NOW), "run")

    def test_guard_does_not_call_the_api(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "refresh-state.json"
            path.write_text(json.dumps({"lastAttemptAt": "2026-12-31T12:00:00Z"}))
            with patch("tools.tracker.fetch.getSeason") as fetch:
                self.assertEqual(begin_refresh(path, NOW), "skip")
                fetch.assert_not_called()

    def test_off_season_when_no_games_in_30_days(self):
        latest = {"gamesThrough": "2026-04-06"}
        self.assertTrue(season_is_idle(latest, datetime(2026, 5, 10, tzinfo=timezone.utc)))
        self.assertFalse(season_is_idle({"gamesThrough": "2026-12-30"}, NOW))


if __name__ == "__main__":
    unittest.main()
