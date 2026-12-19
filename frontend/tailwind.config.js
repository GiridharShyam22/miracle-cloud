/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,ts,jsx,tsx}'],
  theme: {
    extend: {
      colors: {
        nimbus: {
          primary: '#181818',
          secondary: '#3F3F3F',
          accent: '#737373',
          surface: '#FFFFFF',
          canvas: '#F6F6F4',
          border: '#E5E5E2',
        },
      },
      fontFamily: {
        sans: ['Inter Variable', 'Inter', 'system-ui', '-apple-system', 'Segoe UI', 'Roboto', 'sans-serif'],
      },
    },
  },
  plugins: [],
}
