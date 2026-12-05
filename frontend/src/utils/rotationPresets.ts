// Rotation presets (Minutes tab): the saved starting five gets the starter minutes, and the bench is picked so that
// guards, wings and bigs each have a backup before the rest goes by OVR. They used to hand minutes out by OVR alone,
// ignoring the starters and the positions.

export type PresetType = 'playoff' | 'balanced' | 'deep';

export interface PresetPlayer {
  nome: string;
  ruolo: string;
  ovr: number;
  infortunato?: boolean;
}

const POSITIONS = ['PG', 'SG', 'SF', 'PF', 'C'];
const GROUPS: string[][] = [['PG', 'SG'], ['SF'], ['PF', 'C']];

// Starter and bench minute shapes, in OVR order within each unit (each preset sums to 240)
const SHAPES: Record<'playoff' | 'balanced', { starters: number[]; bench: number[] }> = {
  playoff: { starters: [38, 38, 32, 32, 32], bench: [24, 24, 20] },
  balanced: { starters: [34, 34, 30, 28, 28], bench: [18, 18, 18, 16, 16] },
};
const DEEP_SIZE = 12;

const byOvr = (a: PresetPlayer, b: PresetPlayer) => b.ovr - a.ovr;
const groupOf = (p: PresetPlayer) => GROUPS.findIndex((g) => g.includes(p.ruolo));

function pickStarters(healthy: PresetPlayer[], lineup: Record<string, string>): PresetPlayer[] {
  const starters: PresetPlayer[] = [];
  for (const pos of POSITIONS) {
    const p = healthy.find((h) => h.nome === lineup[pos]);
    if (p && !starters.includes(p)) starters.push(p);
  }
  for (const p of [...healthy].sort(byOvr)) {
    if (starters.length >= 5) break;
    if (!starters.includes(p)) starters.push(p);
  }
  return starters;
}

function pickBench(rest: PresetPlayer[], count: number): PresetPlayer[] {
  const sorted = [...rest].sort(byOvr);
  const bench: PresetPlayer[] = [];
  for (let g = 0; g < GROUPS.length && bench.length < count; g++) {
    if (bench.some((p) => groupOf(p) === g)) continue;
    const best = sorted.find((p) => groupOf(p) === g && !bench.includes(p));
    if (best) bench.push(best);
  }
  for (const p of sorted) {
    if (bench.length >= count) break;
    if (!bench.includes(p)) bench.push(p);
  }
  return bench;
}

/** Minutes for every roster player, or null when there are not enough healthy players for the preset. */
export function buildPresetMinutes(
  roster: PresetPlayer[],
  lineup: Record<string, string>,
  type: PresetType,
): Record<string, number> | null {
  const healthy = roster.filter((p) => !p.infortunato);
  const minutes: Record<string, number> = {};
  roster.forEach((p) => { minutes[p.nome] = 0; });

  if (type === 'deep') {
    const count = Math.min(DEEP_SIZE, healthy.length);
    if (count === 0) return null;
    const starters = pickStarters(healthy, lineup).slice(0, count);
    const unit = [...starters, ...pickBench(healthy.filter((p) => !starters.includes(p)), count - starters.length)];
    const each = Math.floor(240 / count);
    let rem = 240 - each * count;
    unit.forEach((p) => { minutes[p.nome] = each + (rem > 0 ? 1 : 0); if (rem > 0) rem--; });
    return minutes;
  }

  const shape = SHAPES[type];
  if (healthy.length < shape.starters.length + shape.bench.length) return null;
  const starters = pickStarters(healthy, lineup).sort(byOvr);
  const bench = pickBench(healthy.filter((p) => !starters.includes(p)), shape.bench.length).sort(byOvr);
  starters.forEach((p, i) => { minutes[p.nome] = shape.starters[i]; });
  bench.forEach((p, i) => { minutes[p.nome] = shape.bench[i]; });
  return minutes;
}
