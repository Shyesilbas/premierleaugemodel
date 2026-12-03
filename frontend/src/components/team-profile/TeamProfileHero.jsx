import { ArrowRight, ChevronDown, ChevronRight, Star } from 'lucide-react';
import { useCompetition } from '../../context/competitionState';
import { seasonsFor } from '../../data/seasons';
import { getTeam } from '../../data/teams';
import { formatSeasonLabel, formatShortDay, parseKickoff } from '../../utils/dateFormatters';
import { useFavorites } from '../../utils/favorites';
import { handleTeamBadgeError } from '../../utils/imageFallbacks';
import Skeleton from '../common/Skeleton';
import TeamForm from '../TeamForm';

function SeasonSelect({ value, options, onChange }) {
  const shown = options.includes(value) ? options : [value, ...options];
  return (
    <div className="relative">
      <select
        id="team-profile-season"
        aria-label="Sezon seçimi"
        value={value}
        onChange={(event) => onChange(event.target.value)}
        className="h-9 min-w-36 cursor-pointer appearance-none rounded border border-border bg-background-primary pl-3 pr-8 text-sm font-medium text-text-primary transition-colors duration-150 ease-out hover:border-card-border-hover focus:outline-none focus-visible:ring-2 focus-visible:ring-border-focus"
      >
        {shown.map((season) => (
          <option key={season} value={season}>
            {season === 'all' ? 'Tüm sezonlar' : `${formatSeasonLabel(season, '/')} sezonu`}
          </option>
        ))}
      </select>
      <ChevronDown
        className="pointer-events-none absolute right-2.5 top-1/2 h-4 w-4 -translate-y-1/2 text-text-tertiary"
        strokeWidth={1.5}
        aria-hidden="true"
      />
    </div>
  );
}

