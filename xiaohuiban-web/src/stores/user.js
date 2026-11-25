import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import api from '@/api/request'

export const useUserStore = defineStore('user', () => {
  const token = ref(localStorage.getItem('token') || '')
  const refreshToken = ref(localStorage.getItem('refreshToken') || '')
  // username 持久化：刷新页面后从 localStorage 恢复（兜底 /api/auth/me）
  const username = ref(localStorage.getItem('username') || '')

  const isLoggedIn = computed(() => !!token.value)

  async function login(usernameVal, password) {
    const res = await api.post('/api/auth/login', {
      username: usernameVal,
      password
    })
    token.value = res.data.access_token
    refreshToken.value = res.data.refresh_token
    setSession(usernameVal)
  }

  async function register(usernameVal, password, inviteCode) {
    const { data } = await api.post('/api/auth/register', {
      username: usernameVal,
      password,
      ...(inviteCode ? { invite_code: inviteCode } : {})
    })
    return data
  }

  function setSession(name) {
    username.value = name
    localStorage.setItem('username', name)
  }

  // 页面刷新后恢复用户名（token 还在但内存用户名丢失时兜底）
  async function restoreSession() {
    if (!token.value || username.value) return
    try {
      const { data } = await api.get('/api/auth/me')
      setSession(data.username)
    } catch (e) {
      /* token 失效由请求拦截器统一处理 */
    }
  }

  function logout() {
    token.value = ''
    refreshToken.value = ''
    username.value = ''
    localStorage.removeItem('token')
    localStorage.removeItem('refreshToken')
    localStorage.removeItem('username')
  }

  return { token, refreshToken, username, isLoggedIn, login, register, logout, restoreSession }
})
