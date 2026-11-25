<template>
  <div class="footprint-page">
    <div class="page-header">
      <div>
        <h1 class="page-title">学习足迹</h1>
        <p class="page-subtitle">记录每一次学习行为，看清自己的成长轨迹</p>
      </div>
      <div class="header-right">
        <span v-if="isMember" class="member-badge">
          {{ levelName }} · 剩余 {{ daysLeft }} 天
        </span>
        <button v-else class="btn-upgrade" @click="$router.push('/member')">开通会员解锁全时段</button>
      </div>
    </div>

    <!-- 概览统计 -->
    <div class="stats-grid" v-if="summary">
      <div class="stat-card glass">
        <div class="stat-value">{{ summary.total_actions }}</div>
        <div class="stat-label">学习行为</div>
      </div>
      <div class="stat-card glass">
        <div class="stat-value">{{ summary.active_days }}</div>
        <div class="stat-label">活跃天数</div>
      </div>
      <div class="stat-card glass">
        <div class="stat-value">{{ summary.current_streak }}</div>
        <div class="stat-label">连续打卡（天）</div>
      </div>
      <div class="stat-card glass">
        <div class="stat-value">{{ summary.max_streak }}</div>
        <div class="stat-label">最长连续（天）</div>
      </div>
      <div class="stat-card glass">
        <div class="stat-value">{{ summary.avg_daily }}</div>
        <div class="stat-label">日均行为</div>
      </div>
      <div class="stat-card glass">
        <div class="stat-value">{{ peakHourText }}</div>
        <div class="stat-label">学习高峰时段</div>
      </div>
    </div>

    <!-- 热力图 -->
    <section class="section glass">
      <div class="section-head">
        <h3 class="section-title">学习热力图</h3>
        <span class="section-meta" v-if="heatmap">
          {{ heatmap.range_start }} ~ {{ heatmap.range_end }}（{{ heatmap.days }} 天）
        </span>
      </div>

      <div class="heatmap-wrap" v-if="heatmap">
        <!-- 全时段：GitHub 风格网格 -->
        <template v-if="!isWeekStrip">
          <div class="heatmap-grid">
            <div
              v-for="cell in heatmap.cells"
              :key="cell.date"
              class="heat-cell"
              :class="`level-${cell.level}`"
              :title="`${cell.date} · ${cell.count} 次`"
            />
          </div>
        </template>
        <!-- 短窗口（免费版 7 天）：横排卡片 -->
        <template v-else>
          <div class="week-strip">
            <div
              v-for="cell in heatmap.cells"
              :key="cell.date"
              class="week-cell"
              :class="`level-${cell.level}`"
              :title="`${cell.date} · ${cell.count} 次`"
            >
              <span class="wc-count">{{ cell.count }}</span>
              <span class="wc-date">{{ cell.date.slice(5) }}</span>
            </div>
          </div>
        </template>
        <div class="heatmap-legend">
          <span class="legend-text">少</span>
          <span class="heat-cell level-0" />
          <span class="heat-cell level-1" />
          <span class="heat-cell level-2" />
          <span class="heat-cell level-3" />
          <span class="heat-cell level-4" />
          <span class="legend-text">多</span>
        </div>
      </div>

      <div v-if="heatmap?.limited" class="limit-tip">
        免费版仅展示最近 7 天，开通会员可回溯 365 天完整轨迹
      </div>
    </section>

    <!-- 会员权益区：时段分布 + 月度趋势 -->
    <div class="charts-grid">
      <section class="section glass locked-host">
        <div class="section-head">
          <h3 class="section-title">学习时段分布</h3>
          <span class="section-meta" v-if="hourly?.unlocked">24 小时活跃度</span>
        </div>
        <div ref="hourlyChart" class="chart-container"></div>
        <div v-if="hourly && !hourly.unlocked" class="paywall">
          <div class="paywall-inner">
            <div class="paywall-title">会员专属</div>
            <p>解锁 24 小时学习时段分布，找到你的高效学习区间</p>
            <button class="btn-upgrade" @click="$router.push('/member')">立即开通</button>
          </div>
        </div>
      </section>

      <section class="section glass locked-host">
        <div class="section-head">
          <h3 class="section-title">月度活跃趋势</h3>
          <span class="section-meta" v-if="trend?.unlocked">近 12 个月</span>
        </div>
        <div ref="trendChart" class="chart-container"></div>
        <div v-if="trend && !trend.unlocked" class="paywall">
          <div class="paywall-inner">
            <div class="paywall-title">会员专属</div>
            <p>解锁月度趋势，看清长期学习投入变化</p>
            <button class="btn-upgrade" @click="$router.push('/member')">立即开通</button>
          </div>
        </div>
      </section>
    </div>

    <!-- 活跃时间线 -->
    <section class="section glass">
      <div class="section-head">
        <h3 class="section-title">活跃时间线</h3>
        <span class="section-meta" v-if="timeline">
          最近 {{ timeline.items.length }} 条{{ isMember ? '' : '（会员可看 200 条）' }}
        </span>
      </div>

      <div class="timeline" v-if="timeline?.items?.length">
        <div v-for="item in timeline.items" :key="item.id" class="timeline-item">
          <span class="tl-dot" :style="{ background: actionColor(item.action) }" />
          <div class="tl-body">
            <div class="tl-line">
              <strong>{{ item.action_label }}</strong>
              <span v-if="item.knowledge_point" class="tl-tag">{{ item.knowledge_point }}</span>
            </div>
            <div class="tl-meta">
              {{ item.time }}
              <span v-if="item.detail?.preview" class="tl-preview">· {{ item.detail.preview }}</span>
            </div>
          </div>
        </div>
      </div>
      <p v-else class="muted">暂无学习记录，去对话页提问或生成资源即可产生足迹</p>
    </section>
  </div>
