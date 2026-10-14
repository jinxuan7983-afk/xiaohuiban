<template>
  <div class="upload-page">
    <div class="page-header">
      <h1 class="page-title">知识库管理</h1>
      <p class="page-subtitle">上传教材/课件，自动解析并加入 RAG 知识库</p>
    </div>

    <!-- 上传区 -->
    <div class="upload-card glass">
      <div class="form-row">
        <label>课程</label>
        <input v-model="course" placeholder="如：计算机网络" class="input" list="course-suggestions"/>
        <datalist id="course-suggestions">
          <option v-for="c in existingCourses" :key="c" :value="c"/>
        </datalist>
      </div>
      <div class="form-row">
        <label>文件</label>
        <div class="file-pick">
          <input type="file" ref="fileInput" @change="onFileChange" accept=".pdf,.ppt,.pptx,.doc,.docx,.txt,.md"/>
          <span v-if="file" class="file-name">{{ file.name }}</span>
          <span v-else class="file-hint">支持 PDF / PPT / Word / TXT / MD（≤50MB）</span>
        </div>
      </div>
      <button class="btn-upload" :disabled="!file || uploading" @click="upload">
        {{ uploading ? '上传解析中...' : '上传并解析' }}
      </button>
    </div>

    <!-- 已上传文档 -->
    <div class="sub-header">
      <h2 class="page-title-sm">已上传文档 <span class="count-badge">{{ docs.length }}</span></h2>
      <div class="sub-actions">
        <span class="stat-pill" v-if="totalChunks > 0">📚 {{ totalChunks }} 个知识块</span>
        <button class="btn-refresh" @click="fetchDocs">
          <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="23 4 23 10 17 10"/><path d="M20.49 15a9 9 0 1 1-2.12-9.36L23 10"/></svg>
          刷新
        </button>
      </div>
    </div>

    <!-- 课程分类筛选 -->
    <div class="filter-bar" v-if="docs.length > 0">
      <button :class="['filter-chip', { active: activeCategory === 'all' }]" @click="activeCategory = 'all'">
        全部 <span class="chip-count">{{ docs.length }}</span>
      </button>
      <button v-for="cat in categories" :key="cat.name"
        :class="['filter-chip', { active: activeCategory === cat.name }]"
        @click="activeCategory = cat.name">
        <span class="chip-dot" :style="{ background: categoryColor(cat.name) }"/>
        {{ cat.name === '_uncategorized' ? '未分类' : cat.name }}
        <span class="chip-count">{{ cat.count }}</span>
      </button>
    </div>

    <!-- 空状态 -->
    <div v-if="docs.length === 0" class="empty-section">
      <div class="empty-graphic">
        <svg width="80" height="80" viewBox="0 0 120 120" fill="none">
          <rect x="30" y="25" width="60" height="75" rx="6" stroke="var(--color-accent-primary)" stroke-width="1.5" opacity="0.5"/>
          <line x1="40" y1="45" x2="80" y2="45" stroke="var(--color-text-muted)" stroke-width="1.5"/>
          <line x1="40" y1="58" x2="75" y2="58" stroke="var(--color-text-muted)" stroke-width="1.5"/>
          <line x1="40" y1="71" x2="80" y2="71" stroke="var(--color-text-muted)" stroke-width="1.5"/>
          <line x1="40" y1="84" x2="65" y2="84" stroke="var(--color-text-muted)" stroke-width="1.5"/>
          <path d="M70 15 L90 15 L90 35" stroke="var(--color-accent-primary)" stroke-width="1.5" fill="none" opacity="0.6"/>
        </svg>
      </div>
      <h3>暂无上传文档</h3>
      <p>上传 PDF / PPT / Word / TXT / MD 文件，AI 会自动解析并加入 RAG 知识库</p>
    </div>

    <!-- 按课程分组的文档列表 -->
    <div v-else-if="activeCategory === 'all'" class="grouped-list">
      <div class="course-group" v-for="group in groupedDocs" :key="group.name">
        <div class="group-header" @click="toggleGroup(group.name)">
          <div class="group-header-left">
            <span class="group-toggle" :class="{ collapsed: collapsedGroups.includes(group.name) }">
              <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><polyline points="6 9 12 15 18 9"/></svg>
            </span>
            <span class="group-dot" :style="{ background: categoryColor(group.name) }"/>
            <h3 class="group-name">{{ group.name === '_uncategorized' ? '未分类' : group.name }}</h3>
            <span class="group-count">{{ group.docs.length }} 个文档</span>
          </div>
          <span class="group-stat">{{ groupStatusSummary(group.docs) }}</span>
        </div>
        <div class="group-body" v-show="!collapsedGroups.includes(group.name)">
          <div class="doc-item glass" v-for="d in group.docs" :key="d.id">
            <div class="doc-icon" :style="{ background: fileTypeColorSoft(d.file_type), color: fileTypeColor(d.file_type) }">
              {{ fileTypeLabel(d.file_type) }}
            </div>
            <div class="doc-info">
              <div class="doc-name">{{ d.original_name }}</div>
              <div class="doc-meta">
                <span :class="['status-tag', d.parse_status]">{{ formatStatus(d.parse_status) }}</span>
                <span>· {{ formatSize(d.file_size) }}</span>
                <span v-if="d.parse_detail && d.parse_detail.chunks_count">· {{ d.parse_detail.chunks_count }} 块</span>
                <span>· {{ formatDate(d.created_at) }}</span>
              </div>
            </div>
            <button class="btn-del" @click="removeDoc(d.id)">删除</button>
          </div>
        </div>
      </div>
    </div>

    <!-- 单分类视图：平铺展示 -->
    <div v-else class="doc-list">
      <div class="doc-item glass" v-for="d in filteredDocs" :key="d.id">
        <div class="doc-icon" :style="{ background: fileTypeColor(d.file_type) + '20', color: fileTypeColor(d.file_type) }">
          {{ fileTypeLabel(d.file_type) }}
        </div>
        <div class="doc-info">
          <div class="doc-name">{{ d.original_name }}</div>
          <div class="doc-meta">
            <span :class="['status-tag', d.parse_status]">{{ formatStatus(d.parse_status) }}</span>
            <span>· {{ formatSize(d.file_size) }}</span>
            <span v-if="d.parse_detail && d.parse_detail.chunks_count">· {{ d.parse_detail.chunks_count }} 块</span>
            <span>· {{ formatDate(d.created_at) }}</span>
          </div>
        </div>
        <button class="btn-del" @click="removeDoc(d.id)">删除</button>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, onMounted } from 'vue'
