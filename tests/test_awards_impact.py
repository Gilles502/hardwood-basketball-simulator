"""MVP and DPOY on the impact metrics (2026-12-01): VORP / Win Shares / DBPM times the record, voter fatigue as before;
the old per-game formulas only without box scores."""
import unittest
from unittest import mock

from core.models import CumulativeStats
from tests.test_analytics_view import bench, game, line, scores
from tests.test_awards_pass_2026_11_28 import _all, _league, _star


def _impact(**by_name):
    base = {'bpm': 0.0, 'obpm': 0.0, 'dbpm': 0.0, 'vorp': 0.5, 'ows': 1.0, 'dws': 1.0, 'ws': 2.0, 'ws48': 0.05,
            'min': 1000.0}
    return {name: dict(base, **vals) for name, vals in by_name.items()}


class ImpactAwards(unittest.TestCase):
    def _two_stars(self):
        torneo = _league()
        players = _all(torneo)
        a, b = torneo.squadre[0].roster[0], torneo.squadre[1].roster[0]
        torneo.squadre[0].vittorie, torneo.squadre[0].sconfitte = 60, 22
        _star(a, 27)
        _star(b, 27)
        impact = _impact(**{p.nome: {} for p in players})
        impact[a.nome].update(vorp=7.0, ws=14.0)
        impact[b.nome].update(vorp=4.0, ws=8.0)
        return torneo, a, b, impact

    def test_mvp_prefers_efficient_winner(self):
        torneo, a, _b, impact = self._two_stars()
        with mock.patch.object(type(torneo), '_season_impact', lambda self: impact):
            torneo._calcola_mvp_regular_season()
        self.assertIs(torneo.regular_season_mvp, a)

    def test_all_league_first_team_on_impact(self):
        torneo, a, b, impact = self._two_stars()
        with mock.patch.object(type(torneo), '_season_impact', lambda self: impact):
            torneo._calcola_mvp_regular_season()
            teams = torneo._calcola_all_nba_teams()
        self.assertIn(a, teams[0])

    def test_dpoy_uses_dws(self):
        torneo = _league()
        players = _all(torneo)
        stopper = torneo.squadre[0].roster[4]
        blocker = torneo.squadre[1].roster[4]
        blocker.season_stats = CumulativeStats(partite_giocate=80, punti=80 * 8, rimbalzi=80 * 10, oreb=80 * 2,
                                               steals=40, blocks=80 * 4, turnover=80)
        torneo.squadre[0].punti_subiti_stagione = 94 * 82     # the better defense
        impact = _impact(**{p.nome: {} for p in players})
        impact[stopper.nome].update(dws=6.0, dbpm=3.0)
        impact[blocker.nome].update(dws=2.0, dbpm=1.0)
        with mock.patch.object(type(torneo), '_season_impact', lambda self: impact):
            torneo._calcola_mvp_regular_season()
            torneo._calcola_defensive_player_of_the_year()
        self.assertIs(torneo.defensive_player_of_the_year, stopper)

    def test_awards_fallback_without_box_scores(self):
        torneo = _league()
        star = torneo.squadre[2].roster[1]
        _star(star, 35)
        self.assertEqual(torneo._season_impact(), {})
        torneo._calcola_mvp_regular_season()
        self.assertIs(torneo.regular_season_mvp, star)

    def test_duplicate_name_gets_no_impact_award(self):
        torneo = _league(teams=2)
        a0, b0 = torneo.squadre[0].roster[0], torneo.squadre[1].roster[0]
        b0.nome = a0.nome   # two players saved under one name
        names_a = [p.nome for p in torneo.squadre[0].roster[:5]]
        names_b = [p.nome for p in torneo.squadre[1].roster[:5]]
        lines_a = [line(n, min=48, pts=20, fga=15, fgm=8, reb=5, ast=4) for n in names_a]
        lines_b = [line(n, min=48, pts=18, fga=15, fgm=7, reb=5, ast=4) for n in names_b]
        torneo.box_scores = scores(game('g1', 1, '2027-10-23', 'Team 0', 'Team 1', lines_a, lines_b),
                                   game('g2', 2, '2027-10-24', 'Team 1', 'Team 0', lines_b, lines_a))
        impact = torneo._season_impact()
        self.assertIn(names_a[1], impact)
        self.assertNotIn(a0.nome, impact)
        self.assertEqual(torneo._mvp_scorer(impact)(a0), 0.0)


if __name__ == '__main__':
    unittest.main()
