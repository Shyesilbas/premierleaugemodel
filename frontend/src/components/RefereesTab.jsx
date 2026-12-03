import React, { useEffect, useMemo, useState } from 'react';
import { ArrowDown, ArrowUp, ChevronRight, Scale, Search, X } from 'lucide-react';
import { useCompetition } from '../context/competitionState';
import { seasonsFor } from '../data/seasons';
import { getTeam } from '../data/teams';
import { getRefereeDetails, getReferees } from '../services/refereeService';
import { formatSeasonLabel } from '../utils/dateFormatters';
import { handleTeamBadgeError } from '../utils/imageFallbacks';
import { Card } from './common/Card';
import EmptyState from './common/EmptyState';
import InlineError from './common/InlineError';
import { Input } from './common/Input';
import ModalDialog from './common/ModalDialog';
import { Select } from './common/Select';
import Skeleton from './common/Skeleton';
import CompetitionBadge from './team-profile/CompetitionBadge';
import { COMPETITIONS } from './team-profile/teamProfileUtils';

const SORT_COLUMNS = [
  { key: 'matches', label: 'Maç', align: 'right' },
  { key: 'cards', label: 'Kart / maç', align: 'right' },
  { key: 'fouls', label: 'Faul / maç', align: 'right' },
  { key: 'reds', label: 'Kırmızı', align: 'right' },
  { key: 'over', label: '4+ kart oranı', align: 'left' },
];

function getInitials(name) {
  return String(name || '?')
    .trim()
    .split(/\s+/)
    .filter(Boolean)
    .map((part) => part[0])
    .join('')
    .slice(0, 2)
    .toUpperCase();
}

function renderStrictnessBadge(label) {
  if (label === 'Yüksek Kart Eğilimi') {
    return (
      <span className="inline-flex items-center gap-1.5 text-xs font-medium text-status-error-text">
        <span className="h-1.5 w-1.5 rounded-full bg-status-error" aria-hidden="true" />
        Yüksek kart eğilimi
      </span>
    );
  }
  if (label === 'Akıcı Oyun / Az Kart') {
    return (
      <span className="inline-flex items-center gap-1.5 text-xs font-medium text-status-success-text">
        <span className="h-1.5 w-1.5 rounded-full bg-status-success" aria-hidden="true" />
        Akıcı oyun / az kart
      </span>
    );
  }
  return (
    <span className="inline-flex items-center gap-1.5 text-xs font-medium text-status-warning-text">
      <span className="h-1.5 w-1.5 rounded-full bg-status-warning" aria-hidden="true" />
      Dengeli yönetim
    </span>
  );
}

