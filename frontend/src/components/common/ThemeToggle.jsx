import React from 'react';
import { Moon, Sun } from 'lucide-react';
import { useTheme } from '../../context/themeState';

export default function ThemeToggle() {
  const { theme, toggleTheme } = useTheme();
  const label = theme === 'dark' ? 'Tema değiştir (Açık tema)' : 'Tema değiştir (Koyu tema)';

  return (
    <button
      type="button"
      onClick={toggleTheme}
      aria-label={label}
      title={label}
      className="inline-flex h-9 w-9 cursor-pointer items-center justify-center rounded border border-border-light bg-background-primary text-text-secondary shadow-sm transition-colors duration-150 hover:bg-background-tertiary hover:text-text-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-border-focus"
    >
      {theme === 'dark' ? (
        <Sun size={16} strokeWidth={1.5} className="text-status-warning-text" aria-hidden="true" />
      ) : (
        <Moon size={16} strokeWidth={1.5} aria-hidden="true" />
      )}
    </button>
  );
}
