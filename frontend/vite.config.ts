import { fileURLToPath } from 'node:url';
import react from '@vitejs/plugin-react';
import { defineConfig } from 'vite';

export default defineConfig({
  plugins: [react()],
  resolve: {
    alias: { '@': fileURLToPath(new URL('./src', import.meta.url)) },
  },
  // One origin, as on the server: cookies work and no CORS is needed.
  server: {
    proxy: { '/api': process.env.API_URL ?? 'http://localhost:8000' },
  },
  preview: {
    proxy: { '/api': process.env.API_URL ?? 'http://localhost:8000' },
  },
});
