// Greatest Teams tab ("one board at a time", like All-Time Leaders): every team season on file against its own
// league, so eras compare; the picked season gets its card. Payload: /api/history/greatest-teams.
import React, { useEffect, useMemo, useState } from 'react';
import { fmtSigned } from '../analytics/useAnalyticsData';
import { EST_NOTE, TeamSeasonCard, type TeamSeasonRow } from './TeamSeasonCard';

interface GreatestView { rows: TeamSeasonRow[]; periods: { id: string; label: string }[]; board_size: number }

type BoardKey = 'win_pct' | 'net' | 'off' | 'dfn';

const BOARDS: { key: BoardKey; label: string; hint: string }[] = [
  { key: 'win_pct', label: 'Best record', hint: 'Winning percentage' },
  { key: 'net', label: 'Best teams', hint: 'Net rating per 100 possessions (point margin per game for older seasons)' },
  { key: 'off', label: 'Best offense', hint: "Points per 100 possessions above that season's league" },
  { key: 'dfn', label: 'Best defense', hint: "Points per 100 possessions fewer than that season's league allowed" },
];

const value = (r: TeamSeasonRow, key: BoardKey) => (key === 'win_pct' ? r.win_pct : r[key]);
const show = (r: TeamSeasonRow, key: BoardKey) =>
  key === 'win_pct' ? `${r.w}-${r.l}` : fmtSigned(r[key]);

export const GreatestTeamsTab: React.FC = () => {
  const [view, setView] = useState<GreatestView | null>(null);
  const [failed, setFailed] = useState(false);
  const [board, setBoard] = useState<BoardKey>('win_pct');
  const [period, setPeriod] = useState('');
  const [champsOnly, setChampsOnly] = useState(false);
  const [mineOnly, setMineOnly] = useState(false);
  const [picked, setPicked] = useState(0);

  useEffect(() => {
    fetch(`/api/history/greatest-teams?_t=${Date.now()}`)
      .then((res) => res.json())
      .then((data) => (data && Array.isArray(data.rows) ? setView(data) : setFailed(true)))
      .catch(() => setFailed(true));
  }, []);

  const rows = useMemo(() => {
    if (!view) return [];
    return view.rows
      .filter((r) => value(r, board) != null && (!period || r.period === period) && (!champsOnly || r.champion)
        && (!mineOnly || r.is_user_team))
      .sort((a, b) => (value(b, board) as number) - (value(a, board) as number) || b.win_pct - a.win_pct)
      .slice(0, view.board_size);
  }, [view, board, period, champsOnly, mineOnly]);

  if (!view && !failed) {
    return <div style={{ display: 'flex', justifyContent: 'center', alignItems: 'center', height: '40vh' }}><div className="spinner"></div></div>;
  }
  if (!view) return <div className="hi-empty"><h2>The greatest teams could not be loaded</h2></div>;
  if (view.rows.length === 0) {
    return <div className="hi-empty"><h2>No completed seasons yet</h2><p>Finish a season to fill the boards.</p></div>;
  }

  const sel = rows[Math.min(picked, rows.length - 1)];
  const vals = rows.map((r) => value(r, board) as number);
  const hi = Math.max(...vals, 0);
  const lo = Math.min(...vals, 0);
  const width = (v: number) => (hi > lo ? ((v - lo) / (hi - lo)) * 100 : 100);
  const reset = () => setPicked(0);

  return (
    <div className="lb-root">
      <div className="lb-groups">
        <span className="lb-group-label">Board</span>
        <div className="tr-tabs" role="tablist">
          {BOARDS.map((b) => (
            <button key={b.key} type="button" role="tab" aria-selected={board === b.key} title={b.hint}
                    className={board === b.key ? 'on' : ''} onClick={() => { setBoard(b.key); reset(); }}>{b.label}</button>
          ))}
        </div>
        <span className="lb-group-label">Period</span>
        <select className="gt-select" value={period} onChange={(e) => { setPeriod(e.target.value); reset(); }} aria-label="Period">
          <option value="">All time</option>
          {view.periods.map((p) => <option key={p.id} value={p.id}>{p.label}</option>)}
        </select>
        <label className="gt-check"><input type="checkbox" checked={champsOnly} onChange={(e) => { setChampsOnly(e.target.checked); reset(); }} /> Champions only</label>
        <label className="gt-check"><input type="checkbox" checked={mineOnly} onChange={(e) => { setMineOnly(e.target.checked); reset(); }} /> My team</label>
      </div>
      <p className="gt-note">Every season is measured against its own league, so eras compare. {BOARDS.find((b) => b.key === board)?.hint}.</p>

      {rows.length === 0 || !sel ? (
        <div className="hi-empty"><h2>No team seasons match</h2><p>Try another period or filter.</p></div>
      ) : (
        <div className="lb-layout">
          <TeamSeasonCard key={`${sel.season}|${sel.team}`} season={sel.season} team={sel.team} />
          <div className="lb-list">
            {rows.map((r, i) => (
              <div key={`${r.season}-${r.team}`} className={`lb-row${i === picked ? ' on' : ''}`} role="button" tabIndex={0}
                   onClick={() => setPicked(i)} onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); setPicked(i); } }}>
                <span className="lb-rank">{i + 1}</span>
                <span className="lb-who">
                  <span className="lb-name">{r.team}{r.is_user_team && <span className="hi-yours">Yours</span>}</span>
                  <span className="lb-meta">
                    {[r.label ?? `Season ${r.season}`, `${r.w}-${r.l}`, r.champion ? '🏆 Champions' : r.playoff].join(' · ')}
                  </span>
                </span>
                <span className="lb-bar"><i style={{ width: `${width(value(r, board) as number)}%` }} /></span>
                <span className="lb-value" title={r.est && board !== 'win_pct' ? EST_NOTE : undefined}>
                  {show(r, board)}{r.est && board !== 'win_pct' && <small className="gt-est"> est.</small>}
                </span>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
};
