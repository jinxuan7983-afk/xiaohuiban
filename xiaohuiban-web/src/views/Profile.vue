<template>
  <div class="profile-page">
    <div class="page-header">
      <h1 class="page-title">学习画像</h1>
      <p class="page-subtitle">AI 自动构建的六维度学习画像</p>
      <button class="btn-refresh" @click="refresh">
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="23 4 23 10 17 10"/><path d="M20.49 15a9 9 0 1 1-2.12-9.36L23 10"/></svg>
        刷新
      </button>
    </div>
    <div v-if="!hasProfile" class="empty-section">
      <div class="empty-graphic">
        <svg viewBox="0 0 120 120" fill="none"><circle cx="60" cy="60" r="50" stroke="var(--color-text-muted)" stroke-width="1" stroke-dasharray="4 4"/><path d="M60 20L62 38L80 40L62 42L60 60L58 42L40 40L58 38L60 20Z" fill="var(--color-accent-primary)" opacity="0.4"/></svg>
      </div>
      <h3>暂无画像数据</h3>
      <p>去对话页面与 AI 聊聊你的学习背景，系统会自动分析你的学习画像</p>
      <router-link to="/" class="cta-link">开始对话</router-link>
    </div>
    <div v-else class="profile-content">
      <div class="radar-card glass"><h3 class="card-title">六维雷达图</h3><div ref="radarChartRef" class="radar-chart"/></div>
      <div class="dimension-grid">
        <div class="dim-card glass" v-for="dim in dimensions" :key="dim.key">
          <div class="dim-icon" :style="{ background: dim.color }"><span v-html="dim.icon"/></div>
          <div class="dim-body">
            <div class="dim-header"><span class="dim-name">{{ dim.label }}</span><span class="dim-score">{{ Number.isFinite(dim.score) ? Math.round(dim.score * 100) : 0 }}%</span></div>
            <div class="dim-bar"><div class="dim-fill" :style="{ width: (Number.isFinite(dim.score) ? dim.score : 0) * 100 + '%', background: dim.color }"/></div>
            <p class="dim-desc">{{ dim.desc }}</p>
          </div>
        </div>
      </div>

      <!-- 长期记忆管理 -->
      <div class="memory-card glass">
        <div class="memory-head">
          <h3 class="card-title">🧠 长期记忆库</h3>
          <span class="memory-count">{{ memories.length }} 条活跃记忆</span>
        </div>
        <p class="memory-sub">AI 从你的对话中沉淀的学习记忆（知识点 / 易错点 / 偏好），辅导时会按需提取关联</p>
        <div v-if="memories.length === 0" class="memory-empty">
          还没有记忆——去对话页面问一个《计算机网络》问题，AI 会自动沉淀学习记忆
        </div>
        <div v-else class="memory-list">
          <div v-for="m in memories" :key="m.id" class="memory-item">
            <div class="memory-main">
              <div class="memory-key">
                <span class="mem-type" :class="m.memory_type">{{ memTypeLabel(m.memory_type) }}</span>
                {{ m.key }}
                <span class="mem-acc" :title="`被回忆 ${m.access_count} 次`">↻ {{ m.access_count }}</span>
              </div>
              <div class="memory-summary">{{ m.summary }}</div>
              <div v-if="m.content" class="memory-content">{{ m.content }}</div>
            </div>
            <div class="memory-ops">
              <button v-if="!m.content" class="mem-btn" @click="loadFull(m)">展开全文</button>
              <button class="mem-btn danger" @click="archiveMemory(m)">归档</button>
            </div>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, onMounted, onUnmounted, nextTick } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import * as echarts from 'echarts'
import api from '@/api/request'
import { useMembershipStore } from '@/stores/membership'

const router = useRouter()
const memberStore = useMembershipStore()
const profile = ref(null)
const radarChartRef = ref(null)
let chart = null

// 长期记忆
const memories = ref([])

const MEM_TYPE_LABELS = { knowledge: '已学', mistake: '易错', fact: '情况', preference: '偏好' }
function memTypeLabel(t) {
  return MEM_TYPE_LABELS[t] || '记忆'
}

async function fetchMemories() {
  try {
    const res = await api.get('/api/review/memories')
    memories.value = res.data || []
  } catch (e) { console.error('加载记忆失败:', e) }
}

async function loadFull(m) {
  try {
    const res = await api.get('/api/review/memories', { params: { full: true } })
    const full = (res.data || []).find(x => x.id === m.id)
    if (full) m.content = full.content
  } catch (e) {
    if (e.response?.status === 403) {
      ElMessage.warning(e.response.data.detail || '全文导出为会员权益')
      router.push('/member')
    }
  }
}

