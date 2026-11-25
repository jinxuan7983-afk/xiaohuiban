<template>
  <div class="graph-page">
    <div class="page-header">
      <div>
        <h1 class="page-title">知识图谱</h1>
        <p class="page-subtitle">《计算机网络》{{ nodes.length }} 个知识点的依赖关系与你的学习状态</p>
      </div>
      <div class="legend">
        <span class="legend-item" v-for="s in STATES" :key="s.key">
          <span class="legend-dot" :style="{ background: s.color }" />{{ s.label }}
        </span>
      </div>
    </div>

    <div class="graph-layout">
      <div class="chart-card glass">
        <div ref="chartEl" class="chart-box" />
        <p class="chart-tip">点击节点查看详情 · 箭头表示前置依赖（先学前置再学后继）</p>
      </div>

      <!-- 节点详情侧栏 -->
      <aside class="detail-panel glass" v-if="selected">
        <div class="detail-head">
          <h3 class="detail-name">{{ selected.name }}</h3>
          <span class="state-tag" :style="{ background: stateOf(selected).color + '22', color: stateOf(selected).color }">
            {{ selected.state_label }}
          </span>
        </div>
        <div class="detail-meta">
          第 {{ selected.chapter }} 章 · 难度 {{ selected.difficulty }}/5
          <span v-if="selected.review"> · 已复习 {{ selected.review.review_count }} 次</span>
        </div>
        <p class="detail-desc">{{ selected.description }}</p>

        <div class="detail-section" v-if="prereqNames(selected).length">
          <h4>前置依赖</h4>
          <div class="kp-list">
            <span v-for="p in prereqNames(selected)" :key="p" class="kp-chip" @click="selectByName(p)">{{ p }}</span>
          </div>
        </div>
        <div class="detail-section" v-if="selected.related && selected.related.length">
          <h4>相关知识点</h4>
          <div class="kp-list">
            <span v-for="p in selected.related" :key="p" class="kp-chip ghost" @click="selectByName(p)">{{ p }}</span>
          </div>
        </div>
        <div class="detail-section" v-if="selected.review && selected.review.next_review_at">
          <h4>复习安排</h4>
          <p class="review-line">下次复习：{{ formatDate(selected.review.next_review_at) }} · 保持率 {{ Math.round(selected.review.retention * 100) }}%</p>
        </div>

        <div class="detail-actions">
          <button class="btn-action primary" @click="askAI(selected.name)">💬 去问 AI</button>
          <button class="btn-action" @click="openLecture(selected.name)">📖 查看讲义</button>
          <button class="btn-action" @click="genResource(selected.name)">📦 生成学习资源</button>
        </div>
        <button class="btn-close" @click="selected = null">收起</button>
      </aside>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, onMounted, onUnmounted, nextTick } from 'vue'
import { useRouter } from 'vue-router'
import * as echarts from 'echarts'
import api from '@/api/request'

const router = useRouter()
const chartEl = ref(null)
let chart = null

const nodes = ref([])
const selected = ref(null)

const STATES = {
  mastered: { label: '已掌握', color: '#4caf50' },
  learning: { label: '学习中', color: '#4c8de8' },
  weak: { label: '薄弱', color: '#e8604c' },
  new: { label: '未学', color: '#9aa4b2' },
}

const stateCount = computed(() => {
  const c = { mastered: 0, learning: 0, weak: 0, new: 0 }
  nodes.value.forEach(n => { c[n.state] = (c[n.state] || 0) + 1 })
  return c
})

function stateOf(n) {
  return STATES[n.state] || STATES.new
}

function prereqNames(n) {
  return (n.prerequisites || []).filter(Boolean)
}

function formatDate(iso) {
  if (!iso) return '—'
  const d = new Date(iso)
  return `${d.getMonth() + 1}月${d.getDate()}日`
}

function selectByName(name) {
  const target = nodes.value.find(n => n.name === name)
  if (target) selected.value = target
}

function askAI(name) {
  sessionStorage.setItem('xhb_pending_question', `请讲解「${name}」这个知识点，我想系统理解它的原理和常见考点。`)
  router.push('/')
}

function genResource(name) {
  sessionStorage.setItem('xhb_pending_question', `帮我生成「${name}」的讲解文档和练习题`)
  router.push('/')
}

function openLecture(name) {
  router.push({ path: '/lectures', query: { kp: name } })
}

// ── 布局：按章节从左到右分层（协议栈学习顺序），章内按难度纵向排布 ──
function buildLayout(data) {
  const byChapter = {}
  data.forEach(n => {
    (byChapter[n.chapter] = byChapter[n.chapter] || []).push(n)
  })
  const chapters = Object.keys(byChapter).map(Number).sort((a, b) => a - b)
  const colGap = 100 / (chapters.length + 1)
  const nameById = {}
  data.forEach(n => { nameById[n.name] = n })

  const positions = {}
  chapters.forEach((ch, ci) => {
    const list = byChapter[ch].sort((a, b) => a.difficulty - b.difficulty)
    list.forEach((n, i) => {
      const yTotal = list.length + 1
      positions[n.name] = [
        colGap * (ci + 1),
        100 * (i + 1) / yTotal,
      ]
    })
  })
  return positions
}

