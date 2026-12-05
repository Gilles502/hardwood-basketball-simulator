// MVP and Defensive Player race during the regular season (payload: /api/awards/race, main.Tournament.award_race).
// The scores are the same votes the season-end awards use; the odds tighten as the season goes on.
import React from 'react';
import { useLeagueStore } from '../../store/leagueStore';
import { TeamCrest } from '../../components/TeamCrest';
import { fmt, fmtSigned, useAnalyticsData } from '../analytics/useAnalyticsData';

interface RaceRow {
  rank: number;
  name: string;
  team: string;
  pos: string;
  record: string;
  gp: number;
  score: number;
  odds: number;
  is_user_team: boolean;
  ppg?: number; rpg?: number; apg?: number; ts_pct?: number | null; bpm?: number; vorp?: number; ws?: number;
  spg?: number; bpg?: number; drpg?: number; dbpm?: number; dws?: number; team_oppg?: number;
}

interface RacePayload {
  progress: number;
  team_games: number;
  season_games: number;
  announced: boolean;
  mvp: RaceRow[];
  dpoy: RaceRow[];
}

type Col = { label: string; title?: string; cell: (r: RaceRow) => string };

const MVP_COLS: Col[] = [
  { label: 'PTS', cell: (r) => fmt(r.ppg) }, { label: 'REB', cell: (r) => fmt(r.rpg) }, { label: 'AST', cell: (r) => fmt(r.apg) },
  { label: 'TS%', cell: (r) => fmt(r.ts_pct) },
  { label: 'BPM', title: 'Box Plus/Minus: points per 100 possessions above an average player', cell: (r) => fmtSigned(r.bpm) },
  { label: 'VORP', title: 'Value over a replacement player, so far this season', cell: (r) => fmt(r.vorp) },
  { label: 'WS', title: 'Win Shares so far this season', cell: (r) => fmt(r.ws) },
];

const DPOY_COLS: Col[] = [
  { label: 'STL', cell: (r) => fmt(r.spg) }, { label: 'BLK', cell: (r) => fmt(r.bpg) }, { label: 'DREB', cell: (r) => fmt(r.drpg) },
  { label: 'DBPM', title: 'Defensive Box Plus/Minus', cell: (r) => fmtSigned(r.dbpm) },
  { label: 'DWS', title: 'Defensive Win Shares so far this season', cell: (r) => fmt(r.dws) },
  { label: 'TEAM OPP', title: "Points his team allows per game", cell: (r) => fmt(r.team_oppg) },
];

const RaceTable: React.FC<{ title: string; rows: RaceRow[]; cols: Col[] }> = ({ title, rows, cols }) => {
  const { openPlayerProfile } = useLeagueStore();
  return (
    <section className="aw-roster aw-race" aria-label={title}>
      <div className="aw-roster-head"><b>{title}</b><span>Odds to win</span></div>
      <table className="aw-race-table">
        <thead>
          <tr>
            <th scope="col">#</th>
            <th scope="col" className="is-left">Player</th>
            <th scope="col" className="is-left">Team</th>
            {cols.map((c) => <th key={c.label} scope="col" title={c.title}>{c.label}</th>)}
            <th scope="col" title="The vote: the numbers above times the team's record, with voter fatigue">Score</th>
            <th scope="col" className="aw-race-odds-h">Odds</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.name} className={r.is_user_team ? 'is-me' : undefined}>
              <td className="aw-race-rank">{r.rank}</td>
              <td className="is-left">
                <button type="button" className="aw-race-name" onClick={() => openPlayerProfile(r.name)}>{r.name}</button>
                <small>{r.pos}</small>
              </td>
              <td className="is-left aw-race-team"><TeamCrest name={r.team} size={20} /><span>{r.team}</span><small>{r.record}</small></td>
              {cols.map((c) => <td key={c.label}>{c.cell(r)}</td>)}
              <td>{fmt(r.score)}</td>
              <td className="aw-race-odds">
                <span className="aw-race-bar" style={{ width: `${Math.max(2, r.odds)}%` }} aria-hidden="true" />
                <b>{fmt(r.odds)}%</b>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
};

export const AwardRace: React.FC = () => {
  const { data, failed } = useAnalyticsData<RacePayload>('/api/awards/race');
  if (!data && !failed) return <div className="an-loading"><div className="spinner"></div></div>;
  if (!data || (!data.mvp.length && !data.dpoy.length)) {
    return (
      <div className="aw-empty">
        <div className="aw-empty-icon" aria-hidden="true">🏆</div>
        <h2>The race starts after a few games</h2>
        <p>MVP and Defensive Player candidates, with their odds, show up here once the season is under way. The awards are handed out after the last regular-season day.</p>
      </div>
    );
  }
  return (
    <>
      <div className="aw-sec">
        Award race <span>After {fmt(data.team_games, 0)} of {data.season_games} games · odds tighten as the season goes on</span>
      </div>
      <div className="aw-grid-2 aw-race-grid">
        <RaceTable title="MVP race" rows={data.mvp} cols={MVP_COLS} />
        <RaceTable title="Defensive Player race" rows={data.dpoy} cols={DPOY_COLS} />
      </div>
    </>
  );
};
