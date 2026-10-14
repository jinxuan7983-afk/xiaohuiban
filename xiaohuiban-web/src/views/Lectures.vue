<template>
  <div class="lectures-page">
    <div class="page-header">
      <div>
        <h1 class="page-title">课程讲义</h1>
        <p class="page-subtitle">《计算机网络》{{ lectures.length }} 篇图文讲义 · 概念 + 图解 + 例题 + 考点</p>
      </div>
    </div>

    <div class="lecture-layout">
      <!-- 左侧章节目录 -->
      <aside class="toc-panel glass">
        <div v-for="ch in chapters" :key="ch.no" class="toc-chapter">
          <div class="toc-chapter-title">第 {{ ch.no }} 章 · {{ chapterNames[ch.no] || '' }}</div>
          <button
            v-for="m in ch.items" :key="m.slug"
            :class="['toc-item', { active: m.slug === currentSlug }]"
            @click="openSlug(m.slug)"
          >
            <span class="state-dot" :style="{ background: stateOf(m.name).color }" :title="stateOf(m.name).label"/>
            <span class="toc-name">{{ m.name }}</span>
            <span class="toc-diff" :title="`难度 ${m.difficulty}/5`">{{ '★'.repeat(m.difficulty) }}</span>
          </button>
        </div>
      </aside>

      <!-- 右侧讲义正文 -->
      <article class="lecture-panel glass" v-if="lecture">
        <div class="lecture-head">
          <div class="head-main">
            <h2 class="lecture-title">{{ lecture.name }}</h2>
            <div class="lecture-meta">
              <span class="meta-chip">第 {{ lecture.chapter }} 章</span>
              <span class="meta-chip">{{ lecture.category }}</span>
              <span class="meta-chip">难度 {{ lecture.difficulty }}/5</span>
              <span class="meta-chip" v-if="lecture.diagram_count">{{ lecture.diagram_count }} 张图解</span>
              <span class="state-tag" :style="{ background: stateOf(lecture.name).color + '22', color: stateOf(lecture.name).color }">
                {{ stateOf(lecture.name).label }}
              </span>
            </div>
            <div class="prereq-row" v-if="prereqLinks.length">
              <span class="prereq-label">前置：</span>
              <button v-for="p in prereqLinks" :key="p.slug" class="prereq-chip" @click="openSlug(p.slug)">{{ p.name }}</button>
            </div>
          </div>
          <div class="lecture-actions">
            <button class="btn-act ghost" @click="askAI">💬 去问 AI</button>
            <button class="btn-act amber" @click="addToReview" :disabled="reviewAdded">
              {{ reviewAdded ? '✓ 已在复习计划' : '⏰ 纳入复习计划' }}
            </button>
            <button class="btn-act" :class="{ done: learnedNow }" @click="markLearned">
              {{ learnedNow ? '✓ 已学' : '标记已学' }}
            </button>
          </div>
        </div>

        <!-- 正文：markdown + SVG 图解；拦截站内讲义链接实现无刷新跳转 -->
        <div class="lecture-md" v-html="rendered" @click="onContentClick"/>

        <div class="lecture-nav">
          <button v-if="lecture.prev" class="nav-btn" @click="openSlug(lecture.prev)">← 上一篇</button>
          <span v-else/>
          <button v-if="lecture.next" class="nav-btn" @click="openSlug(lecture.next)">下一篇 →</button>
        </div>
      </article>

      <div class="lecture-panel glass empty-panel" v-else>
        <p>{{ loading ? '加载中…' : '左侧选择一篇讲义开始学习' }}</p>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, watch, onMounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import MarkdownIt from 'markdown-it'
import hljs from 'highlight.js'
import 'highlight.js/styles/atom-one-light.css'
import { ElMessage } from 'element-plus'
import api from '@/api/request'

const route = useRoute()
const router = useRouter()

const md = new MarkdownIt({
  linkify: true,
  highlight(str, lang) {
    if (lang && hljs.getLanguage(lang)) {
      try { return hljs.highlight(str, { language: lang }).value } catch {}
    }
    return ''
  },
})

const lectures = ref([])
const lecture = ref(null)
const loading = ref(false)
const reviewAdded = ref(false)
const learnedNow = ref(false)
let currentSlug = ref(null)

const chapterNames = {
  1: '概述', 2: '物理层', 3: '数据链路层', 4: '网络层',
  5: '传输层', 6: '应用层', 7: '网络安全',
}

