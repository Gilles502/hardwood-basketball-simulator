"""Shot profiles: whether a free 2-pointer (catch-and-shoot, swing pass, forced shot) is a jumper or a short shot
near the basket, from the player's size and skills. Bigs who live in the paint take short shots, mid-range shooters
keep their jumpers. All numbers in CONFIG.SHOT_PROFILE."""
import math

from .config import CONFIG


def mid_share(p) -> float:
    """Share (0..1) of this player's free 2-pointers taken as mid-range jumpers."""
    cfg = CONFIG.SHOT_PROFILE
    a, t = p.temp_abilita, p.temp_tendenze
    score = (cfg.BIAS
             + (a.mid_range_shot_rating - 60) * cfg.MID_RATING_W
             + (t.mid_range_shot_tendency - 50) * cfg.MID_TENDENCY_W
             - (a.close_shot_rating - 60) * cfg.CLOSE_RATING_W
             - (getattr(a, 'post_control_rating', 50) - 50) * cfg.POST_RATING_W
             - (a.strength - 60) * cfg.STRENGTH_W
             - (t.post_up_tendency - 30) * cfg.POST_TENDENCY_W
             + cfg.ROLE_OFFSET.get(p.ruolo, 0.0))
    return cfg.MIN_MID + (cfg.MAX_MID - cfg.MIN_MID) / (1.0 + math.exp(-score))


def is_jumper(p, rng) -> bool:
    """Draws whether this free 2-pointer is a jumper (True) or a short shot near the basket (False)."""
    return rng.random() < mid_share(p)