import api from '@/api/request'
import { ElMessage, ElMessageBox } from 'element-plus'

const course = ref('')
const file = ref(null)
const fileInput = ref(null)
const uploading = ref(false)
const docs = ref([])
const activeCategory = ref('all')
const collapsedGroups = ref([])

function onFileChange(e) { file.value = e.target.files[0] || null }

async function upload() {
  if (!file.value) return
  uploading.value = true
  const fd = new FormData()
  fd.append('file', file.value)
  fd.append('course', course.value)
  try {
    const res = await api.post('/api/upload', fd, {
      headers: { 'Content-Type': 'multipart/form-data' },
      timeout: 120000,
    })
    ElMessage.success(`上传成功，向量化 ${res.data.vectorized_count || 0} 块`)
    file.value = null
    if (fileInput.value) fileInput.value.value = ''
    fetchDocs()
  } catch (e) {
    ElMessage.error('上传失败')
  } finally {
    uploading.value = false
  }
}

async function fetchDocs() {
  try { const res = await api.get('/api/upload'); docs.value = res.data } catch (e) {}
}

async function removeDoc(id) {
  try {
    await ElMessageBox.confirm('删除文档及其向量数据？', '确认删除')
    await api.delete('/api/upload/' + id)
    ElMessage.success('已删除')
    fetchDocs()
  } catch (e) { if (e !== 'cancel') ElMessage.error('删除失败') }
}

// 已存在的课程列表（用于 datalist 自动补全）
const existingCourses = computed(() => {
  const set = new Set()
  for (const d of docs.value) {
    if (d.course) set.add(d.course)
  }
  return Array.from(set)
})

// 分类统计（用于筛选 chip）
const categories = computed(() => {
  const map = new Map()
  for (const d of docs.value) {
    const cat = d.course || '_uncategorized'
    if (!map.has(cat)) map.set(cat, 0)
    map.set(cat, map.get(cat) + 1)
  }
  return Array.from(map.entries()).map(([name, count]) => ({ name, count }))
})

// 按课程分组（用于"全部"视图的折叠分组）
const groupedDocs = computed(() => {
  const map = new Map()
  for (const d of docs.value) {
    const cat = d.course || '_uncategorized'
    if (!map.has(cat)) map.set(cat, [])
    map.get(cat).push(d)
  }
  // 未分类排到最后
  return Array.from(map.entries()).map(([name, docs]) => ({ name, docs }))
    .sort((a, b) => {
      if (a.name === '_uncategorized') return 1
      if (b.name === '_uncategorized') return -1
      return a.name.localeCompare(b.name)
    })
})

