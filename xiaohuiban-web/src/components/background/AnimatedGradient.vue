<template>
  <div class="animated-gradient" />
</template>

<style scoped>
/* 极简克制：仅保留一层极淡中性光晕。
   原实现为蓝 + 紫双色氛围渐变，与「单一强调色」原则冲突，已移除紫色层 */
.animated-gradient {
  position: fixed;
  inset: 0;
  pointer-events: none;
  z-index: 0;
  background:
    radial-gradient(
      ellipse 80% 60% at 50% 0%,
      var(--color-ambient-glow) 0%,
      transparent 60%
    );
  animation: gradient-shift-1 18s ease-in-out infinite;
}
</style>