</template>

<script setup>
import { ref, computed, onMounted, nextTick, watch } from 'vue'
import api from '@/api/request'
import * as echarts from 'echarts'
import { useMembershipStore } from '@/stores/membership'
import { useUserStore } from '@/stores/user'

const memberStore = useMembershipStore()
const userStore = useUserStore()

const isMember = computed(() => memberStore.isMember)
const levelName = computed(() => memberStore.levelName)
const daysLeft = computed(() => memberStore.daysLeft)

const heatmap = ref(null)
const hourly = ref(null)
const trend = ref(null)
const timeline = ref(null)
const summary = ref(null)

const hourlyChart = ref(null)
const trendChart = ref(null)
let hourlyInstance = null
let trendInstance = null

/* 行为类型色统一走设计令牌（src/styles/tokens.css），
   原为 8 个硬编码 hex，其中 #22d3ee 游离于令牌之外，已纳管为 --color-chart-cyan */
const ACTION_COLORS = {
  login: 'var(--color-success)',
  chat: 'var(--color-accent-primary)',
  view: 'var(--color-accent-secondary)',
  complete: 'var(--color-accent-primary)',
  quiz: 'var(--color-warning)',
  resource: 'var(--color-type-reading)',
  path: 'var(--color-chart-cyan)',
  evaluation: 'var(--color-danger)'
}
function actionColor(a) {
  return ACTION_COLORS[a] || 'var(--color-text-secondary)'
}

const isWeekStrip = computed(() => (heatmap.value?.cells?.length ?? 0) <= 14)

const peakHourText = computed(() => {
  const h = summary.value?.peak_hour
  if (h === null || h === undefined) return '—'
  return `${String(h).padStart(2, '0')}:00`
})

async function loadFootprint() {
  if (!userStore.isLoggedIn) return
  try {
    const { data } = await api.get('/api/footprint/overview', { params: { days: 365 } })
    heatmap.value = data.heatmap
    hourly.value = data.hourly
    trend.value = data.monthly_trend
    timeline.value = data.timeline
    summary.value = data.summary
    await nextTick()
    renderHourly()
    renderTrend()
  } catch (e) {
    console.warn('足迹加载失败', e)
  }
}

/* ECharts 以 canvas 渲染，无法解析 CSS 自定义属性，需运行时读取令牌计算值 */
function token(name) {
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim()
}

