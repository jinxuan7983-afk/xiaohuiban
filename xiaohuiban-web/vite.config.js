import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
import path from 'path'

// https://vite.dev/config/
export default defineConfig({
  plugins: [vue()],
  resolve: {
    alias: {
      '@': path.resolve(__dirname, 'src')
    }
  },
  server: {
    proxy: {
      '/api': {
        target: 'http://localhost:8000',
        changeOrigin: true
      }
    }
  },
  build: {
    // 业务 chunk 已拆到 10KB 级；仅 echarts / highlight.js / element-plus 三个第三方 vendor 仍 >500KB，属库自身体积
    chunkSizeWarningLimit: 1200,
    rollupOptions: {
      output: {
        manualChunks(id) {
          if (!id.includes('node_modules')) return
          if (/node_modules[\\/](echarts|zrender)/.test(id)) return 'vendor-echarts'
          if (/node_modules[\\/](markdown-it|highlight\.js|entities|linkify-it|mdurl|uc\.micro)/.test(id)) return 'vendor-markdown'
          if (/node_modules[\\/](element-plus|@element-plus|@ctrl|dayjs|async-validator)/.test(id)) return 'vendor-ui'
          if (/node_modules[\\/](vue|@vue|pinia|vue-router)/.test(id)) return 'vendor-vue'
          return 'vendor'
        }
      }
    }
  }
})
