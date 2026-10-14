<template>
  <div class="evaluation-page">
    <div class="page-header">
      <h1 class="page-title">学习评估</h1>
      <p class="page-subtitle">多维度学习效果分析与建议</p>
      <button class="btn-generate" :disabled="loading" @click="generateReport">
        {{ loading ? '分析中...' : '生成评估报告' }}
      </button>
    </div>

    <!-- 统计卡片（轻量，无需 LLM） -->
    <div class="stats-grid" v-if="stats">
      <div class="stat-card glass">
        <div class="stat-value">{{ stats.total_activities || 0 }}</div>
        <div class="stat-label">学习活动</div>
      </div>
      <div class="stat-card glass">
        <div class="stat-value">{{ stats.quiz_attempts || 0 }}</div>
        <div class="stat-label">练习次数</div>
      </div>
      <div class="stat-card glass">
        <div class="stat-value">{{ stats.average_quiz_score != null ? stats.average_quiz_score + '%' : '—' }}</div>
        <div class="stat-label">平均正确率</div>
      </div>
      <div class="stat-card glass">
        <div class="stat-value">{{ stats.topics_count || 0 }}</div>
        <div class="stat-label">涉及知识点</div>
      </div>
    </div>

    <!-- 图表区域 -->
    <div v-if="stats" class="charts-grid">
      <div class="chart-card glass">
        <h3 class="chart-title">评估雷达图</h3>
        <div ref="radarChart" class="chart-container"></div>
      </div>
      <div class="chart-card glass">
        <h3 class="chart-title">学习活动分布</h3>
        <div ref="pieChart" class="chart-container"></div>
      </div>
    </div>

    <!-- 空状态 -->
    <div v-if="!report && !loading" class="empty-section">
      <h3>点击「生成评估报告」获取个性化分析</h3>
      <p>系统将基于你的学习记录和画像，分析优势、薄弱点并给出学习建议</p>
    </div>

    <!-- 评估报告 -->
    <div v-if="report" class="report-section">
      <div v-if="report.summary" class="summary-card glass">
        <h3>综合评估</h3>
        <div class="summary-row"><span>综合评分</span><strong>{{ report.summary.overall_score ?? 'N/A' }}</strong></div>
        <div class="summary-row"><span>成长趋势</span><strong>{{ report.summary.growth_trend ?? 'N/A' }}</strong></div>
      </div>
      <div class="report-grid">
        <div class="report-card glass">
          <h3 class="card-title positive">✓ 优势方面</h3>
          <div v-for="(s, i) in (report.strengths || [])" :key="'s'+i" class="report-item">
            <strong>{{ s.area }}</strong>
            <p>{{ s.description }}</p>
          </div>
          <p v-if="!(report.strengths && report.strengths.length)" class="muted">暂无数据</p>
        </div>
        <div class="report-card glass">
          <h3 class="card-title negative">⚠ 需要加强</h3>
          <div v-for="(w, i) in (report.weaknesses || [])" :key="'w'+i" class="report-item">
            <strong>{{ w.area }}</strong>
            <p>{{ w.description }}</p>
          </div>
          <p v-if="!(report.weaknesses && report.weaknesses.length)" class="muted">暂无数据</p>
        </div>
      </div>
      <div class="report-card glass">
        <h3 class="card-title">💡 学习建议</h3>
        <div v-for="(r, i) in (report.recommendations || [])" :key="'r'+i" class="report-item">
          <p>{{ r.content }}</p>
        </div>
        <p v-if="!(report.recommendations && report.recommendations.length)" class="muted">暂无数据</p>
      </div>
      <div class="report-card glass" v-if="report.next_steps && report.next_steps.length">
        <h3 class="card-title">🚀 下一步行动</h3>
        <div v-for="(s, i) in report.next_steps" :key="'ns'+i" class="next-step-item">
          <span class="ns-priority" :class="nsClass(s.priority)">{{ s.priority || 'P2' }}</span>
          <div>
            <strong>{{ s.action }}</strong>
            <p>{{ s.reason }}</p>
          </div>
        </div>
      </div>
    </div>

    <div v-if="reportError" class="error-section">{{ reportError }}</div>
  </div>
</template>

<script setup>
import { ref, onMounted, watch, nextTick } from 'vue'
import api from '@/api/request'
import { ElMessage } from 'element-plus'
import * as echarts from 'echarts'

const stats = ref(null)
const report = ref(null)
const loading = ref(false)
const reportError = ref('')

const radarChart = ref(null)
const pieChart = ref(null)
let radarInstance = null
let pieInstance = null