// 单分类筛选时的文档列表
const filteredDocs = computed(() => {
  if (activeCategory.value === 'all') return docs.value
  if (activeCategory.value === '_uncategorized') {
    return docs.value.filter(d => !d.course)
  }
  return docs.value.filter(d => d.course === activeCategory.value)
})

// 总知识块数
const totalChunks = computed(() => {
  return docs.value.reduce((sum, d) => sum + ((d.parse_detail && d.parse_detail.chunks_count) || 0), 0)
})

function toggleGroup(name) {
  const idx = collapsedGroups.value.indexOf(name)
  if (idx >= 0) {
    collapsedGroups.value.splice(idx, 1)
  } else {
    collapsedGroups.value.push(name)
  }
}

function groupStatusSummary(docsInGroup) {
  const completed = docsInGroup.filter(d => d.parse_status === 'completed').length
  const failed = docsInGroup.filter(d => d.parse_status === 'failed').length
  const pending = docsInGroup.filter(d => d.parse_status === 'pending').length
  const parts = []
  if (completed) parts.push(`✓ ${completed}`)
  if (pending) parts.push(`⏳ ${pending}`)
  if (failed) parts.push(`✗ ${failed}`)
  return parts.join(' · ') || '—'
}

function formatSize(b) {
  if (!b) return '—'
  return b > 1024 * 1024 ? (b / 1024 / 1024).toFixed(1) + 'MB' : Math.round(b / 1024) + 'KB'
}

function formatDate(iso) {
  if (!iso) return ''
  const d = new Date(iso)
  return `${d.getMonth() + 1}/${d.getDate()}`
}

function formatStatus(s) {
  return { completed: '解析完成', failed: '解析失败', pending: '解析中' }[s] || s
}

/* 文件类型图标与配色 —— 复用语义令牌（src/styles/tokens.css），
   避免在 JS 中维护第二份色值。soft 为图标底色，替代原 hex + '20' 拼接。 */
const FILE_TYPE_FALLBACK = { label: 'FILE', color: 'var(--color-text-secondary)', soft: 'var(--color-type-neutral-soft)' }
const FILE_TYPE_STYLES = {
  pdf: { label: 'PDF', color: 'var(--color-danger)', soft: 'var(--color-danger-soft)' },
  ppt: { label: 'PPT', color: 'var(--color-warning)', soft: 'var(--color-warning-soft)' },
  pptx: { label: 'PPT', color: 'var(--color-warning)', soft: 'var(--color-warning-soft)' },
  doc: { label: 'DOC', color: 'var(--color-accent-primary)', soft: 'var(--color-accent-primary-soft)' },
  docx: { label: 'DOC', color: 'var(--color-accent-primary)', soft: 'var(--color-accent-primary-soft)' },
  txt: { label: 'TXT', color: 'var(--color-text-secondary)', soft: 'var(--color-type-neutral-soft)' },
  md: { label: 'MD', color: 'var(--color-accent-secondary)', soft: 'var(--color-accent-secondary-soft)' },
}
function fileTypeLabel(t) { return (FILE_TYPE_STYLES[t] || FILE_TYPE_FALLBACK).label }
function fileTypeColor(t) { return (FILE_TYPE_STYLES[t] || FILE_TYPE_FALLBACK).color }
function fileTypeColorSoft(t) { return (FILE_TYPE_STYLES[t] || FILE_TYPE_FALLBACK).soft }

/* 分类配色 —— 原为 8 色硬编码数组，其中 cyan/orange/pink 三色游离于设计令牌之外。
   收敛为 6 个语义令牌：消除游离色值，同时符合「主色主导 + 少量强调」的配色策略。
   影响：课程数 > 6 时会出现重复配色，但 chip 与分组标题均带文字标签，不影响识别。 */
const CATEGORY_COLORS = [
  'var(--color-accent-primary)',
  'var(--color-accent-secondary)',
  'var(--color-success)',
  'var(--color-warning)',
  'var(--color-danger)',
  'var(--color-type-reading)',
]
function categoryColor(name) {
  if (name === '_uncategorized') return 'var(--color-text-muted)'
  // 基于 name hash 选色，保证同一课程颜色稳定
  let hash = 0
  for (let i = 0; i < name.length; i++) {
    hash = ((hash << 5) - hash) + name.charCodeAt(i)
    hash |= 0
  }
  return CATEGORY_COLORS[Math.abs(hash) % CATEGORY_COLORS.length]
}