const STATES = {
  mastered: { label: '已掌握', color: '#4caf50' },
  learning: { label: '学习中', color: '#4c8de8' },
  weak: { label: '薄弱', color: '#e8604c' },
  new: { label: '未学', color: '#9aa4b2' },
}
const statusMap = ref({})

const chapters = computed(() => {
  const map = new Map()
  for (const m of lectures.value) {
    if (!map.has(m.chapter)) map.set(m.chapter, { no: m.chapter, items: [] })
    map.get(m.chapter).items.push(m)
  }
  return Array.from(map.values())
})

const nameToSlug = computed(() => {
  const map = {}
  for (const m of lectures.value) map[m.name] = m.slug
  return map
})

const prereqLinks = computed(() => {
  if (!lecture.value) return []
  return (lecture.value.prerequisites || [])
    .filter(n => nameToSlug.value[n])
    .map(n => ({ name: n, slug: nameToSlug.value[n] }))
})

const rendered = computed(() => (lecture.value ? md.render(lecture.value.content) : ''))

function stateOf(name) {
  return STATES[statusMap.value[name]] || STATES.new
}

async function fetchList() {
  const res = await api.get('/api/lectures')
  lectures.value = res.data
}

async function fetchStatus() {
  try {
    const res = await api.get('/api/knowledge-graph/status')
    const map = {}
    for (const n of res.data.nodes || []) map[n.name] = n.state
    statusMap.value = map
  } catch { /* 状态标记是增强信息，失败不影响阅读 */ }
}

async function loadLecture(slug) {
  if (!slug) return
  loading.value = true
  reviewAdded.value = false
  learnedNow.value = false
  try {
    const res = await api.get('/api/lectures/' + slug)
    lecture.value = res.data
    currentSlug.value = slug
  } catch {
    ElMessage.error('讲义加载失败')
  } finally {
    loading.value = false
  }
}

function openSlug(slug) {
  if (slug === currentSlug.value) return
  router.push('/lectures/' + slug)
}

// 正文里的站内讲义链接（如"关联知识点"）转为路由跳转，避免整页刷新
function onContentClick(e) {
  const a = e.target.closest('a')
  if (!a) return
  const href = a.getAttribute('href') || ''
  if (href.startsWith('/lectures/')) {
    e.preventDefault()
    openSlug(href.replace('/lectures/', ''))
  }
}

function askAI() {
  sessionStorage.setItem('xhb_pending_question', `我在学「${lecture.value.name}」这篇讲义，有几个地方想请你再讲透一些。`)
  router.push('/')
}

async function addToReview() {
  try {
    const res = await api.post('/api/review/schedule', { knowledge_point: lecture.value.name })
    reviewAdded.value = true
    ElMessage.success(`已纳入复习计划，首次复习：${formatDate(res.data.next_review_at)}`)
    fetchStatus()
  } catch (e) {
    ElMessage.error(e?.response?.data?.detail || '加入复习计划失败')
  }
}

async function markLearned() {
  try {
    await api.post(`/api/lectures/${currentSlug.value}/mark-learned`)
    learnedNow.value = true
    ElMessage.success('已记录，学习画像与评估会同步更新')
    fetchStatus()
  } catch {
    ElMessage.error('操作失败，请稍后重试')
  }
}

function formatDate(iso) {
  if (!iso) return '—'
  const d = new Date(iso)
  return `${d.getMonth() + 1}月${d.getDate()}日`
}

watch(
  () => [route.params.slug, route.query.kp],
  async ([slug, kp]) => {
    if (!lectures.value.length) await fetchList()
    let target = slug
    if (!target && kp) target = nameToSlug.value[kp]
    if (!target && lectures.value.length) target = lectures.value[0].slug
    if (target && target !== currentSlug.value) await loadLecture(target)
  },
  { immediate: false }
)

onMounted(async () => {
  await fetchList()
  fetchStatus()
  let slug = route.params.slug
  if (!slug && route.query.kp) slug = nameToSlug.value[route.query.kp]
  if (!slug && lectures.value.length) slug = lectures.value[0].slug
  if (slug) await loadLecture(slug)
})
</script>

<style scoped>
.lectures-page { position: relative; z-index: 1; }

