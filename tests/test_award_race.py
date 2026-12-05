"""Award race (2026-12-01): MVP and DPOY candidates with scores and odds during the season, the same votes the
season-end awards use, and race news at fixed moments."""
import unittest
from unittest import mock

from core import news_generator
from core.save_manager import restore_tournament_state, serialize_tournament_state
from tests.test_awards_impact import _impact
from tests.test_awards_pass_2026_11_28 import _all, _league, _star
from tests.test_front_office_awards import make_torneo


def _race_league(games=82):
    torneo = _league()
    torneo.squadra_giocatore = None
    for s in torneo.squadre:
        s.vittorie, s.sconfitte = games // 2, games - games // 2
    players = _all(torneo)
    impact = _impact(**{p.nome: {} for p in players})
    a, b = torneo.squadre[0].roster[0], torneo.squadre[1].roster[2]
    _star(a, 28)
    _star(b, 22)
    impact[a.nome].update(vorp=7.0, ws=13.0, dws=3.0, dbpm=1.0)
    impact[b.nome].update(vorp=5.0, ws=10.0, dws=6.0, dbpm=3.5)
    return torneo, a, b, impact


class AwardRace(unittest.TestCase):
    def test_race_leader_matches_award(self):
        torneo, a, b, impact = _race_league()
        with mock.patch.object(type(torneo), '_season_impact', lambda self: impact):
            race = torneo.award_race()
            torneo._calcola_mvp_regular_season()
            torneo._calcola_defensive_player_of_the_year()
        self.assertEqual(race['mvp'][0]['name'], torneo.regular_season_mvp.nome)
        self.assertEqual(race['dpoy'][0]['name'], torneo.defensive_player_of_the_year.nome)
        self.assertEqual(race['mvp'][0]['name'], a.nome)
        self.assertFalse(race['announced'])
        self.assertLessEqual(len(race['mvp']), 10)

    def test_odds_sum_and_sharpen(self):
        from main import Tournament
        early = Tournament._race_odds([10.0, 9.0, 5.0], 0.2)
        late = Tournament._race_odds([10.0, 9.0, 5.0], 0.9)
        self.assertAlmostEqual(sum(early), 100.0, delta=0.5)
        self.assertAlmostEqual(sum(late), 100.0, delta=0.5)
        self.assertGreater(late[0], early[0])
        self.assertGreater(early[0], early[1])

    def test_race_empty_early(self):
        torneo, _a, _b, impact = _race_league(games=0)
        with mock.patch.object(type(torneo), '_season_impact', lambda self: impact):
            race = torneo.award_race()
        self.assertEqual((race['mvp'], race['dpoy']), ([], []))

    def test_race_empty_after_awards(self):
        torneo, a, _b, impact = _race_league()
        torneo.regular_season_mvp = a
        with mock.patch.object(type(torneo), '_season_impact', lambda self: impact):
            race = torneo.award_race()
        self.assertTrue(race['announced'])
        self.assertEqual(race['mvp'], [])

    def test_race_news_once_per_moment(self):
        torneo, a, _b, impact = _race_league(games=20)
        torneo.award_race_news_done = []
        news_generator.reset_news()
        with mock.patch.object(type(torneo), '_season_impact', lambda self: impact):
            torneo._maybe_award_race_news()
            torneo._maybe_award_race_news()
        feed = [n for n in news_generator.get_news_feed() if n.get('kind') == 'award']
        self.assertEqual(len(feed), 1)
        self.assertIn(a.nome, feed[0]['title'] + feed[0]['body'])
        self.assertEqual(torneo.award_race_news_done, [20])

    def test_race_news_flags_saved(self):
        torneo, _fo = make_torneo({})
        torneo.award_race_news_done = [20, 52]
        saved = serialize_tournament_state(torneo)
        fresh, _ = make_torneo({})
        restore_tournament_state(fresh, saved)
        self.assertEqual(fresh.award_race_news_done, [20, 52])


if __name__ == '__main__':
    unittest.main()