async function archiveMemory(m) {
  try {
    await api.post(`/api/review/memories/${m.id}/archive`)
    memories.value = memories.value.filter(x => x.id !== m.id)
    ElMessage.success('已归档该记忆')
  } catch (e) {
    ElMessage.error('归档失败')
  }
}

const hasProfile = computed(() => {
  if (!profile.value) return false
  return Object.values(profile.value).some(v => v && typeof v === 'object' && Object.keys(v).length > 0)
})

function fmtK(kb) {
  if (!kb || Object.keys(kb).length === 0) return '待分析'
  const p = []
  if (kb.mastered && kb.mastered.length) p.push('已掌握: ' + kb.mastered.join(', '))
  if (kb.weak && kb.weak.length) p.push('薄弱: ' + kb.weak.join(', '))
  if (kb.score !== undefined && Number.isFinite(kb.score)) p.push('综合: ' + Math.round(kb.score * 100) + '%')
  return p.join(' | ') || '待分析'
}
function fmtC(cs) {
  if (!cs || Object.keys(cs).length === 0) return '待分析'
  if (cs.summary) return cs.summary
  const p = []
  if (cs.visual !== undefined && Number.isFinite(cs.visual)) p.push('视觉 ' + Math.round(cs.visual * 100) + '%')
  if (cs.auditory !== undefined && Number.isFinite(cs.auditory)) p.push('听觉 ' + Math.round(cs.auditory * 100) + '%')
  if (cs.kinesthetic !== undefined && Number.isFinite(cs.kinesthetic)) p.push('动觉 ' + Math.round(cs.kinesthetic * 100) + '%')
  return p.join(' | ') || '待分析'
}
function fmtA(la) {
  if (!la || Object.keys(la).length === 0) return '待分析'
  if (la.summary) return la.summary
  const p = []
  if (la.absorption_speed !== undefined && Number.isFinite(la.absorption_speed)) p.push('吸收: ' + Math.round(la.absorption_speed * 100) + '%')
  if (la.understanding_depth !== undefined && Number.isFinite(la.understanding_depth)) p.push('深度: ' + Math.round(la.understanding_depth * 100) + '%')
  if (la.transfer_ability !== undefined && Number.isFinite(la.transfer_ability)) p.push('迁移: ' + Math.round(la.transfer_ability * 100) + '%')
  return p.join(' | ') || '待分析'
}
function fmtE(ep) {
  if (!ep || Object.keys(ep).length === 0) return '待分析'
  const p = []
  if (ep.types && ep.types.length) p.push('类型: ' + ep.types.join(', '))
  if (ep.root_causes && ep.root_causes.length) p.push('原因: ' + ep.root_causes.join(', '))
  return p.join(' | ') || '待分析'
}
function fmtG(lg) {
  if (!lg || Object.keys(lg).length === 0) return '待分析'
  const p = []
  if (lg.short_term) p.push('短期: ' + lg.short_term)
  if (lg.long_term) p.push('长期: ' + lg.long_term)
  return p.join(' | ') || '待分析'
}
function fmtP(lp) {
  if (!lp || Object.keys(lp).length === 0) return '待分析'
  const p = []
  if (lp.resource_types && lp.resource_types.length) p.push('资源: ' + lp.resource_types.join(', '))
  if (lp.time_pref) p.push('时段: ' + lp.time_pref)
  if (lp.difficulty_pref) p.push('难度: ' + lp.difficulty_pref)
  return p.join(' | ') || '待分析'
}

function safeScore(v, fallback = 0.15) {
  if (typeof v !== 'number' || !Number.isFinite(v) || v < 0 || v > 1) return fallback
  return v
}

function getRadarValues(p) {
  if (!p) return [0, 0, 0, 0, 0, 0]
  return [
    safeScore(p.knowledge_base?.score, p.knowledge_base?.mastered?.length ? 0.5 : 0.15),
    safeScore(p.cognitive_style?.visual, p.cognitive_style?.summary ? 0.5 : 0.15),
    safeScore(p.learning_ability?.absorption_speed, p.learning_ability?.summary ? 0.5 : 0.15),
    safeScore(p.error_patterns?.severity, p.error_patterns?.types?.length ? 0.4 : 0.2),
    p.learning_goals?.short_term ? 0.65 : 0.15,
    p.learning_preferences?.resource_types?.length ? 0.55 : 0.15,
  ]
}

/* ECharts 以 canvas 渲染，无法解析 CSS 自定义属性（var() 在 canvas 中不生效），
   必须运行时读取令牌的计算值。这是全站唯一需要 JS 取色值之处。 */
function token(name) {
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim()
}

