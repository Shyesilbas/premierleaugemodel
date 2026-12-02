import { RefreshCw } from 'lucide-react';
import { handleTeamBadgeError } from '../../utils/imageFallbacks';
import TeamForm from '../TeamForm';
import { penaltyText, tieNote } from '../../utils/knockout';

export default function FixtureMatchCard({
  match: m,
  home,
  away,
  homeForm,
  awayForm,
  isPendingRefresh = false,
  isRefreshing = false,
  onRefreshMatch,
  onMatchClick,
  onSelectTeam,
}) {
  const isCompleted = m.status === 'COMPLETED' && m.home_score !== null;
  const nameClass = (won, lost) => (won ? 'font-semibold text-text-primary' : lost ? 'font-normal text-text-secondary' : 'font-normal text-text-primary');
  const homeWon = isCompleted && m.home_score > m.away_score;
  const awayWon = isCompleted && m.away_score > m.home_score;
  const note = tieNote(m);
  const shootout = penaltyText(m.home_penalties, m.away_penalties);
  const hasXg = isCompleted && (m.home_xg != null || m.away_xg != null);
  const tag = m.prediction?.favorite_label
    ? `Öngörü: ${m.prediction.favorite_label}`
    : hasXg
      ? `xG ${m.home_xg != null ? Number(m.home_xg).toFixed(1) : '-'} - ${m.away_xg != null ? Number(m.away_xg).toFixed(1) : '-'}`
      : null;

  return (
    <article
      onClick={() => onMatchClick(m)}
      onKeyDown={(event) => {
        if (event.key === 'Enter' && event.target === event.currentTarget) onMatchClick(m);
      }}
      tabIndex={0}
      className="bg-background-primary border border-border-light hover:border-border hover:shadow-md rounded p-4 transition duration-150 ease-out cursor-pointer flex flex-col gap-3 focus:outline-none focus-visible:ring-2 focus-visible:ring-border-focus shadow-sm"
    >
      <div className="flex items-center justify-between gap-3 text-xs text-text-tertiary">
        <span className="truncate tabular-nums">{m.group ? `Grup ${m.group} · ` : ''}{m.time_label || m.kickoff_label}</span>
        <div className="flex items-center gap-2 shrink-0">
          {tag && <span className="truncate tabular-nums">{tag}</span>}
          {isPendingRefresh && onRefreshMatch && (
            <button
              type="button"
              disabled={isRefreshing}
              onClick={(event) => { event.stopPropagation(); onRefreshMatch(m.match_id); }}
              title="Maç verisini yenile"
              aria-label="Maç verisini yenile"
              className="inline-flex h-7 w-7 cursor-pointer items-center justify-center rounded text-text-tertiary transition-colors hover:bg-background-tertiary hover:text-text-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-border-focus disabled:opacity-50"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${isRefreshing ? 'animate-spin' : ''}`} strokeWidth={1.5} aria-hidden="true" />
            </button>
          )}
        </div>
      </div>

      {note && (note.leg || note.result) && (
        <div className="flex flex-wrap items-center gap-x-2 gap-y-0.5 text-xs">
          {note.leg && <span className="text-text-secondary">{note.leg}</span>}
          {note.result && <span className="font-medium text-text-primary">{note.result}</span>}
        </div>
      )}

      <div className="grid grid-cols-versus items-center gap-3">
        <div className="flex items-center gap-2 min-w-0">
          <img
            src={home.badge}
            alt=""
            className="w-6 h-6 object-contain shrink-0"
            onError={handleTeamBadgeError}
          />
          <button
            type="button"
            onClick={(event) => { event.stopPropagation(); onSelectTeam?.(home.id); }}
            className={`text-sm ${nameClass(homeWon, awayWon)} hover:underline truncate text-left rounded-sm focus:outline-none focus-visible:ring-2 focus-visible:ring-border-focus`}
            aria-label={`${home.name} takım profiline git`}
          >
            {home.name}
          </button>
        </div>

        <span className={`min-w-12 text-center text-lg tabular-nums ${isCompleted ? 'font-semibold text-text-primary' : 'text-text-tertiary'}`}>
          {isCompleted ? `${m.home_score} - ${m.away_score}` : 'vs'}
          {shootout && <span className="block text-xs font-normal text-text-secondary">{shootout}</span>}
        </span>

        <div className="flex items-center gap-2 min-w-0 justify-end">
          <button
            type="button"
            onClick={(event) => { event.stopPropagation(); onSelectTeam?.(away.id); }}
            className={`text-sm ${nameClass(awayWon, homeWon)} hover:underline truncate text-right rounded-sm focus:outline-none focus-visible:ring-2 focus-visible:ring-border-focus`}
            aria-label={`${away.name} takım profiline git`}
          >
            {away.name}
          </button>
          <img
            src={away.badge}
            alt=""
            className="w-6 h-6 object-contain shrink-0"
            onError={handleTeamBadgeError}
          />
        </div>
      </div>

      <div className="flex items-center justify-between gap-2 border-t border-border-light pt-3 text-xs text-text-tertiary">
        <div aria-label={`${home.name} son 5 maç formu`}>
          <TeamForm results={homeForm} />
        </div>
        <span className="shrink-0">Son 5 maç</span>
        <div aria-label={`${away.name} son 5 maç formu`}>
          <TeamForm results={awayForm} />
        </div>
      </div>
    </article>
  );
}
