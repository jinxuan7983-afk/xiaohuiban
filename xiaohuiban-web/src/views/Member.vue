<template>
  <div class="member-page">
    <div class="page-header">
      <div>
        <h1 class="page-title">会员中心</h1>
        <p class="page-subtitle">会员解锁全时段学习足迹分析，让每一次努力都被看见</p>
      </div>
    </div>

    <!-- 当前状态 -->
    <section class="status-card glass">
      <div class="status-left">
        <div class="status-level">
          <span class="level-name">{{ levelName }}</span>
          <span v-if="isMember" class="level-tag">生效中</span>
        </div>
        <p class="status-desc">
          <template v-if="isMember">
            有效期至 {{ expireText }}，剩余 {{ daysLeft }} 天
          </template>
          <template v-else>
            当前为免费版：每日 20 次 AI 对话，学习足迹仅可回溯 7 天
          </template>
        </p>
      </div>
      <div class="status-right">
        <div class="status-stat">
          <div class="sv">{{ limits.daily_chat_quota >= 999 ? '不限' : limits.daily_chat_quota }}</div>
          <div class="sl">每日对话</div>
        </div>
        <div class="status-stat">
          <div class="sv">{{ limits.footprint_days }}</div>
          <div class="sl">足迹回溯(天)</div>
        </div>
        <div class="status-stat">
          <div class="sv">{{ limits.footprint_hourly ? '已解锁' : '未解锁' }}</div>
          <div class="sl">时段分布</div>
        </div>
      </div>
    </section>

    <!-- 今日用量（免费版可视化，会员显示不限） -->
    <section class="usage-card glass" v-if="usage">
      <div class="usage-item" v-for="u in usageItems" :key="u.label">
        <div class="usage-head">
          <span class="usage-label">{{ u.label }}</span>
          <span class="usage-num" :class="{ limited: !u.unlimited && u.remaining === 0 }">
            {{ u.unlimited ? '不限' : `剩余 ${u.remaining}/${u.limit}` }}
          </span>
        </div>
        <div class="usage-bar">
          <div class="usage-fill" :class="{ warn: !u.unlimited && u.remaining / u.limit <= 0.2 }"
               :style="{ width: u.unlimited ? '100%' : Math.round(((u.limit - u.remaining) / u.limit) * 100) + '%' }" />
        </div>
      </div>
      <button v-if="usage && !usage.is_member" class="btn-mini upgrade-btn" @click="$router.push('/member')">升级不限量</button>
    </section>

    <!-- 学生认证 -->
    <section class="section student-card glass">
      <div class="student-left">
        <h3 class="section-title">🎓 学生认证</h3>
        <p class="student-desc" v-if="!isStudent">
          使用校园邮箱（.edu / .edu.cn 结尾）完成认证，订阅自动享学生专属价（月 ¥12 / 季 ¥33 / 年 ¥99）
        </p>
        <p class="student-desc" v-else>
          已认证：{{ email }}，订阅自动享学生专属价
        </p>
      </div>
      <div class="student-action" v-if="!isStudent">
        <input v-model="studentEmail" class="redeem-input" placeholder="your@stu.xxx.edu.cn" @keyup.enter="doVerifyStudent" />
        <button class="btn-ghost" :disabled="!studentEmail || verifying" @click="doVerifyStudent">
          {{ verifying ? '认证中...' : '立即认证' }}
        </button>
      </div>
      <span v-else class="level-tag">学生价已生效</span>
    </section>

    <!-- 套餐 -->
    <section class="section">
      <h3 class="section-title">选择套餐</h3>
      <div class="plans-grid">
        <div
          v-for="p in plans"
          :key="p.code"
          class="plan-card glass"
          :class="{ active: selectedPlan === p.code, recommended: p.code === 'quarterly' }"
          @click="selectedPlan = p.code"
        >
          <div v-if="p.code === 'quarterly'" class="plan-badge">最受欢迎</div>
          <div class="plan-name">{{ p.name }}</div>
          <div class="plan-price">
            <span class="price-symbol">¥</span>
            <span class="price-value">{{ p.effective_price ?? p.price }}</span>
            <span class="price-unit">/ {{ p.duration_days }} 天</span>
          </div>
          <div class="plan-original" v-if="p.original_price > p.price">原价 ¥{{ p.original_price }}</div>
          <div class="student-price-tag" v-if="isStudent && p.student_price && p.student_price < p.price">
            🎓 学生价已应用（原 ¥{{ p.price }}）
          </div>
          <div class="plan-subtitle">{{ p.subtitle }}</div>
          <ul class="plan-features">
            <li v-for="(f, i) in p.features" :key="i">{{ f }}</li>
          </ul>
        </div>
      </div>

      <div class="pay-row">
        <div class="pay-methods">
          <span class="pay-label">支付方式</span>
          <label v-for="m in payMethods" :key="m.value" class="pay-item" :class="{ on: payMethod === m.value }">
            <input type="radio" :value="m.value" v-model="payMethod" hidden />
            {{ m.label }}
          </label>
        </div>
        <button class="btn-primary" :disabled="submitting || !selectedPlan" @click="submitOrder">
          {{ submitting ? '处理中...' : '立即开通' }}
        </button>
      </div>
    </section>

    <!-- 激活码 -->
    <section class="section glass redeem-section">
      <h3 class="section-title">激活码兑换</h3>
      <div class="redeem-row">
        <input v-model="redeemCode" class="redeem-input" placeholder="输入激活码，如 XHB2026" />
        <button class="btn-ghost" :disabled="!redeemCode" @click="doRedeem">兑换</button>
      </div>
      <p class="redeem-tip">演示激活码：XHB-DEMO-MONTH（30 天） / XHB-DEMO-YEAR、XHB2026（365 天）</p>
    </section>

    <!-- 连续打卡奖励 -->
    <section class="section glass rewards-section" v-if="rewards">
      <div class="rewards-head">
        <h3 class="section-title">🔥 连续打卡赚会员</h3>
        <span class="streak-num">已连续 <b>{{ rewards.current_streak }}</b> 天</span>
      </div>
      <div class="tier-track">
        <div
          v-for="t in rewards.tiers"
          :key="t.streak"
          class="tier-node"
          :class="{ achieved: t.achieved, claimed: t.claimed }"
        >
          <div class="tier-circle">{{ t.claimed ? '✓' : `+${t.days}天` }}</div>
          <div class="tier-label">连续 {{ t.streak }} 天</div>
        </div>
      </div>
      <p class="rewards-tip" v-if="rewards.next_tier">
        再坚持 <b>{{ rewards.next_tier.streak - rewards.current_streak }}</b> 天可领 <b>+{{ rewards.next_tier.days }} 天</b> 会员
      </p>
      <p class="rewards-tip" v-else>🎉 全部档位已达成，继续保持！</p>
      <div class="reward-log" v-if="rewards.items.length">
        <div v-for="(r, i) in rewards.items" :key="i" class="reward-row">
          <span>{{ rewardLabel(r.reward_type, r.meta) }}</span>
          <span class="reward-days">+{{ r.days_granted }} 天</span>
        </div>
      </div>
    </section>

    <!-- 邀请返利 -->
    <section class="section glass invite-section" v-if="invite">
      <div class="invite-head">
        <h3 class="section-title">🤝 邀请好友，双方得会员</h3>
        <span class="invite-count">已邀请 {{ invite.invited_count }} 人</span>
      </div>
      <div class="invite-row">
        <code class="invite-code">{{ invite.invite_code }}</code>
        <button class="btn-ghost" @click="copyInvite">复制邀请码</button>
      </div>
      <p class="redeem-tip">好友注册时填写你的邀请码，你和好友各得 {{ invite.reward_days }} 天会员</p>
    </section>

    <!-- 权益对比 -->
    <section class="section">
      <h3 class="section-title">免费版 vs 会员版</h3>
      <div class="compare-table glass">
        <div class="ct-head">
          <span>能力</span><span>免费版</span><span>会员版</span>
        </div>
        <div v-for="row in compareRows" :key="row.item" class="ct-row">
          <span>{{ row.item }}</span><span class="ct-free">{{ row.free }}</span><span class="ct-member">{{ row.member }}</span>
        </div>
      </div>
    </section>

    <!-- 订单记录 -->
    <section class="section">
      <h3 class="section-title">我的订单</h3>
      <div class="orders glass">
        <div v-if="!orders.length" class="muted empty">暂无订单</div>
        <div v-for="o in orders" :key="o.order_no" class="order-row">
          <div>
            <div class="order-name">{{ o.plan_name }} · ¥{{ o.amount }}</div>
            <div class="order-meta">{{ o.order_no }} · {{ formatTime(o.created_at) }}</div>
          </div>
          <div class="order-right">
            <span class="order-status" :class="o.status">{{ statusText(o.status) }}</span>
            <button v-if="o.status === 'pending'" class="btn-mini" @click="pay(o.order_no)">去支付</button>
          </div>
        </div>
      </div>
    </section>

    <!-- 支付弹窗（演示级） -->
    <div v-if="payDialog" class="modal-mask" @click.self="payDialog = false">
      <div class="modal glass">
        <h3 class="modal-title">订单支付</h3>
        <div class="modal-order">
          <div class="mo-row"><span>订单号</span><b>{{ payDialog.order_no }}</b></div>
          <div class="mo-row"><span>套餐</span><b>{{ payDialog.plan_name }}</b></div>
          <div class="mo-row"><span>金额</span><b class="amount">¥{{ payDialog.amount }}</b></div>
          <div class="mo-row"><span>支付方式</span><b>{{ payMethodLabel }}</b></div>
        </div>
        <div class="mock-qr">
          <div class="qr-box" />
          <p class="qr-tip">演示环境：点击「确认支付」即可模拟支付成功并立即开通</p>
        </div>
        <div class="modal-actions">
          <button class="btn-ghost" @click="payDialog = false">稍后支付</button>
          <button class="btn-primary" :disabled="paying" @click="confirmPay">
            {{ paying ? '支付中...' : '确认支付' }}
          </button>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, onMounted } from 'vue'
