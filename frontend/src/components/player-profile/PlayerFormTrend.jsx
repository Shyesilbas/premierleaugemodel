import React, { useMemo, useState } from 'react';
import { TrendingDown, TrendingUp } from 'lucide-react';
import { getTeam } from '../../data/teams';
import { formatShortDay, kickoffSortKey, parseKickoff } from '../../utils/dateFormatters';
import { Badge } from '../common/Badge';
import { Card } from '../common/Card';
import { ChartPoint, ChartTooltip } from '../common/ChartTooltip';
import { SegmentedControl } from '../common/Tabs';

const OUTFIELD_METRICS = [
  { key: 'rating', label: 'Reyting', decimals: 1, higherIsBetter: true },
  { key: 'goals', label: 'Gol', decimals: 0, higherIsBetter: true },
  { key: 'assists', label: 'Asist', decimals: 0, higherIsBetter: true },
  { key: 'ga', label: 'G+A', decimals: 0, higherIsBetter: true },
  { key: 'minutes', label: 'Dakika', decimals: 0, higherIsBetter: true },
];

const GK_METRICS = [
  { key: 'rating', label: 'Reyting', decimals: 1, higherIsBetter: true },
  { key: 'conceded', label: 'Yenen gol', decimals: 0, higherIsBetter: false },
  { key: 'clean_sheet', label: 'Clean sheet', decimals: 0, higherIsBetter: true },
  { key: 'minutes', label: 'Dakika', decimals: 0, higherIsBetter: true },
];

function extractValue(match, key) {
  if (key === 'rating') return match.rating != null ? Number(match.rating) : null;
  if (key === 'goals') return Number(match.goals || 0);
  if (key === 'assists') return Number(match.assists || 0);
  if (key === 'ga') return Number(match.goals || 0) + Number(match.assists || 0);
  if (key === 'conceded') return match.opp_score != null ? Number(match.opp_score) : null;
  if (key === 'clean_sheet') return match.opp_score != null ? (Number(match.opp_score) === 0 ? 1 : 0) : null;
  return Number(match.minutes_played || 0);
}

function formatMetric(value, decimals) {
  if (value == null || Number.isNaN(value)) return '—';
  return Number(value).toFixed(decimals);
}

function ratingTone(r) {
  if (r == null) return 'text-text-tertiary';
  if (r >= 7.5) return 'text-status-success-text';
  if (r < 5.5) return 'text-status-error-text';
  return 'text-text-primary';
}

