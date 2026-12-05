"""The situation director inside real games: end-of-period plans, the star in the clutch, heaves, timeouts, fouls."""
import copy
import os
import random
import shutil
import sys
import tempfile
import unittest
from collections import Counter
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import main
from core import db_manager, paths
from core.config import CONFIG
from core.game_engine import Partita
from core.league.builder import build_league_db
from core.league.schema import load_league

TEAMS = []
GAMES = []
N_GAMES = 80


def setUpModule():
    """Fictional league in a temp DB (never data/nba_sim.db); plays N_GAMES watched games once for all tests."""
    global _TMP
    main.main_log.disabled = True
    _TMP = tempfile.mkdtemp(prefix="hardwood_situation_")
    db = os.path.join(_TMP, "league.db")
    build_league_db(load_league(paths.game_path("data", "leagues", "fictional_2002", "league.json")), db)
    with mock.patch.object(db_manager, "DB_NAME", db):
        teams, _fa = main.caricamento_squadre()
    TEAMS.extend(teams)
    for seed in range(N_GAMES):
        GAMES.append(play(seed))


def tearDownModule():
    main.main_log.disabled = False
    shutil.rmtree(_TMP, ignore_errors=True)


def play(seed):
    home, away = (copy.deepcopy(t) for t in (TEAMS[(2 * seed) % len(TEAMS)], TEAMS[(2 * seed + 1) % len(TEAMS)]))
    random.seed(seed)
    game = Partita(home, away, enable_play_log=True)
    home.partita = away.partita = game
    game.gioca()
    return game


def seconds(ev):
    mm, ss = ev['time'].split(':')
    return int(mm) * 60 + int(ss)


class EndOfPeriodTest(unittest.TestCase):
    def test_quarters_end_on_a_late_last_shot(self):
        # Before the director 78% of quarters had their last shot in the final 4 seconds (now ~95%)
        late = total = 0
        for g in GAMES:
            for q in range(1, 5):
                if any(ev['quarter'] == q and 'runs out the clock' in ev['detail'] for ev in g.play_log):
                    continue  # the leader dribbled the game out: no last shot to take
                # a shooting foul at the buzzer is a last shot too (it logs free throws, not a FGA)
                shots = [seconds(ev) for ev in g.play_log if ev['quarter'] == q
                         and (ev.get('shot') or 'Shooting foul' in (ev.get('detail') or ''))]
                if shots:
                    total += 1
                    late += min(shots) <= 4
        self.assertGreater(late / total, 0.88)

    def test_star_takes_clutch_shots(self):
        clutch, whole = Counter(), Counter()
        for g in GAMES:
            for team in (g.squadra_casa, g.squadra_ospite):
                # The engine's star: the first option, or the best player when none is set
                star = (team.tactical_plan.offensive_first_option if team.tactical_plan else None) or                     max(team.roster, key=lambda p: p.ovr).nome
                for ev in g.play_log:
                    if ev.get('shot') and ev['team'] == team.nome:
                        is_star = ev['player'] == star
                        whole['star' if is_star else 'all'] += 1
                        margin = abs(ev['score'][g.squadra_casa.nome] - ev['score'][g.squadra_ospite.nome])
                        if ev['quarter'] >= 4 and seconds(ev) <= 120 and margin <= 6:
                            clutch['star' if is_star else 'all'] += 1
        self.assertGreater(clutch['star'], 0)
        # Before the director the star took 26% of the clutch shots vs 21% of all shots (now ~36%)
        self.assertGreater(clutch['star'] / (clutch['star'] + clutch['all']),
                           whole['star'] / (whole['star'] + whole['all']) + 0.06)

    def test_quarter_scores_add_up(self):
        for g in GAMES:
            for team in (g.squadra_casa.nome, g.squadra_ospite.nome):
                self.assertEqual(sum(g.punteggi_quarti[team]), g.punteggio[team])
            self.assertTrue(all(seconds(ev) >= 0 for ev in g.play_log if ev.get('time')))

    def test_heave_rarely_goes_in(self):
        g = play(99)
        shooter = g.squadra_casa.quintetto[0]
        made = 0
        random.seed(4)
        for _ in range(3000):
            g.tempo_rimanente_secondi = 2
            before = g.punteggio[g.squadra_casa.nome]
            g._risolvi_heave(shooter, g.squadra_casa, g.squadra_ospite)
            made += g.punteggio[g.squadra_casa.nome] > before
            self.assertEqual(g.tempo_rimanente_secondi, 0)
        self.assertAlmostEqual(made / 3000, CONFIG.SITUATION.HEAVE_MAKE, delta=0.015)


