<template>
  <div class="path-page">
    <div class="page-header">
      <h1 class="page-title">学习路径</h1>
      <p class="page-subtitle">个性化学习路线规划</p>
    </div>

    <div v-if="paths.length === 0 && !loading" class="empty-section">
      <div class="empty-graphic">
        <svg viewBox="0 0 120 120" fill="none"><circle cx="60" cy="20" r="6" stroke="var(--color-accent-primary)" stroke-width="1.5"/><circle cx="30" cy="100" r="6" stroke="var(--color-accent-secondary)" stroke-width="1.5"/><circle cx="90" cy="100" r="6" stroke="var(--color-success)" stroke-width="1.5"/><line x1="60" y1="26" x2="30" y2="94" stroke="var(--color-text-muted)" stroke-width="1" stroke-dasharray="4 3"/><line x1="60" y1="26" x2="90" y2="94" stroke="var(--color-text-muted)" stroke-width="1" stroke-dasharray="4 3"/><line x1="30" y1="94" x2="90" y2="94" stroke="var(--color-text-muted)" stroke-width="1"/></svg>
      </div>
      <h3>暂无学习路径</h3>
      <p>在对话页面让 AI 帮你规划学习路线</p>
    </div>

    <div v-else class="path-list">
      <div class="path-card glass" v-for="path in paths" :key="path.id" @click="viewPath(path)">
        <div class="path-progress-ring">
          <svg viewBox="0 0 60 60">
            <circle cx="30" cy="30" r="26" fill="none" stroke="var(--color-border-subtle)" stroke-width="3"/>
            <circle cx="30" cy="30" r="26" fill="none" :stroke="progressColor(path.progress)" stroke-width="3"
              :stroke-dasharray="163.36" :stroke-dashoffset="163.36 * (1 - path.progress)"
              stroke-linecap="round" transform="rotate(-90 30 30)" class="ring-fill"/>
          </svg>
          <span class="progress-text">{{ Number.isFinite(path.progress) ? Math.round(path.progress * 100) : 0 }}%</span>
        </div>
        <div class="path-body">
          <h3 class="path-name">{{ path.name }}</h3>
          <p class="path-course">{{ path.course }} · {{ path.steps_count || 0 }} 个步骤</p>
          <div class="path-bar">
            <div class="path-fill" :style="{ width: (Number.isFinite(path.progress) ? path.progress : 0) * 100 + '%' }"/>
          </div>
        </div>
      </div>
    </div>

    <el-dialog v-model="dialogVisible" :title="currentPath ? currentPath.name : ''" width="60%">
      <template v-if="currentPath">
        <el-timeline>
          <el-timeline-item v-for="step in currentPath.steps" :key="step.order"
            :type="step.status === 'completed' ? 'success' : step.status === 'current' ? 'primary' : 'info'"
            :hollow="step.status === 'pending'">
            <div class="step-content">
              <h4>
                {{ step.topic }}
                <span class="step-status" :class="step.status">{{ statusLabel(step.status) }}</span>
              </h4>
              <p v-if="step.description">{{ step.description }}</p>
              <span class="step-time">{{ step.estimated_time }}</span>
              <div v-if="step.knowledge_points && step.knowledge_points.length" class="step-kps">
                <span v-for="kp in step.knowledge_points" :key="kp" class="kp-tag">{{ kp }}</span>
              </div>
              <div class="step-actions" v-if="step.status !== 'completed'">
                <button class="btn-step primary" :disabled="updatingStep" @click="markStep(step, 'current')">
                  {{ step.status === 'current' ? '进行中' : '设为当前' }}
                </button>
                <button class="btn-step success" :disabled="updatingStep" @click="markStep(step, 'completed')">
                  ✓ 标记完成
                </button>
              </div>
              <p class="step-done-tip" v-else>✅ 已完成，相关知识点已纳入遗忘曲线复习计划</p>
            </div>
          </el-timeline-item>
        </el-timeline>
      </template>
      <template #footer>
        <div class="dialog-footer">
          <button class="btn-export-path" @click="exportPath" v-if="currentPath">
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" y1="15" x2="12" y2="3"/></svg>
            导出为 Word 时间线
          </button>
        </div>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { ref, watch, onMounted } from 'vue'