export default function PlayerFormTrend({ matches = [], position = null, onSelectMatch }) {
  const [metric, setMetric] = useState('rating');
  const [hoverIdx, setHoverIdx] = useState(null);

  const isGk = ['G', 'GK', 'GOALKEEPER'].includes(String(position || '').toUpperCase());
  const metricsList = isGk ? GK_METRICS : OUTFIELD_METRICS;

  const ordered = useMemo(
    () => [...matches].sort((a, b) => kickoffSortKey(a.kickoff) - kickoffSortKey(b.kickoff)),
    [matches],
  );

  const hasRatings = useMemo(() => ordered.some((m) => m.rating != null), [ordered]);
  const availableMetrics = useMemo(
    () => metricsList.filter((m) => m.key !== 'rating' || hasRatings),
    [metricsList, hasRatings],
  );
  const activeMetric = availableMetrics.some((m) => m.key === metric)
    ? metric
    : (availableMetrics[0]?.key || 'minutes');
  const activeMeta = availableMetrics.find((m) => m.key === activeMetric) || metricsList[0];

  const series = useMemo(() => {
    return ordered
      .map((m) => {
        const value = extractValue(m, activeMetric);
        if (value == null) return null;
        const opp = getTeam(m.opponent_id, m.opponent_name);
        const kickoff = parseKickoff(m.kickoff);
        const shortDay = formatShortDay(m.kickoff) || kickoff.date;
        const label = m.round_label || (m.gameweek ? `H${Math.round(Number(m.gameweek))}` : shortDay);
        return {
          matchId: m.match_id,
          match: m,
          value,
          label,
          date: shortDay,
          opponent: opp?.short || opp?.name || m.opponent_name || 'Rakip',
          isHome: Boolean(m.is_home),
          score: m.team_score != null && m.opp_score != null ? `${m.team_score}-${m.opp_score}` : '',
          minutes: Number(m.minutes_played || 0),
          started: Boolean(m.started),
          goals: Number(m.goals || 0),
          assists: Number(m.assists || 0),
          conceded: m.opp_score != null ? Number(m.opp_score) : null,
          rating: m.rating != null ? Number(m.rating) : null,
          expectedGoals: m.expected_goals != null ? Number(m.expected_goals) : null,
        };
      })
      .filter(Boolean);
  }, [ordered, activeMetric]);

  if (ordered.length < 2 || series.length < 2) {
    return null;
  }

  const recent = series.slice(-24);
  const seasonAvg = series.reduce((acc, s) => acc + s.value, 0) / series.length;
  const last5 = series.slice(-5);
  const last5Avg = last5.reduce((acc, s) => acc + s.value, 0) / last5.length;
  const last10 = series.slice(-10);
  const last10Avg = last10.reduce((acc, s) => acc + s.value, 0) / last10.length;
  const delta = last5Avg - seasonAvg;
  const avgDecimals = 2;

  const values = recent.map((p) => p.value);
  const rawMin = Math.min(...values, seasonAvg);
  const rawMax = Math.max(...values, seasonAvg);
  const minVal = activeMetric === 'rating' ? Math.max(0, Math.floor(rawMin - 0.5)) : 0;
  const maxVal = activeMetric === 'rating'
    ? Math.min(10, Math.max(minVal + 2, Math.ceil(rawMax + 0.5)))
    : Math.max(rawMax * 1.15, minVal + 1);
  const span = Math.max(0.01, maxVal - minVal);

  // Percentage coordinates inside the plot box (4% horizontal padding, 10% vertical padding)
  const toXPct = (i) => (recent.length === 1 ? 50 : 4 + (i / (recent.length - 1)) * 92);
  const toYPct = (v) => 10 + ((v - minVal) / span) * 80;

  const pointsAttr = recent.map((p, i) => `${toXPct(i).toFixed(2)},${(100 - toYPct(p.value)).toFixed(2)}`).join(' ');
  const avgTopPct = 100 - toYPct(seasonAvg);
  const hoveredPoint = hoverIdx != null && recent[hoverIdx] ? recent[hoverIdx] : null;
  const headerPoint = hoveredPoint || recent[recent.length - 1];

  return (
    <Card padding="md" className="space-y-4">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h2 className="text-sm font-semibold text-text-primary">Form ve trend</h2>
          <p className="text-xs tabular-nums text-text-tertiary">
            Son {recent.length} maçlık {activeMeta.label.toLowerCase()} seyri · kesikli çizgi sezon ortalaması ({formatMetric(seasonAvg, avgDecimals)})
          </p>
        </div>

        <SegmentedControl
          ariaLabel="Trend metriği"
          value={activeMetric}
          onChange={(key) => {
            setMetric(key);
            setHoverIdx(null);
          }}
          items={availableMetrics.map((m) => ({ id: m.key, label: m.label }))}
        />
      </div>

      <div className="grid grid-cols-3 divide-x divide-border-light border-t border-border-light pt-3">
        <div className="pr-3">
          <span className="block text-xs text-text-tertiary">Son {last5.length} maç ort.</span>
          <div className="mt-1 flex flex-wrap items-center gap-2">
            <span className="text-lg font-semibold tabular-nums text-text-primary">
              {formatMetric(last5Avg, avgDecimals)}
            </span>
            {Math.abs(delta) >= 0.05 && (() => {
              const isPositive = activeMeta.higherIsBetter ? delta > 0 : delta < 0;
              return (
                <Badge variant={isPositive ? 'success' : 'error'} size="sm">
                  {delta > 0 ? (
                    <TrendingUp className="h-3 w-3" aria-hidden="true" />
                  ) : (
                    <TrendingDown className="h-3 w-3" aria-hidden="true" />
                  )}
                  <span className="tabular-nums">
                    {delta > 0 ? '+' : ''}
                    {delta.toFixed(2)}
                  </span>
                </Badge>
              );
            })()}
          </div>
        </div>

        <div className="px-3">
          <span className="block text-xs text-text-tertiary">Son {last10.length} maç ort.</span>
          <span className="mt-1 block text-lg font-semibold tabular-nums text-text-primary">
            {formatMetric(last10Avg, avgDecimals)}
          </span>
        </div>

        <div className="pl-3">
          <span className="block text-xs text-text-tertiary">Sezon ortalaması ({series.length} maç)</span>
          <span className="mt-1 block text-lg font-semibold tabular-nums text-text-primary">
            {formatMetric(seasonAvg, avgDecimals)}
          </span>
        </div>
      </div>

      <div className="border-t border-border-light pt-3">
        <div className="mb-2 flex flex-wrap items-center justify-between gap-2 text-xs tabular-nums text-text-tertiary">
          <span>
            {headerPoint.label} · {headerPoint.isHome ? 'vs' : '@'} {headerPoint.opponent}
            {headerPoint.score ? ` (${headerPoint.score})` : ''}
          </span>
          <span className="font-semibold text-text-primary">
            {activeMeta.label}: {formatMetric(headerPoint.value, activeMeta.decimals)}
          </span>
        </div>

        <div className="relative h-36 w-full" onMouseLeave={() => setHoverIdx(null)}>
          <svg
            viewBox="0 0 100 100"
            preserveAspectRatio="none"
            className="pointer-events-none h-full w-full overflow-visible"
            role="img"
            aria-label={`${activeMeta.label} form grafiği`}
          >
            <line
              x1="4"
              x2="96"
              y1={avgTopPct}
              y2={avgTopPct}
              className="stroke-text-muted"
              strokeWidth="0.8"
              strokeDasharray="2.5 2.5"
              vectorEffect="non-scaling-stroke"
            />
            <polyline
              fill="none"
              className="stroke-accent-teal"
              strokeWidth="2"
              strokeLinejoin="round"
              strokeLinecap="round"
              vectorEffect="non-scaling-stroke"
              points={pointsAttr}
            />
          </svg>

          {recent.map((point, idx) => {
            const xPct = toXPct(idx);
            const yPct = toYPct(point.value);
            const goodPoint = activeMeta.higherIsBetter ? point.value >= seasonAvg : point.value <= seasonAvg;
            return (
              <ChartPoint
                key={`${point.matchId}-${idx}`}
                xPct={xPct}
                yPct={yPct}
                active={hoverIdx === idx}
                emphasized={idx === recent.length - 1}
                dotClassName={goodPoint ? 'bg-status-success' : 'bg-accent-teal'}
                label={`${point.label} ${point.opponent}: ${formatMetric(point.value, activeMeta.decimals)}`}
                onActivate={() => setHoverIdx(idx)}
                onDeactivate={() => setHoverIdx((cur) => (cur === idx ? null : cur))}
                onClick={onSelectMatch ? () => onSelectMatch(point.match) : undefined}
              />
            );
          })}

          {hoveredPoint && hoverIdx != null && (
            <ChartTooltip xPct={toXPct(hoverIdx)} yPct={toYPct(hoveredPoint.value)}>
              <div className="space-y-1.5 text-xs">
                <div>
                  <p className="font-semibold text-text-primary">
                    {hoveredPoint.label} · {hoveredPoint.isHome ? 'vs' : '@'} {hoveredPoint.opponent}
                    {hoveredPoint.score ? ` (${hoveredPoint.score})` : ''}
                  </p>
                  <p className="tabular-nums text-text-tertiary">
                    {hoveredPoint.date} · {hoveredPoint.minutes}&apos; ({hoveredPoint.started ? 'İlk 11' : 'Yedek'})
                  </p>
                </div>

                <div className="flex items-center gap-3 border-t border-border-light pt-1.5 tabular-nums">
                  {hoveredPoint.rating != null && (
                    <span>
                      <span className="text-text-tertiary">Not </span>
                      <strong className={`font-semibold ${ratingTone(hoveredPoint.rating)}`}>
                        {hoveredPoint.rating.toFixed(1)}
                      </strong>
                    </span>
                  )}
                  {isGk ? (
                    <>
                      {hoveredPoint.conceded != null && (
                        <span>
                          <span className="text-text-tertiary">Yenen </span>
                          <strong className="font-semibold text-text-primary">{hoveredPoint.conceded}</strong>
                        </span>
                      )}
                      {hoveredPoint.conceded === 0 && (
                        <strong className="font-semibold text-status-success-text">Clean sheet</strong>
                      )}
                    </>
                  ) : (
                    <>
                      <span>
                        <span className="text-text-tertiary">Gol </span>
                        <strong className="font-semibold text-text-primary">{hoveredPoint.goals}</strong>
                      </span>
                      <span>
                        <span className="text-text-tertiary">Asist </span>
                        <strong className="font-semibold text-text-primary">{hoveredPoint.assists}</strong>
                      </span>
                      {hoveredPoint.expectedGoals != null && (
                        <span>
                          <span className="text-text-tertiary">xG </span>
                          <strong className="font-semibold text-text-primary">{hoveredPoint.expectedGoals.toFixed(2)}</strong>
                        </span>
                      )}
                    </>
                  )}
                </div>
              </div>
            </ChartTooltip>
          )}
        </div>
      </div>
    </Card>
  );
}
