import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// VITE_BASE_PATH: sub-path the app is served from (GitHub Pages project site: "/<repo>/").
const base = process.env.VITE_BASE_PATH || '/'

// Static assets are referenced as absolute paths in source ('/badges/1.svg'); below a sub-path they
// must carry the base. Rewritten at build time only, so dev and the local preview keep plain paths.
const prefixPublicAssets = () => ({
  name: 'prefix-public-assets',
  enforce: 'pre',
  transform(code, id) {
    if (base === '/' || !/\/src\/.*\.(js|jsx)$/.test(id)) return null
    const next = code.replace(/(['"`])\/(badges|competitions)\//g, `$1${base}$2/`)
    return next === code ? null : { code: next, map: null }
  },
})

// https://vite.dev/config/
export default defineConfig({
  base,
  plugins: [prefixPublicAssets(), react()],
  server: {
    port: 5173,
    watch: {
      ignored: ['**/dist/**'],
    },
    proxy: {
      '/api': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true,
      },
    },
  },
  preview: {
    port: 5173,
    strictPort: true,
    proxy: {
      '/api': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true,
      },
    },
  },
})
