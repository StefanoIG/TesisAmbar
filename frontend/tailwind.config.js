/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,jsx}'],
  theme: {
    extend: {
      fontFamily: {
        sans: ['"Inter Variable"', 'Inter', 'ui-sans-serif', 'system-ui', 'sans-serif'],
        display: ['"Fraunces Variable"', 'Fraunces', 'ui-serif', 'Georgia', 'serif'],
      },
      colors: {
        // Superficies y texto: papel cálido, tinta suave, líneas finas.
        paper: '#F7F5F0',
        surface: '#FFFFFF',
        line: { DEFAULT: '#E7E3DA', strong: '#D6D0C4' },
        ink: { DEFAULT: '#2B2A26', muted: '#6B675E', faint: '#9A958A' },
        // Primario: musgo.
        moss: {
          50: '#EEF3EF',
          100: '#D9E5DC',
          200: '#B5CCBC',
          300: '#8CB09A',
          400: '#5F8C72',
          500: '#3D6B52',
          600: '#335A45',
          700: '#2A4A39',
          800: '#213A2D',
          900: '#182A21',
        },
        // Acento (uso escaso): arcilla.
        clay: {
          50: '#FBF0EA',
          100: '#F5DCCE',
          200: '#EBBCA4',
          300: '#DE9873',
          400: '#D07F57',
          500: '#C2683F',
          600: '#A5552F',
          700: '#86441F',
        },
        ochre: { DEFAULT: '#C9A227', 50: '#FAF5E1', 600: '#8A6D12', 700: '#6E560E' },
        plum: { DEFAULT: '#6E4E7A', 50: '#F3EEF5' },
        danger: { DEFAULT: '#B4443A', 50: '#FBEEEC', 700: '#8F342B' },
      },
      boxShadow: {
        // Única sombra permitida: elementos flotantes (tooltips, toasts).
        float: '0 2px 8px rgba(43, 42, 38, 0.08)',
      },
    },
  },
  plugins: [],
}