import api from '@/api/request'
import { ElMessage } from 'element-plus'
import { useMembershipStore } from '@/stores/membership'

const memberStore = useMembershipStore()

const plans = ref([])
const orders = ref([])
const selectedPlan = ref('quarterly')
const payMethod = ref('mock')
const submitting = ref(false)
const paying = ref(false)
const redeemCode = ref('')
const payDialog = ref(null)
// v3.1 新增状态
const studentEmail = ref('')
const verifying = ref(false)

const payMethods = [
  { value: 'mock', label: '演示支付' },
  { value: 'alipay', label: '支付宝（模拟）' },
  { value: 'wechat', label: '微信支付（模拟）' }
]

const isMember = computed(() => memberStore.isMember)
const levelName = computed(() => memberStore.levelName)
const daysLeft = computed(() => memberStore.daysLeft)
const limits = computed(() => memberStore.status?.limits || { daily_chat_quota: 20, footprint_days: 7, footprint_hourly: false })
const expireText = computed(() => (memberStore.status?.expire_at || '').slice(0, 10) || '—')
const payMethodLabel = computed(() => payMethods.find(m => m.value === payMethod.value)?.label || '')

// v3.1
const usage = computed(() => memberStore.usage)
const rewards = computed(() => memberStore.rewards)
const invite = computed(() => memberStore.invite)
const isStudent = computed(() => !!memberStore.status?.is_student)
const email = computed(() => memberStore.status?.email || '')

