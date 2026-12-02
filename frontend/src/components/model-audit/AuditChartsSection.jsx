import React, { useState } from 'react';
import { Card } from '../common/Card';
import { ChartPoint, ChartTooltip } from '../common/ChartTooltip';
import { formatIsoDate } from '../../utils/dateFormatters';

const pct = (v, digits = 0) => `%${Number(v).toFixed(digits)}`;
const signed = v => `${v >= 0 ? '+' : ''}${v.toFixed(1)}`;

/** Card with y ticks, a bordered plot, x ticks, legend and a one-line summary (nbaModelApp PaperCharts layout). */
function ChartFrame({ title, description, summary, yTicks, xTicks, legend, children }) {
  return (
    <Card padding="md" className="space-y-3">
      <div>
        <h2 className="text-sm font-semibold text-text-primary">{title}</h2>
        <p className="text-xs text-text-secondary">{description}</p>
      </div>
      <figure className="m-0" role="img" aria-label={`${title}. ${summary}`}>
        <div className="flex gap-2">
          <div className="flex h-44 w-8 flex-col justify-between text-right text-xs tabular-nums text-text-secondary" aria-hidden="true">
            {yTicks.map(t => <span key={t}>{t}</span>)}
          </div>
          <div className="relative h-44 flex-1 border-b border-l border-border">{children}</div>
        </div>
        <div className="mt-1.5 flex justify-between pl-10 text-xs tabular-nums text-text-secondary" aria-hidden="true">
          {xTicks.map(t => <span key={t}>{t}</span>)}
        </div>
      </figure>
      {legend}
      <p className="border-t border-border-light pt-2.5 text-xs tabular-nums text-text-secondary">{summary}</p>
    </Card>
  );
}

function Legend({ items }) {
  return (
    <ul className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-text-secondary">
      {items.map(i => (
        <li key={i.label} className="flex items-center gap-1.5">
          <span className={`h-0.5 w-4 ${i.className}`} aria-hidden="true" />
          {i.label}
        </li>
      ))}
    </ul>
  );
}

function EmptyChart({ title, text }) {
  return (
    <Card padding="md" className="space-y-1">
      <h2 className="text-sm font-semibold text-text-primary">{title}</h2>
      <p className="text-xs text-text-secondary">{text}</p>
    </Card>
  );
}

function TooltipRow({ dotClassName, label, value, strong = false }) {
  return (
    <div className="flex items-center justify-between gap-4">
      <dt className="flex items-center gap-1.5 text-text-secondary">
        {dotClassName && <span className={`h-1.5 w-1.5 rounded-full ${dotClassName}`} aria-hidden="true" />}
        {label}
      </dt>
      <dd className={strong ? 'font-semibold text-text-primary' : 'text-text-secondary'}>{value}</dd>
    </div>
  );
}

const MIN_WINDOW = 10;

