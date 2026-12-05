"""History > Greatest Teams (core/greatest_teams_view.py): team seasons against their own league, old and new
archives mixed, the team-season card."""
import unittest

from core.greatest_teams_view import greatest_teams_view, team_season_card


def standing(team, w, l, ppg, oppg, rnd="Playoff"):
    return {"team": team, "wins": w, "losses": l, "ppg": ppg, "oppg": oppg, "diff": round(ppg - oppg, 1),
            "playoff_round": rnd}


def old_entry(season=1, year=2002):
    return {"stagione": season, "anno": year, "campione": "Alpha", "mvp_finali": "Ace",
            "premi": {"mvp": "Ace", "dpoy": "Wall", "all_nba_1st": ["Ace", "Other"], "all_defensive": ["Wall"]},
            "standings": [standing("Alpha", 60, 22, 101.0, 92.0, "Campione NBA 🏆"),
                          standing("Beta", 41, 41, 96.0, 96.0, "Finali NBA"),
                          standing("Gamma", 22, 60, 91.0, 100.0, "Lottery")]}


def new_entry(season=2, year=2003):
    e = old_entry(season, year)
    e["team_seasons"] = {
        "Alpha": {"net": 8.5, "rel_ortg": 4.0, "rel_drtg": 4.5, "ortg": 106.0, "drtg": 97.5, "pace": 92.0,
                  "players": [{"name": "Ace", "pos": "SF", "gp": 80, "min": 3000, "mpg": 37.5, "pts_pg": 27.0,
                               "reb_pg": 7.0, "ast_pg": 6.0, "ts_pct": 58.0, "bpm": 8.1, "vorp": 6.5, "ws": 14.2}]},
        "Beta": {"net": 0.0, "rel_ortg": 0.0, "rel_drtg": 0.0, "ortg": 102.0, "drtg": 102.0, "pace": 93.0,
                 "players": []},
        "Gamma": {"net": -8.5, "rel_ortg": -4.0, "rel_drtg": -4.5, "ortg": 98.0, "drtg": 106.5, "pace": 94.0,
                  "players": []},
    }
    return e


def careers():
    return {"ace": [{"stagione": 1, "squadra": "Alpha", "nome": "Ace", "ruolo": "SF", "gp": 78,
                     "stats_rs": {"ppg": 26.0, "rpg": 7.5, "apg": 5.0}}],
            "wall": [{"stagione": 1, "squadra": "Alpha", "nome": "Wall", "ruolo": "C", "gp": 80,
                      "stats_rs": {"ppg": 8.0, "rpg": 12.0, "apg": 1.0}}],
            "gone": [{"stagione": 1, "squadra": "Beta", "nome": "Gone", "ruolo": "PG", "gp": 70,
                      "stats_rs": {"ppg": 15.0, "rpg": 3.0, "apg": 7.0}}]}


