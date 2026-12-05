"""Growth outlook (docs/superpowers/specs/2026-11-30-growth-outlook-design.md): how fast a young player grows this
season and why, from the same rules the summer progression applies. Ages in the rules are summer ages (eta + 1)."""
import random
import unittest
from types import SimpleNamespace


def _player(age=21, ovr=74, pot=88, gp=30, minutes=645):
    from offseason.draft import Draft
    random.seed(9)
    d = object.__new__(Draft)
    d.torneo = SimpleNamespace(anno_corrente=2002, squadre=[], free_agents_pool=[], draft_class=[])
    p = d._genera_giocatori_mancanti(1, [])[0]
    p.eta = age
    p.valutazione = ovr
    p.potenziale = pot
    p.season_stats.partite_giocate = gp
    p.season_stats.minuti_giocati = minutes
    return p


class Helpers(unittest.TestCase):
    def test_playing_time_bands_match_the_old_table(self):
        from core.growth import playing_time_factor as f
        cases = {(24.0, 50): 1.0, (23.9, 82): 0.70, (30, 49): 0.70, (18, 40): 0.70, (12, 30): 0.40,
                 (6, 20): 0.15, (5.9, 82): 0.05, (30, 19): 0.05}
        for (mpg, gp), want in cases.items():
            self.assertEqual(f(mpg, gp), want, (mpg, gp))

    def test_performance_multiplier(self):
        from core.growth import performance_multiplier as m
        cases = {(23, 80, -6.0): 0.25, (23, 80, -3.0): 0.60, (23, 80, -2.9): 1.0, (20, 88, -4.0): 0.85,
                 (20, 88, -7.0): 0.85, (20, 84, -7.0): 0.25, (27, 80, -4.0): 0.50, (27, 80, -3.9): 1.0,
                 (31, 80, -9.0): 1.0}
        for args, want in cases.items():
            self.assertEqual(m(*args), want, args)

    def test_potential_at_risk(self):
        from core.growth import potential_at_risk as r
        cases = {(23, 20, 30): True, (23, 60, 9.9): True, (23, 60, 12): False, (21, 10, 3): False, (26, 10, 3): False}
        for args, want in cases.items():
            self.assertEqual(r(*args), want, args)


class Outlook(unittest.TestCase):
    def test_outlook_mid_season(self):
        from core.growth import growth_outlook
        o = growth_outlook(_player(), team_games=40)
        self.assertEqual(o['gp'], 30)
        self.assertAlmostEqual(o['mpg'], 21.5)
        self.assertEqual(o['projected_gp'], 62)
        self.assertEqual(o['band'], 0.70)
        self.assertEqual(o['next_band'], 1.0)
        self.assertAlmostEqual(o['mpg_to_next'], 2.5)
        self.assertFalse(o['no_games'])

    def test_outlook_no_games(self):
        from core.growth import growth_outlook
        o = growth_outlook(_player(gp=0, minutes=0), team_games=0)
        self.assertTrue(o['no_games'])

    def test_outlook_none_from_29(self):
        from core.growth import growth_outlook
        self.assertIsNone(growth_outlook(_player(age=29), team_games=40))
        self.assertIsNotNone(growth_outlook(_player(age=28), team_games=40))

    def test_outlook_at_potential(self):
        from core.growth import growth_outlook
        self.assertTrue(growth_outlook(_player(ovr=80, pot=80), team_games=40)['at_potential'])

    def test_projected_gp_capped(self):
        from core.growth import growth_outlook
        from core.config import CONFIG
        o = growth_outlook(_player(gp=10, minutes=300), team_games=10)
        self.assertEqual(o['projected_gp'], CONFIG.PROGRESSION.SEASON_GAMES)

    def test_pvs_preview_does_not_write(self):
        p = _player(gp=40, minutes=1200)
        before = p.performance_scores.total
        p.pvs_preview()
        self.assertEqual(p.performance_scores.total, before)


class Payloads(unittest.TestCase):
    def test_player_details_carry_the_outlook(self):
        from main import _get_player_details
        young = _player()
        young.squadra = SimpleNamespace(nome="Team", vittorie=25, sconfitte=15)
        self.assertEqual(_get_player_details(young)['growth_outlook']['band'], 0.70)
        old = _player(age=30)
        self.assertIsNone(_get_player_details(old)['growth_outlook'])


if __name__ == '__main__':
    unittest.main()
