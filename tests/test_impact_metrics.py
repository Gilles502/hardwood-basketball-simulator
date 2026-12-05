"""Impact metrics (core/impact_metrics.py): BPM 2.0, VORP, Oliver ratings, Win Shares on hand-built stints."""
import math
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.impact_metrics import (bpm_for_team, defensive_rating, estimate_positions, fit_win_scale,
                                 offensive_rating, vorp, win_shares)

LINE = ('pts', 'reb', 'ast', 'stl', 'blk', 'to', 'pf', 'fgm', 'fga', 'tpm', 'tpa', 'ftm', 'fta', 'oreb', 'dreb')

# A team's game: 101 points on 82 FGA, 25 FTA, 14 TO (107 possessions)
TEAM_GAME = {'pts': 101, 'reb': 42, 'ast': 22, 'stl': 7, 'blk': 5, 'to': 14, 'pf': 20, 'fgm': 38, 'fga': 82,
             'tpm': 6, 'tpa': 18, 'ftm': 19, 'fta': 25, 'oreb': 11, 'dreb': 31}
OPP_GAME = dict(TEAM_GAME, pts=97, fgm=36)


def stint(name, team='A', pos='SF', minutes=2000.0, gp=82, team_game=TEAM_GAME, opp_game=OPP_GAME, **stats):
    """One player's stint with the team (and opponent) season sums of an 82-game team season."""
    tm_min = 240.0 * gp
    s = {'name': name, 'team': team, 'pos': pos, 'gp': gp, 'min': minutes, 'tm_min': tm_min}
    for k in LINE:
        s[k] = stats.get(k, 0)
        s['tm_' + k] = team_game[k] * gp
        s['ts_' + k] = team_game[k] * gp
        s['op_' + k] = opp_game[k] * gp
    poss = (team_game['fga'] - team_game['oreb'] + 0.44 * team_game['fta'] + team_game['to']) * gp   # real possessions
    s['on_poss'] = poss * minutes / (tm_min / 5)
    s['ts_min'], s['ts_poss'], s['ts_gp'] = tm_min, poss, gp
    tsa = team_game['fga'] + 0.44 * team_game['fta']
    s['tm_ppt'] = team_game['pts'] / tsa
    s['lg_ppt'] = (team_game['pts'] + opp_game['pts']) / (2 * tsa)
    return s


def even_team(team='A', team_game=TEAM_GAME, opp_game=OPP_GAME, n=5, gp=82):
    """n identical players sharing the team's stats and minutes."""
    minutes = 240.0 * gp / n
    per = {k: team_game[k] * gp / n for k in LINE}
    return [stint(f'{team}{i}', team=team, minutes=minutes, gp=gp, team_game=team_game, opp_game=opp_game, **per)
            for i in range(n)]


def share(st):
    return st['min'] / (st['tm_min'] / 5)


class BpmTests(unittest.TestCase):
    def test_team_constraint_mean_three(self):
        stints = [stint('big', pos='C', reb=900, blk=150, ast=100, stl=40, pf=250),
                  stint('wing', pos='SF', reb=400, blk=40, ast=250, stl=80, pf=200),
                  stint('guard', pos='PG', reb=250, blk=10, ast=700, stl=120, pf=150)]
        pos = estimate_positions(stints)
        mean = sum(pos[i] * s['min'] for i, s in enumerate(stints)) / sum(s['min'] for s in stints)
        self.assertAlmostEqual(mean, 3.0, delta=0.01)
        self.assertTrue(all(1.0 <= v <= 5.0 for v in pos.values()))
        self.assertEqual(max(pos, key=pos.get), 0)

    def test_bpm_team_sum_equals_rating(self):
        stints = even_team()
        stints[0].update(pts=stints[0]['pts'] + 300, ast=stints[0]['ast'] + 100)
        out = bpm_for_team(stints, 4.0, 1.5)
        self.assertAlmostEqual(sum(o['bpm'] * share(s) for o, s in zip(out, stints)), 4.0, delta=1e-6)
        self.assertAlmostEqual(sum(o['obpm'] * share(s) for o, s in zip(out, stints)), 1.5, delta=1e-6)

    def test_team_sum_uses_season_minutes(self):
        """A player who missed games weighs his share of the team's season minutes, not of the games he played."""
        stints = even_team()
        half = stints[4]
        for k in list(half):
            if k.startswith('tm_') or k in LINE or k == 'min':
                half[k] = half[k] / 2
        half['on_poss'] /= 2
        half['gp'] = 41
        sub = dict(half, name='sub')
        stints.append(sub)
        out = bpm_for_team(stints, 4.0, 1.5)
        season_share = lambda s: s['min'] / (s['ts_min'] / 5)
        self.assertAlmostEqual(sum(o['bpm'] * season_share(s) for o, s in zip(out, stints)), 4.0, delta=1e-6)
        self.assertAlmostEqual(sum(o['obpm'] * season_share(s) for o, s in zip(out, stints)), 1.5, delta=1e-6)

    def test_dbpm_is_difference(self):
        out = bpm_for_team(even_team(), 2.0, -1.0)
        for o in out:
            self.assertAlmostEqual(o['dbpm'], o['bpm'] - o['obpm'], delta=1e-9)

    def test_better_line_higher_bpm(self):
        stints = even_team()
        good, bad = stints[0], stints[1]
        good.update(pts=good['pts'] + 200, fgm=good['fgm'] + 100, ast=good['ast'] + 100, to=good['to'] - 50)
        bad.update(pts=bad['pts'] - 200, fgm=bad['fgm'] - 100, ast=bad['ast'] - 100, to=bad['to'] + 50)
        out = bpm_for_team(stints, 0.0, 0.0)
        self.assertGreater(out[0]['bpm'], out[1]['bpm'])

    def test_vorp_formula(self):
        self.assertAlmostEqual(vorp(7.6, 2460, 19780, 82), (7.6 + 2) * 2460 / (19780 / 5), delta=0.01)
        self.assertAlmostEqual(vorp(7.6, 2460, 19780, 82), 5.97, delta=0.01)

    def test_zero_attempts_safe(self):
        stints = even_team()
        stints.append(stint('cameo', minutes=3.0))
        for s in stints:
            s['tm_oreb'] = 0
            s['oreb'] = 0
        out = bpm_for_team(stints, 1.0, 0.5)
        for o in out:
            for v in o.values():
                self.assertTrue(math.isfinite(v))


