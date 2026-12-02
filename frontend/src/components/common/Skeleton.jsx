import React from 'react';

export default function Skeleton({ variant = 'rectangular', width, height, className = '', style, ...props }) {
  const variantStyles = {
    text: 'h-3.5 w-full rounded-sm',
    rectangular: 'rounded',
    circular: 'rounded-full',
  }[variant];

  return (
    <div
      aria-hidden="true"
      className={`animate-pulse bg-background-tertiary motion-reduce:animate-none ${variantStyles} ${className}`.trim()}
      style={{ width, height, ...style }}
      {...props}
    />
  );
}

export { Skeleton };