export default function RefereesTab({ selectedSeason, onSelectMatch }) {
  const { competitionKey, activeCompetition } = useCompetition();
  const [seasonOverride, setSeasonOverride] = useState({ prop: selectedSeason, value: selectedSeason });
  const [refereesResult, setRefereesResult] = useState({ key: '', items: [], error: false });
  const [reloadSeq, setReloadSeq] = useState(0);
  const [search, setSearch] = useState('');
  const [sortBy, setSortBy] = useState('matches');
  const [sortDir, setSortDir] = useState('desc');
  const [refSelection, setRefSelection] = useState({ competition: competitionKey, name: null });
  const [detailResult, setDetailResult] = useState({ key: '', data: null, error: false });
  const [detailSeq, setDetailSeq] = useState(0);

  const availableSeasons = seasonsFor(competitionKey);
  const rawSeason = seasonOverride.prop === selectedSeason
    ? (seasonOverride.value || '2026_27')
    : (selectedSeason || '2026_27');
  const activeSeason = availableSeasons.includes(rawSeason) ? rawSeason : (availableSeasons[0] || '2026_27');
  const selectedReferee = refSelection.competition === competitionKey ? refSelection.name : null;

  const listKey = `${activeSeason}:${competitionKey}:${reloadSeq}`;
  const loading = refereesResult.key !== listKey;
  const listError = refereesResult.key === listKey && refereesResult.error;
  const referees = useMemo(
    () => (refereesResult.key === listKey && !refereesResult.error ? refereesResult.items : []),
    [refereesResult, listKey],
  );

  useEffect(() => {
    let cancelled = false;
    getReferees(activeSeason, competitionKey)
      .then((data) => {
        if (!cancelled) setRefereesResult({ key: listKey, items: data?.referees || [], error: false });
      })
      .catch((err) => {
        console.error('Error fetching referees:', err);
        if (!cancelled) setRefereesResult({ key: listKey, items: [], error: true });
      });
    return () => { cancelled = true; };
  }, [activeSeason, competitionKey, listKey]);

  const detailKey = selectedReferee ? `${selectedReferee}:${activeSeason}:${competitionKey}:${detailSeq}` : '';
  const loadingDetail = Boolean(selectedReferee && detailResult.key !== detailKey);
  const detailError = Boolean(selectedReferee && detailResult.key === detailKey && detailResult.error);
  const refereeDetail = detailResult.key === detailKey && !detailResult.error ? detailResult.data : null;

  useEffect(() => {
    if (!selectedReferee) return undefined;
    let cancelled = false;
    getRefereeDetails(selectedReferee, activeSeason, competitionKey)
      .then((data) => {
        if (!cancelled) setDetailResult({ key: detailKey, data, error: false });
      })
      .catch((err) => {
        console.error('Error fetching referee detail:', err);
        if (!cancelled) setDetailResult({ key: detailKey, data: null, error: true });
      });
    return () => { cancelled = true; };
  }, [selectedReferee, activeSeason, competitionKey, detailKey]);

  const closeRefereeModal = () => setRefSelection({ competition: competitionKey, name: null });
  const handleOpenDetail = (refName) => {
    if (!refName) return;
    setRefSelection({ competition: competitionKey, name: refName });
  };

  const handleSort = (colKey) => {
    if (sortBy === colKey) {
      setSortDir((prev) => (prev === 'desc' ? 'asc' : 'desc'));
    } else {
      setSortBy(colKey);
      setSortDir('desc');
    }
  };

  const filteredReferees = useMemo(() => {
    if (!search.trim()) return referees;
    const q = search.toLowerCase().trim();
    return referees.filter((r) => (r.referee_name || '').toLowerCase().includes(q));
  }, [referees, search]);

  const sortedReferees = useMemo(() => {
    const valOf = (r) => {
      if (sortBy === 'cards') return Number(r.avg_cards) || 0;
      if (sortBy === 'fouls') return Number(r.avg_fouls) || 0;
      if (sortBy === 'reds') return Number(r.total_red_cards) || 0;
      if (sortBy === 'over') return Number(r.over_3_5_pct) || 0;
      return Number(r.matches_count) || 0;
    };
    return [...filteredReferees].sort((a, b) => {
      const diff = valOf(b) - valOf(a);
      return sortDir === 'desc' ? diff : -diff;
    });
  }, [filteredReferees, sortBy, sortDir]);

  const summaryStats = useMemo(() => {
    if (!referees.length) return null;
    const totalMatches = referees.reduce((acc, r) => acc + (r.matches_count || 0), 0);
    const totalCards = referees.reduce((acc, r) => acc + (r.total_cards || 0), 0);
    const totalFouls = referees.reduce((acc, r) => acc + (r.total_fouls || 0), 0);
    const avgCards = totalMatches > 0 ? (totalCards / totalMatches).toFixed(2) : '-';
    const avgFouls = totalMatches > 0 ? (totalFouls / totalMatches).toFixed(1) : '-';
    const topStrict = [...referees].sort((a, b) => (b.avg_cards || 0) - (a.avg_cards || 0))[0];

    return { count: referees.length, totalMatches, avgCards, avgFouls, topStrict };
  }, [referees]);

  const seasonOptions = availableSeasons.map((s) => ({
    value: s,
    label: s === 'all' ? 'Tüm sezonlar (kariyer)' : `${formatSeasonLabel(s, '/')} sezonu`,
  }));

  const openMatchAndClose = (detailMatch) => {
    closeRefereeModal();
    onSelectMatch?.(detailMatch);
  };

  return (
    <div className="space-y-5">
      <h1 className="visually-hidden">Hakem profilleri</h1>

      {/* Global Summary Metrics */}
      {summaryStats && (
        <Card padding="none" className="grid grid-cols-2 divide-y divide-border-light sm:divide-y-0 sm:divide-x lg:grid-cols-4">
          <div className="px-4 py-3.5 sm:px-5">
            <span className="block text-xs text-text-tertiary">Listelenen hakem</span>
            <span className="mt-1 block text-xl font-semibold tabular-nums text-text-primary">{summaryStats.count}</span>
          </div>
          <div className="px-4 py-3.5 sm:px-5">
            <span className="block text-xs text-text-tertiary">Lig kart ortalaması</span>
            <span className="mt-1 block text-xl font-semibold tabular-nums text-text-primary">
              {summaryStats.avgCards}
              <span className="ml-1 text-xs font-normal text-text-tertiary">/ maç</span>
            </span>
          </div>
          <div className="px-4 py-3.5 sm:px-5">
            <span className="block text-xs text-text-tertiary">Lig faul ortalaması</span>
            <span className="mt-1 block text-xl font-semibold tabular-nums text-text-primary">
              {summaryStats.avgFouls}
              <span className="ml-1 text-xs font-normal text-text-tertiary">/ maç</span>
            </span>
          </div>
          {summaryStats.topStrict?.referee_name ? (
            <button
              type="button"
              onClick={() => handleOpenDetail(summaryStats.topStrict.referee_name)}
              className="group min-w-0 cursor-pointer px-4 py-3.5 text-left transition-colors hover:bg-background-tertiary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-border-focus sm:px-5"
              title={`${summaryStats.topStrict.referee_name} detayını aç`}
            >
              <span className="flex items-center justify-between gap-2 text-xs text-text-tertiary">
                <span>En yüksek kart ort.</span>
                <ChevronRight className="h-3.5 w-3.5 text-text-muted transition-colors group-hover:text-accent-teal" strokeWidth={1.5} aria-hidden="true" />
              </span>
              <span className="mt-1 block truncate text-base font-semibold text-text-primary transition-colors group-hover:text-accent-teal">
                {summaryStats.topStrict.referee_name}
              </span>
              <span className="block text-xs tabular-nums text-text-tertiary">
                {summaryStats.topStrict.avg_cards} kart / maç
              </span>
            </button>
          ) : (
            <div className="min-w-0 px-4 py-3.5 sm:px-5">
              <span className="block text-xs text-text-tertiary">En yüksek kart ort.</span>
              <span className="mt-1 block text-base font-semibold text-text-tertiary">-</span>
            </div>
          )}
        </Card>
      )}

      <Card as="section" padding="none" aria-labelledby="referee-list-title">
        <div className="flex flex-col gap-3 border-b border-border-light px-4 py-3 sm:flex-row sm:items-center sm:justify-between sm:px-5">
          <div>
            <h2 id="referee-list-title" className="text-sm font-semibold text-text-primary">Hakem listesi</h2>
            <p className="text-xs tabular-nums text-text-tertiary">
              {loading
                ? 'Hakem verileri yükleniyor'
                : `${sortedReferees.length} hakem · ${activeSeason === 'all' ? 'Kariyer istatistikleri' : `${formatSeasonLabel(activeSeason, '/')} sezonu`}`}
            </p>
          </div>
          <div className="flex flex-col gap-2 sm:flex-row sm:items-center">
            <Input
              type="search"
              aria-label="Hakem ara"
              placeholder="Hakem ara"
              containerClassName="sm:w-56"
              leftIcon={<Search className="h-4 w-4" strokeWidth={1.5} aria-hidden="true" />}
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
            <Select
              id="referee-season-select"
              aria-label="Sezon"
              containerClassName="sm:w-48"
              value={activeSeason}
              onChange={(e) => setSeasonOverride({ prop: selectedSeason, value: e.target.value })}
              options={seasonOptions}
            />
          </div>
        </div>

        {loading ? (
          <div className="space-y-2 p-4" role="status" aria-label="Hakem verileri yükleniyor">
            {Array.from({ length: 6 }).map((_, i) => <Skeleton key={i} className="h-10 w-full" />)}
          </div>
        ) : listError ? (
          <div className="p-4">
            <InlineError
              title="Hakem verileri yüklenemedi"
              message="Sunucudan hakem istatistikleri alınamadı."
              onRetry={() => setReloadSeq((s) => s + 1)}
            />
          </div>
        ) : sortedReferees.length === 0 ? (
          <EmptyState
            bordered={false}
            icon={Scale}
            title="Hakem bulunamadı"
            description="Arama terimini değiştirip tekrar deneyin."
          />
        ) : (
          <>
            <div className="hidden overflow-x-auto md:block">
              <table className="w-full min-w-max border-collapse text-left text-xs">
                <thead>
                  <tr className="border-b border-border-light bg-background-secondary text-xs text-text-tertiary">
                    <th scope="col" className="px-5 py-2.5 font-medium">Hakem</th>
                    {SORT_COLUMNS.map((col) => {
                      const active = sortBy === col.key;
                      const Arrow = sortDir === 'asc' ? ArrowUp : ArrowDown;
                      return (
                        <th
                          key={col.key}
                          scope="col"
                          aria-sort={active ? (sortDir === 'asc' ? 'ascending' : 'descending') : 'none'}
                          className={`px-4 py-2 font-medium ${col.align === 'right' ? 'text-right' : 'text-left'}`}
                        >
                          <button
                            type="button"
                            onClick={() => handleSort(col.key)}
                            className={`inline-flex cursor-pointer items-center gap-1 transition-colors hover:text-text-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-border-focus ${active ? 'text-text-primary' : ''}`}
                          >
                            <span>{col.label}</span>
                            {active && <Arrow className="h-3.5 w-3.5" strokeWidth={1.5} aria-hidden="true" />}
                          </button>
                        </th>
                      );
                    })}
                    <th scope="col" className="w-10 px-4 py-2.5" />
                  </tr>
                </thead>
                <tbody className="divide-y divide-border-light bg-background-primary">
                  {sortedReferees.map((ref) => {
                    const initials = getInitials(ref.referee_name);
                    const overRate = Math.min(100, Number(ref.over_3_5_pct) || 0);
                    return (
                      <tr
                        key={ref.id || ref.referee_name}
                        tabIndex={0}
                        onClick={() => handleOpenDetail(ref.referee_name)}
                        onKeyDown={(e) => {
                          if (e.key === 'Enter' || e.key === ' ') {
                            e.preventDefault();
                            handleOpenDetail(ref.referee_name);
                          }
                        }}
                        className="group cursor-pointer transition-colors hover:bg-background-tertiary focus-visible:outline-none focus-visible:bg-background-tertiary"
                      >
                        <td className="px-5 py-3">
                          <div className="flex items-center gap-3">
                            <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full border border-border bg-background-tertiary text-xs font-semibold text-text-primary">
                              {initials}
                            </span>
                            <div className="min-w-0">
                              <span className="block truncate text-sm font-medium text-text-primary transition-colors group-hover:text-accent-teal">
                                {ref.referee_name}
                              </span>
                              <div className="mt-0.5">
                                {ref.is_career_fallback
                                  ? <span className="text-xs text-text-muted">Bu sezon atama yok</span>
                                  : renderStrictnessBadge(ref.strictness_label)}
                              </div>
                            </div>
                          </div>
                        </td>
                        <td className="px-4 py-3 text-right text-xs font-medium tabular-nums text-text-primary">{ref.matches_count ?? 0}</td>
                        <td className="px-4 py-3 text-right text-xs font-semibold tabular-nums text-text-primary">{ref.avg_cards ?? '-'}</td>
                        <td className="px-4 py-3 text-right text-xs tabular-nums text-text-secondary">{ref.avg_fouls ?? '-'}</td>
                        <td className={`px-4 py-3 text-right text-xs tabular-nums ${ref.total_red_cards > 0 ? 'font-medium text-status-error-text' : 'text-text-tertiary'}`}>
                          {ref.total_red_cards || 0}
                        </td>
                        <td className="px-4 py-3">
                          <div className="flex w-36 items-center gap-2">
                            <div className="h-1.5 flex-1 overflow-hidden rounded-full bg-background-tertiary">
                              <div className="h-full rounded-full bg-accent-teal" style={{ width: `${overRate}%` }} />
                            </div>
                            <span className="w-8 text-right text-xs tabular-nums text-text-secondary">%{overRate}</span>
                          </div>
                        </td>
                        <td className="px-4 py-3 text-right">
                          <ChevronRight className="inline-block h-4 w-4 text-text-muted transition-transform group-hover:translate-x-0.5 group-hover:text-text-secondary" strokeWidth={1.5} aria-hidden="true" />
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>

            <div className="divide-y divide-border-light md:hidden">
              {sortedReferees.map((ref) => {
                const initials = getInitials(ref.referee_name);
                const overRate = Math.min(100, Number(ref.over_3_5_pct) || 0);
                return (
                  <button
                    key={ref.id || ref.referee_name}
                    type="button"
                    onClick={() => handleOpenDetail(ref.referee_name)}
                    className="block w-full cursor-pointer space-y-3 p-4 text-left transition-colors hover:bg-background-tertiary focus-visible:outline-none focus-visible:bg-background-tertiary"
                  >
                    <div className="flex items-center justify-between gap-3">
                      <div className="flex min-w-0 items-center gap-3">
                        <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full border border-border bg-background-tertiary text-xs font-semibold text-text-primary">
                          {initials}
                        </span>
                        <div className="min-w-0">
                          <h3 className="truncate text-sm font-medium text-text-primary">{ref.referee_name}</h3>
                          <div className="mt-0.5">
                            {ref.is_career_fallback
                              ? <span className="text-xs text-text-muted">Bu sezon atama yok</span>
                              : renderStrictnessBadge(ref.strictness_label)}
                          </div>
                        </div>
                      </div>
                      <ChevronRight className="h-4 w-4 shrink-0 text-text-muted" strokeWidth={1.5} aria-hidden="true" />
                    </div>

                    <div className="grid grid-cols-4 divide-x divide-border-light border-y border-border-light py-2 text-center text-xs">
                      <div>
                        <span className="block text-text-tertiary">Maç</span>
                        <span className="font-semibold tabular-nums text-text-primary">{ref.matches_count ?? 0}</span>
                      </div>
                      <div>
                        <span className="block text-text-tertiary">Kart / maç</span>
                        <span className="font-semibold tabular-nums text-text-primary">{ref.avg_cards ?? '-'}</span>
                      </div>
                      <div>
                        <span className="block text-text-tertiary">Faul / maç</span>
                        <span className="tabular-nums text-text-secondary">{ref.avg_fouls ?? '-'}</span>
                      </div>
                      <div>
                        <span className="block text-text-tertiary">Kırmızı</span>
                        <span className="tabular-nums text-text-secondary">{ref.total_red_cards || 0}</span>
                      </div>
                    </div>

                    <div className="flex items-center gap-2 text-xs text-text-tertiary">
                      <span className="shrink-0 tabular-nums">4+ kart: %{overRate}</span>
                      <div className="h-1.5 flex-1 overflow-hidden rounded-full bg-background-tertiary">
                        <div className="h-full rounded-full bg-accent-teal" style={{ width: `${overRate}%` }} />
                      </div>
                    </div>
                  </button>
                );
              })}
            </div>
          </>
        )}
      </Card>

      {/* Referee Detail Modal */}
      <ModalDialog
        open={Boolean(selectedReferee)}
        onClose={closeRefereeModal}
        ariaLabelledBy="referee-modal-title"
        maxWidthClass="max-w-3xl"
      >
        <div className="sticky top-0 z-sticky flex items-center justify-between border-b border-border-light bg-background-primary px-5 py-4">
          <div className="flex items-center gap-3">
            <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full border border-border bg-background-tertiary text-xs font-semibold text-text-primary">
              {getInitials(selectedReferee)}
            </span>
            <div>
              <h2 id="referee-modal-title" className="text-lg font-semibold text-text-primary">{selectedReferee}</h2>
              <span className="text-xs text-text-tertiary">
                {activeCompetition.name} · {activeSeason === 'all' ? 'Kariyer' : `${formatSeasonLabel(activeSeason, '/')} sezonu`}
              </span>
            </div>
          </div>

          <button
            type="button"
            onClick={closeRefereeModal}
            aria-label="Kapat"
            className="cursor-pointer rounded p-1.5 text-text-secondary transition-colors hover:bg-background-tertiary hover:text-text-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-border-focus"
          >
            <X className="h-4 w-4" strokeWidth={1.5} aria-hidden="true" />
          </button>
        </div>

        {loadingDetail ? (
          <div className="space-y-4 p-5" aria-busy="true" aria-label="Hakem detayları yükleniyor">
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
              {Array.from({ length: 4 }).map((_, i) => <Skeleton key={i} className="h-16 w-full" />)}
            </div>
            <Skeleton className="h-48 w-full" />
          </div>
        ) : detailError ? (
          <div className="p-5">
            <InlineError
              title="Hakem detayı yüklenemedi"
              message="Bağlantıyı kontrol edip tekrar deneyin."
              onRetry={() => setDetailSeq((s) => s + 1)}
            />
          </div>
        ) : refereeDetail ? (
          <div className="space-y-6 p-5">
            {/* Season Stats Summary */}
            <div className="grid grid-cols-2 divide-y divide-border-light border-b border-border-light pb-4 sm:grid-cols-4 sm:divide-x sm:divide-y-0">
              <div className="py-1 sm:pr-4">
                <span className="block text-xs text-text-tertiary">Yönettiği maç</span>
                <span className="mt-1 block text-xl font-semibold tabular-nums text-text-primary">{refereeDetail.matches_count}</span>
              </div>
              <div className="py-1 sm:px-4">
                <span className="block text-xs text-text-tertiary">Kart / maç</span>
                <span className="mt-1 block text-xl font-semibold tabular-nums text-text-primary">{refereeDetail.season_stats?.avg_cards || '-'}</span>
              </div>
              <div className="py-1 sm:px-4">
                <span className="block text-xs text-text-tertiary">Kırmızı kart</span>
                <span className="mt-1 block text-xl font-semibold tabular-nums text-text-primary">{refereeDetail.season_stats?.total_red_cards || 0}</span>
              </div>
              <div className="py-1 sm:pl-4">
                <span className="block text-xs text-text-tertiary">Faul / maç</span>
                <span className="mt-1 block text-xl font-semibold tabular-nums text-text-primary">{refereeDetail.season_stats?.avg_fouls || '-'}</span>
              </div>
            </div>

            {refereeDetail.career_stats && activeSeason !== 'all' && (
              <div className="flex flex-wrap items-center justify-between gap-3 border-b border-border-light pb-4">
                <div>
                  <span className="block text-xs font-semibold text-text-primary">Kariyer ortalaması</span>
                  <span className="text-xs text-text-tertiary">Tüm kayıtlı sezonlar</span>
                </div>
                <div className="flex items-center gap-4 text-xs tabular-nums">
                  <span className="text-text-secondary"><strong className="font-semibold text-text-primary">{refereeDetail.career_stats.matches_count || 0}</strong> maç</span>
                  <span className="text-text-secondary"><strong className="font-semibold text-text-primary">{refereeDetail.career_stats.avg_cards ?? '-'}</strong> kart / maç</span>
                  <span className="text-text-secondary"><strong className="font-semibold text-text-primary">{refereeDetail.career_stats.avg_fouls ?? '-'}</strong> faul / maç</span>
                </div>
              </div>
            )}

            {/* Team Disciplinary Breakdown */}
            {refereeDetail.team_breakdown && refereeDetail.team_breakdown.length > 0 && (
              <div className="space-y-2">
                <h3 className="text-sm font-semibold text-text-primary">En çok kart gösterdiği takımlar</h3>
                <div className="divide-y divide-border-light border-t border-border-light">
                  {refereeDetail.team_breakdown.map((t, index) => (
                    <div key={t.team_name} className="flex items-center justify-between gap-3 py-2.5 text-xs">
                      <span className="flex min-w-0 items-center gap-2 font-medium text-text-primary">
                        <span className="w-5 text-right tabular-nums text-text-tertiary">{index + 1}</span>
                        <span className="truncate">{t.team_name}</span>
                      </span>
                      <span className="shrink-0 tabular-nums text-text-secondary">
                        <span className="font-medium text-text-primary">{t.yellows} sarı</span>
                        {t.reds > 0 && <span className="ml-2 font-medium text-status-error-text">{t.reds} kırmızı</span>}
                      </span>
                    </div>
                  ))}
                </div>
              </div>
            )}

            {/* Match History List */}
            <div className="space-y-2">
              <h3 className="text-sm font-semibold text-text-primary">
                Yönettiği maçlar <span className="text-xs font-normal tabular-nums text-text-tertiary">({refereeDetail.matches?.length || 0})</span>
              </h3>

              {refereeDetail.matches && refereeDetail.matches.length > 0 ? (
                <div className="divide-y divide-border-light border-t border-border-light">
                  {refereeDetail.matches.map((m) => {
                    const homeTeam = getTeam(m.home_id, m.home_name);
                    const awayTeam = getTeam(m.away_id, m.away_name);
                    const detailMatch = {
                      match_id: m.match_id,
                      status: 'COMPLETED',
                      gameweek: m.gameweek,
                      kickoff_label: m.kickoff_label || m.match_date || '',
                      home_id: Number(m.home_id),
                      home_name: m.home_name,
                      home_score: m.home_score,
                      away_id: Number(m.away_id),
                      away_name: m.away_name,
                      away_score: m.away_score,
                      ground_name: m.ground_name || m.ground || '',
                    };

                    return (
                      <button
                        key={m.match_id}
                        type="button"
                        onClick={() => openMatchAndClose(detailMatch)}
                        className="group flex w-full cursor-pointer flex-col gap-2 py-2.5 text-left transition-colors hover:bg-background-tertiary sm:flex-row sm:items-center sm:gap-3"
                      >
                        <div className="flex items-center justify-between text-xs text-text-tertiary sm:w-16 sm:shrink-0 sm:flex-col sm:items-start">
                          <span className="font-medium tabular-nums text-text-primary">H{m.gameweek ?? '-'}</span>
                          {activeSeason === 'all' && <span>{formatSeasonLabel(m.season || '')}</span>}
                        </div>

                        <div className="flex min-w-0 flex-1 items-center justify-center gap-1.5 sm:gap-3">
                          <div className="flex min-w-0 flex-1 items-center justify-end gap-1.5 text-right">
                            <span className="truncate text-xs font-medium text-text-primary">{homeTeam.short || m.home_name}</span>
                            <img src={homeTeam.badge} alt="" className="h-4 w-4 shrink-0 object-contain" onError={handleTeamBadgeError} />
                          </div>
                          <span className="min-w-12 shrink-0 text-center text-xs font-semibold tabular-nums text-text-primary">
                            {m.home_score ?? '-'} - {m.away_score ?? '-'}
                          </span>
                          <div className="flex min-w-0 flex-1 items-center gap-1.5">
                            <img src={awayTeam.badge} alt="" className="h-4 w-4 shrink-0 object-contain" onError={handleTeamBadgeError} />
                            <span className="truncate text-xs font-medium text-text-primary">{awayTeam.short || m.away_name}</span>
                          </div>
                        </div>

                        <div className="flex items-center justify-between gap-3 text-xs tabular-nums text-text-tertiary sm:w-44 sm:shrink-0 sm:justify-end">
                          <span className="whitespace-nowrap">Sarı <strong className="font-medium text-text-primary">{m.total_yellow_cards || 0}</strong></span>
                          <span className="whitespace-nowrap">Kırmızı <strong className="font-medium text-text-primary">{m.total_red_cards || 0}</strong></span>
                          <span className="whitespace-nowrap">Faul <strong className="font-medium text-text-primary">{m.total_fouls || 0}</strong></span>
                          <ChevronRight className="hidden h-4 w-4 shrink-0 text-text-muted transition-transform group-hover:translate-x-0.5 sm:block" />
                        </div>
                      </button>
                    );
                  })}
                </div>
              ) : (
                <p className="py-6 text-center text-sm text-text-tertiary">
                  Bu hakemin seçili sezonda tamamlanmış maçı bulunmuyor.
                </p>
              )}
            </div>

            {/* European matches */}
            {refereeDetail.european?.matches?.length > 0 && (() => {
              const european = refereeDetail.european;
              const eStats = european.stats || {};
              const value = (number, digits = 0) => (number == null ? '-' : Number(number).toFixed(digits));
              return (
                <div className="space-y-3 border-t border-border-light pt-5">
                  <h3 className="text-sm font-semibold text-text-primary">
                    Avrupa maçları <span className="text-xs font-normal tabular-nums text-text-tertiary">({european.matches.length})</span>
                  </h3>

                  <div className="grid grid-cols-2 divide-y divide-border-light border-y border-border-light py-2.5 sm:grid-cols-5 sm:divide-x sm:divide-y-0">
                    {[
                      ['Maç', eStats.matches_count],
                      ['Sarı kart', eStats.matches_with_stats ? value(eStats.total_yellow_cards) : null],
                      ['Kırmızı kart', eStats.matches_with_stats ? value(eStats.total_red_cards) : null],
                      ['Kart / maç', value(eStats.avg_cards, 2)],
                      ['Faul / maç', value(eStats.avg_fouls, 1)],
                    ].map(([label, figure]) => (
                      <div key={label} className="px-2 py-1 first:pl-0">
                        <span className="block text-xs text-text-tertiary">{label}</span>
                        <span className="mt-0.5 block text-base font-semibold tabular-nums text-text-primary">{figure ?? '-'}</span>
                      </div>
                    ))}
                  </div>

                  <div className="divide-y divide-border-light">
                    {european.matches.map((m) => {
                      const homeTeam = getTeam(m.home_id, m.home_name);
                      const awayTeam = getTeam(m.away_id, m.away_name);
                      const competition = COMPETITIONS[m.competition?.key] || COMPETITIONS.champions_league;
                      const detailMatch = {
                        match_id: m.match_id,
                        status: 'COMPLETED',
                        gameweek: m.gameweek,
                        kickoff_label: m.kickoff_label || '',
                        home_id: m.home_id,
                        home_name: m.home_name,
                        home_score: m.home_score,
                        away_id: m.away_id,
                        away_name: m.away_name,
                        away_score: m.away_score,
                        ground_name: m.ground_name || '',
                        stage: m.stage,
                        group: m.group,
                      };
                      const shootout = m.home_penalties != null && m.away_penalties != null ? ` (P ${m.home_penalties}-${m.away_penalties})` : '';
                      return (
                        <button
                          key={m.match_id}
                          type="button"
                          onClick={() => openMatchAndClose(detailMatch)}
                          className="group flex w-full cursor-pointer flex-col gap-2 py-2.5 text-left transition-colors hover:bg-background-tertiary sm:flex-row sm:items-center sm:gap-3"
                        >
                          <div className="flex items-center gap-2 text-xs text-text-secondary sm:w-36 sm:shrink-0">
                            <CompetitionBadge competition={competition} />
                            <span className="truncate">{m.round_label}</span>
                          </div>
                          <div className="flex min-w-0 flex-1 items-center justify-center gap-1.5 sm:gap-3">
                            <div className="flex min-w-0 flex-1 items-center justify-end gap-1.5 text-right">
                              <span className="truncate text-xs font-medium text-text-primary">{homeTeam.short || m.home_name}</span>
                              <img src={homeTeam.badge} alt="" className="h-4 w-4 shrink-0 object-contain" onError={handleTeamBadgeError} />
                            </div>
                            <span className="min-w-12 shrink-0 text-center text-xs font-semibold tabular-nums text-text-primary">
                              {m.home_score ?? '-'} - {m.away_score ?? '-'}{shootout}
                            </span>
                            <div className="flex min-w-0 flex-1 items-center gap-1.5">
                              <img src={awayTeam.badge} alt="" className="h-4 w-4 shrink-0 object-contain" onError={handleTeamBadgeError} />
                              <span className="truncate text-xs font-medium text-text-primary">{awayTeam.short || m.away_name}</span>
                            </div>
                          </div>
                          <div className="flex items-center justify-between gap-3 text-xs tabular-nums text-text-tertiary sm:w-44 sm:shrink-0 sm:justify-end">
                            <span className="whitespace-nowrap">Sarı <strong className="font-medium text-text-primary">{m.total_yellow_cards ?? '-'}</strong></span>
                            <span className="whitespace-nowrap">Kırmızı <strong className="font-medium text-text-primary">{m.total_red_cards ?? '-'}</strong></span>
                            <span className="whitespace-nowrap">Faul <strong className="font-medium text-text-primary">{m.total_fouls ?? '-'}</strong></span>
                            <ChevronRight className="hidden h-4 w-4 shrink-0 text-text-muted transition-transform group-hover:translate-x-0.5 sm:block" />
                          </div>
                        </button>
                      );
                    })}
                  </div>
                </div>
              );
            })()}
          </div>
        ) : null}
      </ModalDialog>
    </div>
  );
}