class EraPaceTest(unittest.TestCase):
    def test_held_last_shot_goes_up_at_2002_pace(self):
        # A real 2002 save plays at pace 0.91: game seconds run faster than the possession's own count
        held = lost = 0
        for seed in range(300, 340):
            home, away = (copy.deepcopy(t) for t in (TEAMS[(2 * seed) % len(TEAMS)], TEAMS[(2 * seed + 1) % len(TEAMS)]))
            random.seed(seed)
            g = Partita(home, away, enable_play_log=True)
            g.pace_factor = 0.91
            home.partita = away.partita = g
            g.gioca()
            log = g.play_log
            for i, ev in enumerate(log):
                if ev['event_type'] == 'info' and 'holds for the last shot' in ev['detail']:
                    held += 1
                    rest = [e for e in log[i + 1:] if e['quarter'] == ev['quarter']]
                    if not any(e.get('shot') or e['event_type'] in ('foul', 'turnover', 'steal') for e in rest):
                        lost += 1
        self.assertGreater(held, 20)
        self.assertLess(lost / held, 0.03)

    def test_foul_with_nobody_on_the_floor_does_not_crash(self):
        g = play(7)
        with mock.patch.object(type(g.squadra_ospite), 'giocatori_in_campo', return_value=[]):
            self.assertTrue(g._foul_to_stop_clock(g.squadra_ospite, g.squadra_casa))


class MinorFixesTest(unittest.TestCase):
    def test_no_heave_after_offensive_rebound(self):
        for g in GAMES:
            plays = [ev for ev in g.play_log if ev['event_type'] not in ('info', 'timeout')]
            for prev, ev in zip(plays, plays[1:]):
                if 'heave' in (ev.get('detail') or ''):
                    self.assertFalse(prev['event_type'] == 'rebound' and 'Offensive' in prev['detail']
                                     and prev['team'] == ev['team'])

    def test_leader_never_heaves_or_holds_for_a_last_shot_late(self):
        for g in GAMES:
            for ev in g.play_log:
                if ev['quarter'] < CONFIG.SIM.QUARTERS:
                    continue
                other = next(t for t in ev['score'] if t != ev['team'])
                leading = ev['score'][ev['team']] > ev['score'][other]
                if leading and ('heave' in (ev.get('detail') or '') or 'holds for the last shot' in ev['detail']):
                    self.fail(f"leader at {ev['time']}: {ev['detail']}")

    def test_down_three_last_shot_goes_to_a_shooter(self):
        g = play(11)
        team = g.squadra_casa
        on_floor = team.giocatori_in_campo()
        worst = min(on_floor, key=lambda p: p.temp_abilita.three_point_shot_rating)
        team.tactical_plan.offensive_first_option = worst.nome
        best = max(p.temp_abilita.three_point_shot_rating for p in on_floor)
        # the premise: the star is a clearly worse shooter (not true for every five the seed puts on the floor)
        worst.temp_abilita.three_point_shot_rating = min(worst.temp_abilita.three_point_shot_rating,
                                                         best - CONFIG.SITUATION.STAR_THREE_GAP - 1)
        self.assertEqual(g._team_star(team, need_three=True).temp_abilita.three_point_shot_rating, best)

    def test_shooting_foul_counts_for_the_late_bonus(self):
        g = play(12)
        name = g.squadra_ospite.nome
        g.tempo_rimanente_secondi = 100
        g._late_fouls = {g.squadra_casa.nome: 0, name: 0}
        g.team_fouls_quarter = {g.squadra_casa.nome: 0, name: 0}
        self.assertFalse(g._count_team_foul(name))
        self.assertTrue(g._count_team_foul(name))

    def test_heave_counts_every_second_at_a_fast_pace(self):
        g = play(13)
        g.pace_factor = 1.09
        g.tempo_rimanente_secondi = 2
        p = g.squadra_casa.giocatori_in_campo()[0]
        before = p.game_stats.secondi_giocati
        g._risolvi_heave(p, g.squadra_casa, g.squadra_ospite)
        self.assertEqual(p.game_stats.secondi_giocati - before, 2)


