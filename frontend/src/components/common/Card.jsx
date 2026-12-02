import React, { forwardRef } from 'react';

// Cards sit on the page canvas and separate by tone and shadow, so the edge stays light.
export const Card = forwardRef(function Card(
  { as: Component = 'div', hoverable = false, padding = 'md', className = '', children, ...props },
  ref,
) {
  const paddingStyles = {
    none: '',
    sm: 'p-3',
    md: 'p-4 sm:p-5',
    lg: 'p-6',
  }[padding];

  const hoverStyles = hoverable
    ? 'transition duration-150 hover:border-border hover:shadow-md cursor-pointer'
    : '';

  return (
    <Component
      ref={ref}
      className={`rounded border border-border-light bg-background-primary shadow-sm ${paddingStyles} ${hoverStyles} ${className}`.trim()}
      {...props}
    >
      {children}
    </Component>
  );
});

export default Card;