/* ECharts 以 canvas 渲染，无法解析 CSS 自定义属性，需运行时读取令牌计算值。
   图表配色直接复用语义令牌，避免维护第二份色板。 */
function token(name) {
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim()
}
function chartColors() {
  return [
    token('--color-accent-primary'),
    token('--color-accent-secondary'),
    token('--color-success'),
    token('--color-warning'),
    token('--color-danger'),
    token('--color-type-reading'),
  ]
}

function initRadar() {
  if (!radarChart.value || !stats.value) return
  if (radarInstance) radarInstance.dispose()
  radarInstance = echarts.init(radarChart.value)
  const s = stats.value
  const r = report.value
  const overallScore = r?.summary?.overall_score ?? 0
  const knowledgeScore = ((s.topics_count || 0) / 19) * 100
  const quizScore = s.average_quiz_score ?? 0
  const resourceScore = ((s.resources_accessed || 0) / 10) * 100
  const activityScore = Math.min((s.total_activities || 0) / 30 * 100, 100)
  radarInstance.setOption({
    color: chartColors(),
    radar: {
      indicator: [
        { name: '综合评分', max: 100 },
        { name: '知识掌握', max: 100 },
        { name: '测试准确率', max: 100 },
        { name: '资源利用', max: 100 },
        { name: '学习活跃度', max: 100 },
      ],
      shape: 'polygon',
      splitNumber: 4,
      axisName: { color: token('--color-text-secondary'), fontSize: 11 },
      splitLine: { lineStyle: { color: token('--color-border-subtle') } },
      /* 交替分区改为「透明 / 令牌描边色」，替代原两组极低透明度蓝 */
      splitArea: { areaStyle: { color: ['transparent', token('--color-border-subtle')] } },
      axisLine: { lineStyle: { color: token('--color-border-default') } },
    },
    series: [{
      type: 'radar',
      data: [{
        value: [overallScore, knowledgeScore, quizScore, resourceScore, activityScore],
        name: '评估指标',
        areaStyle: { color: token('--color-accent-primary-soft') },
        lineStyle: { color: token('--color-accent-primary'), width: 2 },
        itemStyle: { color: token('--color-accent-primary') },
      }],
    }],
  })
}

function initPie() {
  if (!pieChart.value || !stats.value) return
  if (pieInstance) pieInstance.dispose()
  pieInstance = echarts.init(pieChart.value)
  const ac = stats.value.action_counts || {}
  const labelMap = { view: '浏览', complete: '完成', quiz: '练习', chat: '对话' }
  const data = Object.entries(ac).map(([k, v]) => ({ name: labelMap[k] || k, value: v }))
  if (!data.length) data.push({ name: '暂无数据', value: 1 })
  pieInstance.setOption({
    color: chartColors(),
    tooltip: { trigger: 'item', formatter: '{b}: {c} ({d}%)' },
    series: [{
      type: 'pie',
      radius: ['40%', '70%'],
      center: ['50%', '55%'],
      avoidLabelOverlap: true,
      /* borderRadius 需数值类型，无法使用令牌字符串；6 对应 --radius-sm */
      itemStyle: { borderRadius: 6, borderColor: token('--color-bg-glass'), borderWidth: 2 },
      label: { color: token('--color-text-secondary'), fontSize: 11 },
      data,
    }],
  })
}

async function fetchStats() {
  try {
    const res = await api.get('/api/evaluation/stats')
    stats.value = res.data
  } catch (e) {
    stats.value = null
  }
}

async function generateReport() {
  loading.value = true
  reportError.value = ''
  try {
    const res = await api.get('/api/evaluation', { timeout: 120000 })
    report.value = res.data.report || res.data
    ElMessage.success('评估报告已生成')
    nextTick(() => { initRadar() })
  } catch (e) {
    reportError.value = '评估报告生成失败，请稍后重试（AI 服务可能暂不可用）'
    ElMessage.error('评估生成失败')
  } finally {
    loading.value = false
  }
}

watch(stats, () => { nextTick(() => { initRadar(); initPie() }) })

onMounted(async () => {
  await fetchStats()
  nextTick(() => { initRadar(); initPie() })
})
</script>

<style scoped>
.evaluation-page { position: relative; z-index: 1; }

