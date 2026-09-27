<template>
  <div class="app-root" :class="theme === 'light' ? 'light-theme' : 'dark-theme'">
    <router-view v-slot="{ Component, route }">
      <Transition :name="route.meta.transition || 'fade'" mode="out-in">
        <component :is="Component" :key="route.path" />
      </Transition>
    </router-view>
  </div>
</template>

<script setup>
import { useTheme } from '@/composables/useTheme'

// Root app component — applies theme and global transitions.
// 引入 useTheme 即完成初始化：按「用户选择 > 系统偏好」写入 <html data-theme>
const { theme } = useTheme()
</script>

<style scoped>
.app-root {
  width: 100%;
  min-height: 100vh;
  background: var(--color-bg-primary);
  color: var(--color-text-primary);
}
</style>
