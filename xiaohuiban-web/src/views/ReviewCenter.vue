<template>
  <div class="review-page">
    <div class="page-header">
      <h1 class="page-title">复习中心</h1>
      <p class="page-subtitle">基于艾宾浩斯遗忘曲线与 SM-2 算法的智能复习安排</p>
    </div>

    <!-- 统计卡片 -->
    <div class="stats-grid" v-if="stats">
      <div class="stat-card glass">
        <div class="stat-value highlight" :class="{ urgent: stats.due_today > 0 }">{{ stats.due_today }}</div>
        <div class="stat-label">今日待复习</div>
      </div>
      <div class="stat-card glass">
        <div class="stat-value">{{ stats.avg_retention != null ? Math.round(stats.avg_retention * 100) + '%' : '—' }}</div>
        <div class="stat-label">平均记忆保持率</div>
      </div>
      <div class="stat-card glass">
        <div class="stat-value">{{ stats.learning }}</div>
        <div class="stat-label">学习中</div>
      </div>
      <div class="stat-card glass">
        <div class="stat-value">{{ stats.mastered }}</div>
        <div class="stat-label">已掌握</div>
      </div>
    </div>

    <!-- 图表区 -->
    <div class="charts-grid">
      <div class="chart-card glass">
        <h3 class="chart-title">遗忘曲线 · 记忆保持率</h3>
        <p class="chart-desc">R = e^(-t/S)：随时间指数衰减；每次复习拉高记忆强度 S，曲线变平</p>
        <div ref="curveChart" class="chart-box"></div>
      </div>
      <div class="chart-card glass">
        <h3 class="chart-title">未来 7 天复习安排</h3>
        <p class="chart-desc">到期知识点数量分布</p>
        <div ref="dueChart" class="chart-box"></div>
      </div>
    </div>

    <!-- 待复习列表 -->
    <div class="section glass">
      <div class="section-head">
        <h3 class="section-title">今日待复习</h3>
        <span class="section-count" v-if="stats">{{ stats.due_today }} 项</span>
      </div>

      <div v-if="dueItems.length === 0" class="empty-tip">
        🎉 当前没有到期的复习任务。继续和校慧伴对话学习《计算机网络》，知识点会自动进入复习计划。
      </div>

      <div v-else class="due-list">
        <div v-for="item in dueItems" :key="item.id" class="due-item">
          <div class="due-info">
            <div class="due-name">
              {{ item.knowledge_point }}
              <span v-if="item.days_overdue > 0" class="overdue-tag">已逾期 {{ item.days_overdue }} 天</span>
              <span v-if="item.lapse_count > 0" class="lapse-tag">遗忘过 {{ item.lapse_count }} 次</span>
            </div>
            <div class="due-meta">
              复习 {{ item.review_count }} 次 · 间隔 {{ item.interval_days }} 天 · 难度系数 {{ item.ease_factor }}
            </div>
          </div>
          <div class="due-right">
            <div class="retention-bar">
              <div class="retention-fill" :style="{ width: Math.round(item.retention * 100) + '%' }" :class="retentionClass(item.retention)"></div>
            </div>
            <span class="retention-num">{{ Math.round(item.retention * 100) }}%</span>
            <button class="btn-review" @click="openReview(item)">开始复习</button>
          </div>
        </div>
      </div>
    </div>

    <!-- 全部计划时间线 -->
    <div class="section glass" v-if="upcoming.length > 0">
      <div class="section-head">
        <h3 class="section-title">后续复习计划</h3>
      </div>
      <div class="due-list">
        <div v-for="item in upcoming" :key="item.id" class="due-item upcoming">
          <div class="due-info">
            <div class="due-name">{{ item.knowledge_point }}</div>
            <div class="due-meta">下次复习：{{ formatDate(item.next_review_at) }} · 保持率 {{ Math.round(item.retention * 100) }}%</div>
          </div>
          <button class="btn-review ghost" @click="openReview(item)">提前复习</button>
        </div>
      </div>
    </div>

    <!-- 复习弹窗：渐进式披露 -->
    <div v-if="reviewing" class="modal-mask" @click.self="closeReview">
      <div class="modal glass">
        <div class="modal-head">
          <h3>{{ reviewing.knowledge_point }}</h3>
          <button class="modal-close" @click="closeReview">✕</button>
        </div>
        <p class="modal-tip">先自己回忆，再逐层查看提示——回忆越费力，记忆越牢固 💪</p>

        <div class="hint-steps">
          <div v-for="lv in revealedLevels" :key="lv" class="hint-step" :class="'hint-lv' + lv">
            <div class="hint-label">
              {{ ['','💡 提示一（关键词线索）','🧩 提示二（结构要点）','📖 参考答案'][lv] }}
            </div>
            <div class="hint-content">{{ hintTexts[lv] || '...' }}</div>
          </div>
        </div>

        <!-- 渐进式披露按钮：从"回想一下"到逐层展开 -->
        <div class="hint-actions" v-if="!selfRating">
          <button v-if="revealedLevels.length === 0" class="btn-primary" :disabled="hintLoading" @click="reveal(1)">
            {{ hintLoading ? '生成中...' : '🔄 想不起来？看提示一' }}
          </button>
          <button v-else-if="revealedLevels.length === 1" class="btn-primary" :disabled="hintLoading" @click="reveal(2)">
            {{ hintLoading ? '生成中...' : '再提示一点' }}
          </button>
          <button v-else-if="revealedLevels.length === 2" class="btn-primary" :disabled="hintLoading" @click="reveal(3)">
            {{ hintLoading ? '生成中...' : '查看完整答案' }}
          </button>
          <button class="btn-primary ghost" @click="selfRating = true">我记得了，去评价</button>
        </div>

        <!-- AI 快速自测：出题 → 回忆 → 揭晓 → 答对/答错 -->
        <div class="quiz-section">
          <div class="quiz-head">
            <span class="quiz-title">🎯 AI 快速自测</span>
            <button v-if="!quiz" class="btn-quiz-start" :disabled="quizLoading" @click="loadQuiz">
              {{ quizLoading ? '出题中...' : '出道题考考我' }}
            </button>
          </div>
          <template v-if="quiz">
            <div class="quiz-question">{{ quiz.question }}</div>
            <template v-if="!quizRevealed">
              <p class="quiz-hint">先在脑子里组织答案，再揭晓参考答案 👇</p>
              <button class="btn-quiz-start" :disabled="quizLoading" @click="revealQuiz">揭晓参考答案</button>
            </template>
            <template v-else>
              <div class="quiz-reference">{{ quiz.reference }}</div>
              <div class="quiz-verdict" v-if="quizDone">
                <span>{{ quizDone.recalled ? '🎉 太棒了！' : '💪 没关系，遗忘是记忆的开始——' }}</span>
                下次复习：<b>{{ formatDate(quizDone.next_review_at) }}</b>
              </div>
              <div class="quiz-btns" v-else>
                <button class="btn-rate good" :disabled="quizSubmitting" @click="answerQuiz(true)">答对了</button>
                <button class="btn-rate bad" :disabled="quizSubmitting" @click="answerQuiz(false)">答错了</button>
              </div>
            </template>
          </template>
        </div>

        <!-- 自评：SM-2 quality 0-5 -->
        <div class="self-rating" v-if="selfRating">
          <p class="rating-tip">刚才的回忆效果如何？</p>
          <div class="rating-btns">
            <button class="btn-rate good" :disabled="submitting" @click="submit(5)">完全记得</button>
            <button class="btn-rate ok" :disabled="submitting" @click="submit(3)">有点模糊</button>
            <button class="btn-rate bad" :disabled="submitting" @click="submit(1)">想不起来</button>
          </div>
        </div>

        <div v-if="reviewDone" class="review-done">
          ✅ 已记录！下次复习：<strong>{{ formatDate(nextReviewAt) }}</strong>
          <span v-if="nextStatus === 'mastered'" class="mastered-tag">🎉 该知识点已掌握</span>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, onMounted, onUnmounted, nextTick } from 'vue'