class GreatestTeams(unittest.TestCase):
    def test_new_and_old_rows_mixed(self):
        view = greatest_teams_view([old_entry(), new_entry()], "Gamma")
        rows = view["rows"]
        self.assertEqual(len(rows), 6)
        old = [r for r in rows if r["season"] == 1]
        new = [r for r in rows if r["season"] == 2]
        self.assertTrue(all(r["est"] for r in old))
        self.assertFalse(any(r["est"] for r in new))
        alpha_new = next(r for r in new if r["team"] == "Alpha")
        self.assertEqual((alpha_new["off"], alpha_new["dfn"], alpha_new["net"]), (4.0, 4.5, 8.5))
        self.assertEqual([p["id"] for p in view["periods"]], ["2000s"])
        self.assertTrue(next(r for r in rows if r["team"] == "Gamma")["is_user_team"])
        alpha_old = next(r for r in old if r["team"] == "Alpha")
        self.assertTrue(alpha_old["champion"])
        self.assertEqual(alpha_old["label"], "2002-03")
        self.assertTrue(next(r for r in old if r["team"] == "Beta")["finals"])

    def test_relative_off_def_old(self):
        rows = greatest_teams_view([old_entry()], None)["rows"]
        by = {r["team"]: r for r in rows}
        self.assertEqual(max(rows, key=lambda r: r["dfn"])["team"], "Alpha")
        self.assertAlmostEqual(sum(r["dfn"] for r in rows), 0.0, delta=0.05)
        self.assertAlmostEqual(by["Alpha"]["off"], 101.0 - 96.0, delta=0.05)
        self.assertEqual(by["Alpha"]["net"], 9.0)

    def test_card_from_careers_when_no_archive(self):
        card = team_season_card([old_entry()], careers(), 1, "Alpha", None)
        self.assertFalse(card["players_split"])
        self.assertEqual({p["name"] for p in card["players"]}, {"Ace", "Wall"})
        self.assertEqual(card["numbers"]["ppg"], 101.0)

    def test_card_from_archive(self):
        card = team_season_card([new_entry()], careers(), 2, "Alpha", None)
        self.assertTrue(card["players_split"])
        self.assertEqual(card["players"][0]["bpm"], 8.1)
        self.assertEqual(card["numbers"]["rel_drtg"], 4.5)

    def test_card_awards(self):
        card = team_season_card([old_entry()], careers(), 1, "Alpha", None)
        awards = {(a["award"], a["player"]) for a in card["awards"]}
        self.assertIn(("MVP", "Ace"), awards)
        self.assertIn(("Finals MVP", "Ace"), awards)
        self.assertIn(("All-League 1st", "Ace"), awards)
        self.assertIn(("Defensive Player", "Wall"), awards)
        self.assertNotIn(("All-League 1st", "Other"), awards)

    def test_row_carries_seed(self):
        entry = old_entry()
        entry["standings"][0]["conf_seed"] = 1
        rows = {r["team"]: r for r in greatest_teams_view([entry], None)["rows"]}
        self.assertEqual(rows["Alpha"]["seed"], 1)
        self.assertIsNone(rows["Beta"]["seed"])

    def test_card_missing(self):
        self.assertIsNone(team_season_card([old_entry()], {}, 9, "Alpha", None))
        self.assertIsNone(team_season_card([old_entry()], {}, 1, "Nobody", None))

    def test_old_entries_tolerated(self):
        history = [{"stagione": 1}, {"stagione": 2, "standings": [{"team": "X"}, "junk", {"team": "Y", "wins": 10,
                                                                                         "losses": 5}]},
                   "junk", {"stagione": 3, "standings": [{"team": "Z", "wins": 3, "losses": 1, "ppg": 99.0}]}]
        view = greatest_teams_view(history, None, starting_year=2002)
        teams = {r["team"]: r for r in view["rows"]}
        self.assertEqual(set(teams), {"Y", "Z"})
        self.assertIsNone(teams["Y"]["net"])
        self.assertEqual(teams["Y"]["year"], 2003)
        self.assertEqual(teams["Z"]["off"], 0.0)


class GreatestTeamsRoutes(unittest.TestCase):
    def setUp(self):
        import server
        from types import SimpleNamespace
        from unittest import mock
        self.server = server
        self._saved = server.SIMULATION_TOURNAMENT
        server.SIMULATION_TOURNAMENT = SimpleNamespace(squadra_giocatore=None, starting_year=2002)
        files = {"league_history.json": [old_entry(), new_entry()], "player_careers.json": careers()}
        patcher = mock.patch.object(server, "_read_historical_json", lambda name, default: files.get(name, default))
        patcher.start()
        self.addCleanup(patcher.stop)
        self.client = server.app.test_client()

    def tearDown(self):
        self.server.SIMULATION_TOURNAMENT = self._saved

    def test_routes(self):
        rows = self.client.get("/api/history/greatest-teams").get_json()["rows"]
        self.assertEqual(len(rows), 6)
        card = self.client.get("/api/history/team-season?season=1&team=Alpha").get_json()
        self.assertEqual(card["row"]["team"], "Alpha")
        self.assertEqual(self.client.get("/api/history/team-season?season=7&team=Alpha").status_code, 404)


if __name__ == "__main__":
    unittest.main()
