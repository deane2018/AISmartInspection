<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useAuthStore } from '../stores/auth'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
const mobileOpen = ref(false)
const profileOpen = ref(false)
const systemMenuOpen = ref(false)

const menu = computed(() => [
  { to: '/', label: '运行总览', mark: '总', show: true },
  { to: '/alerts', label: '告警初筛', mark: '警', show: true },
  { to: '/tasks', label: '巡检任务', mark: '任', show: true },
  { to: '/templates', label: '巡检模板', mark: '模', show: true },
  { to: '/runs', label: '巡检记录', mark: '记', show: true },
  { to: '/reports', label: '巡检报告', mark: '报', show: true },
  { to: '/issues', label: '风险问题', mark: '险', show: true },
  { to: '/admin', label: '用户与审计', mark: '管', show: auth.isAdmin },
])

const integrationMenu = [
  { to: '/settings/data-sources', label: '观测数据源', mark: '源' },
  { to: '/settings/channels', label: '通知渠道', mark: '通' },
]

const pageTitle = computed(() => {
  return String(route.meta.title || '智巡平台')
})

function navigate(path: string) {
  mobileOpen.value = false
  router.push(path)
}

function toggleSystemMenu() {
  systemMenuOpen.value = !systemMenuOpen.value
}

function logout() {
  auth.logout()
  router.push('/login')
}
</script>

<template>
  <div class="shell">
    <div v-if="mobileOpen" class="nav-mask" @click="mobileOpen = false"></div>
    <aside class="sidebar" :class="{ open: mobileOpen }">
      <div class="brand">
        <div class="brand-mark"><span></span><span></span><span></span></div>
        <div>
          <strong>智巡</strong>
          <small>AI INSPECTION</small>
        </div>
      </div>
      <div class="env-pill"><i></i> 生产观测域</div>
      <nav>
        <p class="nav-label">工作台</p>
        <button
          v-for="item in menu.filter((entry) => entry.show)"
          :key="item.to"
          class="nav-item"
          :class="{ active: item.to === '/' ? route.path === '/' : route.path.startsWith(item.to) }"
          @click="navigate(item.to)"
        >
          <span class="nav-mark">{{ item.mark }}</span>
          <span>{{ item.label }}</span>
        </button>
        <div v-if="auth.canOperate" class="nav-group">
          <button
            class="nav-parent"
            :class="{ active: route.path.startsWith('/settings') }"
            :aria-expanded="systemMenuOpen"
            @click="toggleSystemMenu"
          >
            <span class="nav-mark">接</span>
            <span>系统管理</span>
            <small>2</small>
            <span class="nav-chevron" :class="{ open: systemMenuOpen }">⌄</span>
          </button>
          <div v-show="systemMenuOpen" class="nav-children">
            <button
              v-for="item in integrationMenu"
              :key="item.to"
              class="nav-item nav-subitem"
              :class="{ active: route.path === item.to }"
              @click="navigate(item.to)"
            >
              <span class="nav-submark">{{ item.mark }}</span>
              <span>{{ item.label }}</span>
            </button>
          </div>
        </div>
      </nav>
      <div class="sidebar-foot">
        <div class="pulse"><span></span></div>
        <div>
          <strong>巡检引擎在线</strong>
          <small>调度与执行服务已连接</small>
        </div>
      </div>
    </aside>

    <main class="main">
      <header class="topbar">
        <button class="mobile-menu" @click="mobileOpen = true">☰</button>
        <div class="crumb">
          <span>运维控制台</span>
          <b>/</b>
          <strong>{{ pageTitle }}</strong>
        </div>
        <div class="top-actions">
          <span class="live"><i></i> 数据实时同步</span>
          <div class="profile" @click="profileOpen = !profileOpen">
            <div class="avatar">{{ auth.user?.display_name.slice(0, 1) }}</div>
            <div class="profile-copy">
              <strong>{{ auth.user?.display_name }}</strong>
              <small>{{ { admin: '系统管理员', operator: '运维工程师', viewer: '只读用户' }[auth.user?.role || 'viewer'] }}</small>
            </div>
            <span class="chevron">⌄</span>
            <div v-if="profileOpen" class="profile-menu">
              <button @click="logout">退出登录</button>
            </div>
          </div>
        </div>
      </header>
      <div class="content">
        <router-view />
      </div>
    </main>
  </div>
