import React, { useEffect, useState } from 'react';
import { ChevronLeft, ChevronRight, ClipboardList, HelpCircle, RotateCw, Search } from 'lucide-react';
import { useCompetition } from '../context/competitionState';
import { getModelAudit } from '../services/auditService';
import { formatSeasonLabel } from '../utils/dateFormatters';
import { Badge } from './common/Badge';
import { Button } from './common/Button';
import { Card } from './common/Card';
import EmptyState from './common/EmptyState';
import InlineError from './common/InlineError';
import { Input } from './common/Input';
import { Select } from './common/Select';
import Skeleton from './common/Skeleton';
import AuditBacktestCalibration from './model-audit/AuditBacktestCalibration';
import AuditBaselinesSection from './model-audit/AuditBaselinesSection';
import AuditChartsSection from './model-audit/AuditChartsSection';
import AuditPredictionsTable from './model-audit/AuditPredictionsTable';
import { SegmentedControl, Tabs } from './common/Tabs';

const SEASON_OPTIONS = [
  { value: '2026_27', label: '2026/27 · Canlı' },
  { value: '2025_26', label: '2025/26 · Tüm sezon' },
  { value: '2024_25', label: '2024/25 · Tüm sezon' },
  { value: '2023_24', label: '2023/24 · Tüm sezon' },
  { value: '2022_23', label: '2022/23 · Tüm sezon' },
  { value: '2021_22', label: '2021/22 · Tüm sezon' },
  { value: '2020_21', label: '2020/21 · Tüm sezon' },
  { value: '2019_20', label: '2019/20 · Tüm sezon' },
];

const SUB_TABS = [
  { id: 'predictions', label: 'Haftalık tahminler' },
  { id: 'baselines', label: 'Sürüm ve baseline' },
  { id: 'calibration', label: 'Kalibrasyon ve trend' },
  { id: 'highlights', label: 'Öne çıkanlar' },
];

const pickCurrentGameweek = (gameweeks = []) => {
  if (gameweeks.length === 0) return 'all';
  const open = gameweeks.find((g) => (g.upcoming_count || 0) > 0);
  return String((open || gameweeks[gameweeks.length - 1]).gameweek);
};

const fmt = (value, prefix = '') => (value === null || value === undefined ? '-' : `${prefix}${value}`);

function AuditSkeleton() {
  return (
    <div className="space-y-5 pb-12" aria-busy="true" aria-label="Model takibi verileri yükleniyor">
      <Skeleton className="h-20 w-full" />
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        {Array.from({ length: 4 }).map((_, i) => (
          <Skeleton key={i} className="h-24 w-full" />
        ))}
      </div>
      <Skeleton className="h-10 w-80" />
      {Array.from({ length: 5 }).map((_, i) => (
        <Skeleton key={i} className="h-16 w-full" />
      ))}
    </div>
  );
}

