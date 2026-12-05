"""The starting five, picked one way for every team: the minutes plan (Tournament.imposta_rotazioni_stagione) and the
pre-game lineup (Squadra.scegli_quintetto_iniziale) both call pick_starting_five, so the players who start are the
players the plan gives starter minutes."""
from __future__ import annotations

from typing import Callable, Dict, Optional

from .config import CONFIG

POSITIONS = ('PG', 'SG', 'SF', 'PF', 'C')


def role_penalty(own_role: str, pos: str) -> int:
    """Rating points a player of `own_role` loses when he plays `pos` (0 for an unknown role)."""
    return CONFIG.COACHING.POSITION_COMPATIBILITY_PENALTY.get(own_role, {}).get(pos, 0)


def fit_score(p, pos: str) -> float:
    """His rating at `pos` minus the penalty for playing out of his role. At his own role it is his OVR, which is
    always current (the per-role table is refreshed only when his ratings are recomputed)."""
    if pos == p.ruolo:
        return p.valutazione
    return p.valutazioni_posizionali.get(pos, p.valutazione) - role_penalty(p.ruolo, pos)


def pick_starting_five(candidates: list, locked: Optional[Dict[str, object]] = None,
                       score: Optional[Callable] = None, per_pos: Optional[int] = None) -> Dict[str, object]:
    """pos -> player for PG..C. Locked positions stay as given; the open ones get the assignment with the best total
    score among the top `per_pos` candidates at each position (no player twice). If those run out, a slot takes the
    best score from anyone left. Fewer than 5 candidates -> fewer entries."""
    score = score or fit_score
    per_pos = per_pos or CONFIG.COACHING.LINEUP_CANDIDATES_PER_POSITION
    five: Dict[str, object] = dict(locked or {})
    used = {id(p) for p in five.values()}
    open_pos = [pos for pos in POSITIONS if pos not in five]
    pool = [p for p in candidates if id(p) not in used]

    shortlist = {pos: sorted(pool, key=lambda p: score(p, pos), reverse=True)[:per_pos] for pos in open_pos}
    scores = {(pos, id(p)): score(p, pos) for pos in open_pos for p in shortlist[pos]}
    best: Dict[str, object] = {}
    best_key = [(-1, float('-inf'))]   # (filled slots, total score): more filled slots first

    def search(i: int, current: Dict[str, object], total: float, taken: set):
        if i == len(open_pos):
            key = (len(current), total)
            if key > best_key[0]:
                best_key[0] = key
                best.clear()
                best.update(current)
            return
        pos = open_pos[i]
        free = [p for p in shortlist[pos] if id(p) not in taken]
        if not free:   # this slot is filled below from whoever is left
            search(i + 1, current, total, taken)
            return
        for p in free:
            current[pos] = p
            taken.add(id(p))
            search(i + 1, current, total + scores[(pos, id(p))], taken)
            taken.discard(id(p))
            del current[pos]

    search(0, {}, 0.0, set())
    five.update(best)
    used |= {id(p) for p in best.values()}

    for pos in POSITIONS:
        if pos in five:
            continue
        rest = [p for p in pool if id(p) not in used]
        if not rest:
            break
        p = max(rest, key=lambda c: score(c, pos))
        five[pos] = p
        used.add(id(p))
    return {pos: five[pos] for pos in POSITIONS if pos in five}
