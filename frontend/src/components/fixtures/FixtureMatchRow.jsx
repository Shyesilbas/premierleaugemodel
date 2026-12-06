import { ChevronRight, RefreshCw } from 'lucide-react';
import { handleTeamBadgeError } from '../../utils/imageFallbacks';
import { penaltyText, tieNote } from '../../utils/knockout';
import { RedCardIcon } from '../match-detail/eventIcons';

/** Red cards a team got in the match: one card icon, "x2" and up when more than one. */
function RedCards({ count, teamName }) {
  if (!count) return null;
  const label = `${teamName}: ${count} kırmızı kart`;
  return (
    <span className="inline-flex shrink-0 items-center gap-0.5" role="img" aria-label={label} title={label}>
      <RedCardIcon className="h-3.5 w-2.5" />
      {count > 1 && <span className="text-xs font-medium tabular-nums text-status-error-text">x{count}</span>}
    </span>
  );
}

export default function FixtureMatchRow({
  match: m,
  home,
  away,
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
    ? m.prediction.favorite_label
    : hasXg
      ? `xG ${Number(m.home_xg).toFixed(1)} - ${Number(m.away_xg).toFixed(1)}`
      : null;

  return (
    <div
      onClick={() => onMatchClick(m)}
      onKeyDown={(event) => {
        if (event.key === 'Enter' && event.target === event.currentTarget) onMatchClick(m);
      }}
      tabIndex={0}
      className="px-3 py-2.5 sm:px-4 sm:py-3 hover:bg-background-tertiary transition-colors duration-150 ease-out cursor-pointer flex flex-wrap items-center gap-x-3 gap-y-1 sm:flex-nowrap sm:gap-4 text-sm focus:outline-none focus-visible:bg-background-tertiary"
    >
      <span className="w-full shrink-0 truncate text-xs tabular-nums text-text-tertiary sm:w-20">
        {isCompleted ? 'Bitti' : (m.time_label || '')}
      </span>

      <div className="flex-1 min-w-0">
      <div className="grid grid-cols-versus items-center gap-2 sm:gap-4">
        <div className="flex items-center justify-end gap-2 min-w-0 text-right">
          <button
            type="button"
            onClick={(event) => { event.stopPropagation(); onSelectTeam?.(home.id); }}
            className={`${nameClass(homeWon, awayWon)} hover:underline truncate rounded-sm focus:outline-none focus-visible:ring-2 focus-visible:ring-border-focus`}
            aria-label={`${home.name} takım profiline git`}
          >
            {home.short || home.name}
          </button>
          {isCompleted && <RedCards count={m.home_red_cards} teamName={home.name} />}
          <img
            src={home.badge}
            alt=""
            className="w-5 h-5 sm:w-6 sm:h-6 object-contain shrink-0"
            onError={handleTeamBadgeError}
          />
        </div>

        <span className={`min-w-12 text-center tabular-nums ${isCompleted ? 'font-semibold text-text-primary' : 'text-text-tertiary'}`}>
          {isCompleted ? `${m.home_score} - ${m.away_score}` : 'vs'}
          {shootout && <span className="block text-xs font-normal text-text-secondary">{shootout}</span>}
        </span>

        <div className="flex items-center gap-2 min-w-0">
          <img
            src={away.badge}
            alt=""
            className="w-5 h-5 sm:w-6 sm:h-6 object-contain shrink-0"
            onError={handleTeamBadgeError}
          />
          <button
            type="button"
            onClick={(event) => { event.stopPropagation(); onSelectTeam?.(away.id); }}
            className={`${nameClass(awayWon, homeWon)} hover:underline truncate rounded-sm focus:outline-none focus-visible:ring-2 focus-visible:ring-border-focus`}
            aria-label={`${away.name} takım profiline git`}
          >
            {away.short || away.name}
          </button>
          {isCompleted && <RedCards count={m.away_red_cards} teamName={away.name} />}
        </div>
      </div>
      {m.group && !note && <p className="mt-1 text-center text-xs text-text-secondary">Grup {m.group}</p>}
      {note && (note.leg || note.result) && (
        <p className="mt-1 text-center text-xs truncate">
          {note.leg && <span className="text-text-secondary">{note.leg}</span>}
          {note.leg && note.result && <span className="text-text-muted"> · </span>}
          {note.result && <span className="font-medium text-text-primary">{note.result}</span>}
        </p>
      )}
      </div>

      <div className={`items-center gap-2 shrink-0 justify-end sm:flex sm:w-36 ${isPendingRefresh && onRefreshMatch ? 'flex' : 'hidden'}`}>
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
        {tag && <span className="hidden truncate text-xs tabular-nums text-text-tertiary sm:block" title={tag}>{tag}</span>}
        <ChevronRight className="hidden w-4 h-4 text-text-tertiary sm:block" strokeWidth={1.5} aria-hidden="true" />
      </div>
    </div>
  );
}
