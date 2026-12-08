import React, { useMemo, useState } from 'react';
import { ArrowDown, ArrowUp, Star } from 'lucide-react';
import { Card } from '../common/Card';
import Skeleton from '../common/Skeleton';
import { SegmentedControl } from '../common/Tabs';
import TeamForm from '../TeamForm';
import { useFavorites } from '../../utils/favorites';
import { handleTeamBadgeError } from '../../utils/imageFallbacks';
import { useCompetition } from '../../context/competitionState';

// Zone ids come from the API (src/api/routes/fixtures.py); the row colour follows the team's overall zone.
const ZONE_BAR = {
  direct_r16: 'bg-status-success',
  champions_league: 'bg-status-info',
  champions_league_qualifying: 'bg-status-info-border',
  playoff: 'bg-status-info',
  europa_league: 'bg-status-warning',
  conference_league: 'bg-status-success',
  relegation_playoff: 'bg-status-error-border',
  relegation: 'bg-status-error',
  eliminated: 'bg-text-muted',
};

// Group stage: green stripe for the teams going through, yellow for the Europa League route; no stripe when out.
const GROUP_ZONE_BAR = {
  direct_r16: 'bg-status-success',
  playoff: 'bg-status-warning',
};

const LEGENDS = {
  league: [
    { dot: 'bg-status-success', label: 'Son 16 turu, doğrudan (1-8)' },
    { dot: 'bg-status-info', label: 'Play-off turu (9-24)' },
    { dot: 'bg-text-muted', label: 'Elendi (25-36)' },
  ],
  groups_champions_league: [
    { dot: 'bg-status-success', label: 'Üst tur: Son 16 (1-2)' },
    { dot: 'bg-status-warning', label: 'Avrupa Ligi play-off (3)' },
  ],
  groups_europa_league: [
    { dot: 'bg-status-success', label: 'Üst tur: Son 16 (1)' },
    { dot: 'bg-status-warning', label: 'Play-off turu (2)' },
  ],
};

// A national league's legend comes from its own zones (config/competitions.yaml via the API), in rank order.
function leagueLegend(rows) {
  const byZone = new Map();
  for (const row of rows) {
    if (!row.zone || row.zone === 'none' || !ZONE_BAR[row.zone] || !Number.isFinite(row.rank)) continue;
    const seen = byZone.get(row.zone);
    byZone.set(row.zone, seen
      ? { ...seen, from: Math.min(seen.from, row.rank), to: Math.max(seen.to, row.rank) }
      : { label: row.zone_label || row.zone, from: row.rank, to: row.rank, dot: ZONE_BAR[row.zone] });
  }
  return [...byZone.values()]
    .sort((a, b) => a.from - b.from)
    .map(z => ({ dot: z.dot, label: `${z.label} (${z.from === z.to ? z.from : `${z.from}-${z.to}`})` }));
}

function formScore(form) {
  if (!Array.isArray(form) || form.length === 0) return -1;
  return form.reduce((sum, r) => sum + (r === 'W' ? 3 : r === 'D' ? 1 : 0), 0);
}

const SORTABLE_COLS = [
  { key: 'played', label: 'O', title: 'Oynanan maç', width: 'w-10', responsive: '' },
  { key: 'won', label: 'G', title: 'Galibiyet', width: 'w-10', responsive: '' },
  { key: 'drawn', label: 'B', title: 'Beraberlik', width: 'w-10', responsive: '' },
  { key: 'lost', label: 'M', title: 'Mağlubiyet', width: 'w-10', responsive: '' },
  { key: 'gf', label: 'AG', title: 'Atılan gol', width: 'w-10', responsive: 'hidden md:table-cell' },
  { key: 'ga', label: 'YG', title: 'Yenilen gol', width: 'w-10', responsive: 'hidden md:table-cell' },
  { key: 'gd', label: 'AV', title: 'Averaj', width: 'w-12', responsive: '' },
  { key: 'points', label: 'P', title: 'Puan', width: 'w-14', responsive: '', bold: true },
];