function RollingAccuracyChart({ points: raw }) {
  const [active, setActive] = useState(null);
  const title = 'Kayan 1X2 doğruluk';
  // Short early windows swing wildly; start once the window holds MIN_WINDOW matches.
  // One point per gameweek (the window after its last match), so the line stays calm all season.
  const eligible = raw.filter(p => (p.window_size ?? p.index) >= MIN_WINDOW);
  const points = eligible.filter((p, i) => i === eligible.length - 1 || eligible[i + 1].gameweek !== p.gameweek);
  if (points.length < 2) {
    return <EmptyChart title={title} text={`Kayan grafik için en az iki haftada ${MIN_WINDOW} tamamlanmış maç gerekir.`} />;
  }

  const homeOf = p => p.rolling_home_baseline ?? p.home_baseline_acc;
  const values = points.flatMap(p => [p.rolling_acc, homeOf(p)]);
  const lo = Math.max(0, Math.floor((Math.min(...values) - 5) / 5) * 5);
  const hi = Math.min(100, Math.max(Math.ceil((Math.max(...values) + 5) / 5) * 5, lo + 20));
  const x = i => (i / (points.length - 1)) * 100;
  const y = v => (1 - (v - lo) / (hi - lo)) * 100;
  const line = key => points.map((p, i) => `${x(i).toFixed(2)},${y(key(p)).toFixed(2)}`).join(' ');
  const last = points[points.length - 1];
  const edge = last.rolling_acc - homeOf(last);
  const windowSize = last.window_size ?? 20;

  return (
    <ChartFrame
      title={title}
      description={`Son ${windowSize} maçın kayan ortalaması ve aynı penceredeki ev sahibi kazanma oranı.`}
      summary={`Son nokta (${last.label}): model ${pct(last.rolling_acc, 1)}, ev sahibi tabanı ${pct(homeOf(last), 1)}, fark ${signed(edge)} puan. Sezon geneli ${pct(last.cumulative_acc, 1)}.`}
      yTicks={[pct(hi), pct((hi + lo) / 2), pct(lo)]}
      xTicks={[points[0].label, last.label]}
      legend={<Legend items={[{ label: 'Model', className: 'bg-accent-teal' }, { label: 'Ev sahibi tabanı', className: 'bg-text-muted' }]} />}
    >
      <svg viewBox="0 0 100 100" preserveAspectRatio="none" className="absolute inset-0 h-full w-full overflow-visible" aria-hidden="true">
        <line x1="0" x2="100" y1="50" y2="50" className="stroke-border-light" strokeWidth="1" vectorEffect="non-scaling-stroke" />
        <polyline points={line(homeOf)} fill="none" className="stroke-text-muted" strokeWidth="2" strokeDasharray="4 3" vectorEffect="non-scaling-stroke" />
        <polyline points={line(p => p.rolling_acc)} fill="none" className="stroke-accent-teal" strokeWidth="2" vectorEffect="non-scaling-stroke" />
      </svg>
      {points.map((p, i) => (
        <ChartPoint
          key={p.match_id ?? p.index}
          xPct={x(i)}
          yPct={100 - y(p.rolling_acc)}
          active={active === i}
          emphasized={i === points.length - 1}
          label={`${p.label}${p.home_name ? `, ${p.home_name} ${p.score ?? ''} ${p.away_name}` : ''}: model ${pct(p.rolling_acc, 1)}, ev sahibi ${pct(homeOf(p), 1)}`}
          onActivate={() => setActive(i)}
          onDeactivate={() => setActive(null)}
        />
      ))}
      {active != null && points[active] && (() => {
        const p = points[active];
        const diff = p.rolling_acc - homeOf(p);
        return (
          <ChartTooltip xPct={x(active)} yPct={100 - y(p.rolling_acc)}>
            <p className="text-xs tabular-nums text-text-tertiary">
              Hafta {p.gameweek} sonu{p.match_date ? ` · ${formatIsoDate(p.match_date)}` : ''}
            </p>
            {p.home_name && (
              <p className="mt-0.5 text-sm text-text-primary">
                <span className="text-text-tertiary">Son maç: </span>
                <span className={`font-medium ${p.hit_1x2 ? 'text-status-success-text' : 'text-status-error-text'}`}>
                  {p.home_name} <span className="tabular-nums">{p.score}</span> {p.away_name}
                </span>
              </p>
            )}
            <dl className="mt-1.5 space-y-1 text-sm tabular-nums">
              <TooltipRow dotClassName="bg-accent-teal" label="Model" value={pct(p.rolling_acc, 1)} strong />
              <TooltipRow dotClassName="bg-text-muted" label="Ev sahibi tabanı" value={pct(homeOf(p), 1)} />
            </dl>
            <p className="mt-1.5 flex justify-between gap-4 border-t border-border-light pt-1.5 text-xs tabular-nums">
              <span className={diff >= 0 ? 'font-medium text-status-success-text' : 'font-medium text-status-error-text'}>
                {signed(diff)} puan
              </span>
              <span className="text-text-tertiary">
                {Math.round(((p.window_size ?? windowSize) * p.rolling_acc) / 100)}/{p.window_size ?? windowSize} doğru
              </span>
            </p>
          </ChartTooltip>
        );
      })()}
    </ChartFrame>
  );
}

