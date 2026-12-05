"""Rotations and minutes (docs/superpowers/specs/2026-11-30-rotations-minutes-design.md): one starting five for the
minutes plan and the game, absent starters replaced by the coach's next man, 0-minute players stay on the bench."""
import random
import unittest
from types import SimpleNamespace

from core.config import CONFIG
import core.models as models
from core.models import Squadra, TacticalPlan

ROLES = ['PG', 'SG', 'SF', 'PF', 'C']


def _prospects(count=60, seed=5):
    from offseason.draft import Draft
    random.seed(seed)
    d = object.__new__(Draft)
    d.torneo = SimpleNamespace(anno_corrente=2002, squadre=[], free_agents_pool=[], draft_class=[])
    return d._genera_giocatori_mancanti(count, [])


_POOL = []


def _player(name, role, ovr, ratings=None, age=27, pot=None):
    """A player with a fixed role and fixed ratings per role (other roles = ovr - 15)."""
    if not _POOL:
        _POOL.extend(_prospects(200))
    p = _POOL.pop()
    p.nome = name
    p.ruolo = role
    p.valutazione = ovr
    p.eta = age
    p.potenziale = pot if pot is not None else ovr
    p.infortunato = False
    p.is_resting_today = False
    vp = {r: ovr - 15 for r in ROLES}
    vp[role] = ovr
    vp.update(ratings or {})
    p.valutazioni_posizionali = vp
    return p


def _guards_team():
    """Two strong SGs, a weak natural PG, a 75 SF/PF/C and a bench."""
    a = _player("Guard A", 'SG', 82, {'PG': 79})   # under 83: not a star, no star minutes on the bench
    b = _player("Guard B", 'SG', 81, {'PG': 78})
    c = _player("Point C", 'PG', 70)
    sf = _player("Wing", 'SF', 75)
    pf = _player("Forward", 'PF', 75)
    ce = _player("Center", 'C', 75)
    bench = [_player(f"Bench {i}", ROLES[i % 5], 66 - i) for i in range(7)]
    return [a, b, c, sf, pf, ce] + bench


class StartingFivePicker(unittest.TestCase):
    def test_two_strong_shooting_guards_start_together(self):
        from core.lineup import pick_starting_five
        roster = _guards_team()
        five = pick_starting_five(roster)
        names = {p.nome for p in five.values()}
        self.assertIn("Guard A", names)
        self.assertIn("Guard B", names)
        self.assertIn(five['PG'].nome, ("Guard A", "Guard B"))

    def test_locked_positions_are_kept(self):
        from core.lineup import pick_starting_five
        roster = _guards_team()
        point = next(p for p in roster if p.nome == "Point C")
        five = pick_starting_five(roster, locked={'PG': point})
        self.assertIs(five['PG'], point)
        self.assertEqual(len({id(p) for p in five.values()}), 5)

    def test_no_player_twice_and_short_list(self):
        from core.lineup import pick_starting_five
        roster = _guards_team()[:4]
        five = pick_starting_five(roster)
        self.assertEqual(len(five), 4)
        self.assertEqual(len({id(p) for p in five.values()}), 4)

    def test_penalty_table_lives_in_config(self):
        self.assertIs(models.POSITION_COMPATIBILITY_PENALTY, CONFIG.COACHING.POSITION_COMPATIBILITY_PENALTY)
        self.assertEqual(CONFIG.COACHING.POSITION_COMPATIBILITY_PENALTY['SG']['PG'], 5)


def _league(rosters):
    from main import Tournament
    squadre = []
    for i, roster in enumerate(rosters):
        squadra = Squadra(nome=f"Team {i}", roster=roster)
        squadra.tactical_plan = TacticalPlan()
        for p in roster:
            p.squadra = squadra
        squadre.append(squadra)
    torneo = object.__new__(Tournament)
    torneo.squadre = squadre
    torneo.squadra_giocatore = None
    torneo.campione = None
    torneo.playoff_state = None
    torneo.anno_corrente = 2002
    for s in squadre:
        s.torneo = torneo
    return torneo


def _plain_roster(tag, top=88):
    return [_player(f"{tag} {i}", ROLES[i % 5], top - i * 2) for i in range(13)]


