"""Tactics cleanup (docs/superpowers/specs/2026-11-30-tactics-cleanup-design.md): ball handlers, a working Pace,
Points of Emphasis folded into the Playbook, matchups that keep the lockdown on the stars you did not assign."""
import unittest
from types import SimpleNamespace

from core.config import CONFIG
from core.models import TacticalPlan


def _p(name):
    return SimpleNamespace(nome=name, id='')


class BallHandlers(unittest.TestCase):
    def test_without_handler_weights_unchanged(self):
        from core.game_engine import Partita
        tp = TacticalPlan(offensive_first_option="Big", player_touch_modifiers={"Big": "GO_TO_GUY", "Bench": "ROLE_PLAYER"})
        self.assertAlmostEqual(Partita._orchestrator_weight_mult(_p("Big"), tp), 1.5 * 1.3)
        self.assertAlmostEqual(Partita._orchestrator_weight_mult(_p("Bench"), tp), 0.7)
        self.assertAlmostEqual(Partita._orchestrator_weight_mult(_p("Other"), tp), 1.0)

    def test_go_to_no_longer_boosts_orchestrator_with_a_handler(self):
        from core.game_engine import Partita
        tp = TacticalPlan(offensive_first_option="Big", player_touch_modifiers={"Big": "GO_TO_GUY"},
                          ball_handler="Point", ball_handler_2="Wing")
        cfg = CONFIG.COACHINGTACTICS
        self.assertAlmostEqual(Partita._orchestrator_weight_mult(_p("Big"), tp), 1.0)
        self.assertAlmostEqual(Partita._orchestrator_weight_mult(_p("Point"), tp), cfg.BALL_HANDLER_MULT)
        self.assertAlmostEqual(Partita._orchestrator_weight_mult(_p("Wing"), tp), cfg.BALL_HANDLER_2_MULT)

    def test_no_plan_is_neutral(self):
        from core.game_engine import Partita
        self.assertEqual(Partita._orchestrator_weight_mult(_p("Any"), None), 1.0)

    def test_plan_roundtrip_keeps_handlers(self):
        from core.save_manager import serialize_tactical_plan, deserialize_tactical_plan
        tp = TacticalPlan(ball_handler="Point", ball_handler_2="Wing")
        back = deserialize_tactical_plan(serialize_tactical_plan(tp))
        self.assertEqual((back.ball_handler, back.ball_handler_2), ("Point", "Wing"))
        old = deserialize_tactical_plan({"pnr_coverage": "DROP"})
        self.assertIsNone(old.ball_handler)

    def test_stale_names_cleared(self):
        from main import Tournament
        tp = TacticalPlan(ball_handler="Gone", ball_handler_2="Point",
                          player_touch_modifiers={"Gone": "GO_TO_GUY", "Point": "SECONDARY"})
        squadra = SimpleNamespace(tactical_plan=tp, roster=[SimpleNamespace(nome="Point", id='')])
        Tournament._clear_stale_offensive_options(squadra)
        self.assertIsNone(tp.ball_handler)
        self.assertEqual(tp.ball_handler_2, "Point")
        self.assertEqual(tp.player_touch_modifiers, {"Point": "SECONDARY"})


class Pace(unittest.TestCase):
    def test_pace_shifts_transition(self):
        from core.game_engine import Partita
        team = lambda pace: SimpleNamespace(tactical_plan=TacticalPlan(pace_preference=pace))
        self.assertEqual(Partita._pace_shift(team("7_SECONDS_OR_LESS")), -1)
        self.assertEqual(Partita._pace_shift(team("BALANCED")), 0)
        self.assertEqual(Partita._pace_shift(team("GRIT_AND_GRIND")), 0)
        self.assertEqual(Partita._pace_shift(SimpleNamespace()), 0)

    def test_slow_pace_holds_the_game_clock_not_the_shot_clock(self):
        from core.game_engine import Partita
        team = lambda pace: SimpleNamespace(tactical_plan=TacticalPlan(pace_preference=pace))
        self.assertEqual(Partita._pace_hold(team("GRIT_AND_GRIND")), 1)
        self.assertEqual(Partita._pace_hold(team("BALANCED")), 0)
        self.assertEqual(Partita._pace_hold(team("7_SECONDS_OR_LESS")), 0)


def _team(scheme="MAN_TO_MAN", focus="BALANCED", pace="BALANCED", poe="Balanced Approach"):
    return SimpleNamespace(active_poe=poe, tactical_plan=TacticalPlan(defensive_scheme=scheme, offensive_focus=focus,
                                                                      pace_preference=pace))


