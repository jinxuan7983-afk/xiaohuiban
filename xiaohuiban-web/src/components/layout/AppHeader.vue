<template>
  <header class="app-header">
    <div class="header-left">
      <h1 class="page-title">{{ title }}</h1>
      <span class="page-breadcrumb">
        <template v-for="(crumb, i) in breadcrumbs" :key="i">
          <span v-if="i > 0" class="crumb-sep">/</span>
          <span class="crumb-item">{{ crumb }}</span>
        </template>
      </span>
    </div>

    <div class="header-right">
      <!-- 续费提醒：会员剩余 ≤3 天 -->
      <router-link to="/member" class="renew-chip" v-if="expiringSoon">
        ⏳ 会员 {{ memberStore.daysLeft }} 天后到期，续费享学生价
      </router-link>

      <span class="username">
        {{ userStore.username }}
        <!-- 会员身份徽章 -->
        <span v-if="memberStore.isMember" class="member-badge" title="会员生效中">👑</span>
        <!-- 免费用户：今日对话剩余角标 -->
        <span v-else-if="usage && !usage.chat.unlimited" class="quota-badge"
              :class="{ exhausted: usage.chat.remaining === 0 }"
              :title="`今日 AI 对话剩余 ${usage.chat.remaining}/${usage.chat.limit}`">
          对话 {{ usage.chat.remaining }}/{{ usage.chat.limit }}
        </span>
      </span>

      <button
        class="btn-theme"
        :title="theme === 'dark' ? '切换到白天模式' : '切换到夜间模式'"
        :aria-label="theme === 'dark' ? '切换到白天模式' : '切换到夜间模式'"
        @click="toggleTheme"
      >
        <!-- 太阳：当前为夜间，点击切到白天 -->
        <svg v-if="theme === 'dark'" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round">
          <circle cx="12" cy="12" r="4" />
          <path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4" />
        </svg>
        <!-- 月亮：当前为白天，点击切到夜间 -->
        <svg v-else width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round">
          <path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z" />
        </svg>
      </button>

      <button class="btn-logout" @click="handleLogout">
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round">
          <path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4" />
          <polyline points="16 17 21 12 16 7" />
          <line x1="21" y1="12" x2="9" y2="12" />
        </svg>
        <span>退出</span>
      </button>
    </div>
  </header>
</template>

<script setup>
import { computed, onMounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useUserStore } from '@/stores/user'
import { useMembershipStore } from '@/stores/membership'
import { useTheme } from '@/composables/useTheme'

const route = useRoute()
const router = useRouter()
const userStore = useUserStore()
const memberStore = useMembershipStore()
const { theme, toggleTheme } = useTheme()

// 挂载后拉取一次会员状态与用量（徽章/角标/续费提醒）
onMounted(() => {
  if (userStore.isLoggedIn) {
    userStore.restoreSession()
    memberStore.fetchStatus().then(() => {
      if (!memberStore.isMember) memberStore.fetchUsage()
    })
  }
})

const expiringSoon = computed(() => memberStore.isMember && memberStore.daysLeft <= 3)
const usage = computed(() => memberStore.usage)

const titleMap = {
  '/': '智能对话',
  '/profile': '学习画像',
  '/resources': '学习资源',
  '/path': '学习路径',
  '/evaluation': '学习评估',
  '/upload': '知识库管理'
}

const title = computed(() => titleMap[route.path] || '校慧伴')

const breadcrumbs = computed(() => {
  const crumbs = ['校慧伴']
  if (route.path !== '/') {
    crumbs.push(titleMap[route.path] || route.path)
  }
  return crumbs
})

function handleLogout() {
  userStore.logout()
  router.push('/login')
}
</script>

<style scoped>
.app-header {
  position: sticky;
  top: 0;
  z-index: var(--z-header);
  display: flex;
  align-items: center;
  justify-content: space-between;
  height: 60px;
  padding: 0 var(--space-6);
  /* 原为硬编码 rgba(10,14,23,0.8)，浅色主题下会不搭，改用令牌 */
  background: var(--color-header-bg);
  backdrop-filter: blur(12px);
  border-bottom: 1px solid var(--color-border-subtle);
}

.header-left {
  display: flex;
  align-items: baseline;
  gap: var(--space-4);
}

.page-title {
  font-family: var(--font-family-display);
  font-size: var(--font-size-lg);
  font-weight: var(--font-weight-semibold);
  color: var(--color-text-primary);
  letter-spacing: var(--letter-spacing-tight);
  margin: 0;
}

.page-breadcrumb {
  display: flex;
  align-items: center;
  gap: var(--space-2);
  font-size: var(--font-size-xs);
  color: var(--color-text-muted);
}

.crumb-sep {
  opacity: 0.4;
}

.header-right {
  display: flex;
  align-items: center;
  gap: var(--space-4);
}

.username {
  font-size: var(--font-size-sm);
  color: var(--color-text-secondary);
  font-weight: var(--font-weight-medium);
  display: inline-flex;
  align-items: center;
  gap: var(--space-2);
}

/* 会员徽章 / 免费版额度角标 */
.member-badge { font-size: 14px; line-height: 1; cursor: pointer; }
.quota-badge {
  padding: 2px 8px;
  border-radius: var(--radius-full);
  background: var(--color-bg-hover);
  border: 1px solid var(--color-border-subtle);
  font-size: var(--font-size-xs);
  color: var(--color-text-muted);
  cursor: pointer;
}
.quota-badge.exhausted { color: var(--color-danger); border-color: var(--color-danger); }

/* 续费提醒条 */
.renew-chip {
  padding: var(--space-1) var(--space-3);
  border-radius: var(--radius-full);
  background: var(--color-warning-soft);
  color: var(--color-warning);
  font-size: var(--font-size-xs);
  text-decoration: none;
  white-space: nowrap;
}

/* 主题切换：图标按钮，与退出按钮同高 */
.btn-theme {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 34px;
  height: 34px;
  background: transparent;
  border: 1px solid var(--color-border-subtle);
  border-radius: var(--radius-md);
  color: var(--color-text-secondary);
  cursor: pointer;
  flex-shrink: 0;
  transition: color var(--transition-fast),
              border-color var(--transition-fast),
              background var(--transition-fast);
}

.btn-theme:hover {
  color: var(--color-text-primary);
  border-color: var(--color-border-default);
  background: var(--color-bg-hover);
}

.btn-logout {
  display: flex;
  align-items: center;
  gap: var(--space-2);
  padding: var(--space-2) var(--space-4);
  background: transparent;
  border: 1px solid var(--color-border-subtle);
  border-radius: var(--radius-md);
  color: var(--color-text-secondary);
  font-size: var(--font-size-sm);
  font-family: var(--font-family);
  cursor: pointer;
  transition: color var(--transition-fast),
              border-color var(--transition-fast),
              background var(--transition-fast);
}

.btn-logout:hover {
  color: var(--color-danger);
  border-color: var(--color-danger);
  background: var(--color-danger-soft);
}

.btn-logout svg {
  flex-shrink: 0;
}
</style>
