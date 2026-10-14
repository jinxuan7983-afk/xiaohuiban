<template>
  <div class="resources-page">
    <div class="page-header">
      <h1 class="page-title">学习资源</h1>
      <p class="page-subtitle">AI 生成的个性化学习资料</p>
    </div>

    <!-- Type Filters -->
    <div class="filter-bar">
      <button v-for="t in types" :key="t.key" :class="['filter-chip', { active: activeType === t.key }]" @click="activeType = t.key; fetchResources()">
        <span class="chip-dot" :style="{ background: t.color }"/>{{ t.label }}
      </button>
      <button class="filter-chip export-all" @click="exportAll" v-if="resources.length > 0">
        <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" y1="15" x2="12" y2="3"/></svg>
        打包导出全部
      </button>
    </div>

    <!-- Knowledge Point Filter（课程筛选：按知识点归类） -->
    <div class="kp-filter-bar" v-if="allKnowledgePoints.length > 0">
      <span class="kp-filter-label">知识点：</span>
      <button :class="['kp-chip', { active: activeKp === 'all' }]" @click="activeKp = 'all'">全部</button>
      <button v-for="kp in allKnowledgePoints" :key="kp" :class="['kp-chip', { active: activeKp === kp }]" @click="activeKp = kp">{{ kp }}</button>
    </div>

    <div v-if="resources.length === 0" class="empty-section">
      <div class="empty-graphic">
        <svg viewBox="0 0 120 120" fill="none"><rect x="20" y="20" width="80" height="80" rx="8" stroke="var(--color-accent-primary)" stroke-width="1.5"/><line x1="30" y1="40" x2="90" y2="40" stroke="var(--color-text-muted)" stroke-width="1.5"/><line x1="30" y1="55" x2="70" y2="55" stroke="var(--color-text-muted)" stroke-width="1.5"/><line x1="30" y1="70" x2="60" y2="70" stroke="var(--color-text-muted)" stroke-width="1.5"/></svg>
      </div>
      <h3>暂无学习资源</h3>
      <p>在对话页面让 AI 帮你生成学习资源</p>
    </div>

    <!-- Resource Grid -->
    <div v-else class="resource-grid">
      <div class="res-card glass" v-for="item in filteredResources" :key="item.id" @click="viewResource(item)">
        <div class="res-accent" :style="{ background: typeColor(item.type) }"/>
        <div class="res-body">
          <div class="res-type-row">
            <span class="res-type-badge" :style="{ background: typeColorSoft(item.type), color: typeColor(item.type) }">{{ typeLabel(item.type) }}</span>
            <span class="res-kp" v-for="kp in (item.knowledge_points || []).slice(0,2)" :key="kp">{{ kp }}</span>
          </div>
          <h3 class="res-title">{{ item.title }}</h3>
          <p class="res-desc" v-if="item.description">{{ item.description }}</p>
          <!-- 差异化预览区域 -->
          <div class="res-preview" v-if="item.status === 'completed'">
            <div v-if="item.type === 'quiz'" class="preview-quiz">
              <span class="preview-badge">{{ getQuizCount(item) }} 道题</span>
              <span class="preview-tag">选择</span><span class="preview-tag">填空</span><span class="preview-tag">判断</span><span class="preview-tag">简答</span>
            </div>
            <div v-else-if="item.type === 'mindmap'" class="preview-mindmap">
              <div class="tree-node root">{{ getMindmapRoot(item) }}</div>
              <div class="tree-branches">
                <div class="tree-node branch" v-for="(b, i) in getMindmapBranches(item).slice(0,3)" :key="i">{{ b }}</div>
              </div>
            </div>
            <div v-else-if="item.type === 'code'" class="preview-code">
              <pre class="code-snippet">{{ getCodePreview(item) }}</pre>
            </div>
            <div v-else-if="item.type === 'reading'" class="preview-reading">
              <p class="reading-excerpt">{{ getReadingExcerpt(item) }}</p>
            </div>
            <div v-else class="preview-doc">
              <p class="doc-excerpt">{{ getDocExcerpt(item) }}</p>
            </div>
          </div>
          <div class="res-footer">
            <span class="res-date">{{ formatDate(item.created_at) }}</span>
            <span class="res-status" :class="item.status">{{ statusLabel(item.status) }}</span>
          </div>
          <div class="res-actions" @click.stop>
            <button class="btn-export" @click="exportOne(item)" :title="'导出为 ' + exportExt(item.type)">
              <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" y1="15" x2="12" y2="3"/></svg>
              {{ exportExt(item.type) }}
            </button>
          </div>
        </div>
      </div>
    </div>

    <!-- Detail Dialog -->
    <el-dialog v-model="dialogVisible" :title="currentResource ? currentResource.title : ''" width="70%">
      <div v-if="currentResource" class="res-detail" v-html="renderContent(currentResource.content)"/>
      <template #footer>
        <div class="dialog-footer">
          <button class="btn-export-dialog" @click="exportOne(currentResource)" v-if="currentResource">
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" y1="15" x2="12" y2="3"/></svg>
            导出为 {{ currentResource ? exportExt(currentResource.type) : '' }}
          </button>
        </div>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { ref, computed, onMounted } from 'vue'
