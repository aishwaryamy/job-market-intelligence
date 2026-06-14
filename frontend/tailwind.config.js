/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,jsx}'],
  theme: {
    extend: {
      fontFamily: {
        sans: ['Inter', 'system-ui', 'sans-serif'],
        mono: ['JetBrains Mono', 'monospace'],
      },
      colors: {
        brand: {
          50: '#f0f4ff',
          100: '#dce6ff',
          500: '#4f6ef7',
          600: '#3b5bdb',
          700: '#2f4ac5',
          900: '#1a2b6b',
        },
        surface: {
          0: '#ffffff',
          1: '#f8f9fc',
          2: '#f1f3f9',
          3: '#e8ebf5',
        },
      },
    },
  },
  plugins: [],
}