class WinSharesTests(unittest.TestCase):
    LG = None

    def league(self):
        ppg = (TEAM_GAME['pts'] + OPP_GAME['pts']) / 2
        pace = TEAM_GAME['fga'] - TEAM_GAME['oreb'] + 0.44 * TEAM_GAME['fta'] + TEAM_GAME['to']
        return {'ppp': ppg / pace, 'ppg': ppg, 'pace': pace}

    def test_team_ws_close_to_wins(self):
        lg = self.league()
        total = sum(win_shares(s, lg)['ws'] for s in even_team())
        exp = 14.0
        pyth = 82 * TEAM_GAME['pts'] ** exp / (TEAM_GAME['pts'] ** exp + OPP_GAME['pts'] ** exp)
        self.assertAlmostEqual(total, pyth, delta=3.0)

    def test_oliver_ortg_efficient_scorer(self):
        a = stint('eff', fga=1200, fgm=650, pts=1500, fta=300, ftm=200, tpm=0, to=150, ast=200, oreb=50, dreb=200)
        b = stint('ineff', fga=1200, fgm=480, pts=1160, fta=300, ftm=200, tpm=0, to=150, ast=200, oreb=50, dreb=200)
        pa, ta = offensive_rating(a)
        pb, tb = offensive_rating(b)
        self.assertGreater(pa / ta, pb / tb)

    def test_drtg_stops_lower(self):
        base = dict(fga=800, fgm=360, pts=900, pf=180)
        good = stint('stopper', stl=150, blk=120, dreb=500, **base)
        poor = stint('matador', stl=30, blk=10, dreb=200, **base)
        self.assertLess(defensive_rating(good), defensive_rating(poor))

    def test_ws_zero_fta_safe(self):
        out = win_shares(stint('cameo', minutes=10.0), self.league())
        for k in ('ows', 'dws', 'ws'):
            self.assertTrue(math.isfinite(out[k]))


class WinScaleFitTests(unittest.TestCase):
    def test_fit_recovers_points_per_win(self):
        # wins = gp/2 + margin / 40 exactly: 40 points of margin per win
        teams = [(41 + m / 40, 82, m) for m in (-800, -400, 0, 400, 800)]
        mpw, gap = fit_win_scale(teams, ppp=1.0, pace=95.0)
        self.assertAlmostEqual(mpw, 40.0, delta=1e-6)
        self.assertAlmostEqual(gap, 0.5 * 40.0 / 95.0, delta=1e-9)

    def test_fit_needs_games_and_spread(self):
        self.assertIsNone(fit_win_scale([(3, 5, 40), (2, 5, -40)], ppp=1.0, pace=95.0))
        self.assertIsNone(fit_win_scale([(41, 82, 0), (41, 82, 0)], ppp=1.0, pace=95.0))

    def test_fitted_scale_makes_team_ws_match_wins(self):
        lg = WinSharesTests().league()
        # a league where this team's +4 margin per game is worth only 8 wins over .500 (51 points per win)
        mpw = 4 * 82 / 10.0
        lg.update(mpw=mpw, gap=0.5 * mpw / (lg['ppp'] * lg['pace']))
        total = sum(win_shares(s, lg)['ws'] for s in even_team())
        # Oliver's possessions add up to ~98% of the team's: a few Win Shares over, as with the NBA constants above
        self.assertAlmostEqual(total, 41 + 10, delta=3.5)


if __name__ == '__main__':
    unittest.main()
