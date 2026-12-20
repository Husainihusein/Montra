import path from 'node:path'

import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { searchForWorkspaceRoot } from 'vite'
import { defineConfig } from 'vitest/config'

// https://vite.dev/config/
export default defineConfig(({ mode }) => ({
  plugins: [react(), tailwindcss()],
  resolve: {
    alias: {
      '@': path.resolve(import.meta.dirname, './src'),
    },
  },
  server: {
    // The browser calls /api/... on the Vite server, which forwards it to FastAPI.
    // Same origin for the browser, so the backend needs no CORS configuration in development.
    proxy: {
      '/api': 'http://127.0.0.1:8000',
    },
    // Tests compare frontend constants with backend schema files, read with ?raw. Vite only
    // serves files inside the frontend, so the test server is allowed those files as well;
    // the dev server keeps Vite's default.
    ...(mode === 'test' && {
      fs: {
        allow: [
          searchForWorkspaceRoot(import.meta.dirname),
          path.resolve(import.meta.dirname, '../backend/app/investigations/schemas.py'),
          path.resolve(import.meta.dirname, '../backend/app/learning/schemas.py'),
        ],
      },
    }),
  },
  test: {
    environment: 'jsdom',
    setupFiles: ['./src/test/setup.ts'],
    // CSS stays off in tests, except ?raw imports: the contrast test reads the theme tokens.
    css: { include: [/\.css\?raw$/] },
  },
}))
