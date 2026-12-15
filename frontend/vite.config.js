import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

const BACKEND_TARGET = 'http://127.0.0.1:8000'

export default defineConfig({
  plugins: [react()],
  server: {
    proxy: {
      '/api': { target: BACKEND_TARGET, changeOrigin: true },
      '/auth': { target: BACKEND_TARGET, changeOrigin: true },
      '/estudiante': { target: BACKEND_TARGET, changeOrigin: true },
      '/docente': { target: BACKEND_TARGET, changeOrigin: true },
      '/periodos': { target: BACKEND_TARGET, changeOrigin: true },
      '/admin': { target: BACKEND_TARGET, changeOrigin: true },
      '/chatbot': { target: BACKEND_TARGET, changeOrigin: true },
      '/asistente': { target: BACKEND_TARGET, changeOrigin: true },
      '/juegos': { target: BACKEND_TARGET, changeOrigin: true },
      '/sistema': { target: BACKEND_TARGET, changeOrigin: true },
      '/integraciones': { target: BACKEND_TARGET, changeOrigin: true },
      '/ws': { target: BACKEND_TARGET, ws: true, changeOrigin: true },
    },
  },
})
