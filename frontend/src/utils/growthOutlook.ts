// Growth this season (core/growth.py growth_outlook): how fast a young player grows toward his potential this
// season and why. The summer progression applies the same numbers.

export interface GrowthOutlook {
  mpg: number;
  gp: number;
  projected_gp: number;
  band: number;
  next_band: number | null;
  mpg_to_next: number | null;
  perf_mult: number;
  perf_delta: number;
  pace: number;
  potential_at_risk: boolean;
  at_potential: boolean;
  no_games: boolean;
}

const pct = (x: number) => `${Math.round(x * 100)}%`;

/** Pace as a share, for a bar: 0 when there is nothing to grow into. */
export function outlookPace(o: GrowthOutlook): number {
  return o.at_potential || o.no_games ? 0 : o.pace;
}

/** Main label: "70%", "At potential", "No games yet". */
export function outlookLabel(o: GrowthOutlook): string {
  if (o.at_potential) return 'At potential';
  if (o.no_games) return 'No games yet';
  return pct(o.pace);
}

/** The reasons, one line: minutes, games, what is missing, performance, potential risk. */
export function outlookLine(o: GrowthOutlook): string {
  if (o.no_games) return 'Growth starts counting with his first game';
  const parts = [`${o.mpg.toFixed(1)} MPG`, `on pace for ${o.projected_gp} GP`];
  if (!o.at_potential && o.next_band !== null && o.mpg_to_next !== null) {
    parts.push(o.mpg_to_next > 0 ? `+${o.mpg_to_next.toFixed(1)} MPG → ${pct(o.next_band)}` : `more games → ${pct(o.next_band)}`);
  }
  if (o.perf_mult < 1) parts.push(`playing below his OVR: growth x${o.perf_mult.toFixed(2)}`);
  if (o.potential_at_risk) parts.push('potential at risk this summer');
  return parts.join(' · ');
}

/** Short form for the Minutes tab: "growth 70% (24 for full)". */
export function outlookShort(o: GrowthOutlook): string {
  if (o.at_potential) return 'at potential';
  if (o.no_games) return 'growth: no games yet';
  const full = o.band < 1 && o.next_band !== null && o.mpg_to_next !== null
    ? ` (${(o.mpg + o.mpg_to_next).toFixed(0)} for ${pct(o.next_band)})` : '';
  return `growth ${pct(o.pace)}${full}${o.potential_at_risk ? ' · POT at risk' : ''}`;
}
