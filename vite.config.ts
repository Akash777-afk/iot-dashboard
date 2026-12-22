import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import { viteSingleFile } from 'vite-plugin-singlefile'

// FastAPI backend (see backend/README.md). 127.0.0.1 rather than "localhost": Node resolves
// localhost to IPv6 ::1 first, while uvicorn listens on IPv4 by default.
const API_TARGET = process.env.API_TARGET || 'http://127.0.0.1:8000'

// https://vitejs.dev/config/
export default defineConfig({
  plugins: [react(), viteSingleFile()],
  server: {
    port: Number(process.env.PORT) || 5173,
    proxy: { '/api': API_TARGET },
  },
  preview: {
    proxy: { '/api': API_TARGET },
  },
})
