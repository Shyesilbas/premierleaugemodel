import React from 'react';
import { CloudOff, RotateCw } from 'lucide-react';
import { Button } from './Button';

/**
 * Error state for content that failed to load. It takes the place of the section, like EmptyState,
 * instead of a red banner: neutral surface, one error-tinted icon, a short reason and a retry button.
 * `size="compact"` is a single row for small panels (a tab, a sidebar block, a list inside a card).
 */
export default function InlineError({
  message,
  title = 'Veriler yüklenemedi',
  onRetry,
  size = 'compact',
  bordered = true,
  className = '',
}) {
  const surface = bordered ? 'rounded border border-border-light bg-background-primary shadow-sm' : '';
  const icon = (
    <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-status-error-bg text-status-error-text">
      <CloudOff size={20} strokeWidth={1.5} aria-hidden="true" />
    </span>
  );
  const retry = onRetry && (
    <Button
      variant="secondary"
      size="sm"
      onClick={onRetry}
      leftIcon={<RotateCw size={14} strokeWidth={1.5} aria-hidden="true" />}
      className="shrink-0"
    >
      Tekrar dene
    </Button>
  );

  if (size === 'compact') {
    return (
      // flex-wrap instead of a viewport breakpoint: in a narrow column the retry button drops below.
      <div role="alert" className={`flex flex-wrap items-center gap-3 p-4 text-left ${surface} ${className}`.trim()}>
        <div className="flex min-w-0 flex-1 basis-56 items-start gap-3">
          {icon}
          <div className="min-w-0">
            <p className="text-sm font-medium text-text-primary">{title}</p>
            {message && <p className="text-sm text-text-secondary">{message}</p>}
          </div>
        </div>
        {retry}
      </div>
    );
  }

  return (
    <div role="alert" className={`flex flex-col items-center px-6 py-10 text-center ${surface} ${className}`.trim()}>
      {icon}
      <p className="mt-3 text-base font-semibold text-text-primary">{title}</p>
      {message && <p className="mt-1 max-w-md text-sm text-text-secondary">{message}</p>}
      {retry && <div className="mt-5">{retry}</div>}
    </div>
  );
}

export { InlineError };
