/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        brand: { 50: '#EEF4FF', 100: '#E0EAFF', 200: '#C7D7FE', 500: '#2970FF', 600: '#155EEF', 700: '#004EEB', 900: '#0B1F4D' },
        ink: { DEFAULT: '#0F1B3D', soft: '#475467', muted: '#667085' },
        safe: { 50: '#ECFDF3', 100: '#DCFCE7', 600: '#16A34A', 700: '#15803D' },
        amber: { 50: '#FFFAEB', 100: '#FEF0C7', 500: '#F79009', 600: '#DC6803', 700: '#B54708' },
        danger: { 50: '#FEF3F2', 100: '#FEE4E2', 600: '#D92D20', 700: '#B42318' },
        // Warm paper tones for sections and document mock-ups.
        paper: { 50: '#FBF9F4', 100: '#F5F1E8', 200: '#E9E2D2', 300: '#D8CEB8' },
        marker: '#FDE68A',
      },
      fontFamily: {
        sans: ['"IBM Plex Sans"', 'system-ui', 'Segoe UI', 'sans-serif'],
        display: ['"Plus Jakarta Sans"', 'system-ui', 'Segoe UI', 'sans-serif'],
        mono: ['"IBM Plex Mono"', 'ui-monospace', 'Consolas', 'monospace'],
        hand: ['Caveat', '"Segoe Print"', 'cursive'],
      },
      boxShadow: {
        card: '0 1px 0 rgba(15,27,61,.04), 0 1px 3px rgba(15,27,61,.06)',
        paper: '0 1px 1px rgba(60,40,10,.06), 0 12px 24px -8px rgba(60,40,10,.18), 0 30px 60px -20px rgba(15,27,61,.18)',
        press: '0 2px 0 #0B1F4D',
      },
    },
  },
  plugins: [],
}
