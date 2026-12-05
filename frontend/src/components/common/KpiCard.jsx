import React from 'react';
import { Card } from './Card';

const TONES = {
  default: 'text-text-primary',
  positive: 'text-status-success-text',
  negative: 'text-status-error-text',
  accent: 'text-accent-teal',
};

/** Label, value and one meta line. `tone` colors the value: outcomes read in color, never black. */
export default function KpiCard({ label, value, meta, icon: Icon, tone = 'default', title, className = '' }) {
  return (
    <Card padding="none" className={`flex min-w-0 flex-col gap-1 p-4 ${className}`.trim()} title={title}>
      <span className="truncate text-sm text-text-tertiary">{label}</span>
      <span className={`flex items-baseline gap-1.5 text-xl font-semibold tabular-nums sm:text-2xl ${TONES[tone] || TONES.default}`}>
        {value}
        {Icon && <Icon className="h-4 w-4 shrink-0 self-center text-text-tertiary" strokeWidth={1.5} aria-hidden="true" />}
      </span>
      {meta != null && meta !== '' && <span className="text-xs tabular-nums text-text-tertiary sm:truncate">{meta}</span>}
    </Card>
  );
}
