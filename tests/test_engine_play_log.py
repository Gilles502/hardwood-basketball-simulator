"""The play-by-play log of a watched game (Courtside Live): it must not change the game, it carries a court position for
every shot, and its per-play stat deltas add up to the final box score."""
import copy
from collections import Counter, defaultdict
import dataclasses
import os
import random
import shutil
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import main
from core import db_manager, paths
from core.game_engine import Partita
from core.league.builder import build_league_db
from core.league.schema import load_league

TEAMS = []


def setUpModule():
    """Loads the built-in fictional league into a temp DB: never the active data/nba_sim.db."""
    global _TMP
    main.main_log.disabled = True
    _TMP = tempfile.mkdtemp(prefix="hardwood_play_log_")
    db = os.path.join(_TMP, "league.db")
    build_league_db(load_league(paths.game_path("data", "leagues", "fictional_2002", "league.json")), db)
    with mock.patch.object(db_manager, "DB_NAME", db):
        teams, _fa = main.caricamento_squadre()
    TEAMS.extend(teams)


def tearDownModule():
    main.main_log.disabled = False
    shutil.rmtree(_TMP, ignore_errors=True)


def pair(seed):
    return TEAMS[(2 * seed) % len(TEAMS)], TEAMS[(2 * seed + 1) % len(TEAMS)]


def play(seed, log):
    """Plays one game on fresh copies of a pair of teams, so every run starts from the same state."""
    home, away = (copy.deepcopy(t) for t in pair(seed))
    random.seed(seed)
    game = Partita(home, away, enable_play_log=log)
    home.partita = away.partita = game
    game.gioca()
    return game


def outcome(game):
    box = {team: {line['nome']: dataclasses.asdict(line['game_stats']) for line in lines}
           for team, lines in game.final_box_scores.items()}
    return dict(game.punteggio), box


class PlayLogDoesNotChangeTheGame(unittest.TestCase):
    def test_play_log_does_not_change_game(self):
        for seed in (1, 2, 3, 4, 5, 6):
            self.assertEqual(outcome(play(seed, log=False)), outcome(play(seed, log=True)), f"seed {seed}")


LOG_GAMES = []


def log_games():
    """30 watched games (seeds 1-30) plus the first later one that goes to overtime, played once for every test.
    Seeds do not repeat across processes (string hashing), so the overtime game is searched, not hard-coded."""
    if not LOG_GAMES:
        LOG_GAMES.extend(play(seed, log=True) for seed in range(1, 31))
        for seed in range(31, 600):
            if any(len(q) > 4 for q in LOG_GAMES[-1].punteggi_quarti.values()):
                break
            LOG_GAMES.append(play(seed, log=True))
    return LOG_GAMES


def is_field_goal(e):
    if e["event_type"] == "miss":
        return True
    return e["event_type"] == "score" and bool(e["player"]) and "Free Throws" not in e["detail"]


def box_lines(game):
    return [(team, line["nome"], line["game_stats"]) for team, lines in game.final_box_scores.items() for line in lines]


def count(game, team, name, pred):
    return sum(1 for e in game.play_log if e["team"] == team and e["player"] == name and pred(e))


class PlayLogEvents(unittest.TestCase):
    def test_every_field_goal_attempt_has_a_shot(self):
        for game in log_games():
            for e in game.play_log:
                if is_field_goal(e):
                    self.assertIn("shot", e, e)
                    three = "3PT" in e["detail"] or "3-pointer" in e["detail"]
                    self.assertEqual(e["shot"]["pts"] == 3, three, e)

    def test_misses_plus_makes_equal_fga(self):
        for game in log_games():
            for team, name, g in box_lines(game):
                self.assertEqual(count(game, team, name, is_field_goal), g.tiri_tentati_2 + g.tiri_tentati_3, name)

    def test_fouls_are_logged(self):
        for game in log_games():
            for team, name, g in box_lines(game):
                self.assertEqual(count(game, team, name, lambda e: e["event_type"] == "foul"), g.falli_commessi, name)

    def test_foul_lines_are_english(self):
        details = {e["detail"].split(" (")[0].split(" on ")[0] for g in log_games() for e in g.play_log if e["event_type"] == "foul"}
        self.assertLessEqual(details, {"Shooting foul", "Personal foul"}, details)
        reasons = {e["detail"] for g in log_games() for e in g.play_log if e["detail"].startswith("Personal foul")}
        self.assertFalse([r for r in reasons if "rimbalzo" in r], reasons)

    def test_feed_assist_is_credited(self):
        for game in log_games():
            for team, name, g in box_lines(game):
                assists = sum(1 for e in game.play_log
                              if e["team"] == team and e["event_type"] == "score" and e.get("assist_by") == name)
                self.assertEqual(assists, g.assist, name)

    def test_tiebreak_point_is_logged(self):
        game = log_games()[0]
        home = game.squadra_casa.nome
        before = game.punteggio[home]
        game._award_tiebreak_point()
        last = game.play_log[-1]
        self.assertEqual((last["event_type"], last["team"], last["player"]), ("score", home, ""))
        self.assertEqual(last["score"][home], before + 1)
        self.assertIsNone(last["highlight_tag"])
        self.assertEqual(last["commentary"], "Tie-break point")

    def test_repeat_matchup_gets_fresh_commentary(self):
        """Two games between the same teams in the same year (a playoff series) must not replay the same lines."""
        first, second = play(1, log=True), play(1, log=True)
        self.assertEqual(outcome(first), outcome(second))
        spots = lambda g: [e["shot"]["x"] for e in g.play_log if "shot" in e][:10]
        self.assertNotEqual(spots(first), spots(second))


def box_fields(g):
    """Final box line in the keys the play log's stat deltas use."""
    return {
        "pts": g.punti, "fgm": g.tiri_fatti_2 + g.tiri_fatti_3, "fga": g.tiri_tentati_2 + g.tiri_tentati_3,
        "tpm": g.tiri_fatti_3, "tpa": g.tiri_tentati_3, "ftm": g.punti_liberi, "fta": g.tiri_liberi_tentati,
        "reb": g.rimbalzi, "oreb": g.oreb, "ast": g.assist, "stl": g.steals, "blk": g.blocks,
        "to": g.turnover, "pf": g.falli_commessi,
    }


class PlayLogStatDeltas(unittest.TestCase):
    def test_deltas_sum_to_final_box(self):
        overtime_games = 0
        for game in log_games():
            overtime_games += any(e["quarter"] > 4 for e in game.play_log)
            totals = defaultdict(Counter)
            for e in game.play_log:
                self.assertIn("stats", e)
                for team, players in e["stats"].items():
                    for name, delta in players.items():
                        totals[(team, name)].update(delta)
            for team, name, g in box_lines(game):
                self.assertEqual(dict(+totals[(team, name)]), dict(+Counter(box_fields(g))), name)
        self.assertGreater(overtime_games, 0, "no overtime game among the seeds: add seeds")


if __name__ == '__main__':
    unittest.main()
