import React, { forwardRef, useId } from 'react';
import { ChevronDown } from 'lucide-react';

export const Select = forwardRef(function Select(
  { label, error, helperText, options, children, id, className = '', containerClassName = 'w-full', disabled = false, ...props },
  ref,
) {
  const generatedId = useId();
  const selectId = id || generatedId;
  const errorId = `${selectId}-error`;
  const helperId = `${selectId}-helper`;

  return (
    <div className={`space-y-1.5 text-left ${containerClassName}`.trim()}>
      {label && (
        <label htmlFor={selectId} className="block text-sm font-medium text-text-primary">
          {label}
        </label>
      )}
      <div className="relative flex items-center">
        <select
          ref={ref}
          id={selectId}
          disabled={disabled}
          aria-invalid={Boolean(error)}
          aria-describedby={error ? errorId : helperText ? helperId : undefined}
          className={`w-full appearance-none rounded border bg-background-primary h-9 pl-3 pr-8 text-sm text-text-primary outline-none transition-colors duration-150 disabled:bg-background-tertiary disabled:opacity-60 cursor-pointer ${
            error
              ? 'border-status-error focus:border-status-error focus:ring-2 focus:ring-status-error-border'
              : 'border-border hover:border-card-border-hover focus:border-border-focus focus:ring-2 focus:ring-border-focus'
          } ${className}`.trim()}
          {...props}
        >
          {options
            ? options.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  {opt.label}
                </option>
              ))
            : children}
        </select>
        <ChevronDown className="pointer-events-none absolute right-2.5 h-4 w-4 text-text-muted" aria-hidden="true" />
      </div>
      {error && (
        <p id={errorId} role="alert" className="text-xs text-status-error-text">
          {error}
        </p>
      )}
      {!error && helperText && (
        <p id={helperId} className="text-xs text-text-muted">
          {helperText}
        </p>
      )}
    </div>
  );
});