/* ── 页头 ── */
.page-header { display: flex; align-items: baseline; gap: var(--space-4); margin-bottom: var(--space-6); flex-wrap: wrap; }
.page-title { font-family: var(--font-family-display); font-size: var(--font-size-2xl); font-weight: var(--font-weight-semibold); color: var(--color-text-primary); letter-spacing: var(--letter-spacing-tight); margin: 0; }
.page-subtitle { color: var(--color-text-secondary); font-size: var(--font-size-base); }
.btn-generate { margin-left: auto; padding: var(--space-3) var(--space-5); background: var(--color-accent-primary); border: none; border-radius: var(--radius-md); color: var(--color-on-accent); font-size: var(--font-size-sm); cursor: pointer; transition: background var(--transition-fast); }
.btn-generate:hover:not(:disabled) { background: var(--color-accent-primary-hover); }
.btn-generate:disabled { opacity: 0.6; cursor: not-allowed; }

.glass { border: 1px solid var(--color-border-subtle); background: var(--color-bg-glass); border-radius: var(--radius-lg); }

/* ── 统计卡 ── */
.stats-grid { display: grid; grid-template-columns: repeat(4, 1fr); gap: var(--space-4); margin-bottom: var(--space-6); }
@media (max-width: 900px) { .stats-grid { grid-template-columns: repeat(2, 1fr); } }
.stat-card { padding: var(--space-5); text-align: center; }
.stat-value { font-size: var(--font-size-2xl); font-weight: var(--font-weight-bold); color: var(--color-accent-primary); }
.stat-label { font-size: var(--font-size-sm); color: var(--color-text-secondary); margin-top: var(--space-1); }

/* ── 图表 ── */
.charts-grid { display: grid; grid-template-columns: 1fr 1fr; gap: var(--space-4); margin-bottom: var(--space-6); }
@media (max-width: 900px) { .charts-grid { grid-template-columns: 1fr; } }
.chart-card { padding: var(--space-5) var(--space-6); }
.chart-title { color: var(--color-text-primary); margin: 0 0 var(--space-3) 0; font-size: var(--font-size-md); font-weight: var(--font-weight-medium); }
/* 图表容器高度由 ECharts 实例决定，保留 px */
.chart-container { width: 100%; height: 280px; }

/* ── 空状态 ── */
.empty-section { display: flex; flex-direction: column; align-items: center; padding: var(--space-16) var(--space-6); text-align: center; color: var(--color-text-secondary); }
.empty-section h3 { color: var(--color-text-primary); margin-bottom: var(--space-2); }

/* ── 评估报告 ── */
.report-section { display: flex; flex-direction: column; gap: var(--space-4); }
.summary-card { padding: var(--space-5) var(--space-6); }
.summary-card h3 { color: var(--color-text-primary); margin: 0 0 var(--space-3) 0; font-size: var(--font-size-md); }
.summary-row { display: flex; justify-content: space-between; padding: var(--space-1-5) 0; color: var(--color-text-secondary); font-size: var(--font-size-sm); }
.summary-row strong { color: var(--color-text-primary); }

.report-grid { display: grid; grid-template-columns: 1fr 1fr; gap: var(--space-4); }
@media (max-width: 900px) { .report-grid { grid-template-columns: 1fr; } }
.report-card { padding: var(--space-5) var(--space-6); }
.card-title { color: var(--color-text-primary); margin: 0 0 var(--space-3) 0; font-size: var(--font-size-md); }
.card-title.positive { color: var(--color-success); }
.card-title.negative { color: var(--color-warning); }
.report-item { padding: var(--space-2) 0; border-bottom: 1px solid var(--color-border-subtle); }
.report-item:last-child { border-bottom: none; }
.report-item strong { color: var(--color-text-primary); font-size: var(--font-size-sm); }
.report-item p { color: var(--color-text-secondary); font-size: var(--font-size-sm); margin: var(--space-1) 0 0 0; line-height: var(--line-height-base); }
.muted { color: var(--color-text-muted); font-size: var(--font-size-sm); }
.error-section { color: var(--color-danger); padding: var(--space-4); text-align: center; }

/* 下一步行动 */
.next-step-item { display: flex; align-items: flex-start; gap: var(--space-3); padding: var(--space-2) 0; border-bottom: 1px solid var(--color-border-subtle); }
.next-step-item:last-child { border-bottom: none; }
.ns-priority { padding: 2px 8px; border-radius: var(--radius-sm); font-size: 11px; font-weight: var(--font-weight-bold); background: var(--color-bg-hover); color: var(--color-text-secondary); flex-shrink: 0; }
.ns-priority.P1 { background: var(--color-danger-soft); color: var(--color-danger); }
.next-step-item strong { color: var(--color-text-primary); font-size: var(--font-size-sm); }
.next-step-item p { color: var(--color-text-secondary); font-size: var(--font-size-xs); margin: var(--space-0-5) 0 0; }
</style>
