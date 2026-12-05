"""Game situation director: reads the state of the game before a possession and decides how to play it.

Pure functions (state -> plan / foul / timeout), no engine objects, so every rule is unit-testable. The same logic
runs for every team; the coach's tactical_acumen only sets how often a plan is executed well (`executes`): a bad
coach sometimes skips the 2-for-1, lets the clock run out, fouls too late or spends a timeout early.
All numbers in CONFIG.SITUATION.
"""
import math
from dataclasses import dataclass
from typing import Optional

from .config import CONFIG


@dataclass
class GameState:
    """The game seen by the team with the ball. margin = offense points minus defense points."""
    period: int
    regulation_periods: int
    clock_left: int
    margin: int
    timeouts_off: int
    timeouts_def: int
    def_team_fouls: int
    is_playoff: bool
    run_against_off: int          # points of the defense's current unanswered run
    worst_ft_on_floor: int = 75   # lowest free-throw rating among the offense on the floor
    advance_ball: bool = False    # the offense just used a timeout to move the ball to the frontcourt
    kept_possession: bool = False  # the offense kept the ball (offensive rebound, inbound): it is near the basket

    @property
    def last_period(self) -> bool:
        return self.period >= self.regulation_periods


@dataclass
class Plan:
    kind: str = "normal"                # normal, two_for_one, last_shot, quick_shot, heave, hold, milk, hurry
    shot_window: Optional[int] = None   # seconds the possession may use after the run-down
    burn: int = 0                       # seconds run off the clock before the play
    star_focus: float = 0.0             # 0..1, ball to the first option / hot hand
    look_for_three: bool = False
    deny_three: bool = False            # the defense takes the three away


def _clamp(x: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, x))


def executes(acumen: int, rng) -> bool:
    """Whether the coach executes a plan well this time."""
    cfg = CONFIG.SITUATION
    chance = _clamp(cfg.EXEC_AT_50 + (acumen - 50) * cfg.EXEC_PER_POINT, cfg.EXEC_MIN, cfg.EXEC_MAX)
    return rng.random() < chance


def tension(s: GameState) -> float:
    """0..1: how much the moment matters. Late and close in the last period; playoffs add a floor everywhere."""
    cfg = CONFIG.SITUATION
    margin_t = _clamp(1 - abs(s.margin) / cfg.TENSION_MARGIN)
    late = _clamp(1 - s.clock_left / cfg.TENSION_SECONDS) * margin_t if s.last_period else 0.0
    return max(late, cfg.PLAYOFF_TENSION * margin_t) if s.is_playoff else late


def plan_possession(s: GameState, acumen: int, rng, def_acumen: int = 75) -> Plan:
    """The plan for this possession. A plan the coach fails to execute becomes a normal possession."""
    cfg = CONFIG.SITUATION
    focus = round(tension(s), 3)
    deny = (s.last_period and s.margin == -3 and s.clock_left <= cfg.DENY_SECONDS and executes(def_acumen, rng))

    if s.last_period and s.margin > 0 and s.clock_left <= 24:
        return Plan("hold")  # the shot clock is off: the leader dribbles the game out
    if s.advance_ball and s.clock_left <= 24:
        return Plan("last_shot", shot_window=s.clock_left, star_focus=1.0,
                    look_for_three=s.margin == -3, deny_three=deny)
    if s.clock_left <= cfg.HEAVE_SECONDS:
        if s.kept_possession:  # already near the basket: a quick shot or a tip, not a heave
            return Plan("quick_shot", shot_window=s.clock_left, deny_three=deny)
        return Plan("heave", shot_window=s.clock_left, deny_three=deny)

    close_late = s.last_period and abs(s.margin) <= cfg.CLOSE_MARGIN
    if s.clock_left <= 24:
        if close_late and s.margin < -3:
            plan = Plan("hurry", shot_window=min(cfg.HURRY_WINDOW, s.clock_left), star_focus=1.0,
                        look_for_three=True)
        else:
            shoot_at = rng.randint(*cfg.LAST_SHOT_TARGET)
            burn = max(0, s.clock_left - shoot_at - cfg.LAST_SHOT_PLAY_SECONDS)
            plan = Plan("last_shot", shot_window=s.clock_left - burn, burn=burn, star_focus=1.0,
                        look_for_three=close_late and s.margin == -3, deny_three=deny)
        return plan if executes(acumen, rng) else Plan(star_focus=focus, deny_three=deny)

    lo, hi = cfg.TWO_FOR_ONE_WINDOW
    if lo <= s.clock_left <= hi and not (close_late and s.margin != 0):
        if executes(acumen, rng):
            return Plan("two_for_one", shot_window=rng.randint(*cfg.TWO_FOR_ONE_SHOT), star_focus=focus)
        return Plan(star_focus=focus)

    if close_late and s.clock_left <= cfg.CLOSE_GAME_SECONDS and s.margin != 0:
        if not executes(acumen, rng):
            return Plan(star_focus=focus)
        if s.margin > 0:
            burn = min(rng.randint(*cfg.MILK_BURN), max(0, s.clock_left - 24))
            return Plan("milk", burn=burn, shot_window=24 - burn, star_focus=focus)
        return Plan("hurry", shot_window=cfg.HURRY_WINDOW, star_focus=focus,
                    look_for_three=s.margin <= -3 and s.clock_left <= cfg.HURRY_THREE_SECONDS)
    return Plan(star_focus=focus)


def should_foul(s: GameState, acumen: int, rng) -> bool:
    """The defense (trailing when s.margin > 0) fouls to stop the clock, or hacks a terrible free-throw shooter."""
    cfg = CONFIG.SITUATION
    if not s.last_period or s.margin <= 0 or s.clock_left <= cfg.HEAVE_SECONDS:
        return False
    if s.margin > 3 * math.ceil(s.clock_left / cfg.FOUL_CYCLE_SECONDS):
        return False  # out of reach even with a three on every trip
    if s.clock_left <= cfg.FOUL_LAST_SECONDS and s.margin <= cfg.FOUL_MAX_MARGIN:
        return executes(acumen, rng)
    if s.clock_left <= cfg.FOUL_MAX_SECONDS and cfg.FOUL_MULTI_MARGIN <= s.margin <= cfg.FOUL_MAX_MARGIN:
        return executes(acumen, rng)
    if (s.worst_ft_on_floor < cfg.HACK_FT_MAX and s.clock_left <= cfg.HACK_MAX_SECONDS
            and s.margin <= cfg.HACK_MAX_MARGIN and s.def_team_fouls >= cfg.TEAM_FOULS_TO_BONUS - 1):
        return rng.random() < cfg.HACK_CHANCE
    return False


def timeout_reason(s: GameState, team_is_offense: bool, acumen: int, rng) -> Optional[str]:
    """Why the team calls a timeout now (advance_ball, last_possession, stop_run), or None.
    Only the team with the ball calls one (NBA dead-ball rule, simplified)."""
    cfg = CONFIG.SITUATION
    if not team_is_offense or s.timeouts_off <= 0:
        return None
    if (s.last_period and s.clock_left <= cfg.ADVANCE_SECONDS and -cfg.ADVANCE_MARGIN <= s.margin <= 0
            and not s.advance_ball):
        return "advance_ball" if executes(acumen, rng) else None
    if s.run_against_off >= cfg.RUN_THRESHOLD and rng.random() < cfg.STOP_RUN_CHANCE:
        saving = s.timeouts_off <= cfg.TIMEOUT_RESERVE and not (s.last_period and s.clock_left <= 24)
        if saving and executes(acumen, rng):
            return None  # a good coach keeps the last ones for the end
        return "stop_run"
    return None
