/**
 * profile store — 学习画像全局状态（Pinia）
 *
 * 当前 Profile.vue 内联处理画像数据，本 store 用于跨页面共享画像状态
 * （例如 Chat.vue 收到 profile_updated 事件时静默刷新，避免用户切到 Profile 页需手动刷新）
 */
import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import api from '@/api/request'

export const useProfileStore = defineStore('profile', () => {
  const profile = ref(null)
  const loading = ref(false)
  const lastUpdated = ref(null)

  const hasProfile = computed(() => {
    if (!profile.value) return false
    return Object.values(profile.value).some(
      v => v && typeof v === 'object' && Object.keys(v).length > 0
    )
  })

  const dimensionCount = computed(() => {
    if (!profile.value) return 0
    let count = 0
    for (const v of Object.values(profile.value)) {
      if (v && typeof v === 'object' && Object.keys(v).length > 0) count++
    }
    return count
  })

  async function fetchProfile() {
    loading.value = true
    try {
      const res = await api.get('/api/profile')
      profile.value = res.data
      lastUpdated.value = Date.now()
      return res.data
    } catch (e) {
      console.error('[ProfileStore] 获取画像失败:', e)
      return null
    } finally {
      loading.value = false
    }
  }

  /** 从 SSE profile_updated 事件静默更新本地画像（避免重新请求后端） */
  function applyUpdate(update) {
    if (!update || typeof update !== 'object') return
    if (!profile.value) {
      profile.value = {}
    }
    for (const key of [
      'knowledge_base', 'cognitive_style', 'learning_ability',
      'error_patterns', 'learning_goals', 'learning_preferences',
    ]) {
      if (update[key]) {
        profile.value[key] = update[key]
      }
    }
    lastUpdated.value = Date.now()
  }

  function clear() {
    profile.value = null
    lastUpdated.value = null
  }

  return {
    profile,
    loading,
    lastUpdated,
    hasProfile,
    dimensionCount,
    fetchProfile,
    applyUpdate,
    clear,
  }
})
