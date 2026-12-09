/** @type {import('tailwindcss').Config} */
// Token names and values match nbaModelApp/frontend/tailwind.config.js; football-only additions sit at the end.
export default {
  darkMode: 'class',
  content: [
    './index.html',
    './src/**/*.{js,ts,jsx,tsx}',
  ],
  theme: {
    extend: {
      // dialog panels take the height cap of their positioned wrapper (Safari collapses a percentage there)
      maxHeight: { inherit: 'inherit' },
      colors: {
        primary: {
          DEFAULT: 'var(--color-primary)',
          hover: 'var(--color-primary-hover)',
        },
        background: {
          page: 'var(--color-bg-page)',
          media: 'var(--color-bg-media)',
          primary: 'var(--color-bg-primary)',
          secondary: 'var(--color-bg-secondary)',
          tertiary: 'var(--color-bg-tertiary)',
        },
        text: {
          primary: 'var(--color-text-primary)',
          secondary: 'var(--color-text-secondary)',
          tertiary: 'var(--color-text-tertiary)',
          muted: 'var(--color-text-muted)',
          link: 'var(--color-text-link)',
          linkHover: 'var(--color-text-link-hover)',
          inverse: 'var(--color-text-on-primary)',
        },
        accent: {
          teal: {
            DEFAULT: 'var(--color-accent-teal)',
            50: 'var(--color-accent-teal-50)',
            800: 'var(--color-accent-teal-800)',
          },
        },
        border: {
          DEFAULT: 'var(--color-border)',
          light: 'var(--color-border-light)',
          focus: 'var(--color-border-focus)',
        },
        'card-border-hover': 'var(--color-border-hover)',
        status: {
          ...Object.fromEntries(
            ['success', 'error', 'warning', 'info'].map((s) => [
              s,
              {
                DEFAULT: `var(--color-status-${s})`,
                bg: `var(--color-status-${s}-bg)`,
                text: `var(--color-status-${s}-text)`,
                border: `var(--color-status-${s}-border)`,
              },
            ]),
          ),
          draw: 'var(--color-status-draw)',
        },
        // Football booking colour (yellow card); red cards use status-error.
        'booking-yellow': 'var(--color-booking-yellow)',
        pitch: {
          DEFAULT: 'var(--color-pitch)',
          line: 'var(--color-pitch-line)',
        },
      },
      borderRadius: {
        sm: '6px',
        DEFAULT: '8px',
        md: '12px',
        full: '9999px',
      },
      fontFamily: {
        sans: ['"Plus Jakarta Sans"', 'Inter', 'system-ui', 'sans-serif'],
      },
      // Premium scale: 15px UI text, 13px captions, display sizes with negative tracking built in.
      fontSize: {
        xs: ['0.8125rem', { lineHeight: '1.125rem' }],
        sm: ['0.9375rem', { lineHeight: '1.375rem' }],
        base: ['1rem', { lineHeight: '1.625rem' }],
        lg: ['1.125rem', { lineHeight: '1.75rem', letterSpacing: '-0.005em' }],
        xl: ['1.3125rem', { lineHeight: '1.875rem', letterSpacing: '-0.01em' }],
        '2xl': ['1.75rem', { lineHeight: '2.25rem', letterSpacing: '-0.015em' }],
        '3xl': ['2.25rem', { lineHeight: '2.625rem', letterSpacing: '-0.02em' }],
        '4xl': ['2.875rem', { lineHeight: '3.25rem', letterSpacing: '-0.025em' }],
      },
      // Resting cards use shadow-sm plus a light border; hover and floating surfaces use shadow-md.
      boxShadow: {
        sm: 'var(--shadow-sm)',
        DEFAULT: 'var(--shadow-sm)',
        md: 'var(--shadow-md)',
      },
      zIndex: {
        sticky: '10',
        header: '30',
        dropdown: '50',
        modal: '100',
        tooltip: '1000',
      },
      aspectRatio: {
        pitch: '68 / 105',
        'pitch-wide': '105 / 68',
      },
      gridTemplateColumns: {
        versus: '1fr auto 1fr',
        'compare-row': 'minmax(0, 1fr) 7.5rem minmax(0, 1fr)',
        'compare-row-wide': 'minmax(0, 1fr) 11rem minmax(0, 1fr)',
        'manager-table': 'minmax(9rem, 1.5fr) repeat(6, minmax(3.25rem, 1fr))',
      },
    },
  },
  plugins: [],
};