const usageItems = computed(() => {
  const u = memberStore.usage
  if (!u) return []
  return [
    { label: '今日 AI 对话', ...u.chat },
    { label: '今日资源生成', ...u.resource },
    { label: '长期记忆容量', ...u.memory },
  ]
})

function rewardLabel(type, meta = {}) {
  if (type.startsWith('streak_')) return `连续打卡 ${type.replace('streak_', '')} 天奖励`
  if (type === 'invite_welcome') return `接受邀请（${meta.inviter || '好友'}）奖励`
  if (type.startsWith('invite_')) return `邀请好友（${meta.invitee || ''}）奖励`
  return type
}

const compareRows = [
  { item: '每日 AI 对话', free: '20 次', member: '不限次' },
  { item: '每日资源生成', free: '5 次', member: '不限次' },
  { item: '学习足迹回溯', free: '最近 7 天', member: '最近 365 天' },
  { item: '学习时段分布', free: '不开放', member: '24 小时分布' },
  { item: '活跃时间线', free: '最近 5 条', member: '最近 200 条' },
  { item: '月度活跃趋势', free: '不开放', member: '近 12 个月' }
]

function statusText(s) {
  return { pending: '待支付', paid: '已支付', cancelled: '已取消' }[s] || s
}
function formatTime(t) {
  return t ? t.replace('T', ' ').slice(0, 19) : ''
}

