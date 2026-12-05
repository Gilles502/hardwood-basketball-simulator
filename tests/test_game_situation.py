"""Game situation director: possession plans, fouls to stop the clock and timeouts from the game state."""
import os
import random
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core import game_situation as gs
from core.game_situation import GameState, executes, plan_possession, should_foul, tension, timeout_reason


def state(**kw):
    base = dict(period=1, regulation_periods=4, clock_left=500, margin=0, timeouts_off=6, timeouts_def=6,
                def_team_fouls=0, is_playoff=False, run_against_off=0)
    base.update(kw)
    return GameState(**base)


ALWAYS = mock.patch.object(gs, 'executes', return_value=True)
NEVER = mock.patch.object(gs, 'executes', return_value=False)


class PlanTest(unittest.TestCase):
    def setUp(self):
        self.rng = random.Random(1)

    def test_two_for_one_window(self):
        with ALWAYS:
            plan = plan_possession(state(clock_left=35), 75, self.rng)
        self.assertEqual(plan.kind, 'two_for_one')
        self.assertLessEqual(plan.shot_window, 10)

    def test_last_shot_when_clock_below_24(self):
        with ALWAYS:
            plan = plan_possession(state(period=2, clock_left=18), 75, self.rng)
        self.assertEqual(plan.kind, 'last_shot')
        self.assertGreaterEqual(plan.burn, 10)
        self.assertLessEqual(plan.burn, 16)
        self.assertEqual(plan.star_focus, 1.0)

    def test_heave_with_two_seconds(self):
        with NEVER:  # anyone throws it, coach or not
            self.assertEqual(plan_possession(state(clock_left=2), 75, self.rng).kind, 'heave')

    def test_quick_shot_not_heave_after_offensive_rebound(self):
        with ALWAYS:
            plan = plan_possession(state(clock_left=2, kept_possession=True), 75, self.rng)
        self.assertNotEqual(plan.kind, 'heave')
        self.assertIsNotNone(plan.shot_window)

    def test_leader_runs_out_the_clock(self):
        for clock in (2, 15, 24):
            self.assertEqual(plan_possession(state(period=4, clock_left=clock, margin=2), 75, self.rng).kind, 'hold')
        self.assertNotEqual(plan_possession(state(period=2, clock_left=15, margin=2), 75, self.rng).kind, 'hold')

    def test_no_heave_after_advance_ball(self):
        with ALWAYS:
            plan = plan_possession(state(period=4, clock_left=2, margin=-2, advance_ball=True), 75, self.rng)
        self.assertEqual(plan.kind, 'last_shot')
        self.assertEqual(plan.burn, 0)

    def test_milk_when_leading_late(self):
        with ALWAYS:
            plan = plan_possession(state(period=4, clock_left=90, margin=4), 75, self.rng)
        self.assertEqual(plan.kind, 'milk')
        self.assertGreater(plan.burn, 0)

    def test_milk_never_runs_past_the_shot_clock(self):
        with ALWAYS:
            for clock in (30, 60, 90, 119):
                plan = plan_possession(state(period=4, clock_left=clock, margin=4), 75, random.Random(clock))
                self.assertEqual(plan.kind, 'milk')
                self.assertLessEqual(plan.burn + plan.shot_window, 24)

    def test_hurry_and_three_when_down_three_late(self):
        with ALWAYS:
            plan = plan_possession(state(period=4, clock_left=50, margin=-3), 75, self.rng)
        self.assertEqual(plan.kind, 'hurry')
        self.assertTrue(plan.look_for_three)

    def test_down_three_last_shot_looks_for_three(self):
        with ALWAYS:
            plan = plan_possession(state(period=4, clock_left=15, margin=-3), 75, self.rng)
        self.assertEqual(plan.kind, 'last_shot')
        self.assertTrue(plan.look_for_three)

    def test_defense_denies_three_when_up_three(self):
        with ALWAYS:
            plan = plan_possession(state(period=4, clock_left=15, margin=-3), 75, self.rng)
        self.assertTrue(plan.deny_three)

    def test_bad_execution_falls_back_to_normal(self):
        with NEVER:
            self.assertEqual(plan_possession(state(clock_left=35), 75, self.rng).kind, 'normal')

    def test_normal_early_game(self):
        plan = plan_possession(state(clock_left=500), 75, self.rng)
        self.assertEqual(plan.kind, 'normal')
        self.assertEqual(plan.star_focus, 0.0)

    def test_playoff_q2_star_focus_higher_than_regular(self):
        regular = plan_possession(state(period=2, clock_left=300, margin=2), 75, self.rng)
        playoff = plan_possession(state(period=2, clock_left=300, margin=2, is_playoff=True), 75, self.rng)
        self.assertGreater(playoff.star_focus, regular.star_focus)

    def test_tension_grows_late_and_close(self):
        self.assertGreater(tension(state(period=4, clock_left=30, margin=1)), 0.8)
        self.assertLess(tension(state(period=4, clock_left=30, margin=20)), 0.1)
        self.assertEqual(tension(state(period=1, clock_left=30, margin=1)), 0.0)


