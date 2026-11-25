import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import api from '@/api/request'

export const useMembershipStore = defineStore('membership', () => {
  const status = ref(null)
  const plans = ref([])
  const orders = ref([])
  const benefits = ref(null)
  const usage = ref(null)
  const rewards = ref(null)
  const invite = ref(null)
  const loading = ref(false)

  const isMember = computed(() => !!status.value?.is_member)
  const level = computed(() => status.value?.level || 'free')
  const levelName = computed(() => status.value?.plan_name || '免费版')
  const daysLeft = computed(() => status.value?.days_left ?? 0)

  async function fetchStatus(force = false) {
    if (status.value && !force) return status.value
    try {
      const { data } = await api.get('/api/membership/status')
      status.value = data
    } catch (e) {
      status.value = { level: 'free', is_member: false, days_left: 0, limits: {} }
    }
    return status.value
  }

  async function fetchPlans() {
    const { data } = await api.get('/api/membership/plans')
    plans.value = data.items || []
    return plans.value
  }

  async function fetchBenefits() {
    const { data } = await api.get('/api/membership/benefits')
    benefits.value = data
    return benefits.value
  }

  async function fetchOrders() {
    const { data } = await api.get('/api/membership/orders')
    orders.value = data.items || []
    return orders.value
  }

  async function createOrder(planCode, payMethod = 'mock') {
    const { data } = await api.post('/api/membership/orders', {
      plan_code: planCode,
      pay_method: payMethod
    })
    return data
  }

  async function payOrder(orderNo) {
    const { data } = await api.post(`/api/membership/orders/${orderNo}/pay`)
    status.value = data.membership
    return data
  }

  async function cancelOrder(orderNo) {
    const { data } = await api.post(`/api/membership/orders/${orderNo}/cancel`)
    return data
  }

  async function redeem(code) {
    const { data } = await api.post('/api/membership/redeem', { code })
    status.value = data.membership
    return data
  }

  // ---- v3.1：学生认证 / 打卡奖励 / 邀请返利 / 用量 ----

  async function fetchUsage() {
    try {
      const { data } = await api.get('/api/membership/usage')
      usage.value = data
    } catch (e) {
      usage.value = null
    }
    return usage.value
  }

  async function fetchRewards() {
    try {
      const { data } = await api.get('/api/membership/rewards')
      rewards.value = data
    } catch (e) {
      rewards.value = null
    }
    return rewards.value
  }

  async function fetchInvite() {
    try {
      const { data } = await api.get('/api/membership/invite')
      invite.value = data
    } catch (e) {
      invite.value = null
    }
    return invite.value
  }

  async function verifyStudent(email) {
    const { data } = await api.post('/api/membership/student/verify', { email })
    status.value = data.membership
    return data
  }

  return {
    status, plans, orders, benefits, usage, rewards, invite, loading,
    isMember, level, levelName, daysLeft,
    fetchStatus, fetchPlans, fetchBenefits, fetchOrders,
    createOrder, payOrder, cancelOrder, redeem,
    fetchUsage, fetchRewards, fetchInvite, verifyStudent
  }
})