function renderHourly() {
  if (!hourlyChart.value || !hourly.value?.unlocked) return
  if (hourlyInstance) hourlyInstance.dispose()
  hourlyInstance = echarts.init(hourlyChart.value)
  const hours = Array.from({ length: 24 }, (_, i) => `${String(i).padStart(2, '0')}时`)
  hourlyInstance.setOption({
    grid: { left: 40, right: 16, top: 24, bottom: 32 },
    tooltip: { trigger: 'axis', backgroundColor: token('--color-bg-elevated'), borderColor: token('--color-border-default'), textStyle: { color: token('--color-text-primary') } },
    xAxis: { type: 'category', data: hours, axisLabel: { color: token('--color-text-secondary'), fontSize: 10, interval: 2 }, axisLine: { lineStyle: { color: token('--color-border-default') } } },
    yAxis: { type: 'value', axisLabel: { color: token('--color-text-secondary'), fontSize: 10 }, splitLine: { lineStyle: { color: token('--color-border-subtle') } } },
    series: [{
      type: 'bar',
      data: hourly.value.hours,
      /* borderRadius 需数值类型，无法使用令牌字符串；4 对应 --radius-sm */
      itemStyle: { color: token('--color-accent-primary'), borderRadius: [4, 4, 0, 0] },
      barMaxWidth: 16
    }]
  })
}

function renderTrend() {
  if (!trendChart.value || !trend.value?.unlocked) return
  if (trendInstance) trendInstance.dispose()
  trendInstance = echarts.init(trendChart.value)
  const items = trend.value.items || []
  trendInstance.setOption({
    grid: { left: 40, right: 16, top: 24, bottom: 32 },
    tooltip: { trigger: 'axis', backgroundColor: token('--color-bg-elevated'), borderColor: token('--color-border-default'), textStyle: { color: token('--color-text-primary') } },
    xAxis: { type: 'category', data: items.map(i => i.month), axisLabel: { color: token('--color-text-secondary'), fontSize: 10 }, axisLine: { lineStyle: { color: token('--color-border-default') } } },
    yAxis: { type: 'value', axisLabel: { color: token('--color-text-secondary'), fontSize: 10 }, splitLine: { lineStyle: { color: token('--color-border-subtle') } } },
    series: [{
      type: 'line',
      smooth: true,
      data: items.map(i => i.count),
      itemStyle: { color: token('--color-accent-secondary') },
      areaStyle: { color: token('--color-accent-secondary-soft') }
    }]
  })
}

watch(() => memberStore.isMember, () => loadFootprint())

onMounted(async () => {
  await memberStore.fetchStatus()
  await loadFootprint()
})
</script>

<style scoped>
.glass { border: 1px solid var(--color-border-subtle); background: var(--color-bg-glass); border-radius: var(--radius-lg); }

/* 1200px 为内容区可读宽度上限，属布局约束，保留 px */
.footprint-page { padding: var(--space-8); max-width: 1200px; margin: 0 auto; }
.page-header { display: flex; justify-content: space-between; align-items: flex-start; gap: var(--space-4); margin-bottom: var(--space-6); }
.page-title { font-size: var(--font-size-2xl); font-weight: var(--font-weight-semibold); color: var(--color-text-primary); margin: 0 0 var(--space-1); }
.page-subtitle { color: var(--color-text-secondary); font-size: var(--font-size-sm); margin: 0; }

/* 会员徽标：渐变底色改用 soft 令牌组合，文字提亮以增强对比 */
.member-badge { display: inline-block; padding: var(--space-1-5) var(--space-4); border-radius: var(--radius-full); background: linear-gradient(135deg, var(--color-accent-primary-soft), var(--color-accent-secondary-soft)); border: 1px solid var(--color-accent-glow); color: var(--color-text-primary); font-size: var(--font-size-sm); }
.btn-upgrade { padding: var(--space-3) var(--space-5); border-radius: var(--radius-md); border: none; background: linear-gradient(135deg, var(--color-accent-primary), var(--color-accent-secondary)); color: var(--color-on-accent); font-size: var(--font-size-sm); font-weight: var(--font-weight-medium); cursor: pointer; transition: opacity var(--transition-fast); }
.btn-upgrade:hover { opacity: 0.88; }

.stats-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: var(--space-4); margin-bottom: var(--space-6); }
.stat-card { padding: var(--space-5); text-align: center; }
.stat-value { font-size: var(--font-size-xl); font-weight: var(--font-weight-semibold); color: var(--color-text-primary); }
.stat-label { font-size: var(--font-size-xs); color: var(--color-text-secondary); margin-top: var(--space-1); }