class CpuPlanAndLineup(unittest.TestCase):
    def test_cpu_starters_are_the_players_with_starter_minutes(self):
        torneo = _league([_plain_roster("A"), _plain_roster("B"), _guards_team()])
        for team in torneo.squadre:
            torneo.imposta_rotazioni_stagione_per_squadra(team)
            team.scegli_quintetto_iniziale()
            starters = team.quintetto
            starter_ids = {id(p) for p in starters}
            bench_minutes = [p.minuti_target for p in team.roster if id(p) not in starter_ids]
            self.assertGreaterEqual(min(p.minuti_target for p in starters), max(bench_minutes), team.nome)
            self.assertEqual(set(team.planned_lineup.values()), {p.nome for p in starters})

    def test_cpu_two_strong_guards_both_get_starter_minutes(self):
        torneo = _league([_plain_roster("A"), _guards_team()])
        team = torneo.squadre[1]
        torneo.imposta_rotazioni_stagione_per_squadra(team)
        by_name = {p.nome: p for p in team.roster}
        self.assertGreaterEqual(by_name["Guard A"].minuti_target, 28)   # starter floor under OVR 84
        self.assertGreaterEqual(by_name["Guard B"].minuti_target, 28)

    def test_stale_lineup_name_is_ignored(self):
        torneo = _league([_plain_roster("A")])
        team = torneo.squadre[0]
        for p in team.roster:
            p.minuti_target = 20
        team.planned_lineup = {'PG': 'Gone Player'}
        team.scegli_quintetto_iniziale()
        self.assertEqual(len(team.quintetto), 5)
        self.assertTrue(all(p in team.roster for p in team.quintetto))

    def test_fixture_without_planned_lineup(self):
        torneo = _league([_plain_roster("A")])
        team = torneo.squadre[0]
        for p in team.roster:
            p.minuti_target = 20
        team.__dict__.pop('planned_lineup', None)
        team.scegli_quintetto_iniziale()
        self.assertEqual(len(team.quintetto), 5)

    def test_rebuilding_team_still_starts_its_prospect(self):
        roster = _plain_roster("R", top=84)
        for p in roster:
            if p.ruolo == 'SF':
                p.valutazione = 60
                p.valutazioni_posizionali['SF'] = 60
        vet = _player("Vet Wing", 'SF', 76)
        kid = _player("Kid Wing", 'SF', 74, age=20, pot=90)
        torneo = _league([roster[:11] + [vet, kid]])
        team = torneo.squadre[0]
        torneo._determina_stato_squadra = lambda s: "Rebuilding"
        torneo.imposta_rotazioni_stagione_per_squadra(team)
        self.assertEqual(team.planned_lineup['SF'], "Kid Wing")


def _user_team():
    """User team with a custom five and a 240-minute plan; bench PG B 18, SF C (better OVR) 24."""
    plan = [("Start PG", 'PG', 80, 34), ("Start SG", 'SG', 80, 34), ("Start SF", 'SF', 80, 32),
            ("Start PF", 'PF', 80, 30), ("Start C", 'C', 80, 30),
            ("Bench PG", 'PG', 70, 18), ("Bench SF", 'SF', 76, 24), ("Bench PF", 'PF', 70, 18),
            ("Bench C", 'C', 70, 20), ("Deep 1", 'SG', 65, 0), ("Deep 2", 'PF', 64, 0)]
    roster = [_player(n, r, o) for n, r, o, _ in plan]
    torneo = _league([roster, _plain_roster("CPU")])
    team = torneo.squadre[0]
    torneo.squadra_giocatore = team
    team.user_custom_lineup = {r: n for n, r, _, _ in plan[:5]}
    team.rotazioni_personalizzate_utente = {n: m for n, _, _, m in plan}
    for p, (_, _, _, m) in zip(roster, plan):
        p.minuti_target = m
    return torneo, team, {p.nome: p for p in roster}


