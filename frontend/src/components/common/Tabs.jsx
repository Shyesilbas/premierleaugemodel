import React, { useRef } from 'react';

const UNDERLINE_TAB =
  '-mb-px inline-flex shrink-0 items-center gap-1.5 whitespace-nowrap border-b-2 px-1 py-2.5 text-sm font-medium transition-colors duration-150 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-border-focus disabled:cursor-not-allowed disabled:opacity-50';

const SEGMENTED_TAB =
  'inline-flex shrink-0 items-center gap-1.5 whitespace-nowrap rounded-sm px-2.5 py-1 text-sm font-medium tabular-nums transition duration-150 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-border-focus disabled:cursor-not-allowed disabled:opacity-50';

const SEGMENTED_TRACK =
  'scrollbar-none inline-flex max-w-full items-center gap-1 overflow-x-auto rounded border border-border bg-background-secondary p-1';

const segmentedState = (active) =>
  active ? 'bg-background-primary text-text-primary shadow-sm' : 'text-text-secondary hover:text-text-primary';

function Count({ value, active }) {
  return <span className={`tabular-nums ${active ? 'text-text-secondary' : 'text-text-tertiary'}`}>{value}</span>;
}

// Items take `icon` as an element or a lucide component.
function renderIcon(icon) {
  if (!icon) return null;
  if (React.isValidElement(icon)) return icon;
  const Icon = icon;
  return <Icon size={16} strokeWidth={1.5} aria-hidden="true" />;
}

/**
 * Shared tab bar with roving tabindex and arrow-key navigation. The row never wraps: on narrow
 * screens it scrolls sideways and keeps the active tab in view.
 */
export function Tabs({
  items,
  activeKey,
  onChange,
  ariaLabel,
  variant = 'underline',
  bordered = true,
  idPrefix,
  className = '',
}) {
  const refs = useRef([]);
  const enabled = items.map((it, i) => (it.disabled ? -1 : i)).filter((i) => i !== -1);

  const select = (idx) => {
    const item = items[idx];
    if (!item || item.disabled) return;
    onChange(item.id);
    const el = refs.current[idx];
    el?.focus();
    el?.scrollIntoView?.({ block: 'nearest', inline: 'nearest' });
  };

  const onKeyDown = (e, idx) => {
    const pos = enabled.indexOf(idx);
    if (pos === -1) return;
    const next =
      e.key === 'ArrowRight' ? enabled[(pos + 1) % enabled.length]
        : e.key === 'ArrowLeft' ? enabled[(pos - 1 + enabled.length) % enabled.length]
          : e.key === 'Home' ? enabled[0]
            : e.key === 'End' ? enabled[enabled.length - 1]
              : null;
    if (next != null) {
      e.preventDefault();
      select(next);
    }
  };

  const segmented = variant === 'segmented';
  return (
    <div
      role="tablist"
      aria-label={ariaLabel}
      className={`${segmented ? SEGMENTED_TRACK : `scrollbar-none flex gap-5 overflow-x-auto ${bordered ? 'border-b border-border-light' : ''}`} ${className}`.trim()}
    >
      {items.map((item, idx) => {
        const active = item.id === activeKey;
        const state = segmented
          ? segmentedState(active)
          : active
            ? 'border-accent-teal text-text-primary'
            : 'border-transparent text-text-secondary hover:text-text-primary';
        return (
          <button
            key={item.id}
            ref={(el) => {
              refs.current[idx] = el;
            }}
            type="button"
            role="tab"
            id={idPrefix ? `${idPrefix}-${item.id}` : undefined}
            aria-selected={active}
            aria-label={item.ariaLabel}
            tabIndex={active ? 0 : -1}
            disabled={item.disabled}
            onClick={() => select(idx)}
            onKeyDown={(e) => onKeyDown(e, idx)}
            className={`${segmented ? SEGMENTED_TAB : UNDERLINE_TAB} cursor-pointer ${state}`}
          >
            {renderIcon(item.icon)}
            {item.label}
            {item.count != null && item.count !== 0 && <Count value={item.count} active={active} />}
          </button>
        );
      })}
    </div>
  );
}

/** Segmented filter or view switch (buttons with aria-pressed, not tabs). */
export function SegmentedControl({ items, value, onChange, ariaLabel, className = '' }) {
  return (
    <div role="group" aria-label={ariaLabel} className={`${SEGMENTED_TRACK} ${className}`.trim()}>
      {items.map((item) => {
        const active = item.id === value;
        return (
          <button
            key={item.id}
            type="button"
            aria-pressed={active}
            aria-label={item.ariaLabel}
            title={item.title}
            disabled={item.disabled}
            onClick={() => onChange(item.id)}
            className={`${SEGMENTED_TAB} cursor-pointer ${segmentedState(active)}`}
          >
            {renderIcon(item.icon)}
            {item.label}
            {item.count != null && <Count value={item.count} active={active} />}
          </button>
        );
      })}
    </div>
  );
}

export default Tabs;
