/**
 * A chart mark that can be hovered, focused or tapped. The visible dot stays small; the button
 * around it is 32px so it is easy to hit on touch screens. Positions are percentages of the plot.
 * Same component as nbaModelApp/frontend/src/components/common/ChartTooltip.tsx.
 */
export function ChartPoint({
  xPct,
  yPct,
  active,
  emphasized = false,
  label,
  onActivate,
  onDeactivate,
  onClick,
  dotClassName = 'bg-accent-teal',
}) {
  return (
    <button
      type="button"
      aria-label={label}
      aria-pressed={active}
      onMouseEnter={onActivate}
      onMouseLeave={onDeactivate}
      onFocus={onActivate}
      onBlur={onDeactivate}
      onClick={() => {
        onActivate?.();
        onClick?.();
      }}
      className="absolute flex h-8 w-8 -translate-x-1/2 translate-y-1/2 cursor-pointer items-center justify-center rounded-full focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-border-focus"
      style={{ left: `${xPct}%`, bottom: `${yPct}%` }}
    >
      <span
        className={`rounded-full transition-transform duration-150 ${dotClassName} ${
          active ? 'h-3 w-3 ring-2 ring-background-primary' : emphasized ? 'h-2.5 w-2.5 ring-2 ring-background-primary' : 'h-2 w-2'
        }`}
      />
    </button>
  );
}

/**
 * Floating card for the active chart point. Near the left or right edge it anchors to that side;
 * in the upper part of the plot it opens below the point so it never leaves the chart area.
 */
export function ChartTooltip({ xPct, yPct, children }) {
  return (
    <div
      role="tooltip"
      className={`pointer-events-none absolute z-dropdown w-max min-w-40 max-w-64 rounded border border-border bg-background-primary px-3 py-2 text-left shadow-md ${
        xPct < 20 ? '-translate-x-3' : xPct > 80 ? 'translate-x-3' : '-translate-x-1/2'
      }`}
      style={{
        ...(xPct > 80 ? { right: `${100 - xPct}%` } : { left: `${xPct}%` }),
        ...(yPct > 55 ? { top: `calc(${100 - yPct}% + 0.875rem)` } : { bottom: `calc(${yPct}% + 0.875rem)` }),
      }}
    >
      {children}
    </div>
  );
}