import { ElMessage } from 'element-plus'
import api from '@/api/request'
import { usePathRefresh } from '@/composables/usePathRefresh'

const paths = ref([])
const loading = ref(false)
const dialogVisible = ref(false)
const currentPath = ref(null)
const updatingStep = ref(false)
const { refreshCounter } = usePathRefresh()

function statusLabel(s) {
  return { completed: '已完成', current: '进行中', pending: '待开始' }[s] || '待开始'
}

async function markStep(step, status) {
  if (!currentPath.value || updatingStep.value) return
  updatingStep.value = true
  try {
    const newSteps = currentPath.value.steps.map(s =>
      s.order === step.order ? { ...s, status } : s
    )
    const res = await api.put(`/api/path/${currentPath.value.id}/progress`, { steps: newSteps })
    currentPath.value.steps = newSteps
    currentPath.value.progress = res.data.progress ?? currentPath.value.progress
    // 同步列表页进度环
    const summary = paths.value.find(p => p.id === currentPath.value.id)
    if (summary) summary.progress = currentPath.value.progress
    if (status === 'completed') {
      ElMessage.success('步骤已完成，相关知识点已纳入复习计划 📖')
    }
  } catch (e) {
    ElMessage.error(e.response?.data?.detail || '更新失败，请稍后重试')
  } finally {
    updatingStep.value = false
  }
}

/* 进度色统一走语义令牌：达标=成功色，进行中=主色，起步=警示色 */
function progressColor(p) {
  if (p >= 0.8) return 'var(--color-success)'
  if (p >= 0.4) return 'var(--color-accent-primary)'
  return 'var(--color-warning)'
}

async function fetchPaths() {
  loading.value = true
  try { const res = await api.get('/api/path'); paths.value = res.data } catch (e) {} finally { loading.value = false }
}

async function viewPath(pathSummary) {
  try { const res = await api.get('/api/path/' + pathSummary.id); currentPath.value = res.data; dialogVisible.value = true } catch (e) {}
}

