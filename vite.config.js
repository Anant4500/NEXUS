import react from '@vitejs/plugin-react';
import { fileURLToPath, URL } from 'node:url';
import { defineConfig } from 'vite';

// https://vitejs.dev/config/
export default defineConfig({
  plugins: [react()],
  resolve: {
    alias: {
      '@': fileURLToPath(new URL('./src', import.meta.url)),
    },
  },
  server: {
    // Only this computer can open the development server.
    host: 'localhost',
    port: 5173,
    strictPort: true,
    // Vite otherwise hands out every file of the project to whoever asks, and
    // the cases with all evidence are in backend/local_data.
    fs: { allow: ['src', 'public', 'node_modules', 'index.html', 'package.json'] },
    cors: false,
    proxy: {
      // Platform API (FastAPI, see backend/): auth, cases, copilot — all
      // under /api/v1 on the backend, proxied straight through.
      '/api': {
        target: process.env.VITE_CNA_TARGET || 'http://127.0.0.1:8001',
        changeOrigin: true,
      },
    },
  },
  build: {
    rollupOptions: {
      output: {
        manualChunks: {
          'vendor-react': ['react', 'react-dom', 'react-router-dom'],
          'vendor-graph': ['reactflow', 'd3-force'],
          'vendor-map': ['leaflet', 'react-leaflet'],
        },
      },
    },
  },
});