class PointsOfEmphasisFolded(unittest.TestCase):
    def test_engine_ignores_poe(self):
        import inspect
        import core.game_engine as ge
        self.assertNotIn("active_poe", inspect.getsource(ge))
        from core.game_engine import Partita
        self.assertEqual(Partita._scheme_effect(_team(poe="Full-Court Press"), "steal_attempt_modifier"), 1.0)

    def test_press_and_zone_effects(self):
        from core.game_engine import Partita
        self.assertEqual(Partita._scheme_effect(_team("FULL_PRESS"), "steal_attempt_modifier"), 1.5)
        self.assertEqual(Partita._scheme_effect(_team("FULL_PRESS"), "fatigue_increase_modifier"), 1.3)
        self.assertEqual(Partita._scheme_effect(_team("ZONE_2_3"), "help_defense_chance_modifier"), 1.25)
        self.assertEqual(Partita._scheme_effect(_team("ZONE_3_2"), "help_defense_chance_modifier"), 1.0)

    def test_old_poe_becomes_its_playbook_choice(self):
        from core.save_manager import migrate_poe
        cases = {"Full-Court Press": ("defensive_scheme", "FULL_PRESS"), "Protect the Paint": ("defensive_scheme", "ZONE_2_3"),
                 "Run Shooters Off the Line": ("defensive_scheme", "ZONE_3_2"), "Pound the Paint": ("offensive_focus", "POUND_PAINT"),
                 "Hunt for Threes": ("offensive_focus", "HUNT_THREES"), "Feed the Hot Hand": ("offensive_focus", "FEED_HOT_HAND"),
                 "Push the Pace": ("pace_preference", "7_SECONDS_OR_LESS")}
        for poe, (field, value) in cases.items():
            team = _team(poe=poe)
            migrate_poe(team)
            self.assertEqual(getattr(team.tactical_plan, field), value, poe)
            self.assertEqual(team.active_poe, "Balanced Approach")

    def test_old_poe_never_overwrites_a_playbook_choice(self):
        from core.save_manager import migrate_poe
        team = _team(scheme="ZONE_3_2", poe="Full-Court Press")
        migrate_poe(team)
        self.assertEqual(team.tactical_plan.defensive_scheme, "ZONE_3_2")
        self.assertEqual(team.active_poe, "Balanced Approach")

    def test_hot_hand_focus(self):
        from core.models import Squadra
        hot = SimpleNamespace(game_stats=SimpleNamespace(punti=20))
        per = CONFIG.COACHINGTACTICS.HOT_HAND_FOCUS_PER_POINT
        self.assertAlmostEqual(Squadra._hot_hand_bonus(hot, TacticalPlan(offensive_focus="FEED_HOT_HAND")), 20 * per)
        self.assertEqual(Squadra._hot_hand_bonus(hot, TacticalPlan()), 0.0)


def _pl(name, role, perim=60, interior=60, touch=50, three=60):
    ab = SimpleNamespace(perimeter_defense_rating=perim, interior_defense_rating=interior, close_shot_rating=60,
                         mid_range_shot_rating=60, three_point_shot_rating=three)
    return SimpleNamespace(nome=name, ruolo=role, temp_abilita=ab, abilita=ab,
                           temp_tendenze=SimpleNamespace(touch_tendency=touch), tendenze=SimpleNamespace(touch_tendency=touch))


def _matchup_setup(matchups):
    from unittest import mock
    from core.models import Squadra
    offense = [_pl("Star A", 'SF', touch=90, three=90), _pl("Star B", 'SG', touch=90, three=90),
               _pl("O PG", 'PG'), _pl("O PF", 'PF'), _pl("O C", 'C')]
    defense = [_pl("Stopper", 'SF', perim=92), _pl("Second", 'SG', perim=85), _pl("D PG", 'PG'),
               _pl("D PF", 'PF'), _pl("D C", 'C')]
    att = Squadra(nome="Them", roster=offense)
    att.giocatori_in_campo = lambda: offense
    att.posizione_in_campo = {p.ruolo: p for p in offense}
    for p in offense:
        p.squadra = att
    dif = Squadra(nome="Us", roster=defense)
    dif.giocatori_in_campo = lambda: defense
    dif.posizione_in_campo = {p.ruolo: p for p in defense}
    dif.tactical_plan = TacticalPlan(opponent_plans={"Them": {"matchups": matchups}})
    by = {p.nome: p for p in offense + defense}
    return dif, by, mock.patch('core.models.random.random', return_value=0.0)


class Matchups(unittest.TestCase):
    def test_assigned_matchup_wins(self):
        dif, by, rnd = _matchup_setup({"Star A": "D PG"})
        with rnd:
            self.assertIs(dif.scegli_difensore(by["Star A"]), by["D PG"])

    def test_unassigned_star_keeps_the_lockdown(self):
        dif, by, rnd = _matchup_setup({"O C": "D C"})
        with rnd:
            self.assertIs(dif.scegli_difensore(by["Star B"]), by["Stopper"])

    def test_lockdown_never_takes_an_assigned_defender(self):
        dif, by, rnd = _matchup_setup({"Star A": "Stopper"})
        with rnd:
            self.assertIs(dif.scegli_difensore(by["Star B"]), by["Second"])


if __name__ == '__main__':
    unittest.main()
