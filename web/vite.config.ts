import { defineConfig } from 'vite'
// относительные пути: страница работает из любой папки
export default defineConfig({ base: './', build: { target: 'es2022', chunkSizeWarningLimit: 1500, modulePreload: { polyfill: false } } })