function render() {
  if (!chartEl.value || !nodes.value.length) return
  if (chart) chart.dispose()
  chart = echarts.init(chartEl.value)

  const positions = buildLayout(nodes.value)
  // 注意：不要给节点设 id —— echarts 6 建图时 _nodesMap 只按 id 索引，
  // 而下方 links 用中文名作 source/target，若 id 与 name 并存所有边会被静默丢弃
  const chartNodes = nodes.value.map(n => ({
    name: n.name,
    x: positions[n.name][0],
    y: positions[n.name][1],
    symbolSize: 26 + n.difficulty * 5,
    category: ['mastered', 'learning', 'weak', 'new'].indexOf(n.state),
    itemStyle: {
      color: stateOf(n).color,
      borderColor: '#fff',
      borderWidth: 2,
      shadowBlur: 6,
      shadowColor: 'rgba(0,0,0,0.2)',
    },
    label: { show: true, position: 'bottom', fontSize: 11, color: '#8b93a3' },
  }))

  const nameSet = new Set(nodes.value.map(n => n.name))
  const links = []
  nodes.value.forEach(n => {
    (n.prerequisites || []).forEach(pre => {
      if (nameSet.has(pre)) {
        links.push({
          source: pre,
          target: n.name,
          lineStyle: { color: '#6b7280', width: 1.2, curveness: 0.15, opacity: 0.55 },
        })
      }
    })
  })

  chart.setOption({
    tooltip: {
      formatter: (p) => p.dataType === 'node'
        ? `<b>${p.name}</b><br/>${stateOf(nodes.value.find(n => n.name === p.name) || {}).label || ''}<br/>难度 ${p.data.difficulty}/5`
        : '',
    },
    series: [{
      type: 'graph',
      layout: 'none',
      roam: true,
      left: 70, top: 30, right: 40, bottom: 50,
      data: chartNodes.map(n => ({ ...n, difficulty: nodes.value.find(m => m.name === n.name)?.difficulty })),
      links,
      categories: Object.values(STATES).map(s => ({ name: s.label, itemStyle: { color: s.color } })),
      emphasis: { focus: 'adjacency', lineStyle: { width: 2.5 } },
      labelLayout: { hideOverlap: false },
    }],
  })

  chart.on('click', (p) => {
    if (p.dataType === 'node') {
      selected.value = nodes.value.find(n => n.name === p.name) || null
    }
  })
}

async function fetchGraph() {
  try {
    const res = await api.get('/api/knowledge-graph/status')
    nodes.value = res.data.nodes || []
    await nextTick()
    render()
  } catch (e) {
    console.error('加载知识图谱失败:', e)
  }
}

function handleResize() {
  chart?.resize()
}

onMounted(() => {
  fetchGraph()
  window.addEventListener('resize', handleResize)
})

onUnmounted(() => {
  window.removeEventListener('resize', handleResize)
  chart?.dispose()
})
</script>

<style scoped>
.graph-page { padding: var(--space-6); max-width: 1200px; margin: 0 auto; }
.page-header { display: flex; justify-content: space-between; align-items: flex-start; margin-bottom: var(--space-5); flex-wrap: wrap; gap: var(--space-3); }
.page-title { font-family: var(--font-family-display); font-size: var(--font-size-xl); font-weight: var(--font-weight-semibold); color: var(--color-text-primary); margin: 0 0 var(--space-1); }
.page-subtitle { color: var(--color-text-secondary); font-size: var(--font-size-sm); margin: 0; }

.legend { display: flex; gap: var(--space-4); align-items: center; }
.legend-item { display: inline-flex; align-items: center; gap: var(--space-1); font-size: var(--font-size-xs); color: var(--color-text-secondary); }
.legend-dot { width: 10px; height: 10px; border-radius: 50%; display: inline-block; }

.graph-layout { display: grid; grid-template-columns: 1fr 300px; gap: var(--space-4); align-items: start; }
.chart-card { padding: var(--space-4); }
.chart-box { height: 560px; }
.chart-tip { text-align: center; font-size: var(--font-size-xs); color: var(--color-text-muted); margin: var(--space-2) 0 0; }

.detail-panel { padding: var(--space-5); position: sticky; top: var(--space-4); }
.detail-head { display: flex; justify-content: space-between; align-items: center; gap: var(--space-2); margin-bottom: var(--space-1); }
.detail-name { margin: 0; font-size: var(--font-size-md); color: var(--color-text-primary); }
.state-tag { padding: 2px 10px; border-radius: var(--radius-full); font-size: var(--font-size-xs); white-space: nowrap; }
.detail-meta { font-size: var(--font-size-xs); color: var(--color-text-muted); margin-bottom: var(--space-3); }
.detail-desc { font-size: var(--font-size-sm); color: var(--color-text-secondary); line-height: 1.7; }
.detail-section { margin-top: var(--space-4); }
.detail-section h4 { margin: 0 0 var(--space-2); font-size: var(--font-size-xs); color: var(--color-text-muted); }
.kp-list { display: flex; flex-wrap: wrap; gap: var(--space-1-5); }
.kp-chip { padding: 2px 10px; background: var(--color-accent-primary-soft); color: var(--color-accent-primary); border-radius: var(--radius-full); font-size: var(--font-size-xs); cursor: pointer; }
.kp-chip.ghost { background: var(--color-bg-hover); color: var(--color-text-secondary); }
.review-line { font-size: var(--font-size-xs); color: var(--color-text-secondary); margin: 0; }
.detail-actions { display: flex; flex-direction: column; gap: var(--space-2); margin-top: var(--space-5); }
.btn-action { padding: var(--space-2); border-radius: var(--radius-md); border: 1px solid var(--color-border-default); background: transparent; color: var(--color-text-secondary); font-size: var(--font-size-sm); cursor: pointer; font-family: inherit; }
.btn-action.primary { background: var(--color-accent-primary); border-color: var(--color-accent-primary); color: var(--color-on-accent); }
.btn-close { margin-top: var(--space-3); background: none; border: none; color: var(--color-text-muted); font-size: var(--font-size-xs); cursor: pointer; width: 100%; }

@media (max-width: 900px) {
  .graph-layout { grid-template-columns: 1fr; }
  .chart-box { height: 420px; }
}
</style>
