import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

export default defineConfig({
  plugins: [react(), tailwindcss()],
  // In development the API runs separately (uvicorn on :8000). In production FastAPI serves
  // these built files itself, so the browser talks to one origin and cookies just work.
  server: { proxy: { '/api': 'http://127.0.0.1:8000' } },
})
