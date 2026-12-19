import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig({
  plugins: [react()],
  server: {
    port:5173,host:'127.0.0.1',strictPort:true,fs:{strict:true,allow:[process.cwd()]},
    proxy: {
      '/api': {
        target: 'http://127.0.0.1:'+(process.env.NIMBUS_PORT||'8000'),
        changeOrigin: false,
      },
      '/health': {
        target: 'http://127.0.0.1:'+(process.env.NIMBUS_PORT||'8000'),
        changeOrigin: false,
      },
    },
  },
})
