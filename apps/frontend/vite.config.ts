import react from '@vitejs/plugin-react';
import tailwind from '@tailwindcss/vite';
import { defineConfig } from 'vite';

const backend = process.env.PEAKCLIP_LOCAL_API ?? 'http://127.0.0.1:8000';

export default defineConfig({
  plugins: [react(), tailwind()],
  server: { proxy: { '/api': backend, '/media': backend } },
  build: { chunkSizeWarningLimit: 700 },
});
