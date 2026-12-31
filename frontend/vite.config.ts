import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import path from 'node:path'
import { defineConfig } from 'vite'

export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: { alias: { '@': path.resolve(import.meta.dirname, 'src') } },
  // In development the page runs on :5173 and the Python API on :8000; this forwards /api calls.
  server: { proxy: { '/api': 'http://localhost:8000' } },
})
