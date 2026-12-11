/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {
      fontFamily: {
        sans: ['Inter', 'system-ui', 'sans-serif'],
        mono: ['JetBrains Mono', 'Menlo', 'Monaco', 'Courier New', 'monospace'],
      },
      colors: {
        charcoal: {
          950: '#060608', // Deepest background
          900: '#0a0a0e', // Primary dark background
          850: '#0e0e14', // Elevated surface
          800: '#14141c', // Card background
          750: '#1a1a24', // Card hover / border
          700: '#22222e', // Divider / border
          600: '#323242',
          500: '#525266',
        },
        crimson: {
          50:  '#fff1f2',
          100: '#ffe4e6',
          200: '#fecdd3',
          300: '#fda4af',
          400: '#fb7185',
          500: '#f43f5e',
          600: '#e11d48', // Nexora primary red accent
          700: '#be123c',
          800: '#9f1239',
          900: '#881337',
          950: '#4c0519',
        },
        brand: {
          primary: '#2563eb',
          hover: '#1d4ed8',
          accent: '#0d9488',
          dark: '#eef2f7',
          card: '#eef2f7',
          border: 'rgba(148, 163, 184, 0.25)',
        },
        neu: {
          bg: '#eef2f7',
          panel: '#e4eaf2',
          surface: '#f4f7fb',
          text: '#0f172a',
          muted: '#64748b',
          blue: '#2563eb',
          teal: '#0d9488',
          green: '#16a34a',
          red: '#dc2626',
          amber: '#d97706',
        },
      },
      boxShadow: {
        'neu-raised': '8px 8px 18px #cfd7e3, -8px -8px 18px #ffffff',
        'neu-sm': '4px 4px 10px #d1d9e6, -4px -4px 10px #ffffff',
        'neu-pressed': 'inset 4px 4px 10px #cfd7e3, inset -4px -4px 10px #ffffff',
        'neu-btn': '4px 4px 12px rgba(37, 99, 235, 0.25), -2px -2px 8px #ffffff',
        'card-dark': '8px 8px 18px #cfd7e3, -8px -8px 18px #ffffff',
      },
      animation: {
        'spin-slow': 'spin 1.4s linear infinite',
        'fade-in':   'fadeIn 0.35s cubic-bezier(0.16, 1, 0.3, 1)',
        'pulse-subtle': 'pulseSubtle 3s ease-in-out infinite',
      },
      keyframes: {
        fadeIn: {
          '0%':   { opacity: '0', transform: 'translateY(6px)' },
          '100%': { opacity: '1', transform: 'translateY(0)'   },
        },
        pulseSubtle: {
          '0%, 100%': { opacity: '0.9' },
          '50%': { opacity: '0.6' },
        },
      },
    },
  },
  plugins: [],
};
