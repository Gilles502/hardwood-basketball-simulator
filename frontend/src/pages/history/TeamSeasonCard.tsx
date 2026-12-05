// One team season of History > Greatest Teams (payload: /api/history/team-season, core/greatest_teams_view.py):
// record and result, raw and league-relative numbers, the roster's lines and the awards its players won.
import React, { useEffect, useState } from 'react';
import { useLeagueStore } from '../../store/leagueStore';
import { TeamCrest } from '../../components/TeamCrest';
import { fmt, fmtSigned } from '../analytics/useAnalyticsData';

export interface TeamSeasonRow {
  season: number;
  year: number | null;
  label: string | null;
  team: string;
  w: number;
  l: number;
  win_pct: number;
  seed: number | null;
  playoff: string;
  champion: boolean;
  finals: boolean;
  net: number | null;
  off: number | null;
  dfn: number | null;
  est: boolean;
  ortg: number | null;
  drtg: number | null;
  pace: number | null;
  is_user_team: boolean;
  period: string;
}

interface RosterLine {
  name: string; pos: string | null; gp: number; mpg: number | null; pts_pg: number | null; reb_pg: number | null;
  ast_pg: number | null; ts_pct: number | null; bpm: number | null; vorp: number | null; ws: number | null;
}

interface CardPayload {
  row: TeamSeasonRow;
  numbers: Record<string, number | null | undefined>;
  players: RosterLine[];
  players_split: boolean;
  awards: { award: string; player: string }[];
}

export const EST_NOTE = "Per game against that season's league: no pace data before this update";

const Stat: React.FC<{ value: string; label: string; title?: string }> = ({ value, label, title }) => (
  <div title={title}><b>{value}</b><span>{label}</span></div>
);

export const TeamSeasonCard: React.FC<{ season: number; team: string }> = ({ season, team }) => {
  const { openPlayerProfile } = useLeagueStore();
  const [card, setCard] = useState<{ key: string; data: CardPayload | null } | null>(null);
  const key = `${season}|${team}`;

  useEffect(() => {
    let alive = true;
    fetch(`/api/history/team-season?season=${season}&team=${encodeURIComponent(team)}&_t=${Date.now()}`)
      .then((res) => (res.ok ? res.json() : null))
      .then((data) => { if (alive) setCard({ key, data }); })
      .catch(() => { if (alive) setCard({ key, data: null }); });
    return () => { alive = false; };
  }, [season, team, key]);

  if (!card || card.key !== key) return <div className="hi-paper lb-card gt-card"><div className="spinner"></div></div>;
  if (!card.data) return <div className="hi-paper lb-card gt-card"><p>This season could not be loaded.</p></div>;
  const { row, numbers: n, players, players_split: split, awards } = card.data;

  return (
    <div className="hi-paper lb-card gt-card">
      <div className="hi-kicker">{row.label ?? `Season ${row.season}`}{row.seed != null ? ` · No. ${row.seed} seed` : ''} · {row.playoff}</div>
      <div className="gt-card-head">
        <TeamCrest name={row.team} size={44} />
        <div>
          <div className="lb-card-name">{row.team}</div>
          {row.is_user_team && <span className="hi-yours">Yours</span>}
        </div>
      </div>
      <div className="lb-card-big">{row.w}-{row.l}</div>
      {row.est ? (
        <div className="lb-stat4">
          <Stat value={fmt(n.ppg)} label="PPG" />
          <Stat value={fmt(n.oppg)} label="Opp PPG" />
          <Stat value={fmtSigned(n.mov)} label="Margin" />
          <Stat value={fmtSigned(n.rel_oppg)} label="Def vs lg" title={EST_NOTE} />
        </div>
      ) : (
        <>
          <div className="lb-stat4">
            <Stat value={fmt(n.ortg)} label="ORtg" />
            <Stat value={fmt(n.drtg)} label="DRtg" />
            <Stat value={fmtSigned(n.net)} label="Net" />
            <Stat value={fmt(n.pace)} label="Pace" />
          </div>
          <div className="lb-stat4">
            <Stat value={fmtSigned(n.rel_ortg)} label="Off vs lg" title="Points per 100 possessions above the league" />
            <Stat value={fmtSigned(n.rel_drtg)} label="Def vs lg" title="Points per 100 possessions fewer than the league allowed" />
            <Stat value={fmtSigned(n.mov)} label="Margin" />
            <Stat value={n.po_w || n.po_l ? `${n.po_w}-${n.po_l}` : '—'} label="Playoffs" />
          </div>
        </>
      )}
      {awards.length > 0 && (
        <div className="hi-chips">
          {awards.map((a) => <span key={`${a.award}-${a.player}`} className="hi-chip"><b>{a.award}</b> {a.player}</span>)}
        </div>
      )}
      <table className="gt-roster">
        <thead>
          <tr>
            <th className="is-left">Player</th><th>GP</th><th>MIN</th><th>PTS</th><th>REB</th><th>AST</th><th>TS%</th>
            <th title="Box Plus/Minus">BPM</th><th title="Value over replacement">VORP</th><th title="Win Shares">WS</th>
          </tr>
        </thead>
        <tbody>
          {players.map((p) => (
            <tr key={p.name}>
              <td className="is-left">
                <button type="button" className="hi-link" onClick={() => openPlayerProfile(p.name)}>{p.name}</button>
                {p.pos && <small>{p.pos}</small>}
              </td>
              <td>{p.gp}</td><td>{fmt(p.mpg)}</td><td>{fmt(p.pts_pg)}</td><td>{fmt(p.reb_pg)}</td><td>{fmt(p.ast_pg)}</td>
              <td>{fmt(p.ts_pct)}</td><td>{fmtSigned(p.bpm)}</td><td>{fmt(p.vorp)}</td><td>{fmt(p.ws)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {!split && (
        <p className="lb-card-meta">Final team only: per-team numbers start with the seasons played after this update.</p>
      )}
    </div>
  );
};
