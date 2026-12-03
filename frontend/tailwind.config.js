/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,ts,jsx,tsx}'],
  theme: {
    extend: {
      colors: {
        matte: {
          bg: '#F6F5F1',
          surface: '#FAF9F6',
          subtle: '#EFECE6',
          border: '#E3DFD7',
        },
        ink: {
          950: '#141820',
          900: '#1F242D',
          800: '#2E3542',
          700: '#414A5A',
          600: '#586274',
          500: '#727C8E',
          400: '#959EAE',
          300: '#BCC3CF',
        },
        accent: {
          blue: '#4A6B94',
          'blue-hover': '#3D5A7E',
          'blue-soft': '#EBF0F7',
          lavender: '#7970A6',
          'lavender-hover': '#665D91',
          'lavender-soft': '#F1EFF8',
        },
        status: {
          success: '#2E7D5B',
          'success-soft': '#EBF6F0',
          warning: '#A66E1E',
          'warning-soft': '#FBF4E8',
          danger: '#B4444C',
          'danger-soft': '#FCEEEF',
          info: '#4A6B94',
          'info-soft': '#EBF0F7',
        },
      },
      fontFamily: {
        sans: ['Inter', 'system-ui', '-apple-system', 'sans-serif'],
        mono: ['JetBrains Mono', 'ui-monospace', 'monospace'],
      },
      boxShadow: {
        glass: '0 4px 20px -4px rgba(25, 34, 48, 0.06), 0 1px 3px rgba(25, 34, 48, 0.03)',
        'glass-hover': '0 8px 28px -6px rgba(74, 107, 148, 0.10), 0 2px 6px rgba(25, 34, 48, 0.04)',
        'soft-sm': '0 1px 2px rgba(25, 34, 48, 0.04)',
      },
      borderRadius: {
        xl: '0.875rem',
        '2xl': '1.125rem',
      },
    },
  },
  plugins: [],
};