class AbsentStarter(unittest.TestCase):
    def test_absent_starter_replaced_by_same_role_backup(self):
        torneo, team, by = _user_team()
        backup = dict(team.rotazioni_personalizzate_utente)
        by["Start PG"].infortunato = True
        torneo.check_and_adjust_user_rotations(team)
        self.assertEqual(team.planned_lineup['PG'], "Bench PG")
        self.assertEqual(by["Bench PG"].minuti_target, 40)   # 18 + 34, capped at the 2002 cap 40
        self.assertGreaterEqual(by["Bench SF"].minuti_target, 24)
        self.assertEqual(sum(p.minuti_target for p in team.roster), 240)
        self.assertEqual(by["Start PG"].minuti_target, 0)
        self.assertEqual(team.rotazioni_personalizzate_utente, backup)
        team.scegli_quintetto_iniziale()
        self.assertIs(team.posizione_in_campo['PG'], by["Bench PG"])

    def test_two_absent_starters_get_different_replacements(self):
        torneo, team, by = _user_team()
        by["Start PG"].infortunato = True
        by["Start SG"].infortunato = True
        torneo.check_and_adjust_user_rotations(team)
        self.assertEqual(team.planned_lineup['PG'], "Bench PG")
        self.assertEqual(team.planned_lineup['SG'], "Bench SF")
        self.assertEqual(len(set(team.planned_lineup.values())), 5)
        self.assertEqual(sum(p.minuti_target for p in team.roster), 240)

    def test_no_absence_restores_plan_and_lineup(self):
        torneo, team, by = _user_team()
        by["Start PG"].infortunato = True
        torneo.check_and_adjust_user_rotations(team)
        by["Start PG"].infortunato = False
        torneo.check_and_adjust_user_rotations(team)
        self.assertEqual({p.nome: p.minuti_target for p in team.roster}, team.rotazioni_personalizzate_utente)
        self.assertEqual(team.planned_lineup, team.user_custom_lineup)

    def test_saving_a_lineup_beats_the_last_games_five(self):
        import server
        torneo, team, by = _user_team()
        team.planned_lineup = {'PG': "Bench PG"}   # left by the last game, when Start PG was hurt
        old = server.SIMULATION_TOURNAMENT
        server.SIMULATION_TOURNAMENT = torneo
        try:
            res = server.app.test_client().post('/api/team-manager/save-lineup', json={'lineup': {'PG': "Start PG"}})
        finally:
            server.SIMULATION_TOURNAMENT = old
        self.assertEqual(res.status_code, 200)
        self.assertIs(team.posizione_in_campo['PG'], by["Start PG"])


def _in_game(court, bench, user=False, quarter=4, clock=60, margin=2, played_share=47 / 48):
    """A team mid-game: court/bench are (name, role, ovr, minutes, energy, minutes played) tuples."""
    from unittest import mock  # noqa: F401  (kept local: only these tests patch substitutions)
    players = []
    for name, role, ovr, mins, energy, played in court + bench:
        p = _player(name, role, ovr)
        p.reset_for_game()
        p.minuti_target = mins
        p.energia = energy
        p.game_stats.secondi_giocati = int(played * 60)
        p.game_stats.falli_commessi = 0
        players.append(p)
    torneo = _league([players])
    team = torneo.squadre[0]
    if user:
        torneo.squadra_giocatore = team
    team.quintetto = players[:len(court)]
    team.panchina = players[len(court):]
    team.posizione_in_campo = {ROLES[i]: p for i, p in enumerate(team.quintetto)}
    team._in_campo_cache = None
    team.giocatori_espulsi = []
    team.partita = SimpleNamespace(quarto_attuale=quarter, tempo_rimanente_secondi=clock,
                                   punteggio={team.nome: 100, 'Opp': 100 - margin},
                                   squadra_avversaria=lambda s: SimpleNamespace(nome='Opp'),
                                   secondi_totali_giocati=int(played_share * 48 * 60), log=[])
    return team, {p.nome: p for p in players}


def _swaps(team, call):
    from unittest import mock
    done = []
    with mock.patch.object(Squadra, '_esegui_sostituzione', autospec=True,
                           side_effect=lambda self, out, inn: done.append((out.nome, inn.nome))):
        call()
    return done


_CLOSERS = [("C1", 'PG', 80, 34, 70, 30), ("C2", 'SG', 80, 34, 70, 30), ("C3", 'SF', 80, 32, 70, 30),
            ("C4", 'PF', 80, 30, 70, 28), ("Low Min", 'C', 78, 12, 70, 10)]