.page-header { display: flex; align-items: baseline; gap: var(--space-4); margin-bottom: var(--space-6); }
.page-title { font-family: var(--font-family-display); font-size: var(--font-size-2xl); font-weight: var(--font-weight-semibold); color: var(--color-text-primary); letter-spacing: var(--letter-spacing-tight); }
.page-subtitle { color: var(--color-text-secondary); font-size: var(--font-size-base); }

.lecture-layout { display: grid; grid-template-columns: 264px 1fr; gap: var(--space-5); align-items: start; }
@media (max-width: 960px) { .lecture-layout { grid-template-columns: 1fr; } }

/* ── 左侧目录 ── */
.toc-panel { border-radius: var(--radius-lg); border: 1px solid var(--color-border-subtle); padding: var(--space-4); max-height: calc(100vh - 160px); overflow-y: auto; position: sticky; top: var(--space-5); }
.toc-chapter { margin-bottom: var(--space-4); }
.toc-chapter:last-child { margin-bottom: 0; }
.toc-chapter-title { font-size: var(--font-size-xs); color: var(--color-text-muted); font-weight: var(--font-weight-medium); margin-bottom: var(--space-2); letter-spacing: var(--letter-spacing-wide); }
.toc-item { display: flex; align-items: center; gap: var(--space-2); width: 100%; padding: var(--space-1-5) var(--space-2); border: none; background: transparent; border-radius: var(--radius-md); color: var(--color-text-secondary); font-size: var(--font-size-sm); cursor: pointer; text-align: left; transition: all var(--transition-fast); font-family: inherit; }
.toc-item:hover { background: var(--color-accent-primary-soft); color: var(--color-text-primary); }
.toc-item.active { background: var(--color-accent-primary-soft); color: var(--color-accent-primary); font-weight: var(--font-weight-medium); }
.state-dot { width: var(--space-1-5); height: var(--space-1-5); border-radius: var(--radius-full); flex-shrink: 0; }
.toc-name { flex: 1; }
.toc-diff { font-size: 10px; color: var(--color-warning); opacity: 0.8; letter-spacing: -1px; }

/* ── 右侧正文 ── */
.lecture-panel { border-radius: var(--radius-lg); border: 1px solid var(--color-border-subtle); padding: var(--space-6); min-height: 60vh; }
.empty-panel { display: flex; align-items: center; justify-content: center; color: var(--color-text-muted); }

.lecture-head { display: flex; justify-content: space-between; gap: var(--space-4); flex-wrap: wrap; margin-bottom: var(--space-5); padding-bottom: var(--space-4); border-bottom: 1px solid var(--color-border-subtle); }
.lecture-title { font-family: var(--font-family-display); font-size: var(--font-size-xl); font-weight: var(--font-weight-semibold); color: var(--color-text-primary); margin-bottom: var(--space-2); }
.lecture-meta { display: flex; align-items: center; gap: var(--space-2); flex-wrap: wrap; }
.meta-chip { font-size: var(--font-size-xs); color: var(--color-text-secondary); background: var(--color-bg-glass); border: 1px solid var(--color-border-subtle); border-radius: var(--radius-full); padding: var(--space-0-5) var(--space-2-5); }
.state-tag { font-size: var(--font-size-xs); padding: 2px 10px; border-radius: var(--radius-full); white-space: nowrap; }

.prereq-row { margin-top: var(--space-2); display: flex; align-items: center; gap: var(--space-1-5); flex-wrap: wrap; }
.prereq-label { font-size: var(--font-size-xs); color: var(--color-text-muted); }
.prereq-chip { font-size: var(--font-size-xs); padding: var(--space-0-5) var(--space-2-5); border-radius: var(--radius-full); border: 1px solid var(--color-accent-secondary-soft); background: var(--color-accent-secondary-soft); color: var(--color-accent-secondary); cursor: pointer; font-family: inherit; transition: all var(--transition-fast); }
.prereq-chip:hover { border-color: var(--color-accent-secondary); }

.lecture-actions { display: flex; gap: var(--space-2); align-items: flex-start; flex-shrink: 0; }
.btn-act { display: inline-flex; align-items: center; gap: var(--space-1); padding: var(--space-1-5) var(--space-3-5); border-radius: var(--radius-md); border: 1px solid var(--color-border-default); background: var(--color-bg-glass); color: var(--color-text-secondary); font-size: var(--font-size-sm); cursor: pointer; transition: all var(--transition-fast); font-family: inherit; white-space: nowrap; }
.btn-act:hover { border-color: var(--color-accent-primary); color: var(--color-accent-primary); }
.btn-act.ghost { background: var(--color-accent-primary-soft); border-color: var(--color-accent-glow); color: var(--color-accent-primary); }
.btn-act.amber:hover { border-color: var(--color-warning); color: var(--color-warning); }
.btn-act.done { color: var(--color-success); border-color: var(--color-success); background: var(--color-success-soft); }
.btn-act:disabled { cursor: default; opacity: 0.85; }

