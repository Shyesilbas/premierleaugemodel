import React, { useEffect, useState } from 'react';
import { ChevronLeft, ChevronRight, ClipboardList, HelpCircle, RotateCw } from 'lucide-react';
import { useCompetition } from '../context/competitionState';
import { getModelAudit } from '../services/auditService';
import { formatSeasonLabel } from '../utils/dateFormatters';
import { Badge } from './common/Badge';
import { Button } from './common/Button';
import { Card } from './common/Card';
import EmptyState from './common/EmptyState';
import InlineError from './common/InlineError';
import { PageHeader } from './common/PageHeader';
import { Select } from './common/Select';
import Skeleton from './common/Skeleton';
import AuditBacktestCalibration from './model-audit/AuditBacktestCalibration';
import AuditBaselinesSection from './model-audit/AuditBaselinesSection';
import AuditChartsSection from './model-audit/AuditChartsSection';
import AuditPredictionsTable from './model-audit/AuditPredictionsTable';
import KpiCard from './common/KpiCard';
import { SegmentedControl, Tabs } from './common/Tabs';

const SEASON_OPTIONS = [
  { value: '2026_27', label: '2026/27 · Canlı' },
  { value: '2025_26', label: '2025/26 · Tüm sezon' },
  { value: '2024_25', label: '2024/25 · Tüm sezon' },
  { value: '2023_24', label: '2023/24 · Tüm sezon' },
  { value: '2022_23', label: '2022/23 · Tüm sezon' },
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
  const selectedGw = gwOverride.key === requestKey
    ? gwOverride.value
    : pickCurrentGameweek(auditData?.gameweeks);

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
      <PageHeader
        title="Model takibi"
        badge={
          <Badge variant={isLive ? 'success' : 'neutral'} dot={isLive}>
            {isLive ? 'Canlı izleme' : 'Tarihsel denetim'}
          </Badge>
        }
        subtitle={`${formatSeasonLabel(auditSeason, '/')} sezonu: maç öncesi dondurulan tahminler ve gerçekleşen sonuçlar.`}
        actions={
          <>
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
          </>
        }
      />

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
              <h3 className="text-sm font-semibold text-text-primary">Taban ve piyasa testi</h3>
              <p className="mt-1 text-sm text-text-secondary">
                İsabet yüzdesi tek başına yanıltıcıdır. Model; ev sahibi tabanı, saf Elo ve kapanış oranlarına karşı Log Loss, Brier ve RPS ile sınanır.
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

      <section aria-label="Model takip özeti" className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <KpiCard
          label="1X2 doğruluğu"
          value={fmt(overall.hit_rate_1x2_pct, '%')}
          tone={overall.hit_rate_1x2_pct == null ? 'default' : homeDiffPp != null && homeDiffPp < 0 ? 'negative' : 'positive'}
          meta={`${overall.hits_1x2 ?? 0} / ${overall.total_audited_matches ?? 0} doğru · 2.5 üst %${overall.hit_rate_over_25_pct ?? '-'}`}
        />
        <KpiCard
          label="Ev sahibi tabanına fark"
          value={homeDiffPp != null ? `${homeDiffPp > 0 ? '+' : ''}${homeDiffPp} yp` : '-'}
          tone={homeDiffPp == null ? 'default' : homeDiffPp >= 0 ? 'positive' : 'negative'}
          meta={`Ev sahibi kazanma %${overall.home_baseline_accuracy ?? '-'} · net favori %${overall.high_confidence_hit_rate ?? '-'}`}
          title="Model doğruluğu eksi her maçta ev sahibini seçen tabanın doğruluğu (yüzde puan)"
        />
        <KpiCard
          label="Kayıtlı maç"
          value={`${overall.total_audited_matches ?? 0}`}
          meta={`${overall.prospective_matches_count ?? 0} canlı · ${overall.in_sample_backfill_matches_count ?? 0} geriye dönük · ${overall.upcoming_predicted_matches ?? 0} bekleyen`}
        />
        <KpiCard
          label="Olasılık kalitesi (Brier)"
          value={overall.brier != null ? Number(overall.brier).toFixed(3) : '-'}
          meta={`Log loss ${overall.log_loss != null ? Number(overall.log_loss).toFixed(3) : '-'} · RPS ${overall.rps ?? '-'}`}
          title="Düşük değer daha iyidir"
        />
      </section>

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
              </div>
              {gwGraded > 0 && (
                <Badge variant={gwHits / gwGraded >= 0.5 ? 'success' : 'error'} className="tabular-nums">
                  {gwHits}/{gwGraded} doğru · %{Math.round((gwHits / gwGraded) * 100)}
                </Badge>
              )}
            </div>

            <SegmentedControl
              ariaLabel="Sonuç filtresi"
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