import MarkdownIt from 'markdown-it'
import api from '@/api/request'

const md = new MarkdownIt()
const activeType = ref('all')
const activeKp = ref('all')
const resources = ref([])
const dialogVisible = ref(false)
const currentResource = ref(null)

/* 类型色统一走设计令牌（src/styles/tokens.css）。
   原实现在 JS 中硬编码 hex 并拼接 alpha（typeColor() + '20'），
   导致颜色无法随主题变更，且与 CSS 令牌双份维护。 */
const TYPE_TOKENS = {
  document: 'var(--color-type-document)',
  quiz: 'var(--color-type-quiz)',
  mindmap: 'var(--color-type-mindmap)',
  code: 'var(--color-type-code)',
  reading: 'var(--color-type-reading)',
}
const TYPE_TOKENS_SOFT = {
  document: 'var(--color-type-document-soft)',
  quiz: 'var(--color-type-quiz-soft)',
  mindmap: 'var(--color-type-mindmap-soft)',
  code: 'var(--color-type-code-soft)',
  reading: 'var(--color-type-reading-soft)',
}
const TYPE_NEUTRAL = 'var(--color-text-secondary)'
const TYPE_NEUTRAL_SOFT = 'var(--color-type-neutral-soft)'

const types = [
  { key: 'all', label: '全部', color: TYPE_NEUTRAL },
  { key: 'document', label: '文档', color: TYPE_TOKENS.document },
  { key: 'quiz', label: '题目', color: TYPE_TOKENS.quiz },
  { key: 'mindmap', label: '思维导图', color: TYPE_TOKENS.mindmap },
  { key: 'code', label: '代码', color: TYPE_TOKENS.code },
  { key: 'reading', label: '拓展阅读', color: TYPE_TOKENS.reading },
]
const typeLabels = { document: '文档', quiz: '题目', mindmap: '思维导图', code: '代码案例', reading: '拓展阅读' }

function typeLabel(t) { return typeLabels[t] || t }
function typeColor(t) { return TYPE_TOKENS[t] || TYPE_NEUTRAL }
function typeColorSoft(t) { return TYPE_TOKENS_SOFT[t] || TYPE_NEUTRAL_SOFT }
function statusLabel(s) { return { completed: '已完成', generating: '生成中', failed: '失败', pending: '待处理' }[s] || '未知' }
function formatDate(iso) { return iso ? new Date(iso).toLocaleDateString('zh-CN') : '' }
function exportExt() { return 'Word' }

