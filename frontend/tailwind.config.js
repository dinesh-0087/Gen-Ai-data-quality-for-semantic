/** @type {import('tailwindcss').Config} */
export default {
  darkMode: 'class',
  content: ['./index.html', './src/**/*.{js,ts,jsx,tsx}'],
  theme: {
    extend: {
      colors: {
        matte: {
          bg: 'rgb(var(--matte-bg) / <alpha-value>)',
          surface: 'rgb(var(--matte-surface) / <alpha-value>)',
          subtle: 'rgb(var(--matte-subtle) / <alpha-value>)',
          border: 'rgb(var(--matte-border) / <alpha-value>)',
        },
        ink: {
          950: 'rgb(var(--ink-950) / <alpha-value>)',
          900: 'rgb(var(--ink-900) / <alpha-value>)',
          800: 'rgb(var(--ink-800) / <alpha-value>)',
          700: 'rgb(var(--ink-700) / <alpha-value>)',
          600: 'rgb(var(--ink-600) / <alpha-value>)',
          500: 'rgb(var(--ink-500) / <alpha-value>)',
          400: 'rgb(var(--ink-400) / <alpha-value>)',
          300: 'rgb(var(--ink-300) / <alpha-value>)',
        },
        accent: {
          blue: 'rgb(var(--accent-blue) / <alpha-value>)',
          'blue-hover': 'rgb(var(--accent-blue-hover) / <alpha-value>)',
          'blue-soft': 'rgb(var(--accent-blue-soft) / <alpha-value>)',
          lavender: 'rgb(var(--accent-lavender) / <alpha-value>)',
          'lavender-hover': 'rgb(var(--accent-lavender-hover) / <alpha-value>)',
          'lavender-soft': 'rgb(var(--accent-lavender-soft) / <alpha-value>)',
        },
        status: {
          success: 'rgb(var(--status-success) / <alpha-value>)',
          'success-soft': 'rgb(var(--status-success-soft) / <alpha-value>)',
          warning: 'rgb(var(--status-warning) / <alpha-value>)',
          'warning-soft': 'rgb(var(--status-warning-soft) / <alpha-value>)',
          danger: 'rgb(var(--status-danger) / <alpha-value>)',
          'danger-soft': 'rgb(var(--status-danger-soft) / <alpha-value>)',
          info: 'rgb(var(--status-info) / <alpha-value>)',
          'info-soft': 'rgb(var(--status-info-soft) / <alpha-value>)',
        },
      },
      fontFamily: {
        sans: ['Inter', 'system-ui', '-apple-system', 'sans-serif'],
        mono: ['JetBrains Mono', 'ui-monospace', 'monospace'],
      },
      boxShadow: {
        glass: 'var(--shadow-glass)',
        'glass-hover': 'var(--shadow-glass-hover)',
        'soft-sm': 'var(--shadow-soft-sm)',
      },
      borderRadius: {
        xl: '0.875rem',
        '2xl': '1.125rem',
      },
    },
  },
  plugins: [],
};