class ExecutesTest(unittest.TestCase):
    def rate(self, acumen):
        rng = random.Random(5)
        return sum(executes(acumen, rng) for _ in range(4000)) / 4000

    def test_bad_coach_misses_more(self):
        self.assertAlmostEqual(self.rate(50), 0.65, delta=0.03)
        self.assertAlmostEqual(self.rate(75), 0.80, delta=0.03)
        self.assertAlmostEqual(self.rate(99), 0.95, delta=0.02)


class FoulTest(unittest.TestCase):
    def setUp(self):
        self.rng = random.Random(2)

    def test_should_foul_only_when_trailing_in_reach(self):
        with ALWAYS:
            # margin is offense minus defense: the defense trails when it is positive
            self.assertTrue(should_foul(state(period=4, clock_left=40, margin=5), 75, self.rng))
            self.assertTrue(should_foul(state(period=4, clock_left=20, margin=2), 75, self.rng))
            self.assertFalse(should_foul(state(period=4, clock_left=40, margin=-2), 75, self.rng))
            self.assertFalse(should_foul(state(period=4, clock_left=40, margin=15), 75, self.rng))
            self.assertFalse(should_foul(state(period=4, clock_left=50, margin=2), 75, self.rng))
            self.assertFalse(should_foul(state(period=3, clock_left=20, margin=5), 75, self.rng))

    def test_no_foul_when_out_of_reach_or_at_the_buzzer(self):
        with ALWAYS:
            self.assertFalse(should_foul(state(period=4, clock_left=5, margin=4), 75, self.rng))
            self.assertFalse(should_foul(state(period=4, clock_left=2, margin=2), 75, self.rng))
            self.assertTrue(should_foul(state(period=4, clock_left=28, margin=8), 75, self.rng))

    def test_hack_only_in_the_bonus(self):
        self.assertFalse(any(should_foul(state(period=4, clock_left=400, margin=4, worst_ft_on_floor=38, def_team_fouls=2),
                                         75, self.rng) for _ in range(500)))

    def test_late_coach_does_not_foul_yet(self):
        with NEVER:
            self.assertFalse(should_foul(state(period=4, clock_left=40, margin=5), 75, self.rng))

    def test_hack_only_on_terrible_shooter(self):
        hits = sum(should_foul(state(period=4, clock_left=400, margin=4, worst_ft_on_floor=38, def_team_fouls=4),
                               75, self.rng) for _ in range(2000))
        self.assertGreater(hits, 0)
        self.assertLess(hits, 2000 * 0.3)
        self.assertFalse(any(should_foul(state(period=4, clock_left=400, margin=4, worst_ft_on_floor=70), 75, self.rng)
                             for _ in range(500)))


class TimeoutTest(unittest.TestCase):
    def setUp(self):
        self.rng = random.Random(3)

    def test_timeout_stop_run(self):
        with ALWAYS:
            reasons = {timeout_reason(state(run_against_off=10), True, 75, self.rng) for _ in range(50)}
        self.assertIn('stop_run', reasons)

    def test_timeout_needs_timeouts_left(self):
        with ALWAYS:
            self.assertIsNone(timeout_reason(state(run_against_off=12, timeouts_off=0), True, 75, self.rng))

    def test_only_the_offense_calls(self):
        self.assertIsNone(timeout_reason(state(run_against_off=12), False, 75, self.rng))

    def test_good_coach_saves_timeouts(self):
        s = state(period=2, run_against_off=8, timeouts_off=2)
        with ALWAYS:
            self.assertFalse(any(timeout_reason(s, True, 95, self.rng) for _ in range(50)))
        with NEVER:
            self.assertIn('stop_run', {timeout_reason(s, True, 50, self.rng) for _ in range(50)})

    def test_advance_ball_late_and_close(self):
        with ALWAYS:
            self.assertEqual(timeout_reason(state(period=4, clock_left=12, margin=-2), True, 75, self.rng),
                             'advance_ball')
            self.assertIsNone(timeout_reason(state(period=4, clock_left=12, margin=-12), True, 75, self.rng))


if __name__ == '__main__':
    unittest.main()
