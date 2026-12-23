/// <reference types="vitest/config" />
import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// En desarrollo, /api se redirige al backend Django para evitar problemas de CORS.
export default defineConfig({
  plugins: [react()],
  server: {
    proxy: {
      '/api': 'http://localhost:8000',
      // Panel de administración de Django (usuarios y plantillas) y sus estáticos.
      // Solo /admin y /admin/...: un '/admin' a secas atraparía también /administracion (la
      // pantalla de React) y al recargar esa página daría 404 en desarrollo.
      // Conserva el origen: si a Django le llega otro puerto que el del navegador, rechaza
      // el inicio de sesión del panel con un 403 (CSRF).
      '^/admin(/|$)': { target: 'http://localhost:8000', changeOrigin: false },
      '/static': 'http://localhost:8000',
    },
  },
  test: {
    environment: 'jsdom',
    setupFiles: './src/test-setup.ts',
  },
})
