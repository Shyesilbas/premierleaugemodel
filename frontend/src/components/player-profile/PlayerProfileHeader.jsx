import React, { useMemo } from 'react';
import { ArrowLeft, ArrowLeftRight, ChevronDown, ChevronRight, Star } from 'lucide-react';
import { useCompetition } from '../../context/competitionState';
import { seasonsFor } from '../../data/seasons';
import { getTeam } from '../../data/teams';
import { formatSeasonLabel, kickoffSortKey } from '../../utils/dateFormatters';
import { useFavorites } from '../../utils/favorites';
import { handleTeamBadgeError } from '../../utils/imageFallbacks';
import PlayerAvatar from '../PlayerAvatar';
import { Card } from '../common/Card';

const SEASONS = [
  ['2026_27', '2026/27 sezonu'],
  ['2025_26', '2025/26 sezonu'],
  ['2024_25', '2024/25 sezonu'],
  ['2023_24', '2023/24 sezonu'],
  ['2022_23', '2022/23 sezonu'],
  ['2021_22', '2021/22 sezonu'],
  ['2020_21', '2020/21 sezonu'],
  ['2019_20', '2019/20 sezonu'],
  ['all', 'Tüm sezonlar'],
];

function ratingColor(value) {
  if (value == null) return 'text-text-tertiary';
  if (value >= 7.5) return 'text-status-success-text';
  if (value < 5.5) return 'text-status-error-text';
  return 'text-text-primary';
}

