import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// The API runs on :8000 (uvicorn spa.main:app); the dev server proxies /api to it,
// so the browser sees one origin and no CORS setup is needed during development.
// Two pages: index.html (staff) and app.html (the customers' app, installable as a PWA).
export default defineConfig({
  plugins: [react(), tailwindcss()],
  build: {
    rollupOptions: { input: { main: 'index.html', app: 'app.html' } },
  },
  server: {
    port: 5173,
    proxy: {
      '/api': 'http://127.0.0.1:8000',
      // Time clocks post to /iclock/* (fixed by their firmware).
      '/iclock': 'http://127.0.0.1:8000',
      // Feedback links sent to customers after a visit: /f/<token>.
      '/f/': 'http://127.0.0.1:8000',
      // Landing pages with a registration form: /l/<address>.
      '/l/': 'http://127.0.0.1:8000',
      // The invoice lookup page printed on every e-invoice: /tra-cuu/<code>.
      '/tra-cuu/': 'http://127.0.0.1:8000',
      // The spa's public web page and contact form.
      '/site': 'http://127.0.0.1:8000',
    },
  },
})
