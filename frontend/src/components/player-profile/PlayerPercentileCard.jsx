import React, { useMemo } from 'react';
import { formatSeasonLabel } from '../../utils/dateFormatters';
import { computePlayerPercentiles } from '../../utils/playerPercentiles';
import { Card } from '../common/Card';

function barFillClass(pct) {
  if (pct >= 75) return 'bg-status-success';
  if (pct < 35) return 'bg-status-error';
  return 'bg-accent-teal';
}

function pctTextClass(pct) {
  if (pct >= 75) return 'text-status-success-text';
  if (pct < 35) return 'text-status-error-text';
  return 'text-text-primary';
}

export default function PlayerPercentileCard({ player, compareData, season }) {
  const result = useMemo(
    () => computePlayerPercentiles(player, compareData, season),
    [player, compareData, season],
  );

  if (!result || result.items.length === 0) return null;

  const seasonLabel = season === 'all' ? 'Tüm sezonlar' : formatSeasonLabel(season, '/');

  return (
    <Card padding="md" className="space-y-4">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <div>
          <h2 className="text-sm font-semibold text-text-primary">Mevki içi yüzdelik dilim</h2>
          <p className="text-xs tabular-nums text-text-tertiary">
            {seasonLabel} · {result.positionLabel} içinde ({result.peerCount} oyuncu
            {result.minMinutes > 1 ? `, en az ${result.minMinutes} dk` : ''})
          </p>
        </div>
        <span className="text-xs text-text-muted">Yüksek = mevkide daha üst sırada</span>
      </div>

      <div className="grid grid-cols-1 gap-x-8 gap-y-3.5 border-t border-border-light pt-3.5 sm:grid-cols-2">
        {result.items.map((item) => (
          <div key={item.key} className="space-y-1.5">
            <div className="flex items-baseline justify-between gap-2 text-xs">
              <span className="truncate font-medium text-text-secondary">{item.label}</span>
              <span className="flex shrink-0 items-baseline gap-2 tabular-nums">
                <span className="font-semibold text-text-primary">{item.display}</span>
                <span className={`min-w-8 text-right font-semibold ${pctTextClass(item.percentile)}`}>
                  %{item.percentile}
                </span>
              </span>
            </div>
            <div
              className="h-1.5 w-full overflow-hidden rounded-full bg-background-tertiary"
              role="progressbar"
              aria-valuenow={item.percentile}
              aria-valuemin={0}
              aria-valuemax={100}
              aria-label={`${item.label}: yüzde ${item.percentile}`}
            >
              <div
                className={`h-full rounded-full transition-all duration-300 ${barFillClass(item.percentile)}`}
                style={{ width: `${item.percentile}%` }}
              />
            </div>
          </div>
        ))}
      </div>
    </Card>
  );
}