function StandingsTable({ rows, standingsType, showZones, grouped = false, onSelectTeam }) {
  const [sortKey, setSortKey] = useState('points');
  const [sortDir, setSortDir] = useState('desc');
  const { isFavoriteTeam } = useFavorites();

  const toggleSort = (key) => {
    if (sortKey === key) {
      setSortDir((prev) => (prev === 'desc' ? 'asc' : 'desc'));
    } else {
      setSortKey(key);
      setSortDir(key === 'ga' || key === 'lost' ? 'asc' : 'desc');
    }
  };

  const sortedRows = useMemo(() => {
    const indexed = rows.map((team, idx) => ({
      team,
      naturalRank: idx + 1,
      stats: standingsType === 'all' ? team : (team[standingsType] || team),
    }));
    if (sortKey === 'points' && sortDir === 'desc') return indexed;
    const mult = sortDir === 'asc' ? 1 : -1;
    return [...indexed].sort((a, b) => {
      const av = sortKey === 'form' ? formScore(a.team.form) : Number(a.stats?.[sortKey] ?? 0);
      const bv = sortKey === 'form' ? formScore(b.team.form) : Number(b.stats?.[sortKey] ?? 0);
      if (av !== bv) return (av - bv) * mult;
      return a.naturalRank - b.naturalRank;
    });
  }, [rows, standingsType, sortKey, sortDir]);

  const isDefaultSort = sortKey === 'points' && sortDir === 'desc';

  return (
    <div className="overflow-x-auto">
      <table className="w-full text-xs text-left border-collapse">
        <thead>
          <tr className="border-b border-border-light bg-background-secondary text-xs font-medium text-text-tertiary">
            <th className="py-2.5 px-3 text-center w-10">#</th>
            <th className="py-2.5 px-3">Takım</th>
            {SORTABLE_COLS.map((col) => {
              const active = sortKey === col.key;
              return (
                <th
                  key={col.key}
                  aria-sort={active ? (sortDir === 'asc' ? 'ascending' : 'descending') : 'none'}
                  className={`py-2.5 px-2 text-center ${col.width} ${col.responsive} ${col.bold ? 'font-semibold text-text-primary' : ''}`}
                  title={col.title}
                >
                  <button
                    type="button"
                    onClick={() => toggleSort(col.key)}
                    className={`inline-flex cursor-pointer items-center justify-center gap-0.5 rounded-sm transition-colors hover:text-text-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-border-focus ${
                      active ? 'font-semibold text-accent-teal' : ''
                    }`}
                  >
                    <span>{col.label}</span>
                    {active && (sortDir === 'desc'
                      ? <ArrowDown className="h-3 w-3" strokeWidth={1.75} aria-hidden="true" />
                      : <ArrowUp className="h-3 w-3" strokeWidth={1.75} aria-hidden="true" />
                    )}
                  </button>
                </th>
              );
            })}
            <th
              aria-sort={sortKey === 'form' ? (sortDir === 'asc' ? 'ascending' : 'descending') : 'none'}
              className="py-2.5 px-3 text-center w-36 hidden sm:table-cell"
              title="Son 5 Maç"
            >
              <button
                type="button"
                onClick={() => toggleSort('form')}
                className={`inline-flex cursor-pointer items-center justify-center gap-0.5 rounded-sm transition-colors hover:text-text-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-border-focus ${
                  sortKey === 'form' ? 'font-semibold text-accent-teal' : ''
                }`}
              >
                <span>Form</span>
                {sortKey === 'form' && (sortDir === 'desc'
                  ? <ArrowDown className="h-3 w-3" strokeWidth={1.75} aria-hidden="true" />
                  : <ArrowUp className="h-3 w-3" strokeWidth={1.75} aria-hidden="true" />
                )}
              </button>
            </th>
          </tr>
        </thead>
        <tbody className="divide-y divide-border-light tabular-nums">
          {sortedRows.map(({ team: t, naturalRank, stats }) => {
            const rank = naturalRank;
            const zoneBar = showZones && isDefaultSort ? (grouped ? GROUP_ZONE_BAR[t.zone] : ZONE_BAR[t.zone]) : null;
            const gdFormatted = stats.gd > 0 ? `+${stats.gd}` : `${stats.gd}`;
            const fav = isFavoriteTeam(t.id);

            return (
              <tr key={t.id} title={showZones ? t.zone_label || undefined : undefined} className="hover:bg-background-tertiary transition-colors">
                <td className="relative py-2.5 px-3 text-center font-medium text-text-secondary">
                  {zoneBar && <span aria-hidden="true" className={`absolute inset-y-0 left-0 ${grouped ? 'w-1' : 'w-0.5'}  ${zoneBar}`} />}
                  <span className={rank === 1 ? 'font-semibold text-text-primary' : 'text-text-tertiary'}>{rank}</span>
                </td>

                <td className="py-2.5 px-3">
                  <div className="flex items-center gap-2.5">
                    <img src={t.badge} alt={t.name} className="w-5 h-5 object-contain shrink-0" onError={handleTeamBadgeError} />
                    <button
                      type="button"
                      onClick={() => onSelectTeam?.(t.id)}
                      className="truncate rounded-sm text-left font-medium text-text-primary transition-colors hover:text-text-link hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-border-focus"
                      aria-label={`${t.name} takım profiline git`}
                    >
                      {t.name}
                    </button>
                    {fav && <Star className="h-3 w-3 shrink-0 fill-current text-accent-teal" strokeWidth={1.5} aria-label="Takipte" />}
                    {t.abbr && <span className="text-xs tabular-nums font-medium text-text-muted hidden lg:inline">{t.abbr}</span>}
                  </div>
                </td>

                <td className="py-2.5 px-2 text-center font-medium text-text-primary">{stats.played}</td>
                <td className="py-2.5 px-2 text-center text-text-secondary">{stats.won}</td>
                <td className="py-2.5 px-2 text-center text-text-secondary">{stats.drawn}</td>
                <td className="py-2.5 px-2 text-center text-text-secondary">{stats.lost}</td>
                <td className="py-2.5 px-2 text-center text-text-muted hidden md:table-cell">{stats.gf}</td>
                <td className="py-2.5 px-2 text-center text-text-muted hidden md:table-cell">{stats.ga}</td>
                <td className={`py-2.5 px-2 text-center font-medium ${
                  stats.gd > 0 ? 'text-status-success-text' : stats.gd < 0 ? 'text-status-error-text' : 'text-text-secondary'
                }`}>
                  {gdFormatted}
                </td>
                <td className="py-2.5 px-3 text-center">
                  <span className="font-semibold text-text-primary">{stats.points}</span>
                </td>
                <td className="py-2.5 px-3 text-center hidden sm:table-cell">
                  <TeamForm results={t.form || []} className="justify-center" />
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

// One group's table, shown under the fixtures once a group is picked.
export function GroupStandingsPanel({ group, rows, loading, onSelectTeam }) {
  const { competitionKey } = useCompetition();
  const legend = LEGENDS[`groups_${competitionKey}`] || [];
  return (
    <Card as="section" aria-label={`Grup ${group} puan durumu`} className="space-y-3">
      <h2 className="text-lg font-semibold text-text-primary">Grup {group} puan durumu</h2>
      {loading ? (
        <div className="space-y-2" aria-busy="true">
          {Array.from({ length: 4 }, (_, i) => <Skeleton key={i} className="h-9 w-full" />)}
        </div>
      ) : rows.length === 0 ? (
        <p className="py-6 text-center text-sm text-text-tertiary">Bu grup için puan durumu verisi bulunamadı.</p>
      ) : (
        <StandingsTable rows={rows} standingsType="all" showZones grouped onSelectTeam={onSelectTeam} />
      )}
      <div className="flex flex-wrap items-center gap-4 border-t border-border-light pt-3 text-sm text-text-tertiary">
        {legend.map(item => (
          <div key={item.label} className="flex items-center gap-1.5">
            <span className={`h-1.5 w-1.5 rounded-full ${item.dot}`} aria-hidden="true" />
            <span>{item.label}</span>
          </div>
        ))}
      </div>
    </Card>
  );
}

export default function FixturesStandingsView({ displayedStandings, groups = [], standingsType, setStandingsType, loadingStandings, onSelectTeam }) {
  const { competitionKey, activeCompetition, isCup } = useCompetition();
  const isGrouped = groups.length > 0;
  const legend = isGrouped ? LEGENDS[`groups_${competitionKey}`] : isCup ? LEGENDS.league : leagueLegend(displayedStandings);
  const subtitle = isGrouped
    ? `Grup Aşaması (${groups.length} grup)`
    : isCup ? 'Lig Aşaması (36 Takım Sıralaması)' : 'Sezon Sıralaması';
  const sections = isGrouped
    ? groups.map(name => ({ title: `Grup ${name}`, rows: displayedStandings.filter(team => team.group === name) }))
    : [{ title: null, rows: displayedStandings }];

  return (
    <Card className="space-y-4">
      <div className="flex flex-col items-start justify-between gap-3 sm:flex-row sm:items-center">
        <div>
          <h2 className="text-lg font-semibold text-text-primary">{activeCompetition?.name || 'Lig'} puan durumu</h2>
          <p className="text-sm text-text-tertiary">{subtitle}</p>
        </div>
        <SegmentedControl
          ariaLabel="Puan durumu kapsamı"
          value={standingsType}
          onChange={setStandingsType}
          items={[{ id: 'all', label: 'Genel' }, { id: 'home', label: 'İç saha' }, { id: 'away', label: 'Deplasman' }]}
        />
      </div>

      {loadingStandings ? (
        <div className="space-y-2" aria-busy="true">
          {Array.from({ length: 8 }, (_, i) => <Skeleton key={i} className="h-9 w-full" />)}
        </div>
      ) : displayedStandings.length === 0 ? (
        <p className="py-12 text-center text-sm text-text-tertiary">Puan durumu verisi bulunamadı.</p>
      ) : (
        <div className={isGrouped ? 'grid grid-cols-1 xl:grid-cols-2 gap-5' : ''}>
          {sections.map(section => (
            <section key={section.title || 'table'} aria-label={section.title || undefined} className="space-y-2">
              {section.title && <h3 className="px-1 text-sm font-semibold text-text-primary">{section.title}</h3>}
              <StandingsTable rows={section.rows} standingsType={standingsType} showZones={standingsType === 'all'} grouped={isGrouped} onSelectTeam={onSelectTeam} />
            </section>
          ))}
        </div>
      )}

      <div className="flex flex-wrap items-center justify-between gap-3 border-t border-border-light pt-3 text-sm text-text-tertiary">
        <div className="flex flex-wrap items-center gap-4">
          {legend.map(item => (
            <div key={item.label} className="flex items-center gap-1.5">
              <span className={`h-1.5 w-1.5 rounded-full ${item.dot}`} aria-hidden="true" />
              <span>{item.label}</span>
            </div>
          ))}
        </div>
        <p className="text-xs text-text-tertiary">
          O: oynanan · G: galibiyet · B: beraberlik · M: mağlubiyet · AV: averaj · P: puan
        </p>
      </div>
    </Card>
  );
}