import * as echarts from 'echarts'
import api from '@/api/request'

const stats = ref(null)
const schedules = ref([])
const reviewing = ref(null)
const revealedLevels = ref([])
const hintTexts = ref({})
const hintLoading = ref(false)
const selfRating = ref(false)
const submitting = ref(false)
const reviewDone = ref(false)
const nextReviewAt = ref(null)
const nextStatus = ref('')
// AI 快速自测
const quiz = ref(null)
const quizLoading = ref(false)
const quizRevealed = ref(false)
const quizSubmitting = ref(false)
const quizDone = ref(null)

const curveChart = ref(null)
const dueChart = ref(null)
let curveInstance = null
let dueInstance = null

const dueItems = computed(() => stats.value?.due_items || [])
const upcoming = computed(() =>
  schedules.value.filter(s => s.status !== 'mastered' && !dueItems.value.some(d => d.id === s.id)).slice(0, 8)
)

function retentionClass(r) {
  if (r < 0.4) return 'low'
  if (r < 0.75) return 'mid'
  return 'high'
}

function formatDate(iso) {
  if (!iso) return '—'
  const d = new Date(iso)
  return `${d.getMonth() + 1}月${d.getDate()}日 ${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`
}

async function fetchData() {
  try {
    const [statsRes, schedRes] = await Promise.all([
      api.get('/api/review/stats'),
      api.get('/api/review/schedule'),
    ])
    stats.value = statsRes.data
    schedules.value = schedRes.data
    await nextTick()
    renderCharts()
  } catch (e) {
    console.error('加载复习数据失败:', e)
  }
}