export default function ModelAuditTab({ selectedSeason = '2026_27', onSelectMatch }) {
  const { competitionKey } = useCompetition();
  const [seasonOverride, setSeasonOverride] = useState({ prop: selectedSeason, value: selectedSeason });
  const [auditResult, setAuditResult] = useState(null);
  const [activeSubTab, setActiveSubTab] = useState('predictions');
  const [showGuide, setShowGuide] = useState(false);
  const [gwOverride, setGwOverride] = useState({ key: '', value: 'all' });
  const [marketFilter, setMarketFilter] = useState('all');
  const [teamQuery, setTeamQuery] = useState('');
  const [reloadState, setReloadState] = useState({ seq: 0, force: false });

  const auditSeason = seasonOverride.prop === selectedSeason
    ? (seasonOverride.value || '2026_27')
    : (selectedSeason || '2026_27');
  const requestKey = `${auditSeason}:${competitionKey}:${reloadState.seq}`;

  useEffect(() => {
    let cancelled = false;
    getModelAudit(auditSeason, reloadState.force, competitionKey)
      .then((data) => {
        if (!cancelled) {
          setAuditResult({ key: requestKey, data, error: false });
        }
      })
      .catch((err) => {
        console.error('Error fetching model audit:', err);
        if (!cancelled) {
          setAuditResult({ key: requestKey, data: null, error: true });
        }
      });
    return () => {
      cancelled = true;
    };
  }, [auditSeason, competitionKey, reloadState.force, requestKey]);

  const settled = auditResult?.key === requestKey;
  const refreshing = Boolean(!settled && reloadState.force);
  const loading = !auditResult || (!settled && !reloadState.force);
  const error = settled && auditResult.error;
  const auditData = settled ? auditResult.data : auditResult?.data || null;
  const defaultGw = pickCurrentGameweek(auditData?.gameweeks);
  const selectedGw = gwOverride.key === requestKey ? gwOverride.value : defaultGw;

  // Keyboard Left/Right navigation between gameweeks on the predictions sub-tab
  useEffect(() => {
    const gws = auditData?.gameweeks || [];
    if (activeSubTab !== 'predictions' || gws.length === 0 || selectedGw === 'all') return undefined;
    const idx = gws.findIndex((g) => String(g.gameweek) === String(selectedGw));
    if (idx === -1) return undefined;
    const onKeyDown = (e) => {
      if (e.metaKey || e.ctrlKey || e.altKey) return;
      const tag = e.target?.tagName?.toLowerCase();
      if (tag === 'input' || tag === 'textarea' || tag === 'select' || e.target?.isContentEditable) return;
      if (document.querySelector('dialog[open]')) return;
      if (e.key === 'ArrowLeft' && idx > 0) {
        e.preventDefault();
        setGwOverride({ key: requestKey, value: String(gws[idx - 1].gameweek) });
        setMarketFilter('all');
      } else if (e.key === 'ArrowRight' && idx < gws.length - 1) {
        e.preventDefault();
        setGwOverride({ key: requestKey, value: String(gws[idx + 1].gameweek) });
        setMarketFilter('all');
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [activeSubTab, auditData?.gameweeks, selectedGw, requestKey]);

  const triggerReload = (force = false) => {
    setReloadState((prev) => ({ seq: prev.seq + 1, force }));
  };

  const handleSeasonChange = (e) => {
    const nextSeason = e.target.value;
    setSeasonOverride({ prop: selectedSeason, value: nextSeason });
    setReloadState((prev) => ({ seq: prev.seq + 1, force: false }));
  };

  if (loading) return <AuditSkeleton />;

  if (error) {
    return (
      <InlineError
        title="Model takibi yüklenemedi"
        message="Bağlantıyı kontrol edip tekrar deneyin."
        onRetry={() => triggerReload(false)}
      />
    );
  }

  if (!auditData || !auditData.matches || auditData.matches.length === 0) {
    return (
      <EmptyState
        icon={ClipboardList}
        title="Kayıtlı tahmin yok"
        description={`${formatSeasonLabel(auditSeason, '/')} sezonu için henüz kayıtlı model tahmini yok.`}
      />
    );
  }

  const {
    overall = {},
    gameweeks = [],
    matches = [],
    benchmark = {},
    calibration_bands: calibrationBands = [],
    rolling_accuracy: rollingAccuracy = [],
    prospective_scorecard: prospectiveScorecard = {},
    backtest_calibration: backtestCalibration = {},
  } = auditData;

  const isLive = auditSeason === '2026_27';
  const gwMatches = selectedGw === 'all'
    ? matches
    : matches.filter((m) => Number(m.gameweek) === Number(selectedGw));

  let filteredMatches = gwMatches;
  if (marketFilter === '1x2_hits') {
    filteredMatches = gwMatches.filter((m) => m.hit_1x2 === true);
  } else if (marketFilter === '1x2_misses') {
    filteredMatches = gwMatches.filter((m) => m.hit_1x2 === false);
  } else if (marketFilter === 'upcoming') {
    filteredMatches = gwMatches.filter((m) => m.is_played === false);
  }
  const normalizedTeamQuery = teamQuery.trim().toLowerCase();
  if (normalizedTeamQuery) {
    filteredMatches = filteredMatches.filter(
      (m) =>
        (m.home_name && m.home_name.toLowerCase().includes(normalizedTeamQuery)) ||
        (m.away_name && m.away_name.toLowerCase().includes(normalizedTeamQuery)),
    );
  }

  const gwHits = gwMatches.filter((m) => m.hit_1x2 === true).length;
  const gwGraded = gwMatches.filter((m) => m.hit_1x2 === true || m.hit_1x2 === false).length;
  const gwUpcoming = gwMatches.filter((m) => m.is_played === false).length;

  const homeDiffPp = overall.hit_rate_1x2_pct != null && overall.home_baseline_accuracy != null
    ? Number((overall.hit_rate_1x2_pct - overall.home_baseline_accuracy).toFixed(1))
    : null;

  // Best and worst weeks: at least 3 graded matches, 5 each (show a few, not one).
  const gradedWeeks = gameweeks.filter((g) => g.matches_count >= 3 && g.hit_rate_1x2_pct != null);
  const bestWeeks = [...gradedWeeks].sort((a, b) => b.hit_rate_1x2_pct - a.hit_rate_1x2_pct || b.matches_count - a.matches_count).slice(0, 5);
  const worstWeeks = [...gradedWeeks].sort((a, b) => a.hit_rate_1x2_pct - b.hit_rate_1x2_pct || b.matches_count - a.matches_count).slice(0, 5);

  const gwIndex = gameweeks.findIndex((g) => String(g.gameweek) === String(selectedGw));
  const setGw = (value) => {
    setGwOverride({ key: requestKey, value: String(value) });
    setMarketFilter('all');
  };
  const goToWeek = (gw) => {
    setGw(gw);
    setActiveSubTab('predictions');
  };

  return (
    <div className="space-y-5 pb-12">
      <h1 className="visually-hidden">Model takibi</h1>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          <Badge variant={isLive ? 'success' : 'neutral'} dot={isLive}>
            {isLive ? 'Canlı izleme' : 'Tarihsel denetim'}
          </Badge>
          <span className="text-xs tabular-nums text-text-tertiary">
            {formatSeasonLabel(auditSeason, '/')} sezonu
          </span>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Select
            id="audit-season"
            aria-label="Sezon"
            containerClassName="w-44"
            value={auditSeason}
            onChange={handleSeasonChange}
            options={SEASON_OPTIONS}
          />
          <Button
            variant="secondary"
            size="sm"
            aria-expanded={showGuide}
            leftIcon={<HelpCircle className="h-4 w-4" strokeWidth={1.5} aria-hidden="true" />}
            onClick={() => setShowGuide((prev) => !prev)}
          >
            Nasıl çalışır?
          </Button>
          <Button
            variant="ghost"
            size="sm"
            isLoading={refreshing}
            leftIcon={<RotateCw className="h-4 w-4" strokeWidth={1.5} aria-hidden="true" />}
            onClick={() => triggerReload(true)}
            title="Denetimi sunucuda yeniden hesapla"
          >
            {refreshing ? 'Hesaplanıyor' : 'Yenile'}
          </Button>
        </div>
      </div>

      {showGuide && (
        <Card padding="md" className="animate-fade-in">
          <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
            <div>
              <h3 className="text-sm font-semibold text-text-primary">Sızıntısız canlı kayıt</h3>
              <p className="mt-1 text-sm text-text-secondary">
                Maç başlamadan önce üretilen 1X2 ve gol olasılıkları tek yönlü günlüğe artifact kimliğiyle yazılır; geriye dönük hesaplananlar ayrı gösterilir.
              </p>
            </div>
            <div>
              <h3 className="text-sm font-semibold text-text-primary">Taban ve referans testi</h3>
              <p className="mt-1 text-sm text-text-secondary">
                İsabet yüzdesi tek başına yanıltıcıdır. Model; ev sahibi tabanı ve saf Elo referansına karşı Log Loss, Brier ve RPS ile sınanır.
              </p>
            </div>
            <div>
              <h3 className="text-sm font-semibold text-text-primary">Kalibrasyon</h3>
              <p className="mt-1 text-sm text-text-secondary">
                Güven bantlarının gerçekleşme uyumu canlı sezonda ve 2023-2026 dış test sezonlarında izlenir; 2026/27 hiçbir eğitim kararına girmez.
              </p>
            </div>
          </div>
        </Card>
      )}

      <Card as="section" padding="none" aria-label="Model takip özeti" className="overflow-hidden">
        <div className="grid grid-cols-2 divide-y divide-border-light lg:grid-cols-4 lg:divide-x lg:divide-y-0">
          <div className="min-w-0 px-4 py-3.5 sm:px-5">
            <span className="block text-xs text-text-tertiary">1X2 doğruluğu</span>
            <span
              className={`mt-1 block text-xl font-semibold tabular-nums ${
                overall.hit_rate_1x2_pct == null
                  ? 'text-text-primary'
                  : homeDiffPp != null && homeDiffPp < 0
                    ? 'text-status-error-text'
                    : 'text-status-success-text'
              }`}
            >
              {fmt(overall.hit_rate_1x2_pct, '%')}
            </span>
            <span className="mt-0.5 block text-xs tabular-nums text-text-tertiary sm:truncate">
              {overall.hits_1x2 ?? 0} / {overall.total_audited_matches ?? 0} doğru · 2.5 üst %{overall.hit_rate_over_25_pct ?? '-'}
            </span>
          </div>

          <div
            className="min-w-0 px-4 py-3.5 sm:px-5"
            title="Model doğruluğu eksi her maçta ev sahibini seçen tabanın doğruluğu (yüzde puan)"
          >
            <span className="block text-xs text-text-tertiary">Ev sahibi tabanına fark</span>
            <span
              className={`mt-1 block text-xl font-semibold tabular-nums ${
                homeDiffPp == null
                  ? 'text-text-primary'
                  : homeDiffPp >= 0
                    ? 'text-status-success-text'
                    : 'text-status-error-text'
              }`}
            >
              {homeDiffPp != null ? `${homeDiffPp > 0 ? '+' : ''}${homeDiffPp} yp` : '-'}
            </span>
            <span className="mt-0.5 block text-xs tabular-nums text-text-tertiary sm:truncate">
              Ev tabanı %{overall.home_baseline_accuracy ?? '-'} · net favori %{overall.high_confidence_hit_rate ?? '-'}
            </span>
          </div>

          <div className="min-w-0 px-4 py-3.5 sm:px-5">
            <span className="block text-xs text-text-tertiary">Kayıtlı maç</span>
            <span className="mt-1 block text-xl font-semibold tabular-nums text-text-primary">
              {overall.total_audited_matches ?? 0}
            </span>
            <span className="mt-0.5 block text-xs tabular-nums text-text-tertiary sm:truncate">
              {overall.prospective_matches_count ?? 0} canlı · {overall.walk_forward_matches_count != null
                ? `${overall.walk_forward_matches_count} walk-forward`
                : `${overall.in_sample_backfill_matches_count ?? 0} geriye dönük`} · {overall.upcoming_predicted_matches ?? 0} bekleyen
            </span>
          </div>

          <div className="min-w-0 px-4 py-3.5 sm:px-5" title="Düşük değer daha iyidir">
            <span className="block text-xs text-text-tertiary">Olasılık kalitesi (Brier)</span>
            <span className="mt-1 block text-xl font-semibold tabular-nums text-text-primary">
              {overall.brier != null ? Number(overall.brier).toFixed(3) : '-'}
            </span>
            <span className="mt-0.5 block text-xs tabular-nums text-text-tertiary sm:truncate">
              Log loss {overall.log_loss != null ? Number(overall.log_loss).toFixed(3) : '-'} · RPS {overall.rps ?? '-'}
            </span>
          </div>
        </div>
      </Card>

      <Tabs
        items={SUB_TABS}
        activeKey={activeSubTab}
        onChange={setActiveSubTab}
        ariaLabel="Model takip bölümleri"
      />

      {activeSubTab === 'predictions' && (
        <section className="space-y-3" aria-label="Haftalık tahminler">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex flex-wrap items-center gap-2">
              <div className="flex items-center gap-0.5">
                <Button
                  variant="ghost"
                  size="sm"
                  aria-label="Önceki hafta"
                  disabled={selectedGw === 'all' || gwIndex <= 0}
                  onClick={() => setGw(gameweeks[gwIndex - 1].gameweek)}
                  leftIcon={<ChevronLeft size={16} strokeWidth={1.5} aria-hidden="true" />}
                />
                <Select
                  id="audit-gw"
                  aria-label="Hafta seç"
                  containerClassName="w-44"
                  value={String(selectedGw)}
                  onChange={(e) => setGw(e.target.value)}
                  options={[
                    { value: 'all', label: `Tüm sezon (${matches.length})` },
                    ...gameweeks.map((g) => ({ value: String(g.gameweek), label: `Hafta ${g.gameweek}` })),
                  ]}
                />
                <Button
                  variant="ghost"
                  size="sm"
                  aria-label="Sonraki hafta"
                  disabled={selectedGw === 'all' || gwIndex === -1 || gwIndex >= gameweeks.length - 1}
                  onClick={() => setGw(gameweeks[gwIndex + 1].gameweek)}
                  leftIcon={<ChevronRight size={16} strokeWidth={1.5} aria-hidden="true" />}
                />
                {defaultGw !== 'all' && String(selectedGw) !== String(defaultGw) && (
                  <Button variant="ghost" size="sm" onClick={() => setGw(defaultGw)} title="Güncel haftaya dön">
                    Güncel hafta
                  </Button>
                )}
              </div>
              {gwGraded > 0 && (
                <Badge variant={gwHits / gwGraded >= 0.5 ? 'success' : 'error'} className="tabular-nums">
                  {gwHits}/{gwGraded} doğru · %{Math.round((gwHits / gwGraded) * 100)}
                </Badge>
              )}
            </div>

            <div className="flex min-w-0 max-w-full flex-wrap items-center gap-2">
              <Input
                type="search"
                value={teamQuery}
                onChange={(e) => setTeamQuery(e.target.value)}
                placeholder="Takım ara..."
                aria-label="Takım adına göre filtrele"
                containerClassName="w-40"
                leftIcon={<Search className="h-3.5 w-3.5" strokeWidth={1.5} aria-hidden="true" />}
              />
              <SegmentedControl
                ariaLabel="Sonuç filtresi"
                className="max-w-full"
                value={marketFilter}
                onChange={setMarketFilter}
                items={[
                  { id: 'all', label: 'Tümü', count: gwMatches.length },
                  { id: '1x2_hits', label: 'Tuttu', count: gwHits },
                  { id: '1x2_misses', label: 'Yanıldı', count: gwGraded - gwHits },
                  { id: 'upcoming', label: 'Bekleyen', count: gwUpcoming },
                ]}
              />
            </div>
          </div>

          <AuditPredictionsTable
            matches={filteredMatches}
            onSelectMatch={onSelectMatch}
            emptyText="Seçili filtreyle eşleşen maç yok."
          />
        </section>
      )}

      {activeSubTab === 'baselines' && (
        <AuditBaselinesSection
          benchmark={benchmark}
          overall={overall}
          prospectiveScorecard={prospectiveScorecard}
          season={auditSeason}
        />
      )}

      {activeSubTab === 'calibration' && (
        <div className="space-y-4">
          <AuditChartsSection rollingAccuracy={rollingAccuracy} calibrationBands={calibrationBands} />
          <AuditBacktestCalibration backtestCalibration={backtestCalibration} />
        </div>
      )}

      {activeSubTab === 'highlights' && (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          {[
            { key: 'best', title: 'En iyi haftalar', weeks: bestWeeks },
            { key: 'worst', title: 'En kötü haftalar', weeks: worstWeeks },
          ].map(({ key, title, weeks }) => (
            <Card key={key} padding="none">
              <h2 className="px-4 pb-2 pt-4 text-sm font-semibold text-text-primary">{title}</h2>
              {weeks.length > 0 ? (
                <ol className="divide-y divide-border-light">
                  {weeks.map((g, idx) => (
                    <li key={g.gameweek}>
                      <button
                        type="button"
                        onClick={() => goToWeek(g.gameweek)}
                        title="Haftanın tahminlerine git"
                        className="flex w-full cursor-pointer items-center gap-3 px-4 py-2.5 text-left transition-colors duration-150 hover:bg-background-tertiary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-border-focus"
                      >
                        <span className="w-4 text-xs tabular-nums text-text-tertiary">{idx + 1}</span>
                        <span className="min-w-0 flex-1">
                          <span className="block text-sm font-medium tabular-nums text-text-primary">Hafta {g.gameweek}</span>
                          <span className="block text-xs tabular-nums text-text-tertiary">
                            {Math.round((g.hit_rate_1x2_pct / 100) * g.matches_count)}/{g.matches_count} doğru · 2.5 üst %{g.hit_rate_over_25_pct ?? '-'}
                          </span>
                        </span>
                        <span className={`text-base font-semibold tabular-nums ${key === 'best' ? 'text-status-success-text' : 'text-status-error-text'}`}>
                          %{g.hit_rate_1x2_pct}
                        </span>
                        <ChevronRight size={16} strokeWidth={1.5} className="shrink-0 text-text-tertiary" aria-hidden="true" />
                      </button>
                    </li>
                  ))}
                </ol>
              ) : (
                <p className="px-4 pb-4 text-sm text-text-tertiary">En az 3 maçı sonuçlanmış hafta yok.</p>
              )}
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}