.section { padding: var(--space-5); margin-bottom: var(--space-6); }
.section-head { display: flex; justify-content: space-between; align-items: center; margin-bottom: var(--space-4); }
.section-title { font-size: var(--font-size-md); font-weight: var(--font-weight-medium); color: var(--color-text-primary); margin: 0; }
.section-meta { font-size: var(--font-size-xs); color: var(--color-text-muted); }

/* ── 热力图 ──
   13px 单元尺寸与 3px 间隙为网格精度参数，非通用间距与圆角，保留 px */
.heatmap-wrap { overflow-x: auto; }
.heatmap-grid { display: grid; grid-auto-flow: column; grid-template-rows: repeat(7, 13px); gap: 3px; min-width: max-content; }
.heat-cell { width: 13px; height: 13px; border-radius: 3px; background: var(--color-heat-0); }
.heat-cell.level-1 { background: var(--color-heat-1); }
.heat-cell.level-2 { background: var(--color-heat-2); }
.heat-cell.level-3 { background: var(--color-heat-3); }
.heat-cell.level-4 { background: var(--color-heat-4); }

.week-strip { display: flex; gap: var(--space-2); flex-wrap: wrap; }
/* 62px 为周卡片固定宽度，保留 px */
.week-cell { width: 62px; padding: var(--space-3) 0; border-radius: var(--radius-md); text-align: center; background: var(--color-heat-0); border: 1px solid transparent; }
.week-cell.level-1 { background: var(--color-heat-1); border-color: var(--color-accent-glow); }
.week-cell.level-2 { background: var(--color-heat-2); border-color: var(--color-accent-glow); }
.week-cell.level-3 { background: var(--color-heat-3); border-color: var(--color-accent-glow); }
.week-cell.level-4 { background: var(--color-heat-4); border-color: var(--color-accent-primary); }
.wc-count { display: block; font-size: var(--font-size-md); font-weight: var(--font-weight-semibold); color: var(--color-text-primary); }
.wc-date { display: block; font-size: var(--font-size-xs); color: var(--color-text-muted); margin-top: var(--space-0-5); }
.heatmap-legend { display: flex; align-items: center; gap: var(--space-1); margin-top: var(--space-3); justify-content: flex-end; }
.legend-text { font-size: var(--font-size-xs); color: var(--color-text-muted); }
.limit-tip { margin-top: var(--space-3); font-size: var(--font-size-xs); color: var(--color-warning); }

.charts-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(360px, 1fr)); gap: var(--space-4); }
/* 图表容器高度由 ECharts 实例决定，保留 px */
.chart-container { height: 220px; }
.locked-host { position: relative; }
.paywall { position: absolute; inset: 0; border-radius: var(--radius-lg); background: var(--color-overlay-scrim); backdrop-filter: blur(3px); display: flex; align-items: center; justify-content: center; }
.paywall-inner { text-align: center; padding: var(--space-5); }
.paywall-title { font-size: var(--font-size-md); font-weight: var(--font-weight-semibold); color: var(--color-warning); margin-bottom: var(--space-2); }
.paywall-inner p { font-size: var(--font-size-sm); color: var(--color-text-secondary); margin-bottom: var(--space-4); }

.timeline { display: flex; flex-direction: column; gap: var(--space-3); max-height: 420px; overflow-y: auto; }
.timeline-item { display: flex; gap: var(--space-3); align-items: flex-start; }
.tl-dot { width: var(--space-2); height: var(--space-2); border-radius: var(--radius-full); margin-top: var(--space-1-5); flex-shrink: 0; }
.tl-line { display: flex; align-items: center; gap: var(--space-2); }
.tl-line strong { font-size: var(--font-size-sm); color: var(--color-text-primary); font-weight: var(--font-weight-medium); }
.tl-tag { font-size: var(--font-size-xs); padding: var(--space-0-5) var(--space-2); border-radius: var(--radius-full); background: var(--color-accent-primary-soft); color: var(--color-accent-primary); }
.tl-meta { font-size: var(--font-size-xs); color: var(--color-text-muted); margin-top: var(--space-0-5); }
.tl-preview { margin-left: var(--space-1); }
.muted { color: var(--color-text-muted); font-size: var(--font-size-sm); }
</style>