onMounted(() => { fetchDocs() })
</script>

<style scoped>
.upload-page { position: relative; z-index: 1; }

/* ── 页头 ── */
.page-header { display: flex; align-items: baseline; gap: var(--space-4); margin-bottom: var(--space-6); }
.page-title { font-family: var(--font-family-display); font-size: var(--font-size-2xl); font-weight: var(--font-weight-semibold); color: var(--color-text-primary); letter-spacing: var(--letter-spacing-tight); margin: 0; }
.page-subtitle { color: var(--color-text-secondary); font-size: var(--font-size-base); }

/* 玻璃拟态容器 —— 与全站卡片统一 */
.glass { border: 1px solid var(--color-border-subtle); background: var(--color-bg-glass); border-radius: var(--radius-lg); }

/* ── 上传表单 ──
   640px 为表单可读宽度上限，属布局约束而非间距，保留 px */
.upload-card { padding: var(--space-6); display: flex; flex-direction: column; gap: var(--space-4); max-width: 640px; margin-bottom: var(--space-8); }
.form-row { display: flex; align-items: center; gap: var(--space-4); }
.form-row label { width: var(--space-12); color: var(--color-text-secondary); font-size: var(--font-size-sm); flex-shrink: 0; }
.input { flex: 1; padding: var(--space-3) var(--space-4); background: var(--color-bg-primary); border: 1px solid var(--color-border-default); border-radius: var(--radius-md); color: var(--color-text-primary); font-size: var(--font-size-sm); outline: none; }
.input:focus { border-color: var(--color-accent-primary); }
.file-pick { flex: 1; display: flex; align-items: center; gap: var(--space-3); flex-wrap: wrap; }
.file-pick input[type=file] { color: var(--color-text-secondary); font-size: var(--font-size-sm); }
.file-pick input[type=file]::file-selector-button { padding: var(--space-2) var(--space-4); background: var(--color-accent-primary-soft); border: 1px solid var(--color-accent-glow); border-radius: var(--radius-md); color: var(--color-accent-primary); cursor: pointer; margin-right: var(--space-3); }
.file-name { color: var(--color-text-primary); font-size: var(--font-size-sm); }
.file-hint { color: var(--color-text-muted); font-size: var(--font-size-sm); }

.btn-upload { align-self: flex-start; padding: var(--space-3) var(--space-6); background: var(--color-accent-primary); border: none; border-radius: var(--radius-md); color: var(--color-on-accent); font-size: var(--font-size-sm); cursor: pointer; transition: background var(--transition-fast); }
.btn-upload:hover:not(:disabled) { background: var(--color-accent-primary-hover); }
.btn-upload:disabled { opacity: 0.6; cursor: not-allowed; }

/* ── 子标题与统计 ── */
.sub-header { display: flex; align-items: center; justify-content: space-between; margin: 0 0 var(--space-4) 0; }
.page-title-sm { color: var(--color-text-primary); font-size: var(--font-size-lg); font-weight: var(--font-weight-semibold); margin: 0; display: flex; align-items: center; gap: var(--space-2); }
.count-badge { display: inline-flex; align-items: center; justify-content: center; min-width: var(--space-6); height: var(--space-6); padding: 0 var(--space-1-5); background: var(--color-accent-primary-soft); border-radius: var(--radius-full); color: var(--color-accent-primary); font-size: var(--font-size-xs); font-weight: var(--font-weight-semibold); }
.sub-actions { display: flex; align-items: center; gap: var(--space-3); }
.stat-pill { padding: var(--space-1) var(--space-3); background: var(--color-accent-secondary-soft); border: 1px solid var(--color-accent-secondary-glow); border-radius: var(--radius-lg); color: var(--color-accent-secondary); font-size: var(--font-size-xs); }
.btn-refresh { display: inline-flex; align-items: center; gap: var(--space-1-5); padding: var(--space-1-5) var(--space-4); background: var(--color-bg-glass); border: 1px solid var(--color-border-default); border-radius: var(--radius-md); color: var(--color-text-secondary); font-size: var(--font-size-sm); cursor: pointer; }
.btn-refresh:hover { border-color: var(--color-accent-primary); color: var(--color-accent-primary); }

