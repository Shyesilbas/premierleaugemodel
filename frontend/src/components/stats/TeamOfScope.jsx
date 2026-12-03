import PlayerAvatar from '../PlayerAvatar';
import { StatsCard } from './statsParts';

const ROWS = ['F', 'M', 'D', 'G'];

const ratingChipClass = (r) =>
  r >= 7.5
    ? 'bg-status-success-bg text-status-success-text'
    : r < 5.5
      ? 'bg-status-error-bg text-status-error-text'
      : 'bg-background-primary text-text-primary';

function PitchPlayer({ player, onSelectPlayer }) {
  const canOpen = Boolean(onSelectPlayer && player?.id != null);
  const body = (
    <>
      <PlayerAvatar
        player={player}
        size="md"
        shape="circle"
        fallback="initials"
        className="border border-white/60 transition-transform duration-150 group-hover:-translate-y-0.5"
      />
      <span className="max-w-full truncate text-xs font-medium text-white">{player.name}</span>
      <span className={`rounded-sm px-1.5 text-xs font-semibold tabular-nums shadow-sm ${ratingChipClass(player.rating)}`}>
        {player.rating.toFixed(1)}
      </span>
    </>
  );

  if (canOpen) {
    return (
      <button
        type="button"
        onClick={() => onSelectPlayer(player.id)}
        title={`${player.name}${player.team_name ? ` (${player.team_name})` : ''} · profili aç`}
        className="group flex w-20 min-w-0 cursor-pointer flex-col items-center gap-1 rounded focus:outline-none focus-visible:ring-2 focus-visible:ring-white sm:w-24"
      >
        {body}
      </button>
    );
  }

  return (
    <div className="flex w-20 min-w-0 flex-col items-center gap-1 sm:w-24">
      {body}
    </div>
  );
}

export default function TeamOfScope({ data, title, scopeLabel, onSelectPlayer }) {
  const players = data?.players || [];
  const meta = data?.average_rating != null
    ? `${data.formation} · ortalama ${data.average_rating.toFixed(1)}`
    : data?.formation;

  return (
    <StatsCard title={title} meta={meta} className="h-full">
      {players.length === 0 ? (
        <p className="px-4 py-8 text-center text-sm text-text-secondary">Kadro için yeterli oyuncu verisi yok.</p>
      ) : (
        <div className="flex flex-col gap-3 p-4">
          <div className="relative flex flex-col gap-5 rounded border border-border bg-pitch px-2 py-5">
            <div aria-hidden="true" className="absolute inset-x-0 top-1/2 border-t border-white/20" />
            {ROWS.map((group) => (
              <div key={group} className="relative flex items-start justify-around gap-1">
                {players.filter((p) => p.position === group).map((player) => (
                  <PitchPlayer key={player.id} player={player} onSelectPlayer={onSelectPlayer} />
                ))}
              </div>
            ))}
          </div>
          <p className="text-xs text-text-tertiary">
            Model reytingi{data.min_matches > 1 ? `, en az ${data.min_matches} maç` : ''}. {scopeLabel}
            {!data.complete && ' Bazı mevkiler için yeterli oyuncu bulunamadı.'}
          </p>
        </div>
      )}
    </StatsCard>
  );
}
