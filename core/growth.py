"""How fast a player grows toward his potential, from minutes, games and performance (CONFIG.PROGRESSION).
Giocatore.gestisci_progressione_offseason applies these rules every summer; growth_outlook shows them during the
season ("Growth this season"), so the page and the summer always agree. Ages are summer ages (age + 1): the
progression adds the year before it applies its rules."""
from __future__ import annotations

from typing import Optional

from .config import CONFIG


def playing_time_factor(mpg: float, gp: int) -> float:
    """Share of the normal growth his playing time earns: the first band whose MPG and GP he reaches."""
    cfg = CONFIG.PROGRESSION
    for min_mpg, min_gp, factor in cfg.PLAYING_TIME_BANDS:
        if gp >= min_gp and mpg >= min_mpg:
            return factor
    return cfg.PLAYING_TIME_FLOOR


def performance_multiplier(age: int, pot: int, delta: float) -> float:
    """Growth multiplier from performance_delta (PVS - OVR) at summer age `age`."""
    cfg = CONFIG.PROGRESSION
    if age <= 25:
        max_age, min_pot, elite_delta, elite_mult = cfg.PERF_MULT_ELITE_YOUTH
        if age <= max_age and pot >= min_pot:
            return elite_mult if delta <= elite_delta else 1.0
        for limit, mult in cfg.PERF_MULT_STEPS:
            if delta <= limit:
                return mult
        return 1.0
    if age <= 29:
        limit, mult = cfg.PERF_MULT_PRIME
        return mult if delta <= limit else 1.0
    return 1.0


def potential_at_risk(age: int, gp: int, mpg: float) -> bool:
    """A young bench player who barely plays loses potential this summer."""
    cfg = CONFIG.PROGRESSION
    lo, hi = cfg.POT_EROSION_AGES
    return lo <= age <= hi and (gp < cfg.POT_EROSION_MIN_GP or mpg < cfg.POT_EROSION_MIN_MPG)


def growth_outlook(player, team_games: int, scales=None) -> Optional[dict]:
    """This season's growth pace and its reasons, or None for players past the growing ages."""
    cfg = CONFIG.PROGRESSION
    age = player.eta + 1
    if age > cfg.OUTLOOK_MAX_AGE:
        return None
    stats = player.season_stats
    gp = stats.partite_giocate
    mpg = stats.minuti_giocati / gp if gp else 0.0
    if not team_games:
        projected = gp
    else:
        projected = min(cfg.SEASON_GAMES, round(gp / team_games * cfg.SEASON_GAMES))
    band = playing_time_factor(mpg, projected)
    next_band = mpg_to_next = None
    for min_mpg, min_gp, factor in reversed(cfg.PLAYING_TIME_BANDS):
        if factor > band and projected >= min_gp:
            next_band, mpg_to_next = factor, round(max(0.0, min_mpg - mpg), 1)
            break
    delta = round(player.pvs_preview(scales) - player.valutazione, 1) if gp else 0.0
    perf = performance_multiplier(age, player.potenziale, delta)
    return {
        'mpg': round(mpg, 1), 'gp': gp, 'projected_gp': projected,
        'band': band, 'next_band': next_band, 'mpg_to_next': mpg_to_next,
        'perf_mult': perf, 'perf_delta': delta, 'pace': round(band * perf, 2),
        'potential_at_risk': potential_at_risk(age, projected, mpg),
        'at_potential': player.potenziale <= player.valutazione,
        'no_games': gp == 0,
    }
