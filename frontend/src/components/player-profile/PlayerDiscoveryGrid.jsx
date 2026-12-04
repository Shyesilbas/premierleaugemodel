import React, { useMemo, useState } from 'react';
import { ArrowDown, ArrowUp, ArrowUpDown, Search, SearchX, Star } from 'lucide-react';
import { getTeam } from '../../data/teams';
import { formatSeasonLabel } from '../../utils/dateFormatters';
import { useFavorites } from '../../utils/favorites';
import { handleTeamBadgeError } from '../../utils/imageFallbacks';
import PlayerAvatar from '../PlayerAvatar';
import { Button } from '../common/Button';
import { Card } from '../common/Card';
import EmptyState from '../common/EmptyState';
import InlineError from '../common/InlineError';
import { Input } from '../common/Input';
import { Select } from '../common/Select';
import Skeleton from '../common/Skeleton';

const POSITION_LABELS = {
  G: 'Kaleci',
  GK: 'Kaleci',
  D: 'Defans',
  DEF: 'Defans',
  M: 'Orta Saha',
  MID: 'Orta Saha',
  F: 'Forvet',
  FWD: 'Forvet',
};

const POSITION_GROUPS = {
  G: 'G',
  GK: 'G',
  D: 'D',
  DEF: 'D',
  M: 'M',
  MID: 'M',
  F: 'F',
  FWD: 'F',
};

const PAGE_SIZE = 25;

function foldText(s) {
  return String(s || '')
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .replace(/ı/g, 'i')
    .replace(/İ/g, 'i')
    .toLowerCase()
    .trim();
}

function ratingTone(value) {
  if (value == null) return 'text-text-tertiary';
  if (value >= 7.5) return 'text-status-success-text font-semibold';
  if (value < 5.5) return 'text-status-error-text font-semibold';
  return 'text-text-primary font-medium';
}

function formatMoneyShort(eurMillions) {
  if (eurMillions == null || Number.isNaN(Number(eurMillions)) || Number(eurMillions) <= 0) return '—';
  const val = Number(eurMillions);
  return val >= 1000 ? `€${(val / 1000).toFixed(2)}B` : `€${val.toFixed(1)}M`;
}

function DiscoverySkeleton() {
  return (
    <Card padding="md" className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Skeleton className="h-9 w-56" />
        <div className="flex gap-2">
          <Skeleton className="h-9 w-32" />
          <Skeleton className="h-9 w-36" />
          <Skeleton className="h-9 w-32" />
        </div>
      </div>
      <div className="space-y-2">
        {Array.from({ length: 8 }).map((_, i) => (
          <Skeleton key={i} className="h-12 w-full" />
        ))}
      </div>
    </Card>
  );
}