class TimeoutFoulTest(unittest.TestCase):
    def test_timeouts_never_negative_and_bounded(self):
        called = 0
        for g in GAMES:
            per_team = Counter(ev['team'] for ev in g.play_log if ev['event_type'] == 'timeout')
            called += sum(per_team.values())
            for team, n in per_team.items():
                self.assertLessEqual(n, g.timeouts_granted[team])
            self.assertTrue(all(v >= 0 for v in g.timeouts_left.values()))
        self.assertGreater(called, 0)

    def test_fouls_to_stop_the_clock_only_late_and_trailing(self):
        seen = 0
        for g in GAMES:
            for ev in g.play_log:
                if 'to stop the clock' in (ev.get('detail') or ''):
                    seen += 1
                    self.assertGreaterEqual(ev['quarter'], 4)
                    self.assertLessEqual(seconds(ev), CONFIG.SITUATION.FOUL_MAX_SECONDS)
                    other = next(t for t in ev['score'] if t != ev['team'])
                    self.assertLess(ev['score'][ev['team']], ev['score'][other])  # the fouling team trails
        self.assertGreater(seen, 0)

    def test_fta_rise_bounded(self):
        # Before the director: 24.2 FTA per team (200-game probe), now ~26.0; 40 games vary by about 0.5, so this
        # guards against fouling getting out of hand rather than measuring the rise
        fta = sum(l['game_stats'].tiri_liberi_tentati for g in GAMES for lines in g.final_box_scores.values()
                  for l in lines)
        self.assertLess(fta / (2 * len(GAMES)), 27.0)

    def test_advance_ball_no_heave(self):
        for g in GAMES:
            log = g.play_log
            for i, ev in enumerate(log):
                if ev['event_type'] == 'timeout' and 'advance' in ev['detail']:
                    # the same possession: events up to the first one by the other team
                    for e in log[i + 1:]:
                        if e['team'] != ev['team'] and e['event_type'] != 'foul':
                            break
                        if e.get('shot'):
                            self.assertNotIn('heave', e['detail'])
                            break

    def test_overtime_tops_up_timeouts(self):
        for seed in range(200, 600):
            g = play(seed)
            overtimes = len(g.punteggi_quarti[g.squadra_casa.nome]) - CONFIG.SIM.QUARTERS
            if overtimes > 0:
                cfg = CONFIG.SITUATION
                for team in g.timeouts_granted:
                    self.assertEqual(g.timeouts_granted[team], cfg.TIMEOUTS_PER_GAME + overtimes * cfg.TIMEOUTS_PER_OVERTIME)
                return
        self.skipTest("no overtime game in the seed range")


class FeedLinesTest(unittest.TestCase):
    def test_feed_lines_for_plans(self):
        info = [ev for g in GAMES for ev in g.play_log if ev['event_type'] == 'info']
        self.assertTrue(any('holds for the last shot, ball to ' in ev['detail'] for ev in info))
        self.assertTrue(any('2-for-1' in ev['detail'] for ev in info))
        for ev in info:
            self.assertEqual(ev['player'], '')
            self.assertEqual(ev['commentary'], ev['detail'])
        timeouts = [ev for g in GAMES for ev in g.play_log if ev['event_type'] == 'timeout']
        self.assertTrue(timeouts and all(ev['detail'].startswith('Timeout ' + ev['team']) for ev in timeouts))


if __name__ == '__main__':
    unittest.main()
