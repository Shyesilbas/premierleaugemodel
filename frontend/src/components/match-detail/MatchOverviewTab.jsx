import { useState } from 'react';
import { ArrowRight } from 'lucide-react';
import { handleTeamBadgeError } from '../../utils/imageFallbacks';
import PlayerAvatar from '../PlayerAvatar';
import { Card } from '../common/Card';
import { SegmentedControl } from '../common/Tabs';
import MatchEventsTab from './MatchEventsTab';
import MatchTimelineTab from './MatchTimelineTab';

const MISSING = 'Veri yok';
const CORE_STAT_PATTERNS = [
  'xg',
  'beklenen gol',
  'toplam şut',
  'isabetli şut',
  'büyük şans',
  'topla oynama',
  'korner',
];

const ratingTone = (rating) =>
  rating >= 7.5 ? 'text-status-success-text' : rating < 5.5 ? 'text-status-error-text' : 'text-text-primary';

function pickCoreStats(teamStats) {
  const flat = [];
  for (const cat of teamStats || []) {
    for (const item of cat.items || []) {
      flat.push(item);
    }
  }
  if (flat.length === 0) return [];

  const picked = [];
  const used = new Set();

  for (const pattern of CORE_STAT_PATTERNS) {
    const idx = flat.findIndex(
      (item, i) => !used.has(i) && String(item.label || '').toLowerCase().includes(pattern),
    );
    if (idx !== -1) {
      used.add(idx);
      picked.push(flat[idx]);
      if (picked.length >= 6) return picked;
    }
  }

  for (let i = 0; i < flat.length && picked.length < 6; i += 1) {
    if (!used.has(i)) {
      used.add(i);
      picked.push(flat[i]);
    }
  }
  return picked;
}

function pickTopPlayers(playerStats, homeTeam, awayTeam) {
  const tagged = [
    ...(playerStats?.home || []).map((p) => ({ ...p, _side: 'home', _team: homeTeam })),
    ...(playerStats?.away || []).map((p) => ({ ...p, _side: 'away', _team: awayTeam })),
  ];
  return tagged
    .filter((p) => p.rating != null && Number.isFinite(Number(p.rating)) && Number(p.rating) > 0)
    .sort((a, b) => Number(b.rating) - Number(a.rating))
    .slice(0, 3);
}

function CompactStatRow({ item, calcBarWidths }) {
  const { homePct, awayPct } = calcBarWidths(item);
  const hVal = item.home !== undefined ? item.home : '-';
  const aVal = item.away !== undefined ? item.away : '-';
  const suffix = item.suffix || '';
  const isNotFound = (hVal === MISSING && aVal === MISSING) || Boolean(item.notFound);
  const hNum = Number(hVal);
  const aNum = Number(aVal);
  const comparable = !isNotFound && Number.isFinite(hNum) && Number.isFinite(aNum) && hNum !== aNum;
  const homeLeads = comparable && hNum > aNum;
  const awayLeads = comparable && aNum > hNum;
  const show = (value) => (value === MISSING ? <span className="text-text-tertiary">yok</span> : `${value}${suffix}`);

  return (
    <div>
      <div className="mb-1 flex items-center justify-between gap-2 text-xs">
        <span className={`min-w-10 tabular-nums ${homeLeads ? 'font-semibold text-text-primary' : 'text-text-secondary'}`}>
          {show(hVal)}
        </span>
        <span className={`truncate text-center font-medium ${item.isXg || item.label?.includes('xG') ? 'text-text-primary' : 'text-text-tertiary'}`}>
          {item.label}
        </span>
        <span className={`min-w-10 text-right tabular-nums ${awayLeads ? 'font-semibold text-text-primary' : 'text-text-secondary'}`}>
          {show(aVal)}
        </span>
      </div>
      {isNotFound ? (
        <div className="h-1.5 rounded-full bg-background-tertiary" title="Veri bulunamadı" />
      ) : (
        <div className="flex h-1.5 gap-0.5 overflow-hidden rounded-full bg-background-tertiary">
          <div style={{ width: `${homePct}%` }} className={`h-full rounded-l-full transition-all duration-300 ${homeLeads ? 'bg-accent-teal' : 'bg-border'}`} />
          <div style={{ width: `${awayPct}%` }} className={`h-full rounded-r-full transition-all duration-300 ${awayLeads ? 'bg-accent-teal' : 'bg-border'}`} />
        </div>
      )}
    </div>
  );
}