export default function PlayerDiscoveryGrid({
  compareData,
  loading,
  error,
  onRetry,
  season,
  onSeasonChange,
  onSelectPlayer,
}) {
  const [query, setQuery] = useState('');
  const [teamFilter, setTeamFilter] = useState('all');
  const [positionFilter, setPositionFilter] = useState('all');
  const [favoritesOnly, setFavoritesOnly] = useState(false);
  const [sortBy, setSortBy] = useState('goals');
  const [sortDir, setSortDir] = useState('desc');
  const [visibleLimit, setVisibleLimit] = useState(PAGE_SIZE);
  const { players: favPlayers } = useFavorites();

  const isGkView = positionFilter === 'G';

  const availableSeasons = useMemo(() => {
    const raw = compareData?.seasons || [];
    if (raw.length === 0) {
      return [
        { value: '2026_27', label: '2026/27' },
        { value: '2025_26', label: '2025/26' },
        { value: '2024_25', label: '2024/25' },
        { value: '2023_24', label: '2023/24' },
        { value: '2022_23', label: '2022/23' },
        { value: '2021_22', label: '2021/22' },
        { value: '2020_21', label: '2020/21' },
        { value: '2019_20', label: '2019/20' },
        { value: 'all', label: 'Tüm sezonlar' },
      ];
    }
    return raw.map((s) => ({
      value: s,
      label: s === 'all' ? 'Tüm sezonlar' : formatSeasonLabel(s, '/'),
    }));
  }, [compareData?.seasons]);

  const activeSeason = useMemo(() => {
    const keys = availableSeasons.map((s) => s.value);
    if (keys.includes(season)) return season;
    return keys[0] || '2026_27';
  }, [availableSeasons, season]);

  const rows = useMemo(() => {
    const profiles = compareData?.profiles || [];
    const averages = compareData?.averages || {};
    const list = [];
    profiles.forEach((profile) => {
      const seasonMap = averages[String(profile.id)] || {};
      const stats = seasonMap[activeSeason];
      if (!stats || !stats.appearances) return;
      const teamIds = stats.teams || [];
      const latestTeamId = teamIds.length > 0 ? teamIds[teamIds.length - 1] : profile.teamId;
      const teamNames = stats.team_names || [];
      const latestTeamName = teamNames.length > 0 ? teamNames[teamNames.length - 1] : profile.teamName;
      list.push({
        id: profile.id,
        name: profile.name,
        photo_url: profile.photo_url,
        shirt: profile.shirt,
        position: profile.position,
        posGroup: POSITION_GROUPS[profile.position] || '',
        posLabel: POSITION_LABELS[profile.position] || profile.position || '—',
        teamId: latestTeamId,
        teamName: latestTeamName || profile.teamName,
        appearances: Number(stats.appearances || 0),
        starts: Number(stats.starts || 0),
        minutes: Number(stats.minutes || 0),
        goals: Number(stats.goals || 0),
        assists: Number(stats.assists || 0),
        goals_plus_assists: Number(stats.goals_plus_assists ?? (Number(stats.goals || 0) + Number(stats.assists || 0))),
        ga_per_90: Number(stats.ga_per_90 || 0),
        expected_goals: stats.expected_goals != null ? Number(stats.expected_goals) : null,
        avg_rating: stats.avg_rating != null ? Number(stats.avg_rating) : null,
        saves: stats.saves != null ? Number(stats.saves) : null,
        save_pct: stats.save_pct != null ? Number(stats.save_pct) : null,
        clean_sheets: stats.clean_sheets != null ? Number(stats.clean_sheets) : 0,
        goals_conceded: stats.goals_conceded != null ? Number(stats.goals_conceded) : null,
        pass_accuracy: stats.pass_accuracy != null ? Number(stats.pass_accuracy) : null,
        market_value_eur: profile.market_value_eur != null ? Number(profile.market_value_eur) : null,
      });
    });
    return list;
  }, [compareData, activeSeason]);

  const hasXg = useMemo(() => !isGkView && rows.some((r) => r.expected_goals != null && r.expected_goals > 0), [rows, isGkView]);

  const teamOptions = useMemo(() => {
    const map = new Map();
    rows.forEach((r) => {
      if (r.teamId && r.teamName && !map.has(String(r.teamId))) {
        map.set(String(r.teamId), r.teamName);
      }
    });
    return [...map.entries()]
      .sort((a, b) => a[1].localeCompare(b[1], 'tr'))
      .map(([id, name]) => ({ value: id, label: name }));
  }, [rows]);

  const columns = useMemo(() => {
    if (isGkView) {
      return [
        { key: 'clean_sheets', label: 'Clean sheet', render: (r) => r.clean_sheets },
        { key: 'saves', label: 'Kurtarış', render: (r) => (r.saves != null ? r.saves : '—') },
        { key: 'save_pct', label: 'Kurt. %', render: (r) => (r.save_pct != null ? `%${r.save_pct.toFixed(1)}` : '—') },
        { key: 'goals_conceded', label: 'Yenen', render: (r) => (r.goals_conceded != null ? r.goals_conceded : '—') },
        { key: 'pass_accuracy', label: 'Pas %', render: (r) => (r.pass_accuracy != null ? `%${r.pass_accuracy.toFixed(1)}` : '—') },
        { key: 'avg_rating', label: 'Reyting', tone: true, render: (r) => (r.avg_rating != null ? r.avg_rating.toFixed(1) : '—') },
        { key: 'appearances', label: 'Maç', render: (r) => r.appearances },
        { key: 'minutes', label: 'Dk', render: (r) => r.minutes.toLocaleString('tr-TR') },
        { key: 'market_value_eur', label: 'Değer', render: (r) => formatMoneyShort(r.market_value_eur) },
      ];
    }
    return [
      { key: 'goals', label: 'Gol', render: (r) => r.goals },
      { key: 'assists', label: 'Asist', render: (r) => r.assists },
      { key: 'goals_plus_assists', label: 'G+A', render: (r) => r.goals_plus_assists },
      { key: 'avg_rating', label: 'Reyting', tone: true, render: (r) => (r.avg_rating != null ? r.avg_rating.toFixed(1) : '—') },
      { key: 'ga_per_90', label: 'G+A/90', render: (r) => r.ga_per_90.toFixed(2) },
      ...(hasXg ? [{ key: 'expected_goals', label: 'xG', render: (r) => (r.expected_goals != null ? r.expected_goals.toFixed(1) : '—') }] : []),
      { key: 'appearances', label: 'Maç', render: (r) => r.appearances },
      { key: 'minutes', label: 'Dk', render: (r) => r.minutes.toLocaleString('tr-TR') },
      { key: 'market_value_eur', label: 'Değer', render: (r) => formatMoneyShort(r.market_value_eur) },
    ];
  }, [isGkView, hasXg]);

  const effectiveSortBy = columns.some((c) => c.key === sortBy)
    ? sortBy
    : (isGkView ? 'clean_sheets' : 'goals');

  const filteredAndSorted = useMemo(() => {
    const q = foldText(query);
    const terms = q.split(/\s+/).filter(Boolean);
    let list = rows;
    if (favoritesOnly) {
      const favSet = new Set(favPlayers);
      list = list.filter((r) => favSet.has(String(r.id)));
    }
    if (teamFilter !== 'all') {
      list = list.filter((r) => String(r.teamId) === String(teamFilter));
    }
    if (positionFilter !== 'all') {
      list = list.filter((r) => r.posGroup === positionFilter);
    }
    if (terms.length > 0) {
      list = list.filter((r) => {
        const hay = foldText(`${r.name} ${r.teamName || ''}`);
        return terms.every((t) => hay.includes(t));
      });
    }
    const mult = sortDir === 'asc' ? 1 : -1;
    return [...list].sort((a, b) => {
      const av = a[effectiveSortBy] ?? -1;
      const bv = b[effectiveSortBy] ?? -1;
      if (av !== bv) return (av - bv) * mult;
      if (isGkView) {
        if ((a.saves ?? -1) !== (b.saves ?? -1)) return (b.saves ?? -1) - (a.saves ?? -1);
      } else if (a.goals_plus_assists !== b.goals_plus_assists) {
        return b.goals_plus_assists - a.goals_plus_assists;
      }
      return b.minutes - a.minutes;
    });
  }, [rows, query, teamFilter, positionFilter, favoritesOnly, favPlayers, effectiveSortBy, sortDir, isGkView]);

  const visibleRows = filteredAndSorted.slice(0, visibleLimit);

  const toggleSort = (key) => {
    if (effectiveSortBy === key) {
      setSortDir((prev) => (prev === 'desc' ? 'asc' : 'desc'));
    } else {
      setSortBy(key);
      setSortDir(key === 'goals_conceded' ? 'asc' : 'desc');
    }
    setVisibleLimit(PAGE_SIZE);
  };

  const handlePositionChange = (nextPos) => {
    setPositionFilter(nextPos);
    if (nextPos === 'G') {
      setSortBy('clean_sheets');
      setSortDir('desc');
    } else if (positionFilter === 'G') {
      setSortBy('goals');
      setSortDir('desc');
    }
    setVisibleLimit(PAGE_SIZE);
  };

  if (loading) return <DiscoverySkeleton />;

  if (error) {
    return (
      <InlineError
        message="Oyuncu istatistik dizini yüklenemedi. Tekrar deneyin."
        onRetry={onRetry}
      />
    );
  }

  return (
    <Card padding="none" className="overflow-hidden">
      <div className="flex flex-col gap-3 border-b border-border-light px-4 py-3 lg:flex-row lg:items-center lg:justify-between sm:px-5">
        <div className="flex flex-wrap items-center gap-3 min-w-0">
          <Input
            type="search"
            value={query}
            onChange={(e) => {
              setQuery(e.target.value);
              setVisibleLimit(PAGE_SIZE);
            }}
            placeholder="Oyuncu veya kulüp ara..."
            aria-label="Oyuncu veya kulüp ara"
            containerClassName="w-full sm:w-64"
            leftIcon={<Search className="h-4 w-4" strokeWidth={1.5} aria-hidden="true" />}
          />
          <span className="text-xs tabular-nums text-text-tertiary">
            {filteredAndSorted.length} oyuncu
          </span>
        </div>

        <div className="grid grid-cols-1 gap-2 sm:flex sm:flex-wrap sm:items-center">
          {favPlayers.length > 0 && (
            <button
              type="button"
              onClick={() => {
                setFavoritesOnly((prev) => !prev);
                setVisibleLimit(PAGE_SIZE);
              }}
              aria-pressed={favoritesOnly}
              className={`inline-flex h-9 cursor-pointer items-center justify-center gap-1.5 rounded border px-3 text-xs font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-border-focus ${
                favoritesOnly
                  ? 'border-accent-teal bg-accent-teal-50 text-accent-teal-800'
                  : 'border-border bg-background-primary text-text-secondary hover:border-card-border-hover hover:text-text-primary'
              }`}
            >
              <Star className={`h-3.5 w-3.5 ${favoritesOnly ? 'fill-current' : ''}`} strokeWidth={1.5} aria-hidden="true" />
              <span>Takip ({favPlayers.length})</span>
            </button>
          )}
          <div className="w-full sm:w-32">
            <Select
              aria-label="Sezon seç"
              value={activeSeason}
              onChange={(e) => {
                onSeasonChange?.(e.target.value);
                setVisibleLimit(PAGE_SIZE);
              }}
              options={availableSeasons}
            />
          </div>
          <div className="w-full sm:w-44">
            <Select
              aria-label="Kulüp filtresi"
              value={teamFilter}
              onChange={(e) => {
                setTeamFilter(e.target.value);
                setVisibleLimit(PAGE_SIZE);
              }}
              options={[{ value: 'all', label: 'Tüm kulüpler' }, ...teamOptions]}
            />
          </div>
          <div className="w-full sm:w-36">
            <Select
              aria-label="Mevki filtresi"
              value={positionFilter}
              onChange={(e) => handlePositionChange(e.target.value)}
              options={[
                { value: 'all', label: 'Tüm mevkiler' },
                { value: 'F', label: 'Forvet' },
                { value: 'M', label: 'Orta Saha' },
                { value: 'D', label: 'Defans' },
                { value: 'G', label: 'Kaleci' },
              ]}
            />
          </div>
        </div>
      </div>

      {filteredAndSorted.length === 0 ? (
        <EmptyState
          bordered={false}
          icon={SearchX}
          title="Oyuncu bulunamadı"
          description="Seçili sezon ve filtrelere göre süre almış oyuncu bulunamadı."
          action={
            (query || teamFilter !== 'all' || positionFilter !== 'all') && (
              <Button
                variant="secondary"
                size="sm"
                onClick={() => {
                  setQuery('');
                  setTeamFilter('all');
                  setPositionFilter('all');
                }}
              >
                Filtreleri sıfırla
              </Button>
            )
          }
        />
      ) : (
        <>
          <div className="overflow-x-auto">
            <table className="w-full border-collapse text-left text-sm">
              <thead>
                <tr className="border-b border-border-light bg-background-secondary text-xs text-text-tertiary">
                  <th scope="col" className="w-10 py-2.5 pl-4 pr-2 font-medium">#</th>
                  <th scope="col" className="py-2.5 px-3 font-medium">Oyuncu</th>
                  {columns.map((col) => {
                    const active = effectiveSortBy === col.key;
                    const Icon = !active ? ArrowUpDown : sortDir === 'asc' ? ArrowUp : ArrowDown;
                    return (
                      <th key={col.key} scope="col" className="py-2.5 px-3 text-right font-medium whitespace-nowrap">
                        <button
                          type="button"
                          onClick={() => toggleSort(col.key)}
                          className={`inline-flex cursor-pointer items-center justify-end gap-1 transition-colors hover:text-text-primary ${
                            active ? 'font-semibold text-text-primary' : 'text-text-tertiary'
                          }`}
                        >
                          <span>{col.label}</span>
                          <Icon className="h-3 w-3 shrink-0" strokeWidth={1.75} aria-hidden="true" />
                        </button>
                      </th>
                    );
                  })}
                </tr>
              </thead>
              <tbody className="divide-y divide-border-light">
                {visibleRows.map((row, index) => {
                  const club = row.teamId ? getTeam(row.teamId, row.teamName) : null;
                  return (
                    <tr
                      key={row.id}
                      onClick={() => onSelectPlayer(row.id)}
                      onKeyDown={(e) => {
                        if (e.key === 'Enter' || e.key === ' ') {
                          e.preventDefault();
                          onSelectPlayer(row.id);
                        }
                      }}
                      tabIndex={0}
                      className="cursor-pointer transition-colors hover:bg-background-tertiary focus-visible:outline-none focus-visible:bg-background-tertiary"
                    >
                      <td className="py-2.5 pl-4 pr-2 text-xs tabular-nums text-text-tertiary">
                        {index + 1}
                      </td>
                      <td className="min-w-52 py-2.5 px-3">
                        <div className="flex items-center gap-2.5">
                          <PlayerAvatar player={row} size="sm" shape="circle" className="h-8 w-8 shrink-0" />
                          <div className="min-w-0">
                            <p className="max-w-48 truncate font-medium text-text-primary">{row.name}</p>
                            <div className="flex items-center gap-1.5 truncate text-xs text-text-secondary">
                              {club?.badge && (
                                <img
                                  src={club.badge}
                                  alt=""
                                  className="h-3.5 w-3.5 shrink-0 object-contain"
                                  onError={handleTeamBadgeError}
                                />
                              )}
                              <span className="truncate">{club?.short || row.teamName}</span>
                              <span aria-hidden="true">·</span>
                              <span className="text-text-tertiary">{row.posLabel}</span>
                            </div>
                          </div>
                        </div>
                      </td>
                      {columns.map((col) => {
                        const active = effectiveSortBy === col.key;
                        const tone = col.tone
                          ? ratingTone(row.avg_rating)
                          : active
                            ? 'font-semibold text-text-primary'
                            : 'text-text-secondary';
                        return (
                          <td key={col.key} className={`py-2.5 px-3 text-right tabular-nums whitespace-nowrap ${tone}`}>
                            {col.render(row)}
                          </td>
                        );
                      })}
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>

          {visibleRows.length < filteredAndSorted.length && (
            <div className="flex items-center justify-between border-t border-border-light bg-background-secondary px-4 py-3 text-xs text-text-secondary">
              <span className="tabular-nums">
                {visibleRows.length} / {filteredAndSorted.length} oyuncu gösteriliyor
              </span>
              <Button
                variant="secondary"
                size="sm"
                onClick={() => setVisibleLimit((prev) => prev + PAGE_SIZE)}
              >
                Daha fazla göster
              </Button>
            </div>
          )}
        </>
      )}
    </Card>
  );
}