const dimensions = computed(() => {
  const p = profile.value
  if (!p) return []
  const vals = getRadarValues(p)
  return [
    { key: 'kb', label: '知识基础', icon: '&#9679;', color: 'var(--color-accent-primary)', score: vals[0], desc: fmtK(p.knowledge_base) },
    { key: 'cs', label: '认知风格', icon: '&#9670;', color: 'var(--color-accent-secondary)', score: vals[1], desc: fmtC(p.cognitive_style) },
    { key: 'la', label: '学习能力', icon: '&#9650;', color: 'var(--color-success)', score: vals[2], desc: fmtA(p.learning_ability) },
    { key: 'ep', label: '易错点', icon: '&#9888;', color: 'var(--color-warning)', score: vals[3], desc: fmtE(p.error_patterns) },
    { key: 'lg', label: '学习目标', icon: '&#9733;', color: 'var(--color-danger)', score: vals[4], desc: fmtG(p.learning_goals) },
    /* 原 #a78bfa 为游离于令牌之外的紫色，改用 type-reading 保持六维色彩可区分 */
    { key: 'lp', label: '学习偏好', icon: '&#9825;', color: 'var(--color-type-reading)', score: vals[5], desc: fmtP(p.learning_preferences) },
  ]
})

function initRadar(data) {
  if (!radarChartRef.value) return
  if (!chart) chart = echarts.init(radarChartRef.value)
  chart.setOption({
    radar: {
      center: ['50%', '52%'], radius: '70%',
      indicator: [
        { name: '知识基础', max: 1 }, { name: '认知风格', max: 1 },
        { name: '学习能力', max: 1 }, { name: '易错点', max: 1 },
        { name: '学习目标', max: 1 }, { name: '学习偏好', max: 1 },
      ],
      axisName: { color: token('--color-text-secondary'), fontSize: 12 },
      /* 交替分区改为「透明 / 令牌描边色」，替代原两组极低透明度蓝（0.02/0.04 无令牌对应） */
      splitArea: { areaStyle: { color: ['transparent', token('--color-border-subtle')] } },
      splitLine: { lineStyle: { color: token('--color-border-subtle') } },
      axisLine: { lineStyle: { color: token('--color-border-default') } },
    },
    series: [{
      type: 'radar', data: [{ value: data, name: '画像',
        areaStyle: { color: token('--color-accent-primary-soft') },
        lineStyle: { color: token('--color-accent-primary'), width: 2 },
        itemStyle: { color: token('--color-accent-primary') }, symbol: 'circle', symbolSize: 5,
      }]
    }]
  })
}

async function refresh() {
  try {
    const res = await api.get('/api/profile')
    profile.value = res.data
    await nextTick()
    initRadar(getRadarValues(res.data))
  } catch (e) { console.error('Failed:', e) }
}

onMounted(() => { refresh(); fetchMemories() })

onUnmounted(() => {
  if (chart) {
    chart.dispose()
    chart = null
  }
})
</script>

<style scoped>
.profile-page { position: relative; z-index: 1; }

/* ── 页头 ── */
.page-header { display: flex; align-items: baseline; gap: var(--space-4); margin-bottom: var(--space-8); }
.page-title { font-family: var(--font-family-display); font-size: var(--font-size-2xl); font-weight: var(--font-weight-semibold); color: var(--color-text-primary); letter-spacing: var(--letter-spacing-tight); }
.page-subtitle { color: var(--color-text-secondary); font-size: var(--font-size-base); }
.btn-refresh { margin-left: auto; display: flex; align-items: center; gap: var(--space-2); padding: var(--space-2) var(--space-4); background: var(--color-bg-glass); border: 1px solid var(--color-border-subtle); border-radius: var(--radius-md); color: var(--color-text-secondary); font-size: var(--font-size-sm); cursor: pointer; transition: all var(--transition-base); }
.btn-refresh:hover { border-color: var(--color-accent-primary); color: var(--color-accent-primary); }

/* ── 空状态 ── */
.empty-section { display: flex; flex-direction: column; align-items: center; padding: var(--space-20) var(--space-6); text-align: center; }
/* 120px 为插画固有尺寸，380px 为文案可读宽度上限，均非间距语义，保留 px */
.empty-graphic { width: 120px; height: 120px; margin-bottom: var(--space-6); opacity: 0.5; }
.empty-section h3 { color: var(--color-text-primary); margin-bottom: var(--space-3); }
.empty-section p { color: var(--color-text-secondary); max-width: 380px; margin-bottom: var(--space-6); line-height: var(--line-height-relaxed); }
.cta-link { color: var(--color-accent-primary); text-decoration: none; font-weight: var(--font-weight-medium); }

