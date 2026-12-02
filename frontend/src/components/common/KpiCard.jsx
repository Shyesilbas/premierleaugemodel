import React from 'react';
import { Card } from './Card';

export default function KpiCard({ label, value, meta, icon: Icon, className = '' }) {
  return (
    <Card padding="none" className={`flex min-w-0 flex-col gap-1 p-4 ${className}`.trim()}>
      <span className="truncate text-sm text-text-tertiary">{label}</span>
      <span className="flex items-baseline gap-1.5 text-xl font-semibold tabular-nums text-text-primary">
        {value}
        {Icon && <Icon className="h-4 w-4 shrink-0 self-center text-text-tertiary" strokeWidth={1.5} aria-hidden="true" />}
      </span>
      {meta != null && meta !== '' && <span className="truncate text-xs tabular-nums text-text-tertiary">{meta}</span>}
    </Card>
  );
}
