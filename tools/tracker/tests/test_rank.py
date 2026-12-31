import unittest

from tools.tracker.rank import fit_strength, rank


def team(team_id, name):
    return {"id": team_id, "name": name}


class RankTests(unittest.TestCase):
    def test_home_win_over_stronger_schedule_ranks_higher(self):
        teams = [team("1", "Alpha"), team("2", "Bravo"), team("3", "Charlie"), team("4", "Delta")]
        games = [
            {"id": "g1", "status": "final", "neutralSite": False, "homeTeamId": "1", "awayTeamId": "2", "homePoints": 80, "awayPoints": 70},
            {"id": "g2", "status": "final", "neutralSite": True, "homeTeamId": "1", "awayTeamId": "3", "homePoints": 75, "awayPoints": 60},
            {"id": "g3", "status": "final", "neutralSite": False, "homeTeamId": "2", "awayTeamId": "4", "homePoints": 90, "awayPoints": 50},
            {"id": "g4", "status": "final", "neutralSite": False, "homeTeamId": "3", "awayTeamId": "4", "homePoints": 70, "awayPoints": 68},
            {"id": "g5", "status": "final", "neutralSite": False, "homeTeamId": "4", "awayTeamId": "1", "homePoints": 55, "awayPoints": 72},
        ]
        config = {"ridge": 1.0, "marginCap": 20, "sigma": 11, "bubbleStrengthRank": 3}
        ranked = rank(teams, games, config)
        self.assertEqual([row["rank"] for row in ranked], [1, 2, 3, 4])
        self.assertEqual(ranked[0]["name"], "Alpha")
        fitted = fit_strength(teams, games, 1.0, 20)
        self.assertGreater(fitted["strength"]["1"], fitted["strength"]["4"])

    def test_non_d1_games_do_not_change_resume(self):
        teams = [team("1", "Alpha"), team("2", "Bravo")]
        games = [
            {"id": "g1", "status": "final", "neutralSite": False, "homeTeamId": "1", "awayTeamId": "2", "homePoints": 70, "awayPoints": 60},
            {"id": "g2", "status": "final", "neutralSite": False, "homeTeamId": "1", "awayTeamId": "99", "homePoints": 120, "awayPoints": 40},
        ]
        config = {"ridge": 1.0, "marginCap": 20, "sigma": 11, "bubbleStrengthRank": 2}
        ranked = rank(teams, games, config)
        alpha = next(row for row in ranked if row["teamId"] == "1")
        self.assertEqual(alpha["d1Games"], 1)


if __name__ == "__main__":
    unittest.main()