/* ── 课程筛选 ── */
.filter-bar { display: flex; gap: var(--space-2); margin-bottom: var(--space-5); flex-wrap: wrap; }
.filter-chip { display: inline-flex; align-items: center; gap: var(--space-1-5); padding: var(--space-1-5) var(--space-4); background: var(--color-bg-glass); border: 1px solid var(--color-border-subtle); border-radius: var(--radius-xl); color: var(--color-text-secondary); font-size: var(--font-size-sm); cursor: pointer; transition: all var(--transition-fast); font-family: inherit; }
.filter-chip:hover { border-color: var(--color-border-default); color: var(--color-text-primary); }
.filter-chip.active { border-color: var(--color-accent-primary); color: var(--color-accent-primary); background: var(--color-accent-primary-soft); }
.chip-dot { width: var(--space-1-5); height: var(--space-1-5); border-radius: var(--radius-full); }
.chip-count { padding: var(--space-0-5) var(--space-1-5); background: var(--color-border-subtle); border-radius: var(--radius-md); font-size: var(--font-size-xs); }
.filter-chip.active .chip-count { background: var(--color-accent-glow); }

/* ── 空状态 ── */
.empty-section { display: flex; flex-direction: column; align-items: center; padding: var(--space-16) var(--space-6); text-align: center; }
.empty-graphic { margin-bottom: var(--space-4); opacity: 0.6; }
.empty-section h3 { color: var(--color-text-primary); margin: 0 0 var(--space-2) 0; }
/* 400px 为单行文案可读宽度上限，属排版约束，保留 px */
.empty-section p { color: var(--color-text-secondary); font-size: var(--font-size-sm); max-width: 400px; }

/* ── 分组文档列表 ── */
.grouped-list { display: flex; flex-direction: column; gap: var(--space-4); }
.group-header { display: flex; align-items: center; justify-content: space-between; padding: var(--space-3) var(--space-4); background: var(--color-bg-glass); border: 1px solid var(--color-border-subtle); border-radius: var(--radius-lg); cursor: pointer; transition: all var(--transition-fast); margin-bottom: var(--space-2); }
.group-header:hover { border-color: var(--color-border-default); }
.group-header-left { display: flex; align-items: center; gap: var(--space-3); }
.group-toggle { display: flex; align-items: center; justify-content: center; width: var(--space-5); height: var(--space-5); color: var(--color-text-secondary); transition: transform var(--transition-fast); }
.group-toggle.collapsed { transform: rotate(-90deg); }
.group-dot { width: var(--space-3); height: var(--space-3); border-radius: var(--radius-full); }
.group-name { color: var(--color-text-primary); font-size: var(--font-size-base); font-weight: var(--font-weight-semibold); margin: 0; }
.group-count { color: var(--color-text-muted); font-size: var(--font-size-xs); }
.group-stat { color: var(--color-text-secondary); font-size: var(--font-size-xs); }
.group-body { display: flex; flex-direction: column; gap: var(--space-2); padding-left: var(--space-1); }

/* ── 文档条目 ── */
.doc-list { display: flex; flex-direction: column; gap: var(--space-2); }
.doc-item { display: flex; align-items: center; gap: var(--space-4); padding: var(--space-4) var(--space-5); }
.doc-icon { display: flex; align-items: center; justify-content: center; width: var(--space-10); height: var(--space-10); border-radius: var(--radius-md); font-size: var(--font-size-xs); font-weight: var(--font-weight-bold); flex-shrink: 0; }
.doc-info { flex: 1; min-width: 0; }
.doc-name { color: var(--color-text-primary); font-size: var(--font-size-sm); margin-bottom: var(--space-1); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.doc-meta { color: var(--color-text-secondary); font-size: var(--font-size-xs); display: flex; align-items: center; gap: var(--space-1); flex-wrap: wrap; }
.status-tag { padding: var(--space-0-5) var(--space-2); border-radius: var(--radius-md); font-size: var(--font-size-xs); font-weight: var(--font-weight-medium); }
.status-tag.completed { color: var(--color-success); background: var(--color-success-soft); }
.status-tag.failed { color: var(--color-danger); background: var(--color-danger-soft); }
.status-tag.pending { color: var(--color-warning); background: var(--color-warning-soft); }
.btn-del { padding: var(--space-1-5) var(--space-3); background: var(--color-danger-soft); border: 1px solid var(--color-danger-soft); border-radius: var(--radius-md); color: var(--color-danger); font-size: var(--font-size-xs); cursor: pointer; flex-shrink: 0; }
.btn-del:hover { border-color: var(--color-danger); }
</style>