function CalibrationChart({ bands }) {
  const [active, setActive] = useState(null);
  const title = 'Canlı güven kalibrasyonu';
  const usable = bands.filter(b => (b.count || 0) > 0);
  if (usable.length === 0) {
    return <EmptyChart title={title} text="Kalibrasyon bantları için tamamlanmış maç yok." />;
  }

  const total = usable.reduce((n, b) => n + b.count, 0);
  const gap = usable.reduce((n, b) => n + Math.abs(b.actual_accuracy - b.avg_confidence) * b.count, 0) / total;
  const lo = 20;
  const hi = 100;
  const pos = v => ((Math.min(Math.max(v, lo), hi) - lo) / (hi - lo)) * 100;

  return (
    <ChartFrame
      title={title}
      description="Modelin verdiği güven ile gerçekleşen isabet; kesikli çizgi kusursuz kalibrasyon."
      summary={`${usable.length} bant, ${total} maç. Ağırlıklı ortalama sapma ${gap.toFixed(1)} puan.`}
      yTicks={[pct(hi), pct((hi + lo) / 2), pct(lo)]}
      xTicks={[pct(lo), pct((hi + lo) / 2), pct(hi)]}
    >
      <svg viewBox="0 0 100 100" preserveAspectRatio="none" className="absolute inset-0 h-full w-full overflow-visible" aria-hidden="true">
        <line x1="0" y1="100" x2="100" y2="0" className="stroke-text-muted" strokeWidth="1" strokeDasharray="4 3" vectorEffect="non-scaling-stroke" />
      </svg>
      {usable.map((b, i) => (
        <ChartPoint
          key={b.label}
          xPct={pos(b.avg_confidence)}
          yPct={pos(b.actual_accuracy)}
          active={active === i}
          label={`${b.label}: model ${pct(b.avg_confidence, 1)}, isabet ${pct(b.actual_accuracy, 1)}, ${b.count} maç`}
          onActivate={() => setActive(i)}
          onDeactivate={() => setActive(null)}
        />
      ))}
      {active != null && usable[active] && (() => {
        const b = usable[active];
        const diff = b.actual_accuracy - b.avg_confidence;
        const calibrated = Math.abs(diff) <= 5;
        return (
          <ChartTooltip xPct={pos(b.avg_confidence)} yPct={pos(b.actual_accuracy)}>
            <p className="text-xs tabular-nums text-text-tertiary">Güven aralığı {b.label}</p>
            <dl className="mt-1.5 space-y-1 text-sm tabular-nums">
              <TooltipRow label="Modelin verdiği" value={pct(b.avg_confidence, 1)} />
              <TooltipRow label="Gerçekleşen" value={pct(b.actual_accuracy, 1)} strong />
            </dl>
            <p className="mt-1.5 flex justify-between gap-4 border-t border-border-light pt-1.5 text-xs tabular-nums">
              <span className={calibrated ? 'font-medium text-status-success-text' : 'font-medium text-status-warning-text'}>
                {calibrated ? 'Kalibre' : diff > 0 ? `${diff.toFixed(1)} puan temkinli` : `${Math.abs(diff).toFixed(1)} puan iddialı`}
              </span>
              <span className="text-text-tertiary">{b.count} maç</span>
            </p>
          </ChartTooltip>
        );
      })()}
    </ChartFrame>
  );
}

function CalibrationTable({ bands }) {
  if (bands.length === 0) return null;
  return (
    <Card padding="none" className="overflow-hidden">
      <div className="overflow-x-auto">
        <table className="w-full text-left text-sm">
          <thead className="border-b border-border-light bg-background-secondary text-xs text-text-tertiary">
            <tr>
              <th scope="col" className="px-4 py-2.5 font-medium">Güven bandı</th>
              <th scope="col" className="px-4 py-2.5 text-right font-medium">Maç</th>
              <th scope="col" className="px-4 py-2.5 text-right font-medium">Ort. güven</th>
              <th scope="col" className="px-4 py-2.5 text-right font-medium">Gerçek isabet</th>
              <th scope="col" className="px-4 py-2.5 text-right font-medium">Fark</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-border-light tabular-nums">
            {bands.map(b => {
              const diff = b.actual_accuracy - b.avg_confidence;
              const tone = Math.abs(diff) <= 5 ? 'text-status-success-text' : diff > 0 ? 'text-text-secondary' : 'text-status-error-text';
              return (
                <tr key={b.label}>
                  <td className="px-4 py-2 font-medium text-text-primary">{b.label}</td>
                  <td className="px-4 py-2 text-right text-text-secondary">{b.count}</td>
                  <td className="px-4 py-2 text-right text-text-secondary">{pct(b.avg_confidence, 1)}</td>
                  <td className="px-4 py-2 text-right font-medium text-text-primary">{pct(b.actual_accuracy, 1)}</td>
                  <td className={`px-4 py-2 text-right font-medium ${tone}`}>{signed(diff)}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </Card>
  );
}

export default function AuditChartsSection({ rollingAccuracy = [], calibrationBands = [] }) {
  return (
    <div className="space-y-4">
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <RollingAccuracyChart points={rollingAccuracy} />
        <CalibrationChart bands={calibrationBands} />
      </div>
      <CalibrationTable bands={calibrationBands} />
    </div>
  );
}
