/**
 * useProfileData — 学习画像数据格式化 composable
 *
 * 提供画像 6 维度数据的统一格式化、雷达图取值、安全分数处理。
 * 抽离自 Profile.vue，便于后续画像对比/历史趋势分析等场景复用。
 */
import { computed } from 'vue'

/** 安全分数处理：NaN/Inf/越界返回 fallback */
export function safeScore(v, fallback = 0.15) {
  if (typeof v !== 'number' || !Number.isFinite(v) || v < 0 || v > 1) return fallback
  return v
}

/** 知识基础格式化 */
export function fmtKnowledgeBase(kb) {
  if (!kb || Object.keys(kb).length === 0) return '待分析'
  const p = []
  if (kb.mastered && kb.mastered.length) p.push('已掌握: ' + kb.mastered.join(', '))
  if (kb.weak && kb.weak.length) p.push('薄弱: ' + kb.weak.join(', '))
  if (kb.score !== undefined && Number.isFinite(kb.score)) p.push('综合: ' + Math.round(kb.score * 100) + '%')
  return p.join(' | ') || '待分析'
}

/** 认知风格格式化 */
export function fmtCognitiveStyle(cs) {
  if (!cs || Object.keys(cs).length === 0) return '待分析'
  if (cs.summary) return cs.summary
  const p = []
  if (cs.visual !== undefined && Number.isFinite(cs.visual)) p.push('视觉 ' + Math.round(cs.visual * 100) + '%')
  if (cs.auditory !== undefined && Number.isFinite(cs.auditory)) p.push('听觉 ' + Math.round(cs.auditory * 100) + '%')
  if (cs.kinesthetic !== undefined && Number.isFinite(cs.kinesthetic)) p.push('动觉 ' + Math.round(cs.kinesthetic * 100) + '%')
  return p.join(' | ') || '待分析'
}

/** 学习能力格式化 */
export function fmtLearningAbility(la) {
  if (!la || Object.keys(la).length === 0) return '待分析'
  if (la.summary) return la.summary
  const p = []
  if (la.absorption_speed !== undefined && Number.isFinite(la.absorption_speed)) p.push('吸收: ' + Math.round(la.absorption_speed * 100) + '%')
  if (la.understanding_depth !== undefined && Number.isFinite(la.understanding_depth)) p.push('深度: ' + Math.round(la.understanding_depth * 100) + '%')
  if (la.transfer_ability !== undefined && Number.isFinite(la.transfer_ability)) p.push('迁移: ' + Math.round(la.transfer_ability * 100) + '%')
  return p.join(' | ') || '待分析'
}

/** 易错点格式化 */
export function fmtErrorPatterns(ep) {
  if (!ep || Object.keys(ep).length === 0) return '待分析'
  const p = []
  if (ep.types && ep.types.length) p.push('类型: ' + ep.types.join(', '))
  if (ep.root_causes && ep.root_causes.length) p.push('原因: ' + ep.root_causes.join(', '))
  return p.join(' | ') || '待分析'
}

/** 学习目标格式化 */
export function fmtGoals(lg) {
  if (!lg || Object.keys(lg).length === 0) return '待分析'
  const p = []
  if (lg.short_term) p.push('短期: ' + lg.short_term)
  if (lg.long_term) p.push('长期: ' + lg.long_term)
  if (lg.career) p.push('职业: ' + lg.career)
  return p.join(' | ') || '待分析'
}

/** 学习偏好格式化 */
export function fmtPreferences(lp) {
  if (!lp || Object.keys(lp).length === 0) return '待分析'
  const p = []
  if (lp.resource_types && lp.resource_types.length) p.push('资源: ' + lp.resource_types.join(', '))
  if (lp.time_pref) p.push('时段: ' + lp.time_pref)
  if (lp.difficulty_pref) p.push('难度: ' + lp.difficulty_pref)
  return p.join(' | ') || '待分析'
}