// ── 遗忘曲线：以"距上次学习天数"为横轴，R=e^(-t/S) 画出当前衰减与复习后对比 ──
function renderCharts() {
  if (curveChart.value) {
    if (curveInstance) curveInstance.dispose()
    curveInstance = echarts.init(curveChart.value)

    const target = (stats.value?.due_items || []).find(s => s.last_reviewed_at) ||
      schedules.value.find(s => s.status !== 'mastered' && s.last_reviewed_at)
    const series = []
    const days = []

    if (target) {
      const S = Math.max(0.5, target.interval_days || 1)
      const span = Math.max(10, Math.ceil(S * 2.2))
      for (let t = 0; t <= span; t += 1) days.push(t)
      series.push({
        name: '当前记忆衰减',
        type: 'line',
        smooth: true,
        data: days.map(t => +(100 * Math.exp(-t / S)).toFixed(1)),
        itemStyle: { color: '#e8604c' },
        areaStyle: { opacity: 0.15 },
      })
      // 复习后：记忆强度提升（S 扩大 ease_factor 倍），曲线明显变平
      const S2 = S * (target.ease_factor || 2.5)
      series.push({
        name: '复习后（预期）',
        type: 'line',
        smooth: true,
        data: days.map(t => +(100 * Math.exp(-t / S2)).toFixed(1)),
        itemStyle: { color: '#4c8de8' },
      })
    } else {
      // 没有复习历史：展示标准艾宾浩斯曲线示意
      for (let t = 0; t <= 30; t += 1) days.push(t)
      series.push({
        name: '标准艾宾浩斯曲线（20分钟后即遗忘42%）',
        type: 'line',
        smooth: true,
        data: days.map(t => +(100 * Math.exp(-t / 1.5)).toFixed(1)),
        itemStyle: { color: '#e8604c' },
        areaStyle: { opacity: 0.15 },
      })
    }

    curveInstance.setOption({
      tooltip: { trigger: 'axis', valueFormatter: v => v + '%' },
      legend: { top: 0, textStyle: { fontSize: 11 } },
      grid: { left: 40, right: 16, top: 32, bottom: 28 },
      xAxis: { type: 'category', data: days.map(d => d + '天'), axisLabel: { interval: Math.max(0, Math.ceil(days.length / 8) - 1) } },
      yAxis: { type: 'value', min: 0, max: 100, axisLabel: { formatter: '{value}%' } },
      series,
    })
  }

  if (dueChart.value) {
    if (dueInstance) dueInstance.dispose()
    dueInstance = echarts.init(dueChart.value)
    const days = stats.value?.due_by_day || []
    dueInstance.setOption({
      tooltip: { trigger: 'axis' },
      grid: { left: 32, right: 16, top: 20, bottom: 28 },
      xAxis: { type: 'category', data: days.map(d => d.label) },
      yAxis: { type: 'value', minInterval: 1 },
      series: [{
        type: 'bar',
        data: days.map(d => d.count),
        barWidth: 22,
        itemStyle: { color: '#8b6ce8', borderRadius: [6, 6, 0, 0] },
      }],
    })
  }
}

