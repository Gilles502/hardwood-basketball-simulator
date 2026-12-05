"""Awards pass of 2026-11-28: All-Defensive on the DPOY score (DPOY always on the first team), two All-Defensive
teams, All-League / All-Defensive by position before CONFIG.ERA.POSITIONLESS_ALL_TEAMS_START_YEAR, MVP always on the
first All-League team; and 'Enter the Playoffs' sets the bracket up without playing a game."""
import random
import unittest
from types import SimpleNamespace
from unittest import mock

from core.config import CONFIG
from core.models import CumulativeStats, Squadra, TacticalPlan

ROLES = ("PG", "SG", "SF", "PF", "C")


def _league(teams=4):
    from main import Tournament
    from offseason.draft import Draft
    random.seed(5)
    d = object.__new__(Draft)
    d.torneo = SimpleNamespace(anno_corrente=2002, squadre=[], free_agents_pool=[], draft_class=[])
    players = d._genera_giocatori_mancanti(teams * 13, [])
    squadre = []
    for i in range(teams):
        roster = players[i * 13:(i + 1) * 13]
        squadra = Squadra(nome=f"Team {i}", roster=roster)
        squadra.tactical_plan = TacticalPlan()
        squadra.vittorie, squadra.sconfitte = 41, 41
        squadra.punti_subiti_stagione = 100 * 82
        for j, p in enumerate(roster):
            p.squadra = squadra
            p.ruolo = ROLES[j % 5]
            p.premi = []
            p.season_stats = CumulativeStats(partite_giocate=70, punti=70 * 8, rimbalzi=70 * 3, assist=70 * 2,
                                             steals=35, blocks=20, turnover=70)
            p.abilita.defensive_iq_rating = 70
            p.abilita.interior_defense_rating = 70
            p.abilita.perimeter_defense_rating = 70
        squadre.append(squadra)
    torneo = object.__new__(Tournament)
    torneo.squadre = squadre
    torneo.season_number = 3
    torneo.anno_corrente = 2002
    torneo.regular_season_mvp = None
    torneo.defensive_player_of_the_year = None
    torneo._award_winner_history = lambda key, label, players: (None, None, {})
    return torneo


def _all(torneo):
    return [p for s in torneo.squadre for p in s.roster]


def _star(p, pts):
    p.season_stats = CumulativeStats(partite_giocate=80, punti=80 * pts, rimbalzi=80 * 5, assist=80 * 5,
                                     steals=80, blocks=40, turnover=80 * 2)


def _stopper(p, stl, blk):
    p.season_stats = CumulativeStats(partite_giocate=80, punti=80 * 10, rimbalzi=80 * 6, oreb=80 * 1,
                                     steals=80 * stl, blocks=80 * blk, turnover=80)


def _groups(team):
    return sorted(("G" if p.ruolo in ("PG", "SG") else "F" if p.ruolo in ("SF", "PF") else "C") for p in team)


class AllLeagueTeams(unittest.TestCase):
    def _guard_heavy(self, year):
        torneo = _league()
        torneo.anno_corrente = year
        guards = [p for p in _all(torneo) if p.ruolo in ("PG", "SG")][:6]
        for k, g in enumerate(guards):
            _star(g, 40 - k)
        return torneo, guards

    def test_by_position_before_the_positionless_year(self):
        torneo, _ = self._guard_heavy(2002)
        teams = torneo._calcola_all_nba_teams()
        self.assertEqual(len(teams), 3)
        for team in teams:
            self.assertEqual(_groups(team), ["C", "F", "F", "G", "G"])

    def test_positionless_from_the_start_year(self):
        torneo, guards = self._guard_heavy(CONFIG.ERA.POSITIONLESS_ALL_TEAMS_START_YEAR)
        teams = torneo._calcola_all_nba_teams()
        self.assertEqual({p.nome for p in teams[0]}, {g.nome for g in guards[:5]})

    def test_the_mvp_is_always_on_the_first_team(self):
        torneo, guards = self._guard_heavy(2002)
        torneo.regular_season_mvp = guards[4]   # third guard by score: would be on the second team
        teams = torneo._calcola_all_nba_teams()
        self.assertIn(guards[4], teams[0])
        self.assertEqual(_groups(teams[0]), ["C", "F", "F", "G", "G"])
        names = [p.nome for team in teams for p in team]
        self.assertEqual(len(names), len(set(names)))