async function loadAll() {
  await memberStore.fetchStatus(true)
  plans.value = await memberStore.fetchPlans()
  orders.value = await memberStore.fetchOrders()
  memberStore.fetchUsage()
  memberStore.fetchRewards()
  memberStore.fetchInvite()
  if (!plans.value.find(p => p.code === selectedPlan.value) && plans.value.length) {
    selectedPlan.value = plans.value[0].code
  }
}

async function doVerifyStudent() {
  verifying.value = true
  try {
    const res = await memberStore.verifyStudent(studentEmail.value.trim())
    ElMessage.success(res.message || '认证成功')
    studentEmail.value = ''
    await loadAll()
  } catch (e) {
    ElMessage.error(e.response?.data?.detail || '认证失败')
  } finally {
    verifying.value = false
  }
}

async function copyInvite() {
  try {
    await navigator.clipboard.writeText(invite.value.invite_code)
    ElMessage.success('邀请码已复制，快去分享给同学吧')
  } catch (e) {
    ElMessage.warning('复制失败，请手动复制：' + invite.value.invite_code)
  }
}

async function submitOrder() {
  submitting.value = true
  try {
    const { order } = await memberStore.createOrder(selectedPlan.value, payMethod.value)
    payDialog.value = order
    orders.value = await memberStore.fetchOrders()
  } catch (e) {
    ElMessage.error(e.response?.data?.detail || '下单失败')
  } finally {
    submitting.value = false
  }
}

async function confirmPay() {
  paying.value = true
  try {
    const res = await memberStore.payOrder(payDialog.value.order_no)
    ElMessage.success(res.message || '支付成功')
    payDialog.value = null
    await loadAll()
  } catch (e) {
    ElMessage.error(e.response?.data?.detail || '支付失败')
  } finally {
    paying.value = false
  }
}

async function pay(orderNo) {
  try {
    const res = await memberStore.payOrder(orderNo)
    ElMessage.success(res.message || '支付成功')
    await loadAll()
  } catch (e) {
    ElMessage.error(e.response?.data?.detail || '支付失败')
  }
}

async function doRedeem() {
  try {
    const res = await memberStore.redeem(redeemCode.value.trim())
    ElMessage.success(res.message || '兑换成功')
    redeemCode.value = ''
    await loadAll()
  } catch (e) {
    ElMessage.error(e.response?.data?.detail || '兑换失败')
  }
}

onMounted(loadAll)
</script>

<style scoped>
.glass { border: 1px solid var(--color-border-subtle); background: var(--color-bg-glass); border-radius: var(--radius-lg); }

/* 1100px 为内容区可读宽度上限，属布局约束而非间距，保留 px */
.member-page { padding: var(--space-8); max-width: 1100px; margin: 0 auto; }
.page-header { margin-bottom: var(--space-6); }
.page-title { font-size: var(--font-size-2xl); font-weight: var(--font-weight-semibold); color: var(--color-text-primary); margin: 0 0 var(--space-1); }
.page-subtitle { color: var(--color-text-secondary); font-size: var(--font-size-sm); margin: 0; }

