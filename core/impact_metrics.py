# File: core/impact_metrics.py
"""Impact metrics from box-score sums: Box Plus/Minus 2.0 (Daniel Myers), Oliver's offensive and defensive
ratings, Win Shares (Basketball-Reference) and VORP. Read-only numbers: no AI reads them.

Pure functions over plain dicts. A *stint* is one player's sums for one team over a season:
- his own sums: `min`, `gp`, 'pts', 'reb', 'ast', 'stl', 'blk', 'to', 'pf', 'fgm', 'fga', 'tpm', 'tpa', 'ftm', 'fta',
  'oreb', 'dreb', plus `team`, `pos`, `name`;
- `tm_<stat>` / `tm_min`: his team's sums over the games he played, `on_poss` the team possessions while he was on;
- `tm_ppt` / `lg_ppt`: team and league points per true shot attempt (BPM only);
- `ts_<stat>` / `ts_min` / `ts_poss` / `ts_gp`: his team's sums over its whole season, `op_<stat>` its opponents'
  (Oliver ratings and Win Shares).
Every ratio with a zero denominator counts as 0, so a cameo or an odd team never raises.
"""
from collections import defaultdict

from core.config import CONFIG

POSITION_NUMBER = {'PG': 1.0, 'SG': 2.0, 'SF': 3.0, 'PF': 4.0, 'C': 5.0}


def _d(num, den):
    return num / den if den else 0.0


def _on_share(st):
    """Share of the team's on-court minutes he played (1.0 = every minute of the games he played)."""
    return _d(st['min'], st['tm_min'] / 5)


def _team_share(st, key):
    """His share (fraction) of the team's `key` while he was on court."""
    return _d(st[key], st['tm_' + key] * _on_share(st))


def _tsa(fga, fta):
    return fga + CONFIG.ANALYTICS.FTA_WEIGHT * fta


def _threshold_share(st):
    """His share of the team's threshold points: points above (team points per TSA - BPM_THRESHOLD_GAP)."""
    bar = st['tm_ppt'] - CONFIG.ANALYTICS.BPM_THRESHOLD_GAP
    mine = st['pts'] - _tsa(st['fga'], st['fta']) * bar
    team = st['tm_pts'] - _tsa(st['tm_fga'], st['tm_fta']) * bar
    return _d(mine, team * _on_share(st))


def _constrain(raw, stints):
    """Per team: one constant added to every player so the minutes-weighted mean is 3.0, each clamped to 1..5,
    repeated because of the clamp. raw: index -> value."""
    by_team = defaultdict(list)
    for i in raw:
        by_team[stints[i]['team']].append(i)
    out = {}
    for ids in by_team.values():
        minutes = sum(stints[i]['min'] for i in ids)
        shift = 0.0
        vals = {i: min(5.0, max(1.0, raw[i])) for i in ids}
        for _ in range(CONFIG.ANALYTICS.BPM_CONSTRAINT_PASSES):
            vals = {i: min(5.0, max(1.0, raw[i] + shift)) for i in ids}
            if not minutes:
                break
            mean = sum(vals[i] * stints[i]['min'] for i in ids) / minutes
            if abs(mean - 3.0) < 0.001:
                break
            shift += 3.0 - mean
        out.update(vals)
    return out


def _blend(value, minutes, prior):
    prior_min = CONFIG.ANALYTICS.BPM_PRIOR_MINUTES
    return (value * minutes + prior * prior_min) / (minutes + prior_min)


def estimate_positions(stints):
    """Index -> position 1 (PG) .. 5 (C) from the share of team rebounds, steals, fouls, assists and blocks."""
    coefs = dict(CONFIG.ANALYTICS.BPM_POSITION_COEFS)
    raw = {}
    for i, st in enumerate(stints):
        est = coefs['intercept'] + sum(c * _team_share(st, k) for k, c in coefs.items() if k != 'intercept')
        raw[i] = _blend(est, st['min'], POSITION_NUMBER.get(st.get('pos'), 3.0))
    return _constrain(raw, stints)


def estimate_roles(stints):
    """Index -> offensive role 1 (creator) .. 5 (receiver) from the share of team assists and threshold points."""
    intercept, ast_c, thr_c = CONFIG.ANALYTICS.BPM_ROLE_REG
    raw = {}
    for i, st in enumerate(stints):
        est = intercept + ast_c * _team_share(st, 'ast') + thr_c * _threshold_share(st)
        raw[i] = _blend(est, st['min'], CONFIG.ANALYTICS.BPM_PRIOR_ROLE)
    return _constrain(raw, stints)


def _lerp(c1, c5, x):
    return c1 + (c5 - c1) * (x - 1.0) / 4.0


