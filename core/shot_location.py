"""Court spots for the Courtside Live shot map.

The engine has already decided the shot (its zone: rim / mid / 3, and the action that led to it); this module only
places it on the floor, so the map can draw it. Nothing here changes a shot's chance to go in. All numbers live in
CONFIG.SHOT_LOCATION. Frame: the attacking half, in feet, x from the baseline toward half court, y from the left
sideline, rim at (RIM_X, 25).
"""
import math
import random
from typing import Optional

from .config import CONFIG

ACTIONS = ("drive", "post", "post_fade", "catch", "pullup")


def shot_action(contesto: Optional[dict], passer, engine_zone: str) -> str:
    """The kind of shot, from what the engine knows when it resolves it."""
    contesto = contesto or {}
    if contesto.get("is_post_fade"):
        return "post_fade"
    if contesto.get("is_post_up") or contesto.get("is_short_two"):
        return "post"
    if engine_zone == "rim":
        return "drive"
    return "catch" if passer else "pullup"


def _spot(rng: random.Random, dist: float, max_angle_deg: float, min_angle_deg: float = 0.0):
    """A point `dist` feet from the rim, at an angle off the rim-to-half-court axis, on either side."""
    cfg = CONFIG.SHOT_LOCATION
    angle = math.radians(rng.uniform(min_angle_deg, max_angle_deg)) * rng.choice((-1, 1))
    return cfg.RIM_X + dist * math.cos(angle), cfg.COURT_WIDTH / 2 + dist * math.sin(angle)


def _three(rng: random.Random, action: str, deep: bool, heave: bool = False):
    cfg = CONFIG.SHOT_LOCATION
    corner_share = cfg.CORNER3_SHARE_CATCH if action == "catch" else cfg.CORNER3_SHARE_PULLUP
    if not deep and not heave and rng.random() < corner_share:
        lateral = rng.uniform(*cfg.CORNER3_LATERAL_FT) * rng.choice((-1, 1))
        return rng.uniform(*cfg.CORNER3_X), cfg.COURT_WIDTH / 2 + lateral, "corner3"
    dist = rng.uniform(*(cfg.HEAVE_FT if heave else cfg.DEEP3_FT if deep else cfg.ABOVE3_FT))
    # Above the break: past the end of the corner segment and inside the sidelines.
    max_angle = min(math.acos(min(1.0, (cfg.CORNER_LINE_X + 0.5 - cfg.RIM_X) / dist)),
                    math.asin(min(1.0, cfg.MAX_LATERAL_FT / dist)))
    x, y = _spot(rng, dist, math.degrees(max_angle))
    return x, y, "above3"


def _two(rng: random.Random, engine_zone: str, action: str):
    cfg = CONFIG.SHOT_LOCATION
    if engine_zone == "rim":
        if action == "post":
            x, y = _spot(rng, rng.uniform(*cfg.POST_HOOK_FT), 80.0, 20.0)
            return x, y, "paint"
        if rng.random() < cfg.DRIVE_FLOATER_SHARE:
            dist = rng.uniform(*cfg.PAINT_FT)
            x, y = _spot(rng, dist, 75.0)
        else:
            dist = rng.uniform(0.5, cfg.RIM_MAX_FT)
            x, y = _spot(rng, dist, 90.0)
        return x, y, "rim" if dist <= cfg.RIM_MAX_FT else "paint"
    if action == "post_fade":
        x, y = _spot(rng, rng.uniform(*cfg.POST_FADE_FT), *reversed(cfg.POST_FADE_ANGLE_DEG))
    elif action == "catch":
        x, y = _spot(rng, rng.uniform(*cfg.CATCH_MID_FT), cfg.CATCH_MID_ANGLE_DEG)
    else:
        x, y = _spot(rng, rng.uniform(*cfg.PULLUP_MID_FT), cfg.PULLUP_MID_ANGLE_DEG)
    return x, y, "mid"


def sample_shot(rng: random.Random, engine_zone: str, action: str, points: int, deep: bool = False,
                heave: bool = False) -> dict:
    """Court spot of one shot: {"x", "y", "zone" (rim/paint/mid/corner3/above3), "dist_ft", "pts"}."""
    cfg = CONFIG.SHOT_LOCATION
    if points == 3:
        x, y, zone = _three(rng, action, deep, heave)
    else:
        x, y, zone = _two(rng, engine_zone, action)
    x = max(0.0, min(cfg.COURT_HALF_X, x))
    y = max(0.0, min(cfg.COURT_WIDTH, y))
    dist = math.hypot(x - cfg.RIM_X, y - cfg.COURT_WIDTH / 2)
    return {"x": x, "y": y, "zone": zone, "dist_ft": round(dist), "pts": 3 if points == 3 else 2}