class InGameSubs(unittest.TestCase):
    def test_clutch_never_brings_a_zero_minute_player(self):
        court = [("C1", 'PG', 80, 34, 70, 30), ("C2", 'SG', 80, 34, 70, 30), ("C3", 'SF', 80, 32, 70, 30),
                 ("C4", 'PF', 80, 30, 70, 28), ("Weak", 'C', 70, 20, 70, 18)]
        bench = [("Benched Star", 'C', 88, 0, 100, 0), ("Sub", 'C', 60, 20, 90, 18)]
        team, _ = _in_game(court, bench)
        self.assertEqual(_swaps(team, team.decidi_sostituzioni), [])

    def test_team_without_a_plan_still_closes_with_its_best(self):
        court = [(n, r, o, 0, e, pl) for n, r, o, _, e, pl in _CLOSERS]
        bench = [("Star", 'C', 90, 0, 90, 30)]
        team, _ = _in_game(court, bench)
        self.assertIn(("Low Min", "Star"), _swaps(team, team.decidi_sostituzioni))

    def test_user_clutch_closers_by_set_minutes(self):
        bench = [("Trusted", 'C', 72, 30, 80, 26), ("Deep", 'C', 60, 0, 100, 0)]
        team, _ = _in_game(_CLOSERS, bench, user=True)
        self.assertIn(("Low Min", "Trusted"), _swaps(team, team.decidi_sostituzioni))

    def test_cpu_clutch_keeps_the_ovr_rule(self):
        bench = [("Trusted", 'C', 72, 30, 80, 26), ("Deep", 'C', 60, 0, 100, 0)]
        team, _ = _in_game(_CLOSERS, bench)
        self.assertEqual(_swaps(team, team.decidi_sostituzioni), [])

    def test_rotation_sub_prefers_rotation_players(self):
        court = [("Tired", 'C', 75, 24, 30, 14), ("C1", 'PG', 80, 34, 90, 10), ("C2", 'SG', 80, 34, 90, 10),
                 ("C3", 'SF', 80, 32, 90, 10), ("C4", 'PF', 80, 30, 90, 10)]
        bench = [("Out Of Plan", 'C', 85, 0, 100, 0), ("Backup C", 'C', 70, 10, 100, 6)]
        team, _ = _in_game(court, bench, quarter=2, clock=400, played_share=0.5)
        team.posizione_in_campo = {'C': team.quintetto[0], 'PG': team.quintetto[1], 'SG': team.quintetto[2],
                                   'SF': team.quintetto[3], 'PF': team.quintetto[4]}
        self.assertEqual(_swaps(team, team.decidi_sostituzioni), [("Tired", "Backup C")])

    def test_short_bench_still_subs(self):
        court = [("Gassed", 'C', 75, 24, 10, 14)] + [(f"C{i}", ROLES[i - 1], 80, 30, 90, 10) for i in range(1, 5)]
        bench = [("Out Of Plan", 'C', 70, 0, 100, 0)]
        team, _ = _in_game(court, bench, quarter=2, clock=400, played_share=0.5)
        team.posizione_in_campo = {'C': team.quintetto[0], 'PG': team.quintetto[1], 'SG': team.quintetto[2],
                                   'SF': team.quintetto[3], 'PF': team.quintetto[4]}
        self.assertEqual(_swaps(team, team.decidi_sostituzioni), [("Gassed", "Out Of Plan")])

    def test_forced_exit_prefers_rotation_players(self):
        court = [("Fouled", 'C', 75, 24, 60, 14)] + [(f"C{i}", ROLES[i - 1], 80, 30, 90, 10) for i in range(1, 5)]
        bench = [("Out Of Plan", 'C', 85, 0, 100, 0), ("Backup C", 'C', 70, 10, 100, 6)]
        team, by = _in_game(court, bench, quarter=3, clock=300, played_share=0.7)
        team.posizione_in_campo = {'C': team.quintetto[0], 'PG': team.quintetto[1], 'SG': team.quintetto[2],
                                   'SF': team.quintetto[3], 'PF': team.quintetto[4]}
        team.gestisci_uscita_giocatore(by["Fouled"])
        self.assertIs(team.posizione_in_campo['C'], by["Backup C"])



class MinutesFollowThePlan(unittest.TestCase):
    def _team(self, played):
        court = [("Worn Guard", 'PG', 78, 30, 50, played), ("C1", 'SG', 80, 34, 90, 12), ("C2", 'SF', 80, 34, 90, 12),
                 ("C3", 'PF', 80, 32, 90, 12), ("C4", 'C', 80, 30, 90, 12)]
        bench = [("Backup PG", 'PG', 70, 18, 100, 4)]
        team, _ = _in_game(court, bench, quarter=2, clock=0, played_share=0.5)
        return team

    def test_player_under_his_target_stays_on(self):
        team = self._team(played=8)    # pace 15 at half time
        self.assertEqual(_swaps(team, team.decidi_sostituzioni), [])

    def test_player_on_pace_still_rests_when_tired(self):
        team = self._team(played=15)
        self.assertEqual(_swaps(team, team.decidi_sostituzioni), [("Worn Guard", "Backup PG")])

if __name__ == '__main__':
    unittest.main()
