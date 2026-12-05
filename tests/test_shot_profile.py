"""Shot profiles: a free 2-pointer is a jumper or a short shot near the basket, by size and skills."""
import os
import random
import sys
import unittest
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.config import CONFIG
from core.shot_profile import is_jumper, mid_share


def player(role, mid=60, close=60, post=50, strength=60, mid_tend=50, post_tend=30):
    return SimpleNamespace(
        ruolo=role,
        temp_abilita=SimpleNamespace(mid_range_shot_rating=mid, close_shot_rating=close,
                                     post_control_rating=post, strength=strength),
        temp_tendenze=SimpleNamespace(mid_range_shot_tendency=mid_tend, post_up_tendency=post_tend))


class ShotProfileTest(unittest.TestCase):
    def test_traditional_center_rarely_jumper(self):
        self.assertLess(mid_share(player('C', mid=45, close=75, post=75, strength=80, mid_tend=20, post_tend=70)), 0.30)

    def test_mid_range_master_keeps_jumpers(self):
        self.assertGreater(mid_share(player('SG', mid=88, close=60, mid_tend=80)), 0.75)

    def test_stretch_big_keeps_jumpers(self):
        self.assertGreater(mid_share(player('PF', mid=82, close=65, post=50, strength=65, mid_tend=70)), 0.60)

    def test_share_bounded(self):
        cfg = CONFIG.SHOT_PROFILE
        for p in (player('C', 25, 99, 99, 99, 0, 99), player('PG', 99, 25, 25, 25, 99, 0)):
            self.assertGreaterEqual(mid_share(p), cfg.MIN_MID)
            self.assertLessEqual(mid_share(p), cfg.MAX_MID)

    def test_is_jumper_follows_share(self):
        rng = random.Random(3)
        big = player('C', mid=45, close=75, post=75, strength=80, mid_tend=20, post_tend=70)
        share = sum(is_jumper(big, rng) for _ in range(4000)) / 4000
        self.assertAlmostEqual(share, mid_share(big), delta=0.03)


if __name__ == '__main__':
    unittest.main()