class AllDefensiveTeams(unittest.TestCase):
    def test_two_teams_of_five_without_repeats(self):
        torneo = _league()
        first, second = torneo._calcola_all_defensive_teams()
        self.assertEqual(len(first), 5)
        self.assertEqual(len(second), 5)
        self.assertFalse({p.nome for p in first} & {p.nome for p in second})
        self.assertEqual(_groups(first), ["C", "F", "F", "G", "G"])

    def test_the_dpoy_is_always_on_the_first_team(self):
        # Voter fatigue gave the DPOY to the second-best center: the old single center slot left him out.
        torneo = _league()
        centers = [p for p in _all(torneo) if p.ruolo == "C"]
        _stopper(centers[0], 1.5, 4.0)
        _stopper(centers[1], 1.4, 3.6)
        torneo.defensive_player_of_the_year = centers[1]
        first, second = torneo._calcola_all_defensive_teams()
        self.assertIn(centers[1], first)
        self.assertIn(centers[0], second)

    def test_ranked_on_the_dpoy_score_defensive_rebounds_not_offensive(self):
        torneo = _league()
        torneo.anno_corrente = CONFIG.ERA.POSITIONLESS_ALL_TEAMS_START_YEAR
        team = torneo.squadre[0]
        crasher, keeper = team.roster[0], team.roster[1]
        crasher.season_stats = CumulativeStats(partite_giocate=80, rimbalzi=80 * 10, oreb=80 * 10, steals=80 * 2,
                                               blocks=80 * 2)
        keeper.season_stats = CumulativeStats(partite_giocate=80, rimbalzi=80 * 5, oreb=0, steals=80 * 2,
                                              blocks=80 * 2)
        first, _ = torneo._calcola_all_defensive_teams()
        self.assertLess(first.index(keeper), first.index(crasher))

    def test_the_wing_of_the_best_defense_beats_a_center_on_a_500_team(self):
        torneo = _league()
        torneo.anno_corrente = CONFIG.ERA.POSITIONLESS_ALL_TEAMS_START_YEAR
        center = next(p for p in torneo.squadre[0].roster if p.ruolo == "C")
        wing = next(p for p in torneo.squadre[1].roster if p.ruolo == "SF")
        _stopper(center, 1.3, 3.0)
        _stopper(wing, 2.0, 1.8)
        torneo.squadre[1].vittorie, torneo.squadre[1].sconfitte = 63, 19
        torneo.squadre[1].punti_subiti_stagione = 94 * 82
        first, _ = torneo._calcola_all_defensive_teams()
        self.assertLess(first.index(wing), first.index(center))


class SecondTeamSaved(unittest.TestCase):
    def test_restore_awards_reads_the_second_team(self):
        from core.save_manager import restore_awards
        torneo = _league()
        names = [p.nome for p in _all(torneo)]
        t = SimpleNamespace(squadre=torneo.squadre, free_agents_pool=[])
        restore_awards(t, {"all_defensive_team": names[:5], "all_defensive_team_2nd": names[5:10]})
        self.assertEqual([p.nome for p in t.all_defensive_team_2nd], names[5:10])
        restore_awards(t, {"all_defensive_team": names[:5]})   # saves before 2026-11-28
        self.assertEqual(t.all_defensive_team_2nd, [])

    def test_end_of_season_honours_name_the_second_team(self):
        from core.end_season_views import _player_honours
        rows = _player_honours({"all_defensive": ["A"], "all_defensive_2nd": ["B"]}, {"A", "B"})
        self.assertEqual({r["player"]: r["honours"] for r in rows}, {"A": ["All-Defense"], "B": ["All-Defense 2nd"]})


class EnterThePlayoffs(unittest.TestCase):
    def _post(self, body):
        import server
        t = mock.MagicMock(campione=None, playoff_state="QF", squadra_giocatore=None)
        with mock.patch.object(server, 'SIMULATION_TOURNAMENT', t), \
                mock.patch.object(server, 'LEAGUE_STATE', 'REGULAR_SEASON_END'), \
                mock.patch.object(server, 'get_lean_league_data_payload', return_value={}), \
                mock.patch.object(server, 'auto_save_active_game'):
            res = server.app.test_client().post('/api/simula_playoff_turno', json=body)
            state = server.LEAGUE_STATE
        self.assertEqual(res.status_code, 200)
        return t, state

    def test_sets_the_bracket_up_and_plays_nothing(self):
        t, state = self._post({})
        t._setup_playoffs.assert_called_once()
        t.simula_turno_playoff.assert_not_called()
        t.simula_gara_playoff.assert_not_called()
        t.simula_gara_playoff_con_diretta.assert_not_called()
        t._simula_play_in.assert_not_called()
        self.assertEqual(state, "PLAYOFFS_IN_PROGRESS")

    def test_a_watch_request_plays_that_one_game(self):
        t, _ = self._post({"watch_series_id": "Team 0"})
        t._setup_playoffs.assert_called_once()
        t.simula_gara_playoff_con_diretta.assert_called_once_with("Team 0")
        t.simula_turno_playoff.assert_not_called()


if __name__ == "__main__":
    unittest.main()
