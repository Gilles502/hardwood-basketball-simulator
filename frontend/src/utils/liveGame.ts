// Play-by-play helpers for Courtside Live: live box score, readable play lines and the game-flow series.

/** Court spot of a field-goal attempt, in feet, in the attacking half: x from the baseline, y from the left sideline. */
export interface ShotInfo {
  x: number;
  y: number;
  zone: 'rim' | 'paint' | 'mid' | 'corner3' | 'above3';
  dist_ft: number;
  pts: 2 | 3;
}

/** Box-score changes of one player in one play (the engine's keys). */
export interface StatDelta {
  pts: number; fgm: number; fga: number; tpm: number; tpa: number; ftm: number; fta: number;
  reb: number; oreb: number; ast: number; stl: number; blk: number; to: number; pf: number;
}

export interface PlayEvent {
  quarter: number;
  time: string;
  event_type: 'score' | 'miss' | 'block' | 'steal' | 'rebound' | 'turnover' | 'foul' | string;
  team: string;
  player: string;
  detail?: string;
  assist_by?: string;
  highlight_tag?: string | null;
  momentum?: number;
  run_info?: string | null;
  commentary?: string;
  score?: Record<string, number>;
  /** Field-goal attempts only. */
  shot?: ShotInfo;
  /** team -> player -> what this play changed in the box; summed, they give the final box score. */
  stats?: Record<string, Record<string, Partial<StatDelta>>>;
}

/** Older logs can mix plain text lines in with the play objects. */
export type PlayLogEntry = PlayEvent | string;

export interface LivePlayerStats extends StatDelta {
  name: string;
  team: string;
}

export const isPlay = (entry: PlayLogEntry | undefined): entry is PlayEvent => typeof entry === 'object' && entry !== null;

const isThree = (play: PlayEvent) => (play.shot ? play.shot.pts === 3 : (play.detail ?? '').includes('3PT') || (play.detail ?? '').includes('3-pointer'));
const isFreeThrows = (detail = '') => /Free Throws (\d+)\/(\d+)/.test(detail);
const freeThrows = (detail = '') => {
  const match = detail.match(/Free Throws (\d+)\/(\d+)/);
  return match ? { made: Number(match[1]), attempts: Number(match[2]) } : null;
};
/** Older engines could name the scorer as their own assister; that is not an assist. */
const assistOf = (play: PlayEvent) => (play.assist_by && play.assist_by !== play.player ? play.assist_by : '');

const STAT_KEYS: (keyof StatDelta)[] = ['pts', 'fgm', 'fga', 'tpm', 'tpa', 'ftm', 'fta', 'reb', 'oreb', 'ast', 'stl', 'blk', 'to', 'pf'];
const emptyLine = (name: string, team: string): LivePlayerStats => ({
  name, team, ...Object.fromEntries(STAT_KEYS.map((k) => [k, 0])) as unknown as StatDelta,
});

/** The engine's own per-play box changes: exact, and equal to the final box at the last play. */
const boxFromDeltas = (plays: PlayLogEntry[]): LivePlayerStats[] => {
  const stats: Record<string, LivePlayerStats> = {};
  plays.forEach((play) => {
    if (!isPlay(play) || !play.stats) return;
    Object.entries(play.stats).forEach(([team, players]) => {
      Object.entries(players).forEach(([name, delta]) => {
        const line = (stats[`${team}|${name}`] ??= emptyLine(name, team));
        STAT_KEYS.forEach((k) => { line[k] += delta[k] ?? 0; });
      });
    });
  });
  return Object.values(stats);
};

/** Safety net for logs without stat deltas: rebuilt from the play text (misses blocked shots, fouls, ...). */
const boxFromText = (plays: PlayLogEntry[]): LivePlayerStats[] => {
  const stats: Record<string, LivePlayerStats> = {};
  const get = (name: string, team: string) => (stats[name] ??= emptyLine(name, team));
  plays.forEach((play) => {
    if (!isPlay(play) || !play.player) return;
    const p = get(play.player, play.team);
    switch (play.event_type) {
      case 'score': {
        const ft = freeThrows(play.detail);
        if (ft) {
          p.ftm += ft.made; p.fta += ft.attempts; p.pts += ft.made;
          break;
        }
        const three = isThree(play);
        p.fgm += 1; p.fga += 1; p.pts += three ? 3 : 2;
        if (three) { p.tpm += 1; p.tpa += 1; }
        const assist = assistOf(play);
        if (assist) get(assist, play.team).ast += 1;
        break;
      }
      case 'miss':
        p.fga += 1;
        if (isThree(play)) p.tpa += 1;
        break;
      case 'rebound': p.reb += 1; break;
      case 'steal': p.stl += 1; break;
      case 'block': p.blk += 1; break;
      case 'turnover': p.to += 1; break;
      case 'foul': p.pf += 1; break;
    }
  });
  return Object.values(stats);
};

export const computeLiveBoxScore = (plays: PlayLogEntry[]): LivePlayerStats[] =>
  (plays.some((p) => isPlay(p) && p.stats) ? boxFromDeltas(plays) : boxFromText(plays));

