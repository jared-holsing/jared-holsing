import json
import tempfile
import unittest
from pathlib import Path

from tools.tracker.tests.fixtures import fake_latest
from tools.tracker.validate import ValidationError, publish_if_valid, validate_latest

CONFIG = {"minTeams": 350, "maxTeams": 380, "fieldSize": 76}


class ValidateTests(unittest.TestCase):
    def test_good_file_passes(self):
        validate_latest(fake_latest(), CONFIG)

    def _assert_rejected_and_live_kept(self, mutator):
        live = fake_latest()
        bad = fake_latest()
        mutator(bad)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "latest.json"
            path.write_text(json.dumps(live))
            with self.assertRaises(ValidationError):
                publish_if_valid(path, bad, CONFIG)
            kept = json.loads(path.read_text())
            self.assertEqual(kept["generatedAt"], live["generatedAt"])
            self.assertEqual(len(kept["teams"]), 360)

    def test_too_few_teams_does_not_replace_live_file(self):
        def mutate(payload):
            payload["teams"] = payload["teams"][:349]
            for index, team in enumerate(payload["teams"], start=1):
                team["rank"] = index
        self._assert_rejected_and_live_kept(mutate)

    def test_missing_conference_does_not_replace_live_file(self):
        def mutate(payload):
            payload["teams"][0]["conferenceId"] = ""
        self._assert_rejected_and_live_kept(mutate)

    def test_duplicate_rank_does_not_replace_live_file(self):
        def mutate(payload):
            payload["teams"][1]["rank"] = 1
        self._assert_rejected_and_live_kept(mutate)

    def test_wrong_field_size_does_not_replace_live_file(self):
        def mutate(payload):
            outsider = next(team for team in payload["teams"] if team["status"] == "out")
            outsider["status"] = "atLarge"
        self._assert_rejected_and_live_kept(mutate)

    def test_missing_automatic_bid_does_not_replace_live_file(self):
        def mutate(payload):
            leader = next(team for team in payload["teams"] if team["status"] == "leader")
            leader["status"] = "out"
            extra = next(team for team in payload["teams"] if team["status"] == "out")
            extra["status"] = "atLarge"
        self._assert_rejected_and_live_kept(mutate)

    def test_earlier_games_through_does_not_replace_live_file(self):
        def mutate(payload):
            payload["gamesThrough"] = "2026-12-01"
        self._assert_rejected_and_live_kept(mutate)

    def test_secret_does_not_replace_live_file(self):
        def mutate(payload):
            payload["note"] = "Bearer abcdefghijklmnopqrstuvwxyz"
        self._assert_rejected_and_live_kept(mutate)

    def test_raw_response_does_not_replace_live_file(self):
        def mutate(payload):
            payload["teams"][0]["homeTeamEloStart"] = 1500
        self._assert_rejected_and_live_kept(mutate)


if __name__ == "__main__":
    unittest.main()
