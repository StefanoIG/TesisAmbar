/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,jsx}'],
  theme: {
    extend: {
      fontFamily: {
        sans: ['Inter', 'ui-sans-serif', 'system-ui', 'sans-serif'],
      },
      colors: {
        // Teal institucional (no índigo/violeta genérico) + dorado como acento secundario
        // para logros/destacados — identidad propia en vez de la paleta por defecto.
        brand: {
          50: '#effcf9',
          100: '#c9f5ec',
          200: '#94ecdb',
          400: '#2a9d8f',
          500: '#1f8275',
          600: '#176b61',
          700: '#145a52',
          800: '#114942',
          900: '#0d3a34',
          950: '#082723',
        },
        accent: {
          400: '#f2b84b',
          500: '#e8a52e',
          600: '#c98a1f',
          700: '#a16d17',
        },
      },
    },
  },
  plugins: [],
}