export const teamTotals = (players: LivePlayerStats[]) => players.reduce(
  (t, p) => ({
    pts: t.pts + p.pts, reb: t.reb + p.reb, ast: t.ast + p.ast, stl: t.stl + p.stl, blk: t.blk + p.blk, to: t.to + p.to,
    fgm: t.fgm + p.fgm, fga: t.fga + p.fga, tpm: t.tpm + p.tpm, tpa: t.tpa + p.tpa, ftm: t.ftm + p.ftm, fta: t.fta + p.fta,
  }),
  { pts: 0, reb: 0, ast: 0, stl: 0, blk: 0, to: 0, fgm: 0, fga: 0, tpm: 0, tpa: 0, ftm: 0, fta: 0 },
);

/** "3-pointer, 26 ft", "basket at the rim", "jump shot, 17 ft": the shot named from where it was taken. */
const shotWords = (shot: ShotInfo, made: boolean) => {
  switch (shot.zone) {
    case 'rim': return made ? 'basket at the rim' : 'shot at the rim';
    case 'paint': return `${made ? 'basket' : 'shot'} in the paint, ${shot.dist_ft} ft`;
    case 'mid': return `jump shot, ${shot.dist_ft} ft`;
    default: return `3-pointer, ${shot.dist_ft} ft${shot.zone === 'corner3' ? ' from the corner' : ''}`;
  }
};

/** Scorer's-sheet wording of one play, e.g. "Adam Smith 3-pointer, 25 ft (assist Ben Jones)". */
export const playLine = (play: PlayEvent) => {
  const detail = play.detail ?? '';
  const assister = assistOf(play);
  const assist = assister ? ` (assist ${assister})` : '';
  switch (play.event_type) {
    case 'score': {
      if (!play.player) return detail || 'Point awarded';
      const ft = freeThrows(detail);
      if (ft) return `${play.player} free throws ${ft.made} of ${ft.attempts}`;
      if (play.shot) return `${play.player} ${shotWords(play.shot, true)}${assist}`;
      return `${play.player} ${isThree(play) ? '3-pointer' : 'basket'}${assist}`;
    }
    case 'miss': {
      if (detail.includes('heave')) return `${play.player} misses a heave${play.shot ? ` from ${play.shot.dist_ft} ft` : ''}`;
      if (detail.startsWith('Blocked')) return `${play.player} misses, blocked${play.shot ? ` (${shotWords(play.shot, false)})` : ''}`;
      if (play.shot) return `${play.player} misses ${shotWords(play.shot, false)}`;
      return `${play.player} misses ${detail.replace(/^Missed\s*/i, '').replace('Jumpshot', 'jump shot').toLowerCase() || 'shot'}`;
    }
    case 'block': {
      const victim = detail.match(/by (.+)$/)?.[1];
      return victim ? `${play.player} blocks ${victim}` : `${play.player} block`;
    }
    case 'steal': {
      const victim = detail.match(/from (.+)$/)?.[1];
      return victim ? `${play.player} steals from ${victim}` : `${play.player} steal`;
    }
    case 'turnover': return `${play.player} turnover`;
    case 'foul': return `${play.player} ${detail.charAt(0).toLowerCase()}${detail.slice(1)}`;
    case 'rebound': return `${play.player} ${detail.toLowerCase() || 'rebound'}`;
    case 'timeout':
    case 'info': return detail;
    default: return detail ? `${play.player} – ${detail}` : play.player;
  }
};

/** Field-goal attempts that carry a court spot, for the shot map. */
export const isShot = (play: PlayEvent) => Boolean(play.shot) && (play.event_type === 'miss' || (play.event_type === 'score' && !isFreeThrows(play.detail)));

const HIGHLIGHT_LABELS: Record<string, string> = {
  clutch_shot: 'Clutch', deep_three: 'Deep three', poster_dunk: 'Dunk', fastbreak: 'Fast break', monster_block: 'Block',
};

export const highlightLabel = (tag: string) =>
  HIGHLIGHT_LABELS[tag] ?? tag.replace(/_/g, ' ').replace(/^\w/, (c) => c.toUpperCase());

const QUARTER_SECONDS = 12 * 60;
const OVERTIME_SECONDS = 5 * 60;

const clockSeconds = (time: string) => {
  const [m, s] = time.split(':').map(Number);
  return (m || 0) * 60 + (s || 0);
};

/** Seconds played from tip-off at this play. */
export const elapsedSeconds = (play: PlayEvent) => {
  const left = clockSeconds(play.time);
  if (play.quarter <= 4) return (play.quarter - 1) * QUARTER_SECONDS + (QUARTER_SECONDS - left);
  return 4 * QUARTER_SECONDS + (play.quarter - 5) * OVERTIME_SECONDS + (OVERTIME_SECONDS - left);
};

/** Length of a game that reaches `quarter` periods, in seconds. */
export const gameSeconds = (quarter: number) =>
  4 * QUARTER_SECONDS + Math.max(0, quarter - 4) * OVERTIME_SECONDS;

/** Game-flow axis for the period being played: 48 minutes, plus 5 only once an overtime has started (no spoiler). */
export const flowSeconds = (currentQuarter: number) => gameSeconds(Math.max(4, currentQuarter));

export const periodLabel = (quarter: number) => (quarter <= 4 ? `Q${quarter}` : `OT${quarter - 4}`);
