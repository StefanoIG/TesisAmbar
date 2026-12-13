/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,jsx}'],
  theme: {
    extend: {
      fontFamily: {
        sans: ['Inter', 'ui-sans-serif', 'system-ui', 'sans-serif'],
      },
      colors: {
        brand: {
          50: '#f4f6ff',
          100: '#e9edff',
          200: '#d7dcff',
          400: '#7b61ff',
          500: '#667eea',
          600: '#5566d6',
          700: '#4d5bd1',
          800: '#4338a3',
          900: '#312e81',
        },
      },
    },
  },
  plugins: [],
}