async function exportPath() {
  if (!currentPath.value) return
  try {
    const res = await api.get('/api/export/path/' + currentPath.value.id, { responseType: 'blob' })
    const filename = (currentPath.value.name || '学习路径').replace(/[\\/:*?"<>|]/g, '_').slice(0, 30) + '.docx'
    const url = URL.createObjectURL(res.data)
    const a = document.createElement('a')
    a.href = url
    a.download = filename
    document.body.appendChild(a)
    a.click()
    document.body.removeChild(a)
    URL.revokeObjectURL(url)
  } catch (e) {
    console.error('路径导出失败:', e)
    alert('导出失败，请稍后重试')
  }
}

onMounted(() => { fetchPaths() })
watch(refreshCounter, () => { fetchPaths() })
</script>

<style scoped>
.path-page { position: relative; z-index: 1; }

/* ── 页头 ── */
.page-header { display: flex; align-items: baseline; gap: var(--space-4); margin-bottom: var(--space-6); }
.page-title { font-family: var(--font-family-display); font-size: var(--font-size-2xl); font-weight: var(--font-weight-semibold); color: var(--color-text-primary); letter-spacing: var(--letter-spacing-tight); }
.page-subtitle { color: var(--color-text-secondary); font-size: var(--font-size-base); }

/* ── 空状态 ── */
.empty-section { display: flex; flex-direction: column; align-items: center; padding: var(--space-20) var(--space-6); text-align: center; }
/* 100px 为插画固有尺寸，保留 px */
.empty-graphic { width: 100px; height: 100px; margin-bottom: var(--space-5); opacity: 0.4; }
.empty-section h3 { color: var(--color-text-primary); margin-bottom: var(--space-3); }
.empty-section p { color: var(--color-text-secondary); }

/* ── 路径卡片 ── */
.path-list { display: flex; flex-direction: column; gap: var(--space-4); }
.path-card { display: flex; align-items: center; gap: var(--space-5); padding: var(--space-5) var(--space-6); border-radius: var(--radius-lg); border: 1px solid var(--color-border-subtle); background: var(--color-bg-glass); cursor: pointer; transition: all var(--transition-base); }
.path-card:hover { border-color: var(--color-border-default); transform: translateX(4px); box-shadow: var(--shadow-md); }

/* 60px 与 SVG viewBox 1:1 对应，避免缩放导致描边失真，保留 px */
.path-progress-ring { position: relative; width: 60px; height: 60px; flex-shrink: 0; }
.path-progress-ring svg { width: 100%; height: 100%; }
.ring-fill { transition: stroke-dashoffset var(--transition-slow); }
.progress-text { position: absolute; inset: 0; display: flex; align-items: center; justify-content: center; font-size: var(--font-size-xs); font-weight: var(--font-weight-bold); color: var(--color-text-primary); }

.path-body { flex: 1; min-width: 0; }
.path-name { font-size: var(--font-size-md); font-weight: var(--font-weight-semibold); color: var(--color-text-primary); margin-bottom: var(--space-1); }
.path-course { font-size: var(--font-size-sm); color: var(--color-text-secondary); margin-bottom: var(--space-3); }
.path-bar { height: var(--space-1); background: var(--color-border-subtle); border-radius: var(--radius-md); overflow: hidden; }
/* 进度条渐变改为引用主色/辅助色令牌 */
.path-fill { height: 100%; background: linear-gradient(90deg, var(--color-accent-secondary), var(--color-accent-primary)); border-radius: var(--radius-md); transition: width var(--transition-slow); }

/* ── 步骤详情 ── */
.step-content h4 { color: var(--color-text-primary); margin: 0 0 var(--space-1) 0; display: flex; align-items: center; gap: var(--space-2); flex-wrap: wrap; }
.step-status { padding: 2px 10px; border-radius: var(--radius-full); font-size: var(--font-size-xs); font-weight: normal; }
.step-status.completed { background: var(--color-success-soft); color: var(--color-success); }
.step-status.current { background: var(--color-accent-primary-soft); color: var(--color-accent-primary); }
.step-status.pending { background: var(--color-bg-hover); color: var(--color-text-muted); }
.step-content p { color: var(--color-text-secondary); font-size: var(--font-size-sm); margin: 0 0 var(--space-1) 0; }
.step-time { color: var(--color-text-muted); font-size: var(--font-size-xs); }
.step-kps { margin-top: var(--space-1-5); display: flex; flex-wrap: wrap; gap: var(--space-1-5); }
.kp-tag { padding: var(--space-0-5) var(--space-3); background: var(--color-accent-primary-soft); border-radius: var(--radius-lg); color: var(--color-accent-primary); font-size: var(--font-size-xs); }
.step-actions { display: flex; gap: var(--space-2); margin-top: var(--space-3); }
.btn-step { padding: var(--space-1) var(--space-4); border-radius: var(--radius-sm); border: 1px solid transparent; font-size: var(--font-size-xs); cursor: pointer; font-family: inherit; }
.btn-step.primary { background: var(--color-accent-primary-soft); color: var(--color-accent-primary); border-color: var(--color-accent-glow); }
.btn-step.success { background: var(--color-success-soft); color: var(--color-success); }
.btn-step:disabled { opacity: 0.5; cursor: not-allowed; }
.step-done-tip { margin-top: var(--space-2); font-size: var(--font-size-xs); color: var(--color-success); }

.dialog-footer { display: flex; justify-content: flex-end; }
.btn-export-path { display: inline-flex; align-items: center; gap: var(--space-1-5); padding: var(--space-2) var(--space-5); background: var(--color-accent-primary-soft); border: 1px solid var(--color-accent-glow); border-radius: var(--radius-md); color: var(--color-accent-primary); font-size: var(--font-size-sm); cursor: pointer; transition: all var(--transition-fast); font-family: inherit; }
.btn-export-path:hover { background: var(--color-accent-glow); }
</style>