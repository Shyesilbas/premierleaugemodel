import React from 'react';

export function Badge({ variant = 'neutral', size = 'md', dot = false, className = '', children, ...props }) {
  const sizeStyles = {
    sm: 'px-1.5 py-0.5 text-xs leading-tight',
    md: 'px-2 py-0.5 text-xs font-medium',
  }[size];

  const variantStyles = {
    neutral: 'border border-border bg-background-secondary text-text-secondary',
    success: 'border border-status-success-border bg-status-success-bg text-status-success-text',
    error: 'border border-status-error-border bg-status-error-bg text-status-error-text',
    warning: 'border border-status-warning-border bg-status-warning-bg text-status-warning-text',
    info: 'border border-status-info-border bg-status-info-bg text-status-info-text',
    primary: 'border border-accent-teal bg-accent-teal-50 text-accent-teal-800',
  }[variant];

  const dotColors = {
    neutral: 'bg-text-muted',
    success: 'bg-status-success',
    error: 'bg-status-error',
    warning: 'bg-status-warning',
    info: 'bg-status-info',
    primary: 'bg-accent-teal',
  }[variant];

  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-sm ${sizeStyles} ${variantStyles} ${className}`.trim()}
      {...props}
    >
      {dot && <span className={`h-1.5 w-1.5 rounded-full ${dotColors}`} aria-hidden="true" />}
      <span>{children}</span>
    </span>
  );
}

export default Badge;