.lecture-nav { display: flex; justify-content: space-between; margin-top: var(--space-6); padding-top: var(--space-4); border-top: 1px solid var(--color-border-subtle); }
.nav-btn { padding: var(--space-2) var(--space-4); border-radius: var(--radius-md); border: 1px solid var(--color-border-subtle); background: var(--color-bg-glass); color: var(--color-text-secondary); font-size: var(--font-size-sm); cursor: pointer; font-family: inherit; transition: all var(--transition-fast); }
.nav-btn:hover { border-color: var(--color-accent-primary); color: var(--color-accent-primary); }

/* ── 讲义 markdown 排版（v-html 内容需 :deep） ── */
.lecture-md { color: var(--color-text-primary); font-size: var(--font-size-base); line-height: 1.85; }
.lecture-md :deep(h1) { font-family: var(--font-family-display); font-size: var(--font-size-xl); color: var(--color-text-primary); margin: var(--space-6) 0 var(--space-4); }
.lecture-md :deep(h2) { font-size: var(--font-size-lg); color: var(--color-text-primary); margin: var(--space-6) 0 var(--space-3); padding-left: var(--space-3); border-left: 3px solid var(--color-accent-primary); }
.lecture-md :deep(h3) { font-size: var(--font-size-md); color: var(--color-text-primary); margin: var(--space-5) 0 var(--space-2); }
.lecture-md :deep(p) { margin: var(--space-2-5) 0; color: var(--color-text-secondary); }
.lecture-md :deep(strong) { color: var(--color-text-primary); }
.lecture-md :deep(blockquote) { margin: var(--space-3) 0; padding: var(--space-2) var(--space-4); border-left: 3px solid var(--color-accent-secondary); background: var(--color-accent-secondary-soft); border-radius: 0 var(--radius-md) var(--radius-md) 0; color: var(--color-text-secondary); }
.lecture-md :deep(blockquote p) { margin: var(--space-1) 0; }
.lecture-md :deep(ul), .lecture-md :deep(ol) { padding-left: var(--space-5); color: var(--color-text-secondary); }
.lecture-md :deep(li) { margin: var(--space-1) 0; }
.lecture-md :deep(table) { width: 100%; border-collapse: collapse; margin: var(--space-3) 0; font-size: var(--font-size-sm); }
.lecture-md :deep(th) { background: var(--color-accent-primary-soft); color: var(--color-text-primary); font-weight: var(--font-weight-medium); }
.lecture-md :deep(th), .lecture-md :deep(td) { border: 1px solid var(--color-border-subtle); padding: var(--space-2) var(--space-3); text-align: left; line-height: 1.6; }
.lecture-md :deep(tr:nth-child(even) td) { background: var(--color-bg-glass); }
.lecture-md :deep(code) { font-family: var(--font-family-mono); font-size: 0.9em; background: var(--color-bg-primary); border: 1px solid var(--color-border-subtle); border-radius: var(--radius-sm); padding: 1px 5px; color: var(--color-accent-secondary); }
.lecture-md :deep(pre) { background: var(--color-bg-primary); border: 1px solid var(--color-border-subtle); border-radius: var(--radius-md); padding: var(--space-3) var(--space-4); overflow-x: auto; margin: var(--space-3) 0; }
.lecture-md :deep(pre code) { border: none; background: transparent; padding: 0; color: var(--color-text-primary); line-height: 1.6; }
.lecture-md :deep(img) { display: block; max-width: 100%; height: auto; margin: var(--space-4) auto; border: 1px solid var(--color-border-subtle); border-radius: var(--radius-md); box-shadow: var(--shadow-sm); background: #fff; }
.lecture-md :deep(a) { color: var(--color-accent-secondary); text-decoration: none; border-bottom: 1px dashed var(--color-accent-secondary); }
.lecture-md :deep(a:hover) { color: var(--color-accent-primary); border-bottom-color: var(--color-accent-primary); }
.lecture-md :deep(hr) { border: none; border-top: 1px solid var(--color-border-subtle); margin: var(--space-5) 0; }
</style>