export default function PlayerProfileHeader({
  player,
  stats,
  matches = [],
  europeanStats = null,
  team,
  position,
  season,
  onSeasonChange,
  onOpenMarketValue,
  onCompare,
  onBack,
  onSelectTeam,
}) {
  const { activeCompetition, competitionKey } = useCompetition();
  // every league's profile carries its career totals (total_*); an older static file without them shows the season
  const hasCareer = player?.total_appearances !== undefined && player?.total_appearances !== null;
  const { isFavoritePlayer, toggleFavoritePlayer } = useFavorites();
  const isFav = isFavoritePlayer(player?.id);
  const seasonChoices = SEASONS
    .filter(([value]) => seasonsFor(competitionKey).includes(value))
    .map(([value, label]) => ({ value, label }));

  const clubChain = useMemo(() => {
    const ordered = [...matches].sort((a, b) => kickoffSortKey(a.kickoff) - kickoffSortKey(b.kickoff));
    const chain = [];
    ordered.forEach((m) => {
      if (!m.team_id) return;
      const prev = chain[chain.length - 1];
      if (!prev || String(prev.id) !== String(m.team_id)) {
        chain.push(getTeam(m.team_id, m.team_name));
      }
    });
    if (chain.length === 0 && team) {
      chain.push(team);
    }
    return chain;
  }, [matches, team]);

  const appearances = Number(stats.appearances || 0);
  const minutes = Number(stats.minutes || 0);
  const goals = Number(stats.goals || 0);
  const assists = Number(stats.assists || 0);
  const ga = goals + assists;
  const startsCount = useMemo(() => matches.filter((m) => Boolean(m.started)).length, [matches]);
  const minsPerMatch = appearances > 0 ? Math.round(minutes / appearances) : 0;
  const gaPer90 = minutes > 0 ? ((ga * 90) / minutes).toFixed(2) : '0.00';
  const avgRating = stats.average_rating != null ? Number(stats.average_rating) : null;

  return (
    <Card padding="none" className="overflow-hidden">
      {/* Top navigation & actions bar */}
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-border-light px-4 py-2 sm:px-5">
        {onBack ? (
          <button
            type="button"
            onClick={onBack}
            className="-ml-2 inline-flex h-9 cursor-pointer items-center gap-2 rounded px-2 text-sm font-medium text-text-secondary transition-colors hover:bg-background-tertiary hover:text-text-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-border-focus"
          >
            <ArrowLeft className="h-4 w-4" strokeWidth={1.5} aria-hidden="true" />
            <span>Tüm oyuncular</span>
          </button>
        ) : (
          <div />
        )}

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => toggleFavoritePlayer(player.id)}
            aria-pressed={isFav}
            title={isFav ? 'Takip listesinden çıkar' : 'Takip listesine ekle'}
            className={`inline-flex h-9 cursor-pointer items-center gap-1.5 rounded border px-3 text-sm font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-border-focus ${
              isFav
                ? 'border-accent-teal bg-accent-teal-50 text-accent-teal-800'
                : 'border-border bg-background-primary text-text-secondary hover:border-card-border-hover hover:text-text-primary'
            }`}
          >
            <Star className={`h-3.5 w-3.5 ${isFav ? 'fill-current' : ''}`} strokeWidth={1.5} aria-hidden="true" />
            <span>{isFav ? 'Takipte' : 'Takip et'}</span>
          </button>
          {onCompare && (
            <button
              type="button"
              onClick={() => onCompare(player.id)}
              title={`${player.name} ile başka bir oyuncuyu karşılaştır`}
              className="inline-flex h-9 cursor-pointer items-center gap-1.5 rounded border border-border bg-background-primary px-3 text-sm font-medium text-text-primary transition-colors hover:border-card-border-hover hover:text-accent-teal focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-border-focus"
            >
              <ArrowLeftRight className="h-3.5 w-3.5 text-text-tertiary" strokeWidth={1.5} aria-hidden="true" />
              <span>Karşılaştır</span>
            </button>
          )}
          <div className="relative">
            <select
              id="player-season-select"
              aria-label="Sezon seçimi"
              value={season}
              onChange={(event) => onSeasonChange(event.target.value)}
              className="h-9 min-w-36 cursor-pointer appearance-none rounded border border-border bg-background-primary pl-3 pr-8 text-sm font-medium text-text-primary transition-colors hover:border-card-border-hover focus:outline-none focus-visible:ring-2 focus-visible:ring-border-focus"
            >
              {seasonChoices.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </select>
            <ChevronDown
              className="pointer-events-none absolute right-2.5 top-1/2 h-4 w-4 -translate-y-1/2 text-text-tertiary"
              strokeWidth={1.5}
              aria-hidden="true"
            />
          </div>
        </div>
      </div>

      {/* Main identity block */}
      <div className="flex flex-col items-center gap-4 px-4 py-4 text-center sm:flex-row sm:items-center sm:px-5 sm:text-left">
        <PlayerAvatar player={player} size="xl" shape="circle" className="h-14 w-14 shrink-0" />
        <div className="min-w-0 flex-1 space-y-1">
          <div className="flex flex-wrap items-baseline justify-center gap-x-2.5 gap-y-1 sm:justify-start">
            <h1 className="text-xl font-semibold leading-tight text-text-primary">{player.name}</h1>
            {position && <span className="text-sm text-text-tertiary">{position.label}</span>}
            {player.shirt && <span className="text-sm tabular-nums text-text-tertiary">#{player.shirt}</span>}
          </div>

          <div className="flex flex-wrap items-center justify-center gap-x-2 gap-y-1 text-sm text-text-secondary sm:justify-start">
            {clubChain.map((club, idx) => {
              const canJump = Boolean(onSelectTeam && club.id != null);
              return (
                <React.Fragment key={`${club.id}-${idx}`}>
                  {idx > 0 && <ChevronRight className="h-3.5 w-3.5 shrink-0 text-text-muted" aria-hidden="true" />}
                  {canJump ? (
                    <button
                      type="button"
                      onClick={() => onSelectTeam(club.id)}
                      className="inline-flex cursor-pointer items-center gap-1.5 rounded-sm font-medium text-text-primary transition-colors hover:text-accent-teal focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-border-focus"
                      title={`${club.name} takım profilini aç`}
                    >
                      <img src={club.badge} alt="" className="h-4 w-4 shrink-0 object-contain" onError={handleTeamBadgeError} />
                      <span>{club.name}</span>
                    </button>
                  ) : (
                    <span className="inline-flex items-center gap-1.5 font-medium text-text-primary">
                      <img src={club.badge} alt="" className="h-4 w-4 shrink-0 object-contain" onError={handleTeamBadgeError} />
                      <span>{club.name}</span>
                    </span>
                  )}
                </React.Fragment>
              );
            })}
            {player.country && (
              <>
                {clubChain.length > 0 && <span className="text-text-muted" aria-hidden="true">·</span>}
                <span className="text-text-tertiary">{player.country}</span>
              </>
            )}
          </div>

          <p className="text-xs tabular-nums text-text-tertiary">
            {hasCareer ? `${activeCompetition.name} kariyeri` : `${activeCompetition.name} · ${formatSeasonLabel(season)}`}
            <span className="mx-1.5" aria-hidden="true">·</span>
            {(hasCareer ? player.total_appearances : appearances) || 0} maç
            <span className="mx-1.5" aria-hidden="true">·</span>
            {(hasCareer ? player.total_goals : goals) || 0} gol
            <span className="mx-1.5" aria-hidden="true">·</span>
            {(hasCareer ? player.total_assists : assists) || 0} asist
            {europeanStats && (
              <>
                <span className="mx-1.5" aria-hidden="true">·</span>
                <span>
                  Avrupa: {europeanStats.appearances} maç, {europeanStats.goals}G/{europeanStats.assists}A
                </span>
              </>
            )}
          </p>
        </div>
      </div>

      {/* Unified 4-column summary band */}
      <dl className="grid grid-cols-2 divide-y divide-border-light border-t border-border-light sm:divide-y-0 sm:divide-x lg:grid-cols-4">
        <div className="min-w-0 px-4 py-3 sm:px-5">
          <dt className="text-xs text-text-tertiary">Maç ve süre</dt>
          <dd className="mt-1 text-lg font-semibold tabular-nums text-text-primary">
            {appearances} <span className="text-xs font-normal text-text-tertiary">maç</span>
          </dd>
          <dd className="mt-0.5 truncate text-xs tabular-nums text-text-tertiary">
            {startsCount} ilk 11 · {minutes.toLocaleString('tr-TR')}&apos; (ort. {minsPerMatch}&apos;)
          </dd>
        </div>

        <div className="min-w-0 px-4 py-3 sm:px-5">
          <dt className="text-xs text-text-tertiary">Gol ve asist</dt>
          <dd className="mt-1 flex items-baseline gap-2 text-lg font-semibold tabular-nums text-text-primary">
            <span>{goals}G</span>
            <span className="text-text-muted" aria-hidden="true">·</span>
            <span>{assists}A</span>
          </dd>
          <dd className="mt-0.5 truncate text-xs tabular-nums text-text-tertiary">
            {ga} katkı · 90 dk başı {gaPer90}
          </dd>
        </div>

        <div className="min-w-0 px-4 py-3 sm:px-5">
          <dt className="text-xs text-text-tertiary">Ortalama reyting</dt>
          <dd className="mt-1 flex items-baseline gap-1">
            <span className={`text-lg font-semibold tabular-nums ${ratingColor(avgRating)}`}>
              {avgRating != null ? avgRating.toFixed(1) : '-'}
            </span>
            {avgRating != null && <span className="text-xs text-text-tertiary">/ 10</span>}
          </dd>
          <dd className="mt-0.5 truncate text-xs tabular-nums text-text-tertiary">
            {stats.rated_matches_count ? `${stats.rated_matches_count} maçlık puan` : 'Reyting verisi yok'}
          </dd>
        </div>

        {player.market_value ? (
          <button
            type="button"
            onClick={() => onOpenMarketValue?.()}
            title={`${player.name} piyasa değeri geçmişini görüntüle`}
            className="group min-w-0 cursor-pointer px-4 py-3 text-left transition-colors hover:bg-background-tertiary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-border-focus sm:px-5"
          >
            <span className="flex items-center justify-between gap-2 text-xs text-text-tertiary">
              <span>Piyasa değeri</span>
              <span className="inline-flex items-center gap-0.5 text-text-secondary transition-colors group-hover:text-accent-teal">
                Grafik
                <ChevronRight className="h-3.5 w-3.5" strokeWidth={1.5} aria-hidden="true" />
              </span>
            </span>
            <strong className="mt-1 block text-lg font-semibold tabular-nums text-text-primary">
              {player.market_value.formatted}
            </strong>
            <span className="mt-0.5 block truncate text-xs text-text-tertiary">Geçmişi görüntüle</span>
          </button>
        ) : (
          <div className="min-w-0 px-4 py-3 sm:px-5">
            <dt className="text-xs text-text-tertiary">Piyasa değeri</dt>
            <dd className="mt-1 text-lg font-semibold text-text-tertiary">-</dd>
            <dd className="mt-0.5 text-xs text-text-tertiary">Veri yok</dd>
          </div>
        )}
      </dl>
    </Card>
  );
}