async function exportOne(item) {
  if (!item) return
  try {
    const res = await api.get('/api/export/' + item.id, { responseType: 'blob' })
    const filename = (item.title || '学习资源').replace(/[\\/:*?"<>|]/g, '_').slice(0, 50) + '.docx'
    triggerDownload(res.data, filename)
  } catch (e) {
    console.error('导出失败:', e)
    alert('导出失败，请稍后重试')
  }
}

async function exportAll() {
  try {
    const res = await api.get('/api/export/batch/all', { responseType: 'blob' })
    triggerDownload(res.data, 'xiaohuiban_resources.zip')
  } catch (e) {
    console.error('批量导出失败:', e)
    alert('批量导出失败，请稍后重试')
  }
}

function triggerDownload(blob, filename) {
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = filename
  document.body.appendChild(a)
  a.click()
  document.body.removeChild(a)
  URL.revokeObjectURL(url)
}

function renderContent(content) {
  if (!content) return ''
  try {
    const data = JSON.parse(content)
    if (data.type === 'quiz' && data.questions) {
      return data.questions.map((q, i) => '<h4>' + (i+1) + '. ' + q.question + '</h4>' + (q.options ? '<ul>' + q.options.map(o => '<li>' + o + '</li>').join('') + '</ul>' : '') + '<p><strong>答案：</strong>' + q.answer + '</p>' + (q.explanation ? '<p><em>' + q.explanation + '</em></p>' : '')).join('<hr/>')
    }
    if (data.type === 'mindmap' && data.tree) {
      return renderMindmapTree(data.tree)
    }
    if (data.content) return md.render(data.content)
  } catch (e) {}
  return md.render(content)
}

function renderMindmapTree(node, depth = 0) {
  const name = node.name || node.topic || ''
  const children = node.children || node.sub_nodes || node.nodes || []
  const indent = ' '.repeat(depth * 2)
  const icon = depth === 0 ? '📌' : depth === 1 ? '├─' : '│ ├─'
  // 动态缩进复用间距令牌：20px === var(--space-5)
  let html = `<div class="mm-node" style="padding-left:calc(${depth} * var(--space-5))">${icon} <strong>${name}</strong></div>`
  children.forEach(c => { html += renderMindmapTree(c, depth + 1) })
  return html
}

function safeParse(content) {
  try { return JSON.parse(content) } catch { return null }
}

function getQuizCount(item) {
  const d = safeParse(item.content)
  return d?.questions?.length || 5
}

function getMindmapRoot(item) {
  const d = safeParse(item.content)
  return d?.tree?.name || d?.tree?.topic || item.title || ''
}

function getMindmapBranches(item) {
  const d = safeParse(item.content)
  const children = d?.tree?.children || d?.tree?.sub_nodes || d?.tree?.nodes || []
  return children.map(c => c.name || c.topic || '').filter(Boolean)
}

function getCodePreview(item) {
  const content = item.content || ''
  try {
    const d = JSON.parse(content)
    if (d.content) {
      const lines = d.content.split('\n')
      return lines.slice(0, 6).join('\n') + (lines.length > 6 ? '\n...' : '')
    }
  } catch {}
  const lines = content.split('\n')
  return lines.slice(0, 6).join('\n') + (lines.length > 6 ? '\n...' : '')
}

function getDocExcerpt(item) {
  const content = item.content || ''
  const clean = content.replace(/[#*`>\-|]/g, '').replace(/\n+/g, ' ').trim()
  return clean.slice(0, 120) + (clean.length > 120 ? '...' : '')
}

function getReadingExcerpt(item) {
  return getDocExcerpt(item)
}

async function fetchResources() {
  try {
    const params = activeType.value === 'all' ? {} : { type: activeType.value }
    const res = await api.get('/api/resources', { params })
    resources.value = res.data
  } catch (e) { console.error('Failed:', e) }
}

// 课程筛选：从资源 knowledge_points 提取独特知识点作为筛选项
const allKnowledgePoints = computed(() => {
  const set = new Set()
  for (const r of resources.value) {
    if (Array.isArray(r.knowledge_points)) {
      for (const kp of r.knowledge_points) {
        if (kp) set.add(kp)
      }
    }
  }
  return Array.from(set).sort()
})

// 本地按知识点过滤
const filteredResources = computed(() => {
  if (activeKp.value === 'all') return resources.value
  return resources.value.filter(r =>
    Array.isArray(r.knowledge_points) && r.knowledge_points.includes(activeKp.value)
  )
})

async function viewResource(item) {
  try {
    const res = await api.get('/api/resources/' + item.id)
    currentResource.value = res.data
    dialogVisible.value = true
  } catch (e) {}
}

onMounted(() => { fetchResources() })
</script>

<style scoped>
.resources-page { position: relative; z-index: 1; }

/* ── 页头 ── */
.page-header { display: flex; align-items: baseline; gap: var(--space-4); margin-bottom: var(--space-6); }
.page-title { font-family: var(--font-family-display); font-size: var(--font-size-2xl); font-weight: var(--font-weight-semibold); color: var(--color-text-primary); letter-spacing: var(--letter-spacing-tight); }
.page-subtitle { color: var(--color-text-secondary); font-size: var(--font-size-base); }

/* ── 类型 / 知识点筛选 ── */
.filter-bar { display: flex; gap: var(--space-2); margin-bottom: var(--space-4); flex-wrap: wrap; }
.filter-chip { display: flex; align-items: center; gap: var(--space-1-5); padding: var(--space-2) var(--space-4); background: var(--color-bg-glass); border: 1px solid var(--color-border-subtle); border-radius: var(--radius-xl); color: var(--color-text-secondary); font-size: var(--font-size-sm); cursor: pointer; transition: all var(--transition-base); }
.filter-chip:hover { border-color: var(--color-border-default); }
.filter-chip.active { border-color: var(--color-accent-primary); color: var(--color-accent-primary); background: var(--color-accent-primary-soft); }
.chip-dot { width: var(--space-1-5); height: var(--space-1-5); border-radius: var(--radius-full); }

.kp-filter-bar { display: flex; gap: var(--space-1-5); margin-bottom: var(--space-6); flex-wrap: wrap; align-items: center; }
.kp-filter-label { font-size: var(--font-size-xs); color: var(--color-text-muted); margin-right: var(--space-1); }
.kp-chip { padding: var(--space-1) var(--space-3); background: var(--color-bg-glass); border: 1px solid var(--color-border-subtle); border-radius: var(--radius-lg); color: var(--color-text-secondary); font-size: var(--font-size-xs); cursor: pointer; transition: all var(--transition-fast); font-family: inherit; }
.kp-chip:hover { border-color: var(--color-border-default); color: var(--color-text-primary); }
.kp-chip.active { border-color: var(--color-accent-secondary); color: var(--color-accent-secondary); background: var(--color-accent-secondary-soft); }

/* ── 空状态 ── */
.empty-section { display: flex; flex-direction: column; align-items: center; padding: var(--space-20) var(--space-6); text-align: center; }
/* 插画尺寸为图形固有比例，不属间距网格，保留 px */
.empty-graphic { width: 100px; height: 100px; margin-bottom: var(--space-5); opacity: 0.4; }
.empty-section h3 { color: var(--color-text-primary); margin-bottom: var(--space-3); }
.empty-section p { color: var(--color-text-secondary); }

/* ── 资源卡片栅格 ── */
.resource-grid { display: grid; grid-template-columns: repeat(3, 1fr); gap: var(--space-4); }
@media (max-width: 1024px) { .resource-grid { grid-template-columns: repeat(2, 1fr); } }
@media (max-width: 640px) { .resource-grid { grid-template-columns: 1fr; } }

.res-card { border-radius: var(--radius-lg); border: 1px solid var(--color-border-subtle); background: var(--color-bg-glass); overflow: hidden; cursor: pointer; transition: all var(--transition-base); }
.res-card:hover { border-color: var(--color-border-default); transform: translateY(-2px); box-shadow: var(--shadow-lg); }
.res-accent { height: var(--space-1); }
.res-body { padding: var(--space-5); }

.res-type-row { margin-bottom: var(--space-3); display: flex; align-items: center; gap: var(--space-1-5); flex-wrap: wrap; }
.res-type-badge { font-size: var(--font-size-xs); padding: var(--space-1) var(--space-3); border-radius: var(--radius-xl); font-weight: var(--font-weight-medium); }
.res-kp { font-size: var(--font-size-xs); padding: var(--space-0-5) var(--space-2); border-radius: var(--radius-md); background: var(--color-accent-secondary-soft); color: var(--color-accent-secondary); }
.res-title { font-size: var(--font-size-md); font-weight: var(--font-weight-semibold); color: var(--color-text-primary); margin-bottom: var(--space-2); }
.res-desc { font-size: var(--font-size-sm); color: var(--color-text-secondary); line-height: var(--line-height-base); display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; margin-bottom: var(--space-3); }

.res-footer { display: flex; justify-content: space-between; align-items: center; font-size: var(--font-size-xs); }
.res-date { color: var(--color-text-muted); }
.res-status { padding: var(--space-0-5) var(--space-2); border-radius: var(--radius-md); font-weight: var(--font-weight-medium); }
.res-status.completed { color: var(--color-success); background: var(--color-success-soft); }
.res-status.generating { color: var(--color-warning); background: var(--color-warning-soft); }
.res-status.failed { color: var(--color-danger); background: var(--color-danger-soft); }
.res-detail { max-height: 60vh; overflow-y: auto; color: var(--color-text-primary); }

/* ── 差异化预览区域 ── */
.res-preview { margin-bottom: var(--space-3); }
.preview-badge { display: inline-block; padding: var(--space-0-5) var(--space-2); border-radius: var(--radius-sm); font-size: var(--font-size-xs); font-weight: var(--font-weight-medium); background: var(--color-accent-primary-soft); color: var(--color-accent-primary); margin-right: var(--space-1); margin-bottom: var(--space-1); }
.preview-tag { display: inline-block; padding: var(--space-0-5) var(--space-1-5); border-radius: var(--radius-sm); font-size: var(--font-size-xs); background: var(--color-border-subtle); color: var(--color-text-secondary); margin-right: var(--space-1); }
.preview-quiz { display: flex; flex-wrap: wrap; align-items: center; gap: var(--space-1); }

.tree-node { font-size: var(--font-size-xs); color: var(--color-text-secondary); padding: var(--space-0-5) 0; }
.tree-node.root { color: var(--color-accent-secondary); font-weight: var(--font-weight-semibold); font-size: var(--font-size-sm); margin-bottom: var(--space-1); }
.tree-branches { padding-left: var(--space-4); border-left: 2px solid var(--color-accent-secondary-soft); }
.tree-node.branch { padding-left: var(--space-2); }

.code-snippet { font-family: var(--font-family-mono); font-size: var(--font-size-xs); line-height: var(--line-height-base); color: var(--color-text-secondary); background: var(--color-bg-primary); padding: var(--space-2) var(--space-3); border-radius: var(--radius-md); margin: 0; overflow: hidden; max-height: var(--space-24); white-space: pre; }

.reading-excerpt, .doc-excerpt { font-size: var(--font-size-xs); color: var(--color-text-secondary); line-height: var(--line-height-base); display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; margin: 0; }

/* 详情弹窗思维导图节点 */
:deep(.mm-node) { padding: var(--space-1) 0; font-size: var(--font-size-sm); color: var(--color-text-primary); }
:deep(.mm-node strong) { color: var(--color-accent-secondary); }

/* ── 操作按钮 ── */
.res-actions { margin-top: var(--space-3); display: flex; gap: var(--space-2); }
.btn-export { display: inline-flex; align-items: center; gap: var(--space-1); padding: var(--space-1) var(--space-3); background: var(--color-accent-primary-soft); border: 1px solid var(--color-accent-glow); border-radius: var(--radius-md); color: var(--color-accent-primary); font-size: var(--font-size-xs); cursor: pointer; transition: all var(--transition-fast); font-family: inherit; }
.btn-export:hover { background: var(--color-accent-glow); border-color: var(--color-accent-primary); }

.filter-chip.export-all { margin-left: auto; background: var(--color-success-soft); border-color: var(--color-success-soft); color: var(--color-success); }
.filter-chip.export-all:hover { border-color: var(--color-success); }

.dialog-footer { display: flex; justify-content: flex-end; }
.btn-export-dialog { display: inline-flex; align-items: center; gap: var(--space-1-5); padding: var(--space-2) var(--space-5); background: var(--color-accent-primary-soft); border: 1px solid var(--color-accent-glow); border-radius: var(--radius-md); color: var(--color-accent-primary); font-size: var(--font-size-sm); cursor: pointer; transition: all var(--transition-fast); font-family: inherit; }
.btn-export-dialog:hover { background: var(--color-accent-glow); }
</style>