def _raw_bpm(st, position, role):
    """(raw BPM, raw OBPM) per 100 team possessions, before the team adjustment."""
    a = CONFIG.ANALYTICS
    per100 = lambda v: _d(v * 100.0, st['on_poss'])
    tsa = _tsa(st['fga'], st['fta'])
    values = dict(st)
    values['adj_pts'] = st['pts'] + tsa * (st['lg_ppt'] - st['tm_ppt'])
    bpm = obpm = 0.0
    for key, b1, b5, o1, o5 in a.BPM_COEFS:
        v = per100(values[key])
        bpm += _lerp(b1, b5, position) * v
        obpm += _lerp(o1, o5, position) * v
    for key, b1, b5, o1, o5 in a.BPM_ROLE_COEFS:
        v = per100(st[key])
        bpm += _lerp(b1, b5, role) * v
        obpm += _lerp(o1, o5, role) * v
    fade = (3.0 - position) / 2.0 if position < 3.0 else 0.0
    bpm += a.BPM_POS_CONST[0] * fade + a.BPM_ROLE_CONST[0] * (role - 3.0) / 2.0
    obpm += a.BPM_POS_CONST[1] * fade + a.BPM_ROLE_CONST[1] * (role - 3.0) / 2.0
    return bpm, obpm


def _adjust(raws, shares, rating):
    """One constant per team so sum(value x share) == rating, then the spread scale around the team's mean."""
    total = sum(shares)
    if not total:
        return list(raws)
    const = (rating - sum(r * s for r, s in zip(raws, shares))) / total
    mean = rating / total
    scale = CONFIG.ANALYTICS.BPM_SPREAD_SCALE
    return [mean + scale * (r + const - mean) for r in raws]


def bpm_for_team(stints, team_rating, team_off_rating):
    """BPM / OBPM / DBPM for every stint of one team. team_rating = the team's net points per 100 possessions,
    team_off_rating = its offensive rating minus the league's. Not modelled: Myers' lead adjustment."""
    positions = estimate_positions(stints)
    roles = estimate_roles(stints)
    raws = [_raw_bpm(st, positions[i], roles[i]) for i, st in enumerate(stints)]
    # The team sum is over the team's season: each player weighs his share of its season minutes (ts_min), not
    # of the games he played (a bench player with 30 full games would count three times).
    shares = [_d(st['min'], st.get('ts_min', st['tm_min']) / 5) for st in stints]
    bpm = _adjust([r[0] for r in raws], shares, team_rating)
    obpm = _adjust([r[1] for r in raws], shares, team_off_rating)
    return [{'bpm': b, 'obpm': o, 'dbpm': b - o} for b, o in zip(bpm, obpm)]


def vorp(bpm, minutes, team_min, team_gp):
    """Value over replacement: (BPM - replacement) x share of the team's minutes x share of a full season."""
    a = CONFIG.ANALYTICS
    return (bpm - a.BPM_REPLACEMENT) * _d(minutes, team_min / 5) * team_gp / a.SEASON_GAMES


def _ft_scoring(ftm, fta):
    """Possessions ended by made free throws per free throw attempt (Oliver)."""
    return 1 - (1 - _d(ftm, fta)) ** 2


def offensive_rating(st):
    """(points produced, total possessions), Oliver (Basketball on Paper), on the team's and opponents' season sums."""
    a = CONFIG.ANALYTICS
    ftw = a.OLIVER_FT_WEIGHT
    mp, tmp = st['min'], st['ts_min']
    fgm, fga, ftm, fta = st['fgm'], st['fga'], st['ftm'], st['fta']
    pts, tpm, ast, tov, orb = st['pts'], st['tpm'], st['ast'], st['to'], st['oreb']
    t = lambda k: st['ts_' + k]
    ratio = _d(mp, tmp / 5)
    q_ast = (ratio * (a.OLIVER_QAST_MULT * _d(t('ast') - ast, t('fgm')))
             + _d(_d(t('ast'), tmp) * mp * 5 - ast, _d(t('fgm'), tmp) * mp * 5 - fgm) * (1 - ratio))
    fg_share = 1 - 0.5 * _d(pts - ftm, 2 * fga) * q_ast
    fg_part = fgm * fg_share
    mates_eff = _d((t('pts') - t('ftm')) - (pts - ftm), 2 * (t('fga') - fga))
    ast_part = 0.5 * mates_eff * ast
    ft_part = _ft_scoring(ftm, fta) * ftw * fta
    team_scoring = t('fgm') + _ft_scoring(t('ftm'), t('fta')) * t('fta') * ftw
    team_orb_pct = _d(t('oreb'), t('oreb') + (st['op_reb'] - st['op_oreb']))
    team_play = _d(team_scoring, t('fga') + t('fta') * ftw + t('to'))
    orb_weight = _d((1 - team_orb_pct) * team_play,
                    (1 - team_orb_pct) * team_play + team_orb_pct * (1 - team_play))
    orb_part = orb * orb_weight * team_play
    orb_cut = 1 - _d(t('oreb'), team_scoring) * orb_weight * team_play
    sc_poss = (fg_part + ast_part + ft_part) * orb_cut + orb_part
    fgx = (fga - fgm) * (1 - a.OLIVER_ORB_MISS * team_orb_pct)
    ftx = (1 - _d(ftm, fta)) ** 2 * ftw * fta
    tot_poss = sc_poss + fgx + ftx + tov
    pprod_fg = 2 * (fgm + 0.5 * tpm) * fg_share
    pprod_ast = 2 * _d(t('fgm') - fgm + 0.5 * (t('tpm') - tpm), t('fgm') - fgm) * 0.5 * mates_eff * ast
    pprod_orb = orb * orb_weight * team_play * _d(t('pts'), team_scoring)
    pprod = (pprod_fg + pprod_ast + ftm) * orb_cut + pprod_orb
    return pprod, tot_poss


