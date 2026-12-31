import unittest

from tools.tracker.project import project
from tools.tracker.tests.fixtures import ranking, sample_league, team


class ProjectTests(unittest.TestCase):
    def setUp(self):
        self.teams, self.rankings, _ = sample_league()
        self.config = {"fieldSize": 6, "leaderRule": "rank"}
        self.overrides = {"clinched": {}, "ineligible": [], "actualField": []}

    def by_name(self, result, name):
        return next(row for row in result["teams"] if row["name"] == name)

    def test_leader_below_cutoff_still_gets_automatic_bid(self):
        # West leader is Hilltop? Ranks: Harbor 1 ... Founders 9.
        # With field size 6 and 3 automatic bids, at-large spots = 3.
        # Leaders by rank: Harbor (A), Redfield (B), New Orchard (C, rank 7).
        # New Orchard is below the eventual cutoff but still in as leader.
        result = project(self.teams, self.rankings, self.overrides, self.config)
        leader = self.by_name(result, "New Orchard")
        self.assertEqual(leader["status"], "leader")
        self.assertGreater(leader["rank"], result["cutoffRank"])
        field_ids = {row["teamId"] for row in result["field"]}
        self.assertIn(leader["teamId"], field_ids)

    def test_clinched_team_need_not_be_top_ranked(self):
        overrides = {"clinched": {"A": "Lakeside"}, "ineligible": [], "actualField": []}
        result = project(self.teams, self.rankings, overrides, self.config)
        self.assertEqual(self.by_name(result, "Lakeside")["status"], "clinched")
        self.assertEqual(self.by_name(result, "Harbor College")["status"], "atLarge")

    def test_ineligible_team_cannot_lead_or_receive_at_large(self):
        overrides = {
            "clinched": {},
            "ineligible": [{"name": "Harbor College"}],
            "actualField": [],
        }
        result = project(self.teams, self.rankings, overrides, self.config)
        harbor = self.by_name(result, "Harbor College")
        self.assertTrue(harbor["ineligible"])
        self.assertEqual(harbor["status"], "out")
        self.assertEqual(self.by_name(result, "Pine State")["status"], "leader")

    def test_rank_ties_break_by_name_for_leader(self):
        teams = [
            team("1", "Zed College", "A", "North"),
            team("2", "Alpha College", "A", "North"),
            team("3", "Other", "B", "South"),
        ]
        rankings = [
            {"teamId": "1", "rank": 1, "score": 5, "name": "Zed College"},
            {"teamId": "2", "rank": 1, "score": 5, "name": "Alpha College"},
            {"teamId": "3", "rank": 2, "score": 1, "name": "Other"},
        ]
        # Rank numbers are unique in production; this checks name order if ranks match.
        result = project(teams, rankings, self.overrides, {"fieldSize": 2, "leaderRule": "rank"})
        self.assertEqual(self.by_name(result, "Alpha College")["status"], "leader")

    def test_standings_rule_prefers_conference_record(self):
        config = {"fieldSize": 6, "leaderRule": "standings"}
        result = project(self.teams, self.rankings, self.overrides, config)
        # Redfield is already top rank and best record in South.
        # In West, New Orchard and Hilltop are both 5-5; rank breaks the tie.
        self.assertEqual(self.by_name(result, "New Orchard")["status"], "leader")
        # Make Hilltop clearly better in conference play.
        self.teams[7]["conferenceRecord"] = "8-2"
        self.teams[6]["conferenceRecord"] = "4-6"
        result = project(self.teams, self.rankings, self.overrides, config)
        self.assertEqual(self.by_name(result, "Hilltop")["status"], "leader")
        self.assertEqual(self.by_name(result, "New Orchard")["status"], "out")


if __name__ == "__main__":
    unittest.main()