.status-card { display: flex; justify-content: space-between; align-items: center; gap: var(--space-6); padding: var(--space-6); margin-bottom: var(--space-8); flex-wrap: wrap; }
.level-name { font-size: var(--font-size-xl); font-weight: var(--font-weight-semibold); color: var(--color-text-primary); }
.level-tag { margin-left: var(--space-3); padding: var(--space-0-5) var(--space-3); border-radius: var(--radius-full); background: var(--color-success-soft); color: var(--color-success); font-size: var(--font-size-xs); }
.status-desc { color: var(--color-text-secondary); font-size: var(--font-size-sm); margin: var(--space-2) 0 0; }
.status-right { display: flex; gap: var(--space-8); }
.status-stat { text-align: center; }
.sv { font-size: var(--font-size-lg); font-weight: var(--font-weight-semibold); color: var(--color-accent-primary); }
.sl { font-size: var(--font-size-xs); color: var(--color-text-muted); margin-top: var(--space-0-5); }

.section { margin-bottom: var(--space-8); }
.section-title { font-size: var(--font-size-md); font-weight: var(--font-weight-medium); color: var(--color-text-primary); margin: 0 0 var(--space-4); }

.plans-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(260px, 1fr)); gap: var(--space-4); }
.plan-card { position: relative; padding: var(--space-6); cursor: pointer; transition: border-color var(--transition-fast), transform var(--transition-fast); }
.plan-card:hover { transform: translateY(-3px); }
.plan-card.active { border-color: var(--color-accent-primary); box-shadow: 0 0 0 1px var(--color-accent-glow); }
/* 徽标浮于卡片上沿之外，负偏移用 calc 复用间距令牌 */
.plan-badge { position: absolute; top: calc(var(--space-3) * -1); right: var(--space-4); padding: var(--space-0-5) var(--space-3); border-radius: var(--radius-full); background: linear-gradient(135deg, var(--color-accent-primary), var(--color-accent-secondary)); color: var(--color-on-accent); font-size: var(--font-size-xs); }
.plan-name { font-size: var(--font-size-md); font-weight: var(--font-weight-medium); color: var(--color-text-primary); }
.plan-price { margin-top: var(--space-3); display: flex; align-items: baseline; gap: var(--space-0-5); }
.price-symbol { color: var(--color-accent-primary); font-size: var(--font-size-md); }
.price-value { font-size: var(--font-size-2xl); font-weight: var(--font-weight-semibold); color: var(--color-text-primary); }
.price-unit { color: var(--color-text-muted); font-size: var(--font-size-xs); margin-left: var(--space-1); }
.plan-original { color: var(--color-text-muted); font-size: var(--font-size-xs); text-decoration: line-through; }
.plan-subtitle { color: var(--color-text-secondary); font-size: var(--font-size-sm); margin: var(--space-2) 0 var(--space-3); }
.plan-features { list-style: none; padding: 0; margin: 0; display: flex; flex-direction: column; gap: var(--space-1-5); }
.plan-features li { font-size: var(--font-size-xs); color: var(--color-text-secondary); padding-left: var(--space-4); position: relative; }
.plan-features li::before { content: '✓'; position: absolute; left: 0; color: var(--color-success); }

.pay-row { display: flex; justify-content: space-between; align-items: center; gap: var(--space-4); margin-top: var(--space-5); flex-wrap: wrap; }
.pay-methods { display: flex; align-items: center; gap: var(--space-2); }
.pay-label { font-size: var(--font-size-sm); color: var(--color-text-secondary); margin-right: var(--space-2); }
.pay-item { padding: var(--space-1-5) var(--space-4); border-radius: var(--radius-md); border: 1px solid var(--color-border-default); color: var(--color-text-secondary); font-size: var(--font-size-xs); cursor: pointer; }
.pay-item.on { border-color: var(--color-accent-primary); color: var(--color-accent-primary); background: var(--color-accent-primary-soft); }

