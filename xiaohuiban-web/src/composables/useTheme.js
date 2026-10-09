import { ref, watchEffect } from 'vue'

/* 主题说明
   · 主题通过 <html data-theme="dark|light"> 切换，所有色值均来自 tokens.css 令牌
   · 优先级：用户手动选择（持久化） > 系统偏好 > 深色兜底
   · 用户未手动选择时，跟随系统变化实时切换 */

const STORAGE_KEY = 'xiaohuiban-theme'
const darkQuery = window.matchMedia('(prefers-color-scheme: dark)')

function savedTheme() {
  const v = localStorage.getItem(STORAGE_KEY)
  return v === 'light' || v === 'dark' ? v : null
}

function resolveInitial() {
  return savedTheme() || (darkQuery.matches ? 'dark' : 'light')
}

const theme = ref(resolveInitial())
// 用户是否已显式固定主题（决定系统变化时是否跟随）
const isPinned = ref(savedTheme() !== null)

function apply(t) {
  document.documentElement.setAttribute('data-theme', t)
}

apply(theme.value)
watchEffect(() => apply(theme.value))

// 未固定时跟随系统
darkQuery.addEventListener('change', (e) => {
  if (!isPinned.value) {
    theme.value = e.matches ? 'dark' : 'light'
  }
})

export function useTheme() {
  function setTheme(t) {
    theme.value = t
    isPinned.value = true
    localStorage.setItem(STORAGE_KEY, t)
  }

  function toggleTheme() {
    setTheme(theme.value === 'dark' ? 'light' : 'dark')
  }

  /** 清除手动选择，恢复跟随系统 */
  function followSystem() {
    isPinned.value = false
    localStorage.removeItem(STORAGE_KEY)
    theme.value = darkQuery.matches ? 'dark' : 'light'
  }

  return { theme, isPinned, setTheme, toggleTheme, followSystem }
}
