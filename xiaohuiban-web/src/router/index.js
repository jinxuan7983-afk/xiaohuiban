import { createRouter, createWebHistory } from 'vue-router'
import { useUserStore } from '@/stores/user'

const routes = [
  {
    path: '/login',
    name: 'Login',
    component: () => import('@/views/Login.vue'),
    meta: { guest: true }
  },
  {
    path: '/',
    component: () => import('@/components/layout/AppLayout.vue'),
    meta: { requiresAuth: true },
    children: [
      {
        path: '',
        name: 'Chat',
        component: () => import('@/views/Chat.vue')
      },
      {
        path: 'profile',
        name: 'Profile',
        component: () => import('@/views/Profile.vue')
      },
      {
        path: 'resources',
        name: 'Resources',
        component: () => import('@/views/Resources.vue')
      },
      {
        path: 'lectures/:slug?',
        name: 'Lectures',
        component: () => import('@/views/Lectures.vue')
      },
      {
        path: 'path',
        name: 'LearningPath',
        component: () => import('@/views/LearningPath.vue')
      },
      {
        path: 'graph',
        name: 'KnowledgeGraph',
        component: () => import('@/views/KnowledgeGraph.vue')
      },
      {
        path: 'evaluation',
        name: 'Evaluation',
        component: () => import('@/views/Evaluation.vue')
      },
      {
        path: 'review',
        name: 'ReviewCenter',
        component: () => import('@/views/ReviewCenter.vue')
      },
      {
        path: 'upload',
        name: 'Upload',
        component: () => import('@/views/Upload.vue')
      },
      {
        path: 'footprint',
        name: 'Footprint',
        component: () => import('@/views/Footprint.vue')
      },
      {
        path: 'member',
        name: 'Member',
        component: () => import('@/views/Member.vue')
      }
    ]
  }
]

const router = createRouter({
  history: createWebHistory(),
  routes
})

// 路由守卫
router.beforeEach((to, from, next) => {
  const userStore = useUserStore()

  if (to.meta.requiresAuth && !userStore.isLoggedIn) {
    next('/login')
  } else if (to.meta.guest && userStore.isLoggedIn) {
    next('/')
  } else {
    next()
  }
})

export default router