export default function MatchOverviewTab({
  match,
  timeline,
  events,
  teamStats,
  playerStats,
  homeTeam,
  awayTeam,
  calcBarWidths,
  onPlayerClick,
  onOpenTab,
}) {
  const [feedView, setFeedView] = useState('timeline');
  const resolvedFeedView = events.length === 0 && feedView === 'events' ? 'timeline' : feedView;

  const coreStats = pickCoreStats(teamStats);
  const topPlayers = pickTopPlayers(playerStats, homeTeam, awayTeam);

  const hasSummaryRail = coreStats.length > 0 || topPlayers.length > 0;

  return (
    <div className={`grid grid-cols-1 items-start gap-6 animate-fade-in ${hasSummaryRail ? 'lg:grid-cols-12' : ''}`}>
      {/* Left column: Match timeline & full event log */}
      <div className={`space-y-3 ${hasSummaryRail ? 'lg:col-span-7' : ''}`}>
        {events.length > 0 && (
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-sm font-semibold text-text-primary">Maç akışı</h2>
            <SegmentedControl
              ariaLabel="Akış görünümü"
              value={resolvedFeedView}
              onChange={setFeedView}
              items={[
                { id: 'timeline', label: 'Önemli anlar' },
                { id: 'events', label: `Tüm olaylar (${events.length})` },
              ]}
            />
          </div>
        )}

        {resolvedFeedView === 'events' ? (
          <MatchEventsTab events={events} />
        ) : (
          <MatchTimelineTab
            timeline={timeline}
            homeTeam={homeTeam}
            awayTeam={awayTeam}
            homeTeamId={match?.home_id}
            onPlayerClick={onPlayerClick}
          />
        )}
      </div>

      {/* Right column: core stats and top performers */}
      {hasSummaryRail && (
        <div className="space-y-4 lg:col-span-5">
          {coreStats.length > 0 && (
            <Card className="space-y-3.5">
              <div className="flex items-center justify-between gap-2 border-b border-border-light pb-3">
                <h2 className="text-sm font-semibold text-text-primary">Temel istatistikler</h2>
                <div className="flex items-center gap-1.5 text-xs font-medium text-text-secondary">
                  <img src={homeTeam.badge} alt="" className="h-4 w-4 object-contain" onError={handleTeamBadgeError} />
                  <span>{homeTeam.short || homeTeam.name}</span>
                  <span className="text-text-muted">·</span>
                  <span>{awayTeam.short || awayTeam.name}</span>
                  <img src={awayTeam.badge} alt="" className="h-4 w-4 object-contain" onError={handleTeamBadgeError} />
                </div>
              </div>

              <div className="space-y-3">
                {coreStats.map((item, idx) => (
                  <CompactStatRow key={idx} item={item} calcBarWidths={calcBarWidths} />
                ))}
              </div>

              {onOpenTab && (
                <div className="border-t border-border-light pt-3">
                  <button
                    type="button"
                    onClick={() => onOpenTab('stats')}
                    className="inline-flex cursor-pointer items-center gap-1.5 text-sm font-medium text-text-link transition-colors hover:text-text-linkHover focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-border-focus"
                  >
                    <span>Tüm istatistikler</span>
                    <ArrowRight className="h-4 w-4" strokeWidth={1.5} aria-hidden="true" />
                  </button>
                </div>
              )}
            </Card>
          )}

          {topPlayers.length > 0 && (
            <Card padding="none" className="divide-y divide-border-light">
              <div className="flex items-center justify-between gap-2 px-4 py-3">
                <h2 className="text-sm font-semibold text-text-primary">Maçın öne çıkanları</h2>
                <span className="text-xs text-text-tertiary">En yüksek reyting</span>
              </div>

              <div className="divide-y divide-border-light">
                {topPlayers.map((player) => {
                  const contrib = [
                    player.goals > 0 ? `${player.goals} gol` : null,
                    player.assists > 0 ? `${player.assists} asist` : null,
                    player.saves > 0 ? `${player.saves} kurtarış` : null,
                  ].filter(Boolean).join(' · ');

                  return (
                    <button
                      key={`${player._side}-${player.id}`}
                      type="button"
                      onClick={(e) => onPlayerClick(player, player._side, e)}
                      className="flex w-full cursor-pointer items-center justify-between gap-3 px-4 py-2.5 text-left transition-colors hover:bg-background-tertiary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-border-focus"
                      title={`${player.name} maç performansını görüntüle`}
                    >
                      <span className="flex min-w-0 items-center gap-2.5">
                        <PlayerAvatar
                          photoUrl={player.photo_url}
                          name={player.name}
                          shirt={player.shirt}
                          fallback="initials"
                          size="w-8 h-8 text-xs"
                          className="shrink-0"
                        />
                        <span className="min-w-0">
                          <span className="block truncate text-sm font-medium text-text-primary">{player.name}</span>
                          <span className="block truncate text-xs text-text-tertiary">
                            {player._team?.short || player._team?.name}
                            {contrib ? ` · ${contrib}` : ''}
                          </span>
                        </span>
                      </span>
                      <span className={`shrink-0 text-sm font-semibold tabular-nums ${ratingTone(Number(player.rating))}`}>
                        {Number(player.rating).toFixed(1)}
                      </span>
                    </button>
                  );
                })}
              </div>

              {onOpenTab && (
                <div className="px-4 py-2.5">
                  <button
                    type="button"
                    onClick={() => onOpenTab('lineups')}
                    className="inline-flex cursor-pointer items-center gap-1.5 text-sm font-medium text-text-link transition-colors hover:text-text-linkHover focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-border-focus"
                  >
                    <span>Kadrolar ve reytingler</span>
                    <ArrowRight className="h-4 w-4" strokeWidth={1.5} aria-hidden="true" />
                  </button>
                </div>
              )}
            </Card>
          )}
        </div>
      )}
    </div>
  );
}