// ── 渐进式披露复习 ──
async function openReview(item) {
  reviewing.value = item
  revealedLevels.value = []
  hintTexts.value = {}
  selfRating.value = false
  reviewDone.value = false
  nextReviewAt.value = null
  nextStatus.value = item.status
  // 重置自测区
  quiz.value = null
  quizRevealed.value = false
  quizDone.value = null
}

function closeReview() {
  reviewing.value = null
  fetchData()
}

async function reveal(level) {
  hintLoading.value = true
  try {
    const res = await api.post(`/api/review/${reviewing.value.id}/hint`, null, { params: { level } })
    hintTexts.value = { ...hintTexts.value, [level]: res.data.hint }
    revealedLevels.value = [...revealedLevels.value, level]
  } catch (e) {
    console.error('获取提示失败:', e)
  } finally {
    hintLoading.value = false
  }
}

async function submit(quality) {
  submitting.value = true
  try {
    const res = await api.post(`/api/review/${reviewing.value.id}/result`, { quality })
    nextReviewAt.value = res.data.next_review_at
    nextStatus.value = res.data.status
    reviewDone.value = true
    selfRating.value = false
  } catch (e) {
    console.error('提交复习结果失败:', e)
  } finally {
    submitting.value = false
  }
}

// ── AI 快速自测 ──
async function loadQuiz() {
  quizLoading.value = true
  try {
    const res = await api.post(`/api/review/${reviewing.value.id}/quiz`)
    quiz.value = { question: res.data.question, reference: '' }
    quizRevealed.value = false
    quizDone.value = null
  } catch (e) {
    console.error('生成自测题失败:', e)
  } finally {
    quizLoading.value = false
  }
}

async function revealQuiz() {
  try {
    const res = await api.post(`/api/review/${reviewing.value.id}/quiz/reveal`)
    quiz.value = { ...quiz.value, reference: res.data.reference }
    quizRevealed.value = true
  } catch (e) {
    console.error('揭晓答案失败:', e)
  }
}

async function answerQuiz(recalled) {
  quizSubmitting.value = true
  try {
    const res = await api.post(`/api/review/${reviewing.value.id}/quiz/answer`, { recalled })
    quizDone.value = { recalled, next_review_at: res.data.next_review_at }
    // 同步列表里的计划状态
    reviewing.value = { ...reviewing.value, status: res.data.status, interval_days: res.data.interval_days }
  } catch (e) {
    console.error('提交自测结果失败:', e)
  } finally {
    quizSubmitting.value = false
  }
}

function handleResize() {
  curveInstance?.resize()
  dueInstance?.resize()
}

onMounted(() => {
  fetchData()
  window.addEventListener('resize', handleResize)
})

onUnmounted(() => {
  window.removeEventListener('resize', handleResize)
  curveInstance?.dispose()
  dueInstance?.dispose()
})
</script>

<style scoped>
.review-page {
  padding: var(--space-6);
  max-width: 1100px;
  margin: 0 auto;
}

.page-header { margin-bottom: var(--space-6); }
.page-title {
  font-family: var(--font-family-display);
  font-size: var(--font-size-xl);
  font-weight: var(--font-weight-semibold);
  color: var(--color-text-primary);
  margin: 0 0 var(--space-2);
}
.page-subtitle { color: var(--color-text-secondary); margin: 0; font-size: var(--font-size-sm); }