/* 主按钮：品牌渐变改为引用主色/辅助色令牌，避免渐变内硬编码 */
.btn-primary { padding: var(--space-3) var(--space-8); border-radius: var(--radius-md); border: none; background: linear-gradient(135deg, var(--color-accent-primary), var(--color-accent-secondary)); color: var(--color-on-accent); font-size: var(--font-size-sm); font-weight: var(--font-weight-medium); cursor: pointer; }
.btn-primary:disabled { opacity: 0.5; cursor: not-allowed; }
.btn-ghost { padding: var(--space-3) var(--space-6); border-radius: var(--radius-md); border: 1px solid var(--color-border-default); background: transparent; color: var(--color-text-secondary); font-size: var(--font-size-sm); cursor: pointer; }
.btn-mini { padding: var(--space-1) var(--space-3); border-radius: var(--radius-sm); border: none; background: var(--color-accent-primary); color: var(--color-on-accent); font-size: var(--font-size-xs); cursor: pointer; }

.redeem-section { padding: var(--space-5); }
.redeem-row { display: flex; gap: var(--space-3); }
.redeem-input { flex: 1; padding: var(--space-3) var(--space-4); border-radius: var(--radius-md); border: 1px solid var(--color-border-default); background: var(--color-bg-primary); color: var(--color-text-primary); font-size: var(--font-size-sm); outline: none; }
.redeem-input:focus { border-color: var(--color-accent-primary); }
.redeem-tip { font-size: var(--font-size-xs); color: var(--color-text-muted); margin: var(--space-3) 0 0; }

/* v3.1 新增：用量 / 学生认证 / 打卡 / 邀请 */
.usage-card { display: grid; grid-template-columns: repeat(3, 1fr) auto; gap: var(--space-5); align-items: center; padding: var(--space-5); margin-bottom: var(--space-6); }
.usage-head { display: flex; justify-content: space-between; margin-bottom: var(--space-2); }
.usage-label { font-size: var(--font-size-xs); color: var(--color-text-secondary); }
.usage-num { font-size: var(--font-size-xs); color: var(--color-text-primary); }
.usage-num.limited { color: var(--color-danger); }
.usage-bar { height: 6px; border-radius: var(--radius-full); background: var(--color-bg-hover); overflow: hidden; }
.usage-fill { height: 100%; border-radius: var(--radius-full); background: var(--color-accent-primary); transition: width 0.4s ease; }
.usage-fill.warn { background: var(--color-danger); }
.upgrade-btn { justify-self: end; }

.student-card { display: flex; justify-content: space-between; align-items: center; gap: var(--space-5); padding: var(--space-5); margin-bottom: var(--space-8); flex-wrap: wrap; }
.student-left { flex: 1; min-width: 260px; }
.student-desc { font-size: var(--font-size-sm); color: var(--color-text-secondary); margin: var(--space-2) 0 0; }
.student-action { display: flex; gap: var(--space-3); min-width: 340px; flex: 1; max-width: 480px; }

.rewards-section, .invite-section { padding: var(--space-5); margin-bottom: var(--space-8); }
.rewards-head, .invite-head { display: flex; justify-content: space-between; align-items: baseline; }
.streak-num, .invite-count { font-size: var(--font-size-sm); color: var(--color-text-secondary); }
.streak-num b { color: var(--color-accent-primary); font-size: var(--font-size-md); }

.tier-track { display: flex; justify-content: space-between; margin: var(--space-5) 0 var(--space-3); }
.tier-node { text-align: center; flex: 1; position: relative; }
.tier-node:not(:last-child)::after { content: ''; position: absolute; top: 18px; left: calc(50% + 26px); width: calc(100% - 52px); height: 2px; background: var(--color-border-default); }
.tier-node.achieved:not(:last-child)::after { background: var(--color-accent-primary); }
.tier-circle { width: 40px; height: 40px; margin: 0 auto var(--space-2); border-radius: 50%; border: 2px solid var(--color-border-default); display: flex; align-items: center; justify-content: center; font-size: var(--font-size-xs); color: var(--color-text-muted); background: var(--color-bg-primary); }
.tier-node.achieved .tier-circle { border-color: var(--color-accent-primary); color: var(--color-accent-primary); }
.tier-node.claimed .tier-circle { background: var(--color-accent-primary); border-color: var(--color-accent-primary); color: var(--color-on-accent); }
.tier-label { font-size: var(--font-size-xs); color: var(--color-text-muted); }
.rewards-tip { font-size: var(--font-size-sm); color: var(--color-text-secondary); margin: 0 0 var(--space-3); }
.rewards-tip b { color: var(--color-accent-primary); }
.reward-log { border-top: 1px solid var(--color-border-subtle); padding-top: var(--space-3); }
.reward-row { display: flex; justify-content: space-between; padding: var(--space-2) 0; font-size: var(--font-size-sm); color: var(--color-text-secondary); }
.reward-days { color: var(--color-success); font-weight: var(--font-weight-medium); }

