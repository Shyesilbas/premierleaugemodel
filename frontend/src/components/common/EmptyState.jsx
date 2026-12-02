import React from 'react';
import { Inbox } from 'lucide-react';
import { Button } from './Button';

/**
 * Takes the place of the list or section it stands for: icon in a soft circle, title, one line, one CTA.
 * `icon` accepts a lucide component or an element. `bordered={false}` drops the card surface when the
 * empty state already sits inside a card. `action` is a ready-made node for a custom CTA.
 */
export default function EmptyState({
  title,
  description,
  icon,
  actionLabel,
  onAction,
  action = null,
  compact = false,
  bordered = true,
  className = '',
  children,
}) {
  const Icon = typeof icon === 'function' || (icon && icon.$$typeof && icon.render) ? icon : null;
  const iconNode = Icon ? <Icon size={20} strokeWidth={1.5} aria-hidden="true" /> : icon || <Inbox size={20} strokeWidth={1.5} aria-hidden="true" />;
  const body = description ?? children;
  const surface = bordered ? 'rounded border border-border-light bg-background-primary shadow-sm' : '';

  return (
    <div
      className={`flex flex-col items-center justify-center text-center ${surface} ${compact ? 'px-6 py-8' : 'px-6 py-12'} ${className}`.trim()}
    >
      <span className="flex h-10 w-10 items-center justify-center rounded-full bg-background-tertiary text-text-tertiary">
        {iconNode}
      </span>
      {title && <h3 className={`mt-3 font-semibold text-text-primary ${compact ? 'text-sm' : 'text-base'}`}>{title}</h3>}
      {body && <p className={`${title ? 'mt-1' : 'mt-3'} max-w-md text-sm text-text-secondary`}>{body}</p>}
      {actionLabel && onAction ? (
        <div className="mt-5">
          <Button variant="secondary" size="sm" onClick={onAction}>
            {actionLabel}
          </Button>
        </div>
      ) : (
        action && <div className="mt-5">{action}</div>
      )}
    </div>
  );
}

export { EmptyState };
