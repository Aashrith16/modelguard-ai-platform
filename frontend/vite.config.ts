import { defineConfig } from 'vite'
export default defineConfig({
  server: { port: 5173, strictPort: true, proxy: {
    '/api': 'http://127.0.0.1:8000'
  } },
  preview: { host: '127.0.0.1', port: 5173, strictPort: true },
  build: { rollupOptions: { output: { manualChunks(id) {
    if (id.includes('/node_modules/recharts/') || /\/node_modules\/d3-/.test(id)) return 'charts'
  } } } }
})
