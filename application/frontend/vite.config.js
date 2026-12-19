import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

// In development, proxy /api to the FastAPI backend (when VITE_USE_MOCK_API=false).
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      '/api': {
        target: 'http://localhost:8000',
        changeOrigin: true,
      },
    },
  },
});
