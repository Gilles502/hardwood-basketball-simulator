"""Court spots for the shot map (core/shot_location.py): threes behind the line, twos inside it, on the court."""
import math
import os
import random
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.shot_location import sample_shot, shot_action

RIM_X, RIM_Y = 5.25, 25.0
ACTIONS = ("drive", "post", "post_fade", "catch", "pullup")
N = 2000


def dist_from_rim(s):
    return math.hypot(s["x"] - RIM_X, s["y"] - RIM_Y)


def behind_the_line(s):
    """NBA line: straight 22 ft from the rim in the corners (up to 14 ft from the baseline), 23.75 ft arc elsewhere."""
    if s["x"] <= 14.0:
        return abs(s["y"] - RIM_Y) >= 22.0
    return dist_from_rim(s) >= 23.75


class ShotLocationTests(unittest.TestCase):
    def setUp(self):
        self.rng = random.Random(7)

    def samples(self, zone, action, points, deep=False):
        return [sample_shot(self.rng, zone, action, points, deep) for _ in range(N)]

    def test_threes_are_behind_the_line(self):
        for action in ACTIONS:
            for deep in (False, True):
                for s in self.samples("3", action, 3, deep):
                    self.assertIn(s["zone"], ("corner3", "above3"))
                    self.assertEqual(s["pts"], 3)
                    self.assertTrue(behind_the_line(s), (action, deep, s))
                    if s["zone"] == "corner3":
                        self.assertLessEqual(s["x"], 14.0)

    def test_twos_are_inside_the_line(self):
        for zone in ("rim", "mid"):
            for action in ACTIONS:
                for s in self.samples(zone, action, 2):
                    self.assertEqual(s["pts"], 2)
                    self.assertFalse(behind_the_line(s), (zone, action, s))

    def test_rim_and_paint_ranges(self):
        for s in self.samples("rim", "drive", 2):
            self.assertIn(s["zone"], ("rim", "paint"))
            self.assertLessEqual(dist_from_rim(s), 10.0)
        for s in self.samples("rim", "post", 2):
            self.assertEqual(s["zone"], "paint")
            self.assertTrue(4.0 <= dist_from_rim(s) <= 10.0, s)
        for s in self.samples("mid", "post_fade", 2):
            self.assertEqual(s["zone"], "mid")
            self.assertTrue(10.0 <= dist_from_rim(s) <= 16.0, s)

    def test_on_the_court(self):
        for zone, points in (("rim", 2), ("mid", 2), ("3", 3)):
            for action in ACTIONS:
                for deep in (False, True):
                    for s in self.samples(zone, action, points, deep):
                        self.assertTrue(0 <= s["x"] <= 47 and 0 <= s["y"] <= 50, s)
                        self.assertEqual(s["dist_ft"], round(dist_from_rim(s)))

    def test_catch_threes_use_corners_more(self):
        def corner_share(action):
            return sum(s["zone"] == "corner3" for s in self.samples("3", action, 3)) / N
        self.assertGreater(corner_share("catch"), corner_share("pullup") + 0.2)

    def test_deep_threes_are_deeper(self):
        deep = [dist_from_rim(s) for s in self.samples("3", "pullup", 3, deep=True)]
        self.assertGreaterEqual(min(deep), 27.0 - 1e-6)

    def test_shot_action(self):
        self.assertEqual(shot_action({"is_post_fade": True}, None, "mid"), "post_fade")
        self.assertEqual(shot_action({"is_post_up": True}, None, "rim"), "post")
        self.assertEqual(shot_action({}, None, "rim"), "drive")
        self.assertEqual(shot_action({}, object(), "3"), "catch")
        self.assertEqual(shot_action(None, None, "mid"), "pullup")


if __name__ == '__main__':
    unittest.main()