def defensive_rating(st):
    """Points allowed per 100 possessions, Oliver (Basketball on Paper): the team's defense plus a fifth of his stops."""
    a = CONFIG.ANALYTICS
    ftw = a.OLIVER_FT_WEIGHT
    mp = st['min']
    o = lambda k: st['op_' + k]
    t = lambda k: st['ts_' + k]
    dor = _d(o('oreb'), o('oreb') + t('dreb'))
    dfg = _d(o('fgm'), o('fga'))
    fmwt = _d(dfg * (1 - dor), dfg * (1 - dor) + (1 - dfg) * dor)
    miss = 1 - a.OLIVER_ORB_MISS * dor
    stops1 = st['stl'] + st['blk'] * fmwt * miss + st['dreb'] * (1 - fmwt)
    stops2 = ((_d(o('fga') - o('fgm') - t('blk'), st['ts_min']) * fmwt * miss
               + _d(o('to') - t('stl'), st['ts_min'])) * mp
              + _d(st['pf'], t('pf')) * ftw * o('fta') * (1 - _d(o('ftm'), o('fta'))) ** 2)
    stop_pct = _d((stops1 + stops2) * st['ts_min'], st['ts_poss'] * mp)
    team_drtg = 100 * _d(o('pts'), st['ts_poss'])
    pts_per_scposs = _d(o('pts'), o('fgm') + _ft_scoring(o('ftm'), o('fta')) * o('fta') * ftw)
    return team_drtg + a.OLIVER_DRTG_BLEND * (100 * pts_per_scposs * (1 - stop_pct) - team_drtg)


def fit_win_scale(teams, ppp, pace):
    """(points of margin per win, replacement gap) fitted to one league season: teams = [(wins, games, point
    margin)]; least squares of wins over .500 on margin through the origin, and the gap (off = 1 - gap/2, def =
    1 + gap/2 of league points per possession) that gives an average team half its games. None with too few games
    (CONFIG.ANALYTICS.WS_FIT_MIN_GAMES a team) or no usable spread. NBA: about 0.32 x points per game and 0.16."""
    if not teams or sum(gp for _w, gp, _m in teams) / len(teams) < CONFIG.ANALYTICS.WS_FIT_MIN_GAMES:
        return None
    sxx = sum(m * m for _w, _gp, m in teams)
    sxy = sum(m * (w - gp / 2) for w, gp, m in teams)
    if sxx <= 0 or sxy <= 0 or ppp <= 0 or pace <= 0:
        return None
    mpw = sxx / sxy
    return mpw, 0.5 * mpw / (ppp * pace)


def win_shares(st, lg):
    """{'ows', 'dws', 'ws', 'ortg', 'drtg'}; lg = {'ppp': league points per possession, 'ppg': points per
    team-game, 'pace': possessions per team-game}, plus 'mpw' / 'gap' from fit_win_scale when the season has them
    (else Basketball-Reference's NBA constants)."""
    a = CONFIG.ANALYTICS
    pprod, tot_poss = offensive_rating(st)
    drtg = defensive_rating(st)
    pace_ratio = _d(_d(st['ts_poss'], st['ts_gp']), lg['pace'])
    if lg.get('mpw'):
        mpw = lg['mpw'] * pace_ratio
        off_repl, def_repl = 1 - lg['gap'] / 2, 1 + lg['gap'] / 2
    else:
        mpw = a.WS_MPW_FACTOR * lg['ppg'] * pace_ratio
        off_repl, def_repl = a.WS_OFF_REPLACEMENT, a.WS_DEF_REPLACEMENT
    ows = _d(pprod - off_repl * lg['ppp'] * tot_poss, mpw)
    dws = _d(_d(st['min'], st['ts_min']) * st['ts_poss'] * (def_repl * lg['ppp'] - drtg / 100), mpw)
    return {'ows': ows, 'dws': dws, 'ws': ows + dws, 'ortg': 100 * _d(pprod, tot_poss), 'drtg': drtg}