.invite-row { display: flex; gap: var(--space-3); align-items: center; margin: var(--space-4) 0 var(--space-1); }
.invite-code { flex: 0 0 auto; padding: var(--space-3) var(--space-6); font-size: var(--font-size-lg); letter-spacing: 3px; background: var(--color-bg-primary); border: 1px dashed var(--color-accent-primary); border-radius: var(--radius-md); color: var(--color-accent-primary); font-weight: var(--font-weight-semibold); }

.student-price-tag { margin-top: var(--space-1); font-size: var(--font-size-xs); color: var(--color-success); }

.compare-table { padding: var(--space-2) var(--space-5); }
.ct-head, .ct-row { display: grid; grid-template-columns: 1.4fr 1fr 1fr; padding: var(--space-3) 0; font-size: var(--font-size-sm); }
.ct-head { color: var(--color-text-muted); font-size: var(--font-size-xs); border-bottom: 1px solid var(--color-border-subtle); }
.ct-row { border-bottom: 1px solid var(--color-border-subtle); color: var(--color-text-primary); }
.ct-free { color: var(--color-text-secondary); }
.ct-member { color: var(--color-accent-primary); }

.orders { padding: var(--space-2) var(--space-5); }
.order-row { display: flex; justify-content: space-between; align-items: center; padding: var(--space-3) 0; border-bottom: 1px solid var(--color-border-subtle); }
.order-row:last-child { border-bottom: none; }
.order-name { font-size: var(--font-size-sm); color: var(--color-text-primary); }
.order-meta { font-size: var(--font-size-xs); color: var(--color-text-muted); margin-top: var(--space-0-5); }
.order-right { display: flex; align-items: center; gap: var(--space-3); }
.order-status { font-size: var(--font-size-xs); padding: var(--space-0-5) var(--space-3); border-radius: var(--radius-full); }
.order-status.pending { background: var(--color-warning-soft); color: var(--color-warning); }
.order-status.paid { background: var(--color-success-soft); color: var(--color-success); }
.order-status.cancelled { background: var(--color-danger-soft); color: var(--color-danger); }
.empty { padding: var(--space-4); font-size: var(--font-size-sm); }

.modal-mask { position: fixed; inset: 0; background: var(--color-overlay-scrim); display: flex; align-items: center; justify-content: center; z-index: var(--z-modal); }
.modal { width: 380px; padding: var(--space-6); }
.modal-title { font-size: var(--font-size-md); color: var(--color-text-primary); margin: 0 0 var(--space-4); }
.modal-order { display: flex; flex-direction: column; gap: var(--space-2); }
.mo-row { display: flex; justify-content: space-between; font-size: var(--font-size-sm); color: var(--color-text-secondary); }
.mo-row b { color: var(--color-text-primary); font-weight: var(--font-weight-medium); }
/* 用更高特异性替代原 !important，避免样式覆盖失控 */
.mo-row b.amount { color: var(--color-warning); }
.mock-qr { margin: var(--space-5) 0; text-align: center; }
/* 二维码占位为图形固有尺寸，保留 px */
.qr-box { width: 120px; height: 120px; margin: 0 auto var(--space-3); border-radius: var(--radius-md); background: repeating-linear-gradient(45deg, var(--color-border-subtle) 0 8px, transparent 8px 16px); border: 1px solid var(--color-border-default); }
.qr-tip { font-size: var(--font-size-xs); color: var(--color-text-muted); }
.modal-actions { display: flex; justify-content: flex-end; gap: var(--space-3); }
.muted { color: var(--color-text-muted); }
</style>
