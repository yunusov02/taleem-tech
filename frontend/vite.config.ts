import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import react from '@vitejs/plugin-react';
import { defineConfig, type Plugin } from 'vite';

/** sw.js with the list of files that Tizm needs without internet. */
function serviceWorker(): Plugin {
  return {
    name: 'service-worker',
    apply: 'build',
    enforce: 'post',
    generateBundle(_, bundle) {
      // The letters of other languages are loaded if somebody needs them.
      const files = Object.keys(bundle)
        .filter((name) => /\.(js|css|woff2)$/.test(name) && !/-(vietnamese|\w+-ext)-/.test(name))
        .map((name) => `/${name}`)
        .sort();
      const source = `const FILES = ${JSON.stringify(files)};\n${readFileSync('sw.js', 'utf8')}`;
      this.emitFile({ type: 'asset', fileName: 'sw.js', source });
    },
  };
}

const API = process.env.API_URL ?? 'http://localhost:8000';
const PROXY = {
  '/api': API,
  // Public pages of centres are drawn by the server as well: backend/apps/site.
  '^/c/': API,
  // Calls in the browser: infra/asterisk.
  '/phone-ws': { target: process.env.PHONE_URL ?? 'http://localhost:8088', ws: true, rewrite: () => '/ws' },
  // For other AI programs: backend/apps/assistant.
  '^/(mcp$|oauth/|\\.well-known/oauth-)': API,
};

export default defineConfig({
  plugins: [react(), serviceWorker()],
  resolve: {
    alias: { '@': fileURLToPath(new URL('./src', import.meta.url)) },
  },
  // One origin, as on the server: cookies work and no CORS is needed.
  server: {
    proxy: PROXY,
  },
  preview: {
    proxy: PROXY,
  },
});
