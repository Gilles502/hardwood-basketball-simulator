// Courtside Live shot map: the full court from above, every field-goal attempt where it was taken (circle = made, X = missed).
import React from 'react';
import { getTeamVisuals } from '../utils/teamVisuals';
import { isShot, periodLabel, playLine } from '../utils/liveGame';
import type { PlayEvent } from '../utils/liveGame';
import './ShotMap.css';

interface ShotMapProps {
  /** Plays shown so far: only their shots are drawn. */
  events: PlayEvent[];
  home: string;
  away: string;
  /** Whether the game's log has court spots at all (older engines did not). */
  hasShotData: boolean;
}

// NBA court in feet: 94 x 50, rim 5.25 ft from the baseline, 3-point line 22 ft in the corners and 23.75 ft on the arc.
const LENGTH = 94;
const WIDTH = 50;
const RIM_X = 5.25;
const CORNER_END_X = RIM_X + Math.sqrt(23.75 ** 2 - 22 ** 2);

/** One half's markings, drawn for the left basket; the right half is the same group turned 180 degrees. */
const HalfMarkings: React.FC = () => (
  <>
    <rect x="0" y="17" width="19" height="16" className="sm-paint" />
    <path d="M19 19 A6 6 0 0 1 19 31" className="sm-line" />
    <path d="M19 19 A6 6 0 0 0 19 31" className="sm-line sm-dashed" />
    <path d={`M${RIM_X} 21 A4 4 0 0 1 ${RIM_X} 29`} className="sm-line" />
    <line x1="4" y1="22" x2="4" y2="28" className="sm-line sm-board" />
    <circle cx={RIM_X} cy="25" r="0.75" className="sm-rim" />
    <line x1="0" y1="3" x2={CORNER_END_X} y2="3" className="sm-line" />
    <line x1="0" y1="47" x2={CORNER_END_X} y2="47" className="sm-line" />
    <path d={`M${CORNER_END_X} 3 A23.75 23.75 0 0 1 ${CORNER_END_X} 47`} className="sm-line" />
  </>
);

export const ShotMap: React.FC<ShotMapProps> = ({ events, home, away, hasShotData }) => {
  const shots = events.filter(isShot);
  const latest = shots.at(-1);

  return (
    <div className="sm-root">
      <div className="sm-head">
        <span className="sm-cap">Shot chart</span>
        <span className="sm-legend">
          <span><i className="sm-key-made" /> made</span>
          <span><i className="sm-key-miss">×</i> missed</span>
          <span className="is-away">■ {getTeamVisuals(away).abbr}</span>
          <span className="is-home">■ {getTeamVisuals(home).abbr}</span>
        </span>
      </div>
      {!hasShotData ? (
        <div className="sm-empty">No shot locations for this game.</div>
      ) : (
        <svg className="sm-court" viewBox={`-1 -1 ${LENGTH + 2} ${WIDTH + 2}`} role="img"
          aria-label={`Shot chart: ${getTeamVisuals(away).abbr} attack the left basket, ${getTeamVisuals(home).abbr} the right one`}>
          <rect x="0" y="0" width={LENGTH} height={WIDTH} className="sm-floor" />
          <line x1={LENGTH / 2} y1="0" x2={LENGTH / 2} y2={WIDTH} className="sm-line" />
          <circle cx={LENGTH / 2} cy={WIDTH / 2} r="6" className="sm-line" />
          <circle cx={LENGTH / 2} cy={WIDTH / 2} r="2" className="sm-line" />
          <HalfMarkings />
          <g transform={`rotate(180 ${LENGTH / 2} ${WIDTH / 2})`}><HalfMarkings /></g>
          {shots.map((play, i) => {
            const shot = play.shot!;
            const isHome = play.team === home;
            // The engine gives spots in the attacking half; the home team attacks the right basket all game.
            const x = isHome ? LENGTH - shot.x : shot.x;
            const y = isHome ? WIDTH - shot.y : shot.y;
            const made = play.event_type === 'score';
            const isLatest = play === latest;
            const side = isHome ? 'is-home' : 'is-away';
            const size = isLatest ? 1.25 : 0.85;
            return (
              <g key={i} className={`sm-shot ${side}${isLatest ? ' is-latest' : ''}`}>
                <title>{`${periodLabel(play.quarter)} ${play.time} · ${playLine(play)}`}</title>
                {made
                  ? <circle cx={x} cy={y} r={size} className="sm-made" />
                  : <path d={`M${x - size} ${y - size} L${x + size} ${y + size} M${x + size} ${y - size} L${x - size} ${y + size}`} className="sm-miss" />}
                {isLatest && <circle cx={x} cy={y} r="2" className="sm-pulse" />}
              </g>
            );
          })}
        </svg>
      )}
    </div>
  );
};
