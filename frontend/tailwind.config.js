/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,ts,jsx,tsx}'],
  theme: {
    extend: {
      colors: {
        obsidian: '#070708',
        charcoal: '#0D0D10',
        smoked: '#141416',
        elevated: '#1C1C20',
        amberforge: '#FFB020',
        amberdeep: '#D97706',
        ambersoft: '#FFD580',
        steelborder: '#2D2D32',
        steelmint: '#22C55E',
        steelred: '#EF4444',
        nightblue: '#60A5FA',
      },
      fontFamily: {
        display: ['"Space Grotesk"', 'system-ui', 'sans-serif'],
        sans: ['Inter', 'system-ui', 'sans-serif'],
        mono: ['"JetBrains Mono"', 'ui-monospace', 'SFMono-Regular', 'monospace'],
      },
    },
  },
  plugins: [],
};
