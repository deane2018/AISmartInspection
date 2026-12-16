import { createRouter, createWebHistory } from 'vue-router'
import { useAuthStore } from '../stores/auth'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/login', name: 'login', component: () => import('../views/LoginView.vue') },
    {
      path: '/',
      component: () => import('../layouts/MainLayout.vue'),
      meta: { requiresAuth: true },
      children: [
        { path: '', name: 'dashboard', component: () => import('../views/DashboardView.vue'), meta: { title: '运行总览' } },
        { path: 'alerts', name: 'alerts', component: () => import('../views/AlertsView.vue'), meta: { title: '告警初筛' } },
        { path: 'tasks', name: 'tasks', component: () => import('../views/TasksView.vue'), meta: { title: '巡检任务' } },
        { path: 'templates', name: 'templates', component: () => import('../views/TemplatesView.vue'), meta: { title: '巡检模板' } },
        { path: 'runs', name: 'runs', component: () => import('../views/RunsView.vue'), meta: { title: '巡检记录' } },
        { path: 'runs/:id', name: 'run-detail', component: () => import('../views/RunDetailView.vue'), meta: { title: '巡检详情' } },
        { path: 'reports', name: 'reports', component: () => import('../views/ReportsView.vue'), meta: { title: '巡检报告' } },
        { path: 'reports/:id', name: 'report-detail', component: () => import('../views/ReportDetailView.vue'), meta: { title: '报告详情' } },
        { path: 'issues', name: 'issues', component: () => import('../views/IssuesView.vue'), meta: { title: '风险问题' } },
        {
          path: 'settings',
          component: () => import('../views/SettingsView.vue'),
          meta: { operator: true },
          children: [
            { path: '', redirect: '/settings/data-sources' },
            {
              path: 'data-sources',
              name: 'integration-data-sources',
              component: () => import('../views/DataSourcesView.vue'),
              meta: { title: '观测数据源', operator: true },
            },
            {
              path: 'channels',
              name: 'integration-channels',
              component: () => import('../views/ChannelsView.vue'),
              meta: { title: '通知渠道', operator: true },
            },
          ],
        },
        { path: 'admin', name: 'admin', component: () => import('../views/AdminView.vue'), meta: { admin: true } },
      ],
    },
  ],
})

router.beforeEach((to) => {
  const auth = useAuthStore()
  if (to.meta.requiresAuth && !auth.isAuthenticated) {
    return { name: 'login', query: { redirect: to.fullPath } }
  }
  if (to.name === 'login' && auth.isAuthenticated) {
    return { name: 'dashboard' }
  }
  if (to.meta.admin && !auth.isAdmin) {
    return { name: 'dashboard' }
  }
  if (to.meta.operator && !auth.canOperate) {
    return { name: 'dashboard' }
  }
})

export default router

