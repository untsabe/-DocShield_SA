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
      },
      fontFamily: { sans: ['Inter', 'system-ui', 'Segoe UI', 'sans-serif'] },
      boxShadow: { card: '0 1px 2px rgba(16,24,40,.04), 0 4px 16px rgba(16,24,40,.06)' },
    },
  },
  plugins: [],
}
