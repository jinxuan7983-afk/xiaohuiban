<template>
  <Transition name="fade">
    <div v-if="agents.length > 0" class="agent-panel">
      <div v-for="agent in agents" :key="agent.name" class="agent-card" :class="agent.status">
        <div class="agent-indicator">
          <span v-if="agent.status === 'running'" class="pulse-dot" />
          <span v-else-if="agent.status === 'done'" class="done-check">&#10003;</span>
          <span v-else-if="agent.status === 'failed'" class="failed-mark">&#10007;</span>
          <span v-else class="wait-dot" />
        </div>
        <div class="agent-body">
          <span class="agent-name">{{ agent.name }}</span>
          <div v-if="agent.message" class="agent-message">{{ agent.message }}</div>
          <div class="agent-track">
            <div class="agent-fill" :class="agent.status" :style="{ width: agent.progress + '%' }" />
          </div>
        </div>
      </div>
    </div>
  </Transition>
</template>

<script setup>
defineProps({ agents: { type: Array, default: () => [] } })
</script>

<style scoped>
.agent-panel {
  display: flex; flex-wrap: wrap; gap: var(--space-3);
  padding: var(--space-4); margin-top: var(--space-2);
  background: var(--color-bg-glass);
  border: 1px solid var(--color-border-subtle);
  border-radius: var(--radius-lg);

}
.agent-card { display: flex; align-items: center; gap: var(--space-3); padding: var(--space-2) var(--space-3); background: var(--color-bg-elevated); border-radius: var(--radius-md); min-width: 160px; transition: opacity var(--transition-fast); }
.agent-card.done { opacity: 0.7; }
.agent-card.failed { border: 1px solid var(--color-danger-soft); }
.agent-indicator { width: var(--space-6); height: var(--space-6); display: flex; align-items: center; justify-content: center; flex-shrink: 0; }
.pulse-dot { width: var(--space-2); height: var(--space-2); border-radius: var(--radius-full); background: var(--color-accent-primary); box-shadow: 0 0 8px var(--color-accent-glow); animation: pulse-ring 1.5s ease-in-out infinite; }
.done-check { width: var(--space-5); height: var(--space-5); font-size: var(--font-size-xs); line-height: var(--space-5); text-align: center; border-radius: var(--radius-full); background: var(--color-success); color: var(--color-on-accent); }
.failed-mark { width: var(--space-5); height: var(--space-5); font-size: var(--font-size-xs); line-height: var(--space-5); text-align: center; border-radius: var(--radius-full); background: var(--color-danger); color: var(--color-on-accent); }
.wait-dot { width: var(--space-2); height: var(--space-2); border-radius: var(--radius-full); background: var(--color-text-muted); }
.agent-body { flex: 1; min-width: 0; }
.agent-name { font-size: var(--font-size-xs); color: var(--color-text-secondary); margin-bottom: var(--space-1); display: block; }
/* 原 10px 低于可读下限，提升至最低字号令牌 12px；200px 为单行省略宽度上限，保留 px */
.agent-message { font-size: var(--font-size-xs); color: var(--color-danger); margin-bottom: var(--space-1); line-height: var(--line-height-tight); max-width: 200px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.agent-track { height: var(--space-1); background: var(--color-border-subtle); border-radius: var(--radius-md); overflow: hidden; }
.agent-fill { height: 100%; border-radius: var(--radius-md); transition: width var(--transition-spring); background: var(--color-accent-primary); }
.agent-fill.done { background: var(--color-success); }
.agent-fill.failed { background: var(--color-danger); }
.fade-enter-active { transition: opacity var(--transition-base); }
.fade-leave-active { transition: opacity var(--transition-fast); }
.fade-enter-from, .fade-leave-to { opacity: 0; }
</style>