/** 计算 6 维度雷达图取值 */
export function getRadarValues(p) {
  if (!p) return [0, 0, 0, 0, 0, 0]
  return [
    safeScore(p.knowledge_base?.score, p.knowledge_base?.mastered?.length ? 0.5 : 0.15),
    safeScore(p.cognitive_style?.visual, p.cognitive_style?.summary ? 0.5 : 0.15),
    safeScore(p.learning_ability?.absorption_speed, p.learning_ability?.summary ? 0.5 : 0.15),
    safeScore(p.error_patterns?.severity, p.error_patterns?.types?.length ? 0.4 : 0.2),
    p.learning_goals?.short_term ? 0.65 : 0.15,
    p.learning_preferences?.resource_types?.length ? 0.6 : 0.15,
  ]
}

/** 6 维度标签 */
export const DIMENSION_LABELS = {
  knowledge_base: '知识基础',
  cognitive_style: '认知风格',
  learning_ability: '学习能力',
  error_patterns: '易错点',
  learning_goals: '学习目标',
  learning_preferences: '学习偏好',
}

/** 统一 useProfileData 入口：传入响应式 profile ref，返回格式化后的维度卡片数据 */
export function useProfileData(profileRef) {
  const hasProfile = computed(() => {
    if (!profileRef.value) return false
    return Object.values(profileRef.value).some(
      v => v && typeof v === 'object' && Object.keys(v).length > 0
    )
  })

  const dimensions = computed(() => {
    const p = profileRef.value || {}
    return [
      {
        key: 'knowledge_base',
        label: '知识基础',
        score: safeScore(p.knowledge_base?.score, p.knowledge_base?.mastered?.length ? 0.5 : 0.15),
        desc: fmtKnowledgeBase(p.knowledge_base),
        color: '#4f8cff',
        icon: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="white" stroke-width="2"><path d="M2 3h6a4 4 0 0 1 4 4v14a3 3 0 0 0-3-3H2z"/><path d="M22 3h-6a4 4 0 0 0-4 4v14a3 3 0 0 1 3-3h7z"/></svg>',
      },
      {
        key: 'cognitive_style',
        label: '认知风格',
        score: safeScore(p.cognitive_style?.visual, p.cognitive_style?.summary ? 0.5 : 0.15),
        desc: fmtCognitiveStyle(p.cognitive_style),
        color: '#7c5cf0',
        icon: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="white" stroke-width="2"><circle cx="12" cy="12" r="10"/><path d="M12 2a14.5 14.5 0 0 0 0 20 14.5 14.5 0 0 0 0-20"/><line x1="2" y1="12" x2="22" y2="12"/></svg>',
      },
      {
        key: 'learning_ability',
        label: '学习能力',
        score: safeScore(p.learning_ability?.absorption_speed, p.learning_ability?.summary ? 0.5 : 0.15),
        desc: fmtLearningAbility(p.learning_ability),
        color: '#34d399',
        icon: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="white" stroke-width="2"><polyline points="22 12 18 12 15 21 9 3 6 12 2 12"/></svg>',
      },
      {
        key: 'error_patterns',
        label: '易错点',
        score: safeScore(p.error_patterns?.severity, p.error_patterns?.types?.length ? 0.4 : 0.2),
        desc: fmtErrorPatterns(p.error_patterns),
        color: '#fbbf24',
        icon: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="white" stroke-width="2"><path d="M10.29 3.86L1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z"/><line x1="12" y1="9" x2="12" y2="13"/><line x1="12" y1="17" x2="12.01" y2="17"/></svg>',
      },
      {
        key: 'learning_goals',
        label: '学习目标',
        score: p.learning_goals?.short_term ? 0.65 : 0.15,
        desc: fmtGoals(p.learning_goals),
        color: '#f87171',
        icon: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="white" stroke-width="2"><circle cx="12" cy="12" r="10"/><circle cx="12" cy="12" r="6"/><circle cx="12" cy="12" r="2"/></svg>',
      },
      {
        key: 'learning_preferences',
        label: '学习偏好',
        score: p.learning_preferences?.resource_types?.length ? 0.6 : 0.15,
        desc: fmtPreferences(p.learning_preferences),
        color: '#06b6d4',
        icon: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="white" stroke-width="2"><path d="M20.59 13.41l-7.17 7.17a2 2 0 0 1-2.83 0L2 12V2h10l8.59 8.59a2 2 0 0 1 0 2.82z"/><line x1="7" y1="7" x2="7.01" y2="7"/></svg>',
      },
    ]
  })

  return { hasProfile, dimensions, getRadarValues, DIMENSION_LABELS }
}