</template>

<style scoped>
.shell { min-height: 100vh; display: flex; background: #f3f6fb; }
.sidebar {
  width: 228px;
  position: fixed;
  inset: 0 auto 0 0;
  z-index: 100;
  background:
    radial-gradient(circle at 10% 4%, rgba(55, 113, 236, .2), transparent 26%),
    linear-gradient(180deg, #111d37, #0c152a 70%, #0a1224);
  color: white;
  padding: 24px 16px 18px;
  display: flex;
  flex-direction: column;
}
.brand { display: flex; align-items: center; gap: 11px; padding: 0 8px; }
.brand-mark { width: 37px; height: 37px; display: flex; align-items: flex-end; gap: 3px; padding: 7px; border-radius: 11px; background: linear-gradient(140deg, #3978ef, #31b7d1); box-shadow: 0 8px 22px rgba(37,105,228,.3); }
.brand-mark span { width: 6px; border-radius: 4px; background: white; }
.brand-mark span:nth-child(1) { height: 10px; opacity: .65; }
.brand-mark span:nth-child(2) { height: 17px; }
.brand-mark span:nth-child(3) { height: 23px; opacity: .82; }
.brand strong { display: block; font-size: 19px; letter-spacing: .12em; }
.brand small { color: #8392b1; font-size: 12px; letter-spacing: .19em; display: block; margin-top: 2px; }
.env-pill { margin: 24px 8px 26px; background: rgba(255,255,255,.055); border: 1px solid rgba(255,255,255,.07); border-radius: 8px; padding: 8px 10px; color: #aab8d2; font-size: 12px; display: flex; align-items: center; gap: 8px; }
.env-pill i { width: 6px; height: 6px; border-radius: 50%; background: #35d49b; box-shadow: 0 0 0 4px rgba(53,212,155,.1); }
.nav-label { margin: 0 11px 9px; color: #5f6f90; font-size: 12px; letter-spacing: .16em; text-transform: uppercase; }
nav { display: grid; gap: 4px; }
.nav-item {
  border: 0;
  width: 100%;
  padding: 11px 12px;
  border-radius: 9px;
  color: #94a5c3;
  background: transparent;
  display: flex;
  align-items: center;
  gap: 12px;
  font-size: 13px;
  text-align: left;
  transition: .2s;
}
.nav-item:hover { background: rgba(255,255,255,.04); color: #dce6f8; }
.nav-item.active { background: linear-gradient(90deg, rgba(56,118,240,.23), rgba(56,118,240,.09)); color: white; box-shadow: inset 2px 0 #4d89ff; }
.nav-mark { width: 24px; height: 24px; border-radius: 7px; display: grid; place-items: center; background: rgba(255,255,255,.055); font-size: 12px; color: #7e91b4; }
.nav-item.active .nav-mark { background: #3976ee; color: white; }
.nav-group { margin-top: 5px; padding-top: 5px; border-top: 1px solid rgba(255,255,255,.055); }
.nav-parent { border: 0; width: 100%; background: transparent; text-align: left; cursor: pointer; display: flex; align-items: center; gap: 12px; padding: 10px 12px 7px; color: #bdcaE0; font-size: 12px; font-weight: 650; border-radius: 9px; }
.nav-parent:hover { background: rgba(255,255,255,.04); color: #e1e9f7; }
.nav-parent.active { color: white; background: rgba(56,118,240,.1); }
.nav-parent small { margin-left: auto; background: rgba(255,255,255,.07); color: #7284a4; border-radius: 7px; padding: 1px 6px; font-size: 12px; }
.nav-chevron { width: 17px; color: #7487a8; font-size: 15px; line-height: 1; text-align: center; transition: transform .2s ease; }
.nav-chevron.open { transform: rotate(180deg); }
.nav-children { display: grid; gap: 4px; padding-top: 4px; }
.nav-subitem { padding: 8px 12px 8px 49px; font-size: 12px; }
.nav-submark { width: 17px; height: 17px; border-radius: 5px; display: grid; place-items: center; background: rgba(255,255,255,.05); color: #7285a7; font-size: 12px; }
.nav-subitem.active .nav-submark { background: #3976ee; color: white; }
.sidebar-foot { margin-top: auto; display: flex; align-items: center; gap: 11px; padding: 13px 10px 4px; border-top: 1px solid rgba(255,255,255,.07); }
.sidebar-foot strong { display: block; font-size: 12px; color: #bfcce2; }
.sidebar-foot small { display: block; margin-top: 3px; color: #667898; font-size: 12px; }
.pulse { width: 27px; height: 27px; border-radius: 50%; background: rgba(53,212,155,.08); display: grid; place-items: center; }
.pulse span { width: 7px; height: 7px; border-radius: 50%; background: #35d49b; animation: pulse 2s infinite; }
@keyframes pulse { 50% { box-shadow: 0 0 0 7px rgba(53,212,155,0); } 0%,100% { box-shadow: 0 0 0 0 rgba(53,212,155,.25); } }
.main { margin-left: 228px; min-width: 0; width: calc(100% - 228px); }
.topbar { height: 66px; background: rgba(255,255,255,.93); backdrop-filter: blur(12px); border-bottom: 1px solid #e5eaf2; display: flex; align-items: center; justify-content: space-between; padding: 0 28px; position: sticky; top: 0; z-index: 50; }
.crumb { display: flex; align-items: center; gap: 9px; font-size: 12px; color: #8b96ab; }
.crumb b { font-weight: 400; color: #c0c7d3; }
.crumb strong { color: #3a4761; font-weight: 600; }
.top-actions { display: flex; align-items: center; gap: 22px; }
.live { color: #74819a; font-size: 12px; display: flex; align-items: center; gap: 7px; }
.live i { width: 6px; height: 6px; border-radius: 50%; background: #20b781; }
.profile { display: flex; align-items: center; gap: 9px; position: relative; cursor: pointer; }
.avatar { width: 33px; height: 33px; border-radius: 10px; background: linear-gradient(145deg,#e9effb,#d9e5fb); color: #3165c0; display: grid; place-items: center; font-weight: 800; }
.profile-copy strong { display: block; font-size: 12px; }
.profile-copy small { display: block; margin-top: 2px; font-size: 12px; color: #8792a6; }
.chevron { color: #8995aa; margin-left: 4px; }
.profile-menu { position: absolute; right: 0; top: 43px; background: white; border: 1px solid var(--line); padding: 6px; border-radius: 10px; box-shadow: var(--shadow); min-width: 120px; }
.profile-menu button { border: 0; width: 100%; background: transparent; padding: 9px 12px; border-radius: 7px; text-align: left; color: #3e4c65; font-size: 12px; }
.profile-menu button:hover { background: #f3f6fb; }
.content { padding: 26px 28px 40px; max-width: 1540px; margin: 0 auto; }
.mobile-menu { display: none; border: 0; background: #f0f4fa; border-radius: 8px; padding: 7px 10px; }
.nav-mask { display: none; }
@media (max-width: 980px) {
  .sidebar { transform: translateX(-100%); transition: transform .22s; }
  .sidebar.open { transform: translateX(0); }
  .nav-mask { display: block; position: fixed; inset: 0; z-index: 90; background: rgba(8,15,31,.45); }
  .main { margin-left: 0; width: 100%; }
  .mobile-menu { display: block; }
  .crumb span, .crumb b { display: none; }
  .topbar { padding: 0 15px; }
  .live { display: none; }
  .profile-copy { display: none; }
  .content { padding: 18px 15px 30px; }
}
</style>