export default function TeamProfileHero({
  profile,
  loading = false,
  currentMeta,
  selectedTeamId,
  onSelectMatch,
  teamSeason,
  setTeamSeason,
  setSelectedSeason,
  standingsMap,
  displayManager,
  onSelectManager,
  last5Matches,
  setShowMarketValueModal,
}) {
  const { competitionKey } = useCompetition();
  const { isFavoriteTeam, toggleFavoriteTeam } = useFavorites();
  const isFav = isFavoriteTeam(selectedTeamId);
  const seasonsList = seasonsFor(competitionKey);
  const changeSeason = (nextSeason) => {
    setTeamSeason(nextSeason);
    setSelectedSeason?.(nextSeason);
  };

  if (loading && !profile) {
    return (
      <div
        className="rounded border border-border-light bg-background-primary p-5 shadow-sm"
        role="status"
        aria-label="Takım profili yükleniyor"
      >
        <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
          <div className="flex items-center gap-4">
            <Skeleton className="h-12 w-12 rounded-full" />
            <div className="space-y-2">
              <Skeleton className="h-6 w-44" />
              <Skeleton className="h-4 w-56" />
            </div>
          </div>
          <Skeleton className="h-9 w-36" />
        </div>
        <div className="mt-4 grid grid-cols-2 gap-4 border-t border-border-light pt-4 lg:grid-cols-4">
          <Skeleton className="h-10 w-full" />
          <Skeleton className="h-10 w-full" />
          <Skeleton className="h-10 w-full" />
          <Skeleton className="h-10 w-full" />
        </div>
      </div>
    );
  }

  // No profile for this team and season (e.g. the club did not play in it): keep the season picker reachable.
  if (!profile) {
    return (
      <div className="flex flex-wrap items-center justify-between gap-3 rounded border border-border-light bg-background-primary p-4 shadow-sm">
        <h1 className="visually-hidden">{currentMeta?.name || 'Takım profili'}</h1>
        <p className="text-sm text-text-secondary">
          {currentMeta?.name ? `${currentMeta.name} için bu sezonda veri yok.` : 'Bu sezon için takım verisi yok.'}
        </p>
        <SeasonSelect value={teamSeason} options={seasonsList} onChange={changeSeason} />
      </div>
    );
  }

  const marketValue = profile.market_value;
  const standing = standingsMap?.[selectedTeamId] || standingsMap?.[Number(selectedTeamId)] || null;
  const record = profile.record || null;
  const hasRecord = Boolean(record && (record.wins + record.draws + record.losses) > 0);
  const goalDiff = hasRecord ? Number(record.gf || 0) - Number(record.ga || 0) : null;
  const nextMatch = profile.next_match || null;
  const nextOpponent = nextMatch ? getTeam(nextMatch.opponent_id, nextMatch.opponent_name) : null;
  const nextKickoffDay = nextMatch ? formatShortDay(nextMatch.kickoff_label) : '';
  const nextKickoffTime = nextMatch ? parseKickoff(nextMatch.kickoff_label).time : '';

  const openNextMatch = () => {
    if (!nextMatch || !onSelectMatch || !nextOpponent) return;
    const isHome = Boolean(nextMatch.is_home);
    onSelectMatch({
      match_id: nextMatch.match_id,
      status: 'UNPLAYED',
      gameweek: nextMatch.gameweek,
      kickoff_label: nextMatch.kickoff_label,
      home_id: isHome ? currentMeta.id : nextOpponent.id,
      home_name: isHome ? currentMeta.name : nextOpponent.name,
      away_id: isHome ? nextOpponent.id : currentMeta.id,
      away_name: isHome ? nextOpponent.name : currentMeta.name,
      ground_name: isHome ? currentMeta.stadium : nextOpponent.stadium,
    });
  };

  const summaryCells = [
    (standing || hasRecord) && (
      <div key="standing" className="min-w-0 px-4 py-3 sm:px-5">
        <span className="block text-xs text-text-tertiary">Lig durumu</span>
        <div className="mt-1 flex flex-wrap items-baseline gap-x-2 text-sm tabular-nums">
          {standing ? (
            <>
              <strong className="text-base font-semibold text-accent-teal">{standing.rank}. sıra</strong>
              <span className="font-semibold text-text-primary">{standing.points} puan</span>
            </>
          ) : (
            <span className="font-semibold text-text-primary">
              {record.wins}G {record.draws}B {record.losses}M
            </span>
          )}
        </div>
        {hasRecord && (
          <p className="mt-0.5 truncate text-xs tabular-nums text-text-secondary">
            <span className="font-medium text-status-success-text">{record.wins}G</span>{' '}
            <span>{record.draws}B</span>{' '}
            <span className="font-medium text-status-error-text">{record.losses}M</span>
            <span className="mx-1.5 text-text-muted" aria-hidden="true">·</span>
            <span>
              {record.gf}:{record.ga}
              {goalDiff != null && (
                <span className={`ml-1 ${goalDiff > 0 ? 'text-status-success-text' : goalDiff < 0 ? 'text-status-error-text' : 'text-text-tertiary'}`}>
                  ({goalDiff > 0 ? `+${goalDiff}` : goalDiff})
                </span>
              )}
            </span>
          </p>
        )}
      </div>
    ),

    last5Matches.length > 0 && (
      <div key="form" className="min-w-0 px-4 py-3 sm:px-5">
        <span className="block text-xs text-text-tertiary">Son 5 maç</span>
        <div className="mt-2">
          <TeamForm
            label="Son 5 maç formu"
            results={last5Matches}
            getKey={(item, index) => item.match_id || index}
            getTitle={(item) => `vs ${item.opponent_name}: ${item.team_score}-${item.opp_score} (${item.result === 'W' ? 'Galibiyet' : item.result === 'D' ? 'Beraberlik' : 'Mağlubiyet'})`}
          />
        </div>
      </div>
    ),

    marketValue && (
      <button
        key="market"
        type="button"
        onClick={() => setShowMarketValueModal?.(true)}
        title="5 yıllık kadro değeri grafiğini aç"
        className="group min-w-0 cursor-pointer px-4 py-3 text-left transition-colors hover:bg-background-tertiary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-border-focus sm:px-5"
      >
        <span className="flex items-center justify-between gap-2 text-xs text-text-tertiary">
          <span>Kadro değeri</span>
          <span className="inline-flex items-center gap-0.5 text-text-secondary transition-colors group-hover:text-accent-teal">
            Grafik
            <ChevronRight className="h-3.5 w-3.5" strokeWidth={1.5} aria-hidden="true" />
          </span>
        </span>
        <strong className="mt-1 block text-base font-semibold tabular-nums text-text-primary">
          {marketValue.formatted}
        </strong>
        {marketValue.avg_formatted && (
          <span className="mt-0.5 block truncate text-xs tabular-nums text-text-tertiary">
            ort. {marketValue.avg_formatted}
          </span>
        )}
      </button>
    ),

    nextMatch && nextOpponent && (
      <button
        key="next"
        type="button"
        onClick={openNextMatch}
        title="Sıradaki maç detayını aç"
        className="group min-w-0 cursor-pointer px-4 py-3 text-left transition-colors hover:bg-background-tertiary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-border-focus sm:px-5"
      >
        <span className="flex items-center justify-between gap-2 text-xs text-text-tertiary">
          <span>Sıradaki maç</span>
          <ArrowRight
            className="h-3.5 w-3.5 text-text-tertiary transition-colors group-hover:text-accent-teal"
            strokeWidth={1.5}
            aria-hidden="true"
          />
        </span>
        <span className="mt-1 flex items-center gap-1.5 text-sm font-semibold text-text-primary transition-colors group-hover:text-accent-teal">
          <img
            src={nextOpponent.badge}
            alt=""
            className="h-4 w-4 shrink-0 object-contain"
            onError={handleTeamBadgeError}
          />
          <span className="truncate">
            {nextMatch.is_home ? 'vs' : '@'} {nextOpponent.short || nextOpponent.name}
          </span>
        </span>
        {(nextKickoffDay || nextKickoffTime) && (
          <span className="mt-0.5 block truncate text-xs tabular-nums text-text-tertiary">
            {[nextKickoffDay, nextKickoffTime].filter(Boolean).join(' ')}
          </span>
        )}
      </button>
    ),
  ].filter(Boolean);

  const summaryGridCols = summaryCells.length === 4
    ? 'grid-cols-2 lg:grid-cols-4'
    : summaryCells.length === 3
      ? 'grid-cols-1 sm:grid-cols-3'
      : summaryCells.length === 2
        ? 'grid-cols-2'
        : 'grid-cols-1';

  return (
    <header className="rounded border border-border-light bg-background-primary shadow-sm">
      {/* Top identity & controls row */}
      <div className="flex flex-col justify-between gap-4 px-4 py-4 sm:flex-row sm:items-center sm:px-5">
        <div className="flex min-w-0 items-center gap-3.5">
          <img
            src={currentMeta.badge}
            alt=""
            className="h-12 w-12 shrink-0 object-contain"
            onError={handleTeamBadgeError}
          />
          <div className="min-w-0">
            <h1 className="truncate text-xl font-semibold leading-tight text-text-primary">{currentMeta.name}</h1>
            <p className="mt-0.5 flex flex-wrap items-center gap-x-2 text-sm text-text-tertiary">
              <span className="truncate">{currentMeta.stadium || 'Stadyum bilgisi yok'}</span>
              {displayManager?.name?.display && (
                <>
                  <span className="text-text-muted" aria-hidden="true">·</span>
                  <button
                    type="button"
                    onClick={() => onSelectManager(displayManager)}
                    className="cursor-pointer rounded-sm font-medium text-text-secondary transition-colors hover:text-accent-teal focus:outline-none focus-visible:ring-2 focus-visible:ring-border-focus"
                    aria-label={`${displayManager.name.display} rakip performansını aç`}
                  >
                    {displayManager.name.display}
                  </button>
                </>
              )}
            </p>
          </div>
        </div>

        <div className="flex shrink-0 items-center gap-2">
          <button
            type="button"
            onClick={() => toggleFavoriteTeam(selectedTeamId)}
            aria-pressed={isFav}
            title={isFav ? 'Takip listesinden çıkar' : 'Takip listesine ekle'}
            className={`inline-flex h-9 cursor-pointer items-center gap-1.5 rounded border px-3 text-sm font-medium transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-border-focus ${
              isFav
                ? 'border-accent-teal bg-accent-teal-50 text-accent-teal-800'
                : 'border-border bg-background-primary text-text-secondary hover:border-card-border-hover hover:text-text-primary'
            }`}
          >
            <Star className={`h-3.5 w-3.5 ${isFav ? 'fill-current' : ''}`} strokeWidth={1.5} aria-hidden="true" />
            <span>{isFav ? 'Takipte' : 'Takip et'}</span>
          </button>
          <SeasonSelect value={teamSeason} options={seasonsList} onChange={changeSeason} />
        </div>
      </div>

      {/* Unified bottom metrics band */}
      {summaryCells.length > 0 && (
        <div className={`grid border-t border-border-light divide-y divide-border-light sm:divide-y-0 sm:divide-x ${summaryGridCols}`}>
          {summaryCells}
        </div>
      )}
    </header>
  );
}