/* ── 雷达图 ── */
.profile-content { display: flex; flex-direction: column; gap: var(--space-6); }
.radar-card { padding: var(--space-6); border-radius: var(--radius-lg); border: 1px solid var(--color-border-subtle); background: var(--color-bg-glass); }
.card-title { font-size: var(--font-size-md); font-weight: var(--font-weight-semibold); color: var(--color-text-primary); margin-bottom: var(--space-4); }
/* 图表容器高度由 ECharts 实例决定，保留 px */
.radar-chart { height: 380px; }

/* ── 六维卡片 ── */
.dimension-grid { display: grid; grid-template-columns: repeat(3, 1fr); gap: var(--space-4); }
@media (max-width: 1024px) { .dimension-grid { grid-template-columns: repeat(2, 1fr); } }
@media (max-width: 640px) { .dimension-grid { grid-template-columns: 1fr; } }
.dim-card { display: flex; gap: var(--space-4); padding: var(--space-5); border-radius: var(--radius-lg); border: 1px solid var(--color-border-subtle); background: var(--color-bg-glass); transition: border-color var(--transition-base), transform var(--transition-base); }
.dim-card:hover { border-color: var(--color-border-default); transform: translateY(-2px); }
/* 图标底色由 JS 传入的维度令牌决定，文字统一用强调色之上文字色 */
.dim-icon { width: var(--space-12); height: var(--space-12); border-radius: var(--radius-md); display: flex; align-items: center; justify-content: center; flex-shrink: 0; font-size: var(--font-size-lg); color: var(--color-on-accent); }
.dim-body { flex: 1; min-width: 0; }
.dim-header { display: flex; justify-content: space-between; align-items: baseline; margin-bottom: var(--space-1); }
.dim-name { font-size: var(--font-size-sm); font-weight: var(--font-weight-semibold); color: var(--color-text-primary); }
.dim-score { font-size: var(--font-size-xs); font-weight: var(--font-weight-bold); color: var(--color-accent-primary); }
.dim-bar { height: var(--space-1); background: var(--color-border-subtle); border-radius: var(--radius-md); overflow: hidden; margin-bottom: var(--space-2); }
.dim-fill { height: 100%; border-radius: var(--radius-md); transition: width var(--transition-slow); }
.dim-desc { font-size: var(--font-size-xs); color: var(--color-text-secondary); line-height: var(--line-height-base); }

/* ── 长期记忆 ── */
.memory-card { padding: var(--space-6); border-radius: var(--radius-lg); border: 1px solid var(--color-border-subtle); background: var(--color-bg-glass); }
.memory-head { display: flex; justify-content: space-between; align-items: baseline; }
.memory-count { font-size: var(--font-size-xs); color: var(--color-text-muted); }
.memory-sub { font-size: var(--font-size-xs); color: var(--color-text-muted); margin: var(--space-1) 0 var(--space-4); }
.memory-empty { font-size: var(--font-size-sm); color: var(--color-text-secondary); padding: var(--space-5) 0; text-align: center; }
.memory-list { display: flex; flex-direction: column; gap: var(--space-3); }
.memory-item { display: flex; justify-content: space-between; gap: var(--space-4); padding: var(--space-3) var(--space-4); background: var(--color-bg-secondary); border: 1px solid var(--color-border-subtle); border-radius: var(--radius-md); }
.memory-main { flex: 1; min-width: 0; }
.memory-key { font-size: var(--font-size-sm); font-weight: var(--font-weight-medium); color: var(--color-text-primary); display: flex; align-items: center; gap: var(--space-2); flex-wrap: wrap; }
.mem-type { padding: 1px 8px; border-radius: var(--radius-full); font-size: 11px; font-weight: normal; }
.mem-type.knowledge { background: var(--color-accent-primary-soft); color: var(--color-accent-primary); }
.mem-type.mistake { background: var(--color-danger-soft); color: var(--color-danger); }
.mem-type.fact, .mem-type.preference { background: var(--color-bg-hover); color: var(--color-text-secondary); }
.mem-acc { font-size: 11px; color: var(--color-text-muted); }
.memory-summary { font-size: var(--font-size-xs); color: var(--color-text-secondary); margin-top: var(--space-1); }
.memory-content { font-size: var(--font-size-xs); color: var(--color-text-muted); margin-top: var(--space-1); line-height: 1.7; white-space: pre-wrap; }
.memory-ops { display: flex; flex-direction: column; gap: var(--space-2); flex-shrink: 0; }
.mem-btn { padding: var(--space-1) var(--space-3); background: transparent; border: 1px solid var(--color-border-default); border-radius: var(--radius-sm); color: var(--color-text-secondary); font-size: var(--font-size-xs); cursor: pointer; font-family: inherit; }
.mem-btn:hover { border-color: var(--color-accent-primary); color: var(--color-accent-primary); }
.mem-btn.danger:hover { border-color: var(--color-danger); color: var(--color-danger); }
</style>