/* 统计卡 */
.stats-grid {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: var(--space-4);
  margin-bottom: var(--space-5);
}
.stat-card { padding: var(--space-5); text-align: center; }
.stat-value {
  font-size: 32px;
  font-weight: var(--font-weight-semibold);
  font-family: var(--font-family-display);
  color: var(--color-text-primary);
}
.stat-value.highlight { color: var(--color-accent-primary); }
.stat-value.urgent { color: var(--color-danger, #e8604c); }
.stat-label { color: var(--color-text-secondary); font-size: var(--font-size-sm); margin-top: var(--space-2); }

/* 图表 */
.charts-grid {
  display: grid;
  grid-template-columns: 3fr 2fr;
  gap: var(--space-4);
  margin-bottom: var(--space-5);
}
.chart-card { padding: var(--space-5); }
.chart-title { margin: 0 0 var(--space-1); font-size: var(--font-size-base); color: var(--color-text-primary); }
.chart-desc { margin: 0 0 var(--space-3); font-size: var(--font-size-xs); color: var(--color-text-muted); }
.chart-box { height: 240px; }

/* 列表 */
.section { padding: var(--space-5); margin-bottom: var(--space-5); }
.section-head { display: flex; align-items: center; justify-content: space-between; margin-bottom: var(--space-4); }
.section-title { margin: 0; font-size: var(--font-size-base); color: var(--color-text-primary); }
.section-count { color: var(--color-text-muted); font-size: var(--font-size-sm); }

.due-list { display: flex; flex-direction: column; gap: var(--space-3); }
.due-item {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-4);
  padding: var(--space-3) var(--space-4);
  background: var(--color-bg-secondary);
  border: 1px solid var(--color-border-subtle);
  border-radius: var(--radius-md);
}
.due-item.upcoming { opacity: 0.75; }
.due-name {
  font-weight: var(--font-weight-medium);
  color: var(--color-text-primary);
  display: flex;
  align-items: center;
  gap: var(--space-2);
  flex-wrap: wrap;
}
.due-meta { font-size: var(--font-size-xs); color: var(--color-text-muted); margin-top: 2px; }

.overdue-tag, .lapse-tag, .mastered-tag {
  font-size: 11px;
  padding: 1px 8px;
  border-radius: var(--radius-full);
  font-weight: normal;
}
.overdue-tag { background: rgba(232, 96, 76, 0.12); color: #e8604c; }
.lapse-tag { background: rgba(232, 179, 76, 0.14); color: #b8862c; }
.mastered-tag { background: rgba(76, 175, 80, 0.14); color: #388e3c; }

.due-right { display: flex; align-items: center; gap: var(--space-3); flex-shrink: 0; }
.retention-bar {
  width: 90px;
  height: 8px;
  border-radius: var(--radius-full);
  background: var(--color-bg-hover);
  overflow: hidden;
}
.retention-fill { height: 100%; border-radius: var(--radius-full); transition: width 0.4s ease; }
.retention-fill.low { background: #e8604c; }
.retention-fill.mid { background: #e8b34c; }
.retention-fill.high { background: #4caf50; }
.retention-num { font-size: var(--font-size-sm); color: var(--color-text-secondary); width: 42px; text-align: right; }

.btn-review {
  padding: var(--space-2) var(--space-4);
  background: var(--color-accent-primary);
  color: var(--color-on-accent);
  border: none;
  border-radius: var(--radius-sm);
  font-size: var(--font-size-sm);
  font-family: var(--font-family);
  cursor: pointer;
  transition: filter 0.15s ease;
}
.btn-review:hover { filter: brightness(1.1); }
.btn-review.ghost {
  background: transparent;
  color: var(--color-accent-primary);
  border: 1px solid var(--color-accent-primary);
}

.empty-tip { color: var(--color-text-secondary); font-size: var(--font-size-sm); text-align: center; padding: var(--space-6) 0; }

/* 复习弹窗 */
.modal-mask {
  position: fixed;
  inset: 0;
  background: rgba(0, 0, 0, 0.4);
  display: flex;
  align-items: center;
  justify-content: center;
  z-index: 1000;
}
.modal {
  width: min(560px, 92vw);
  max-height: 82vh;
  overflow-y: auto;
  padding: var(--space-6);
  border-radius: var(--radius-lg);
}
.modal-head { display: flex; align-items: center; justify-content: space-between; margin-bottom: var(--space-2); }
.modal-head h3 { margin: 0; font-family: var(--font-family-display); color: var(--color-text-primary); }
.modal-close {
  background: none;
  border: none;
  font-size: 16px;
  color: var(--color-text-muted);
  cursor: pointer;
}
.modal-tip { color: var(--color-text-secondary); font-size: var(--font-size-sm); margin: 0 0 var(--space-4); }

.hint-steps { display: flex; flex-direction: column; gap: var(--space-3); margin-bottom: var(--space-4); }
.hint-step { padding: var(--space-3) var(--space-4); border-radius: var(--radius-md); border: 1px solid var(--color-border-subtle); }
.hint-lv1 { background: rgba(139, 108, 232, 0.07); }
.hint-lv2 { background: rgba(76, 141, 232, 0.07); }
.hint-lv3 { background: rgba(76, 175, 80, 0.07); }
.hint-label { font-size: var(--font-size-xs); color: var(--color-text-muted); margin-bottom: var(--space-1); }
.hint-content { font-size: var(--font-size-sm); color: var(--color-text-primary); line-height: 1.7; white-space: pre-wrap; }

.hint-actions { display: flex; gap: var(--space-3); flex-wrap: wrap; }
.btn-primary {
  padding: var(--space-2) var(--space-5);
  background: var(--color-accent-primary);
  color: var(--color-on-accent);
  border: none;
  border-radius: var(--radius-sm);
  font-size: var(--font-size-sm);
  font-family: var(--font-family);
  cursor: pointer;
}
.btn-primary.ghost { background: transparent; color: var(--color-accent-primary); border: 1px solid var(--color-accent-primary); }
.btn-primary:disabled { opacity: 0.5; cursor: not-allowed; }

.self-rating { margin-top: var(--space-2); }
.rating-tip { color: var(--color-text-secondary); font-size: var(--font-size-sm); margin: 0 0 var(--space-3); }
.rating-btns { display: flex; gap: var(--space-3); }

/* AI 快速自测 */
.quiz-section {
  margin-top: var(--space-4);
  padding: var(--space-4);
  border-radius: var(--radius-md);
  border: 1px dashed var(--color-accent-primary);
  background: var(--color-accent-primary-soft);
}
.quiz-head { display: flex; justify-content: space-between; align-items: center; margin-bottom: var(--space-2); }
.quiz-title { font-size: var(--font-size-sm); font-weight: var(--font-weight-medium); color: var(--color-text-primary); }
.btn-quiz-start {
  padding: var(--space-1) var(--space-4);
  background: var(--color-accent-primary);
  color: var(--color-on-accent);
  border: none;
  border-radius: var(--radius-sm);
  font-size: var(--font-size-xs);
  font-family: var(--font-family);
  cursor: pointer;
}
.btn-quiz-start:disabled { opacity: 0.5; cursor: not-allowed; }
.quiz-question { font-size: var(--font-size-sm); color: var(--color-text-primary); line-height: 1.7; font-weight: var(--font-weight-medium); }
.quiz-hint { font-size: var(--font-size-xs); color: var(--color-text-muted); margin: var(--space-2) 0; }
.quiz-reference {
  margin-top: var(--space-2);
  padding: var(--space-3);
  border-radius: var(--radius-sm);
  background: var(--color-bg-primary);
  font-size: var(--font-size-xs);
  color: var(--color-text-secondary);
  line-height: 1.7;
}
.quiz-verdict { margin-top: var(--space-3); font-size: var(--font-size-sm); color: var(--color-text-secondary); }
.quiz-verdict b { color: var(--color-accent-primary); }
.quiz-btns { display: flex; gap: var(--space-3); margin-top: var(--space-3); }
.btn-rate {
  flex: 1;
  padding: var(--space-3);
  border: none;
  border-radius: var(--radius-md);
  font-size: var(--font-size-sm);
  font-family: var(--font-family);
  cursor: pointer;
  color: #fff;
}
.btn-rate.good { background: #4caf50; }
.btn-rate.ok { background: #e8b34c; }
.btn-rate.bad { background: #e8604c; }
.btn-rate:disabled { opacity: 0.5; cursor: not-allowed; }

.review-done {
  margin-top: var(--space-4);
  padding: var(--space-3) var(--space-4);
  background: rgba(76, 175, 80, 0.1);
  border-radius: var(--radius-md);
  color: var(--color-text-primary);
  font-size: var(--font-size-sm);
  display: flex;
  align-items: center;
  gap: var(--space-2);
  flex-wrap: wrap;
}

@media (max-width: 900px) {
  .stats-grid { grid-template-columns: repeat(2, 1fr); }
  .charts-grid { grid-template-columns: 1fr; }
}
</style>
