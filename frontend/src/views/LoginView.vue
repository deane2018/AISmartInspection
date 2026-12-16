<script setup lang="ts">
import { reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useAuthStore } from '../stores/auth'
import { errorMessage } from '../api/client'

const auth = useAuthStore()
const router = useRouter()
const route = useRoute()
const loading = ref(false)
const error = ref('')
const form = reactive({ username: 'admin', password: '' })

async function submit() {
  loading.value = true
  error.value = ''
  try {
    await auth.login(form.username, form.password)
    const target = typeof route.query.redirect === 'string' ? route.query.redirect : '/'
    await router.push(target)
  } catch (reason) {
    error.value = errorMessage(reason)
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <main class="login-page">
    <section class="login-visual">
      <div class="grid-lines"></div>
      <div class="visual-inner">
        <div class="brand">
          <div class="brand-mark"><span></span><span></span><span></span></div>
          <div><strong>智巡</strong><small>AI SMART INSPECTION</small></div>
        </div>
        <div class="hero-copy">
          <p class="eyebrow">OBSERVABILITY · AUTOMATION · CLOSED LOOP</p>
          <h1>让每一次巡检<br />都看见风险。</h1>
          <p>统一汇聚 Prometheus、Alertmanager 与 ELK 的观测信号，将被动告警转化为可追踪、可闭环的主动巡检。</p>
        </div>
        <div class="signal-card">
          <div class="signal-head">
            <span>平台健康态势</span>
            <span class="online"><i></i> LIVE</span>
          </div>
          <div class="signal-chart">
            <svg viewBox="0 0 460 110" preserveAspectRatio="none">
              <defs>
                <linearGradient id="area" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="0%" stop-color="#42cfe6" stop-opacity=".38" />
                  <stop offset="100%" stop-color="#42cfe6" stop-opacity="0" />
                </linearGradient>
              </defs>
              <path d="M0,84 C35,74 53,84 82,66 C109,48 126,65 151,53 C179,38 192,70 218,48 C245,26 264,44 286,37 C310,29 327,58 350,44 C378,27 393,39 416,22 C436,8 447,17 460,10 L460,110 L0,110 Z" fill="url(#area)" />
              <path d="M0,84 C35,74 53,84 82,66 C109,48 126,65 151,53 C179,38 192,70 218,48 C245,26 264,44 286,37 C310,29 327,58 350,44 C378,27 393,39 416,22 C436,8 447,17 460,10" fill="none" stroke="#45cfe5" stroke-width="2" />
            </svg>
          </div>
          <div class="signal-stats">
            <div><span>核心服务</span><strong>24</strong><small>全部在线</small></div>
            <div><span>规则覆盖</span><strong>186</strong><small>持续检测</small></div>
            <div><span>平均响应</span><strong>42s</strong><small>自动发现</small></div>
          </div>
        </div>
        <p class="visual-foot">面向 Kubernetes 生产环境的主动巡检与风险治理平台</p>
      </div>
    </section>

    <section class="login-form-side">
      <form class="login-form" @submit.prevent="submit">
        <div class="mobile-brand">
          <div class="brand-mark"><span></span><span></span><span></span></div>
          <strong>智巡平台</strong>
        </div>
        <p class="welcome">WELCOME BACK</p>
        <h2>登录运维控制台</h2>
        <p class="intro">使用您的企业账号继续访问巡检平台。</p>
        <div v-if="error" class="error-box">{{ error }}</div>
        <div class="field">
          <label for="username">用户名</label>
          <input id="username" v-model.trim="form.username" autocomplete="username" placeholder="请输入用户名" required />
        </div>
        <div class="field">
          <label for="password">密码</label>
          <input id="password" v-model="form.password" type="password" autocomplete="current-password" placeholder="请输入密码" required />
        </div>
        <button class="login-btn" type="submit" :disabled="loading">
          {{ loading ? '正在验证身份…' : '进入控制台' }}
          <span v-if="!loading">→</span>
        </button>
        <div class="security-note">
          <span class="shield">◇</span>
          <p>企业级身份验证与操作审计已启用。所有操作均记录并关联请求链路。</p>
        </div>
      </form>
      <footer>© 2026 智巡平台 · 运维数字化基础设施</footer>
    </section>
  </main>
</template>

<style scoped>
.login-page { min-height: 100vh; display: grid; grid-template-columns: minmax(460px, 1.15fr) minmax(420px, .85fr); background: #f8faff; }
.login-visual { position: relative; overflow: hidden; min-height: 100vh; background: radial-gradient(circle at 15% 8%, rgba(45,118,243,.28), transparent 28%), radial-gradient(circle at 90% 90%, rgba(25,195,214,.15), transparent 28%), linear-gradient(145deg, #101d38, #0a1429); color: white; display: grid; place-items: center; padding: 48px; }
.grid-lines { position: absolute; inset: 0; opacity: .16; background-image: linear-gradient(rgba(255,255,255,.09) 1px, transparent 1px), linear-gradient(90deg, rgba(255,255,255,.09) 1px, transparent 1px); background-size: 54px 54px; mask-image: linear-gradient(to bottom right, black, transparent 80%); }
.visual-inner { width: min(570px, 100%); position: relative; z-index: 1; }
.brand, .mobile-brand { display: flex; align-items: center; gap: 11px; }
.brand-mark { width: 40px; height: 40px; display: flex; align-items: flex-end; gap: 3px; padding: 8px; border-radius: 12px; background: linear-gradient(140deg, #3978ef, #31b7d1); box-shadow: 0 8px 24px rgba(37,105,228,.35); }
.brand-mark span { width: 6px; border-radius: 4px; background: white; }
.brand-mark span:nth-child(1) { height: 10px; opacity: .65; }
.brand-mark span:nth-child(2) { height: 17px; }
.brand-mark span:nth-child(3) { height: 24px; opacity: .82; }
.brand strong { display: block; font-size: 20px; letter-spacing: .14em; }
.brand small { color: #8090b1; font-size: 12px; letter-spacing: .18em; display: block; margin-top: 2px; }
.hero-copy { margin: 66px 0 40px; }
.eyebrow { color: #4fc8de; font-size: 12px; font-weight: 700; letter-spacing: .18em; margin: 0 0 19px; }
.hero-copy h1 { font-size: clamp(36px, 4.2vw, 58px); line-height: 1.14; letter-spacing: -.04em; margin: 0; font-weight: 650; }
.hero-copy > p:last-child { margin: 23px 0 0; max-width: 510px; color: #99a9c5; font-size: 13px; line-height: 1.9; }
.signal-card { border: 1px solid rgba(255,255,255,.09); background: linear-gradient(160deg, rgba(255,255,255,.075), rgba(255,255,255,.025)); border-radius: 16px; padding: 18px 20px 0; backdrop-filter: blur(16px); box-shadow: 0 22px 60px rgba(0,0,0,.14); }
.signal-head { display: flex; justify-content: space-between; font-size: 12px; color: #afbdd3; }
.online { color: #35d5a0; font-size: 12px; letter-spacing: .12em; display: flex; align-items: center; gap: 6px; }
.online i { width: 5px; height: 5px; border-radius: 50%; background: currentColor; }
.signal-chart { height: 102px; margin: 10px -6px 0; }
.signal-chart svg { width: 100%; height: 100%; overflow: visible; }
.signal-stats { display: grid; grid-template-columns: repeat(3, 1fr); border-top: 1px solid rgba(255,255,255,.07); margin: 0 -20px; }
.signal-stats div { padding: 15px 18px 17px; border-right: 1px solid rgba(255,255,255,.07); }
.signal-stats div:last-child { border-right: 0; }
.signal-stats span { display: block; color: #7486a5; font-size: 12px; }
.signal-stats strong { display: block; margin: 4px 0 2px; font-size: 19px; font-weight: 600; }
.signal-stats small { color: #36ce9d; font-size: 12px; }
.visual-foot { color: #566987; font-size: 12px; letter-spacing: .08em; margin-top: 25px; }
.login-form-side { min-height: 100vh; display: flex; flex-direction: column; justify-content: center; align-items: center; padding: 40px; position: relative; }
.login-form { width: min(390px, 100%); }
.mobile-brand { display: none; margin-bottom: 45px; color: var(--navy-900); }
.welcome { color: #3b72dd; font-size: 12px; letter-spacing: .18em; font-weight: 800; margin: 0 0 11px; }
.login-form h2 { margin: 0; font-size: 28px; letter-spacing: -.6px; }
.intro { color: var(--muted); font-size: 13px; margin: 10px 0 30px; }
.login-form .field { margin-bottom: 18px; }
.login-form .field input { padding: 13px 14px; background: white; }
.error-box { background: #fdecef; color: #b82f42; border: 1px solid #f6d7dc; border-radius: 9px; padding: 10px 12px; font-size: 12px; margin-bottom: 18px; }
.login-btn { width: 100%; border: 0; border-radius: 10px; padding: 13px 18px; background: linear-gradient(135deg, #2d67e5, #3f84f6); color: white; font-weight: 650; font-size: 13px; margin-top: 4px; box-shadow: 0 10px 24px rgba(43,103,232,.23); display: flex; justify-content: space-between; align-items: center; }
.login-btn:disabled { opacity: .65; }
.security-note { display: flex; gap: 10px; margin-top: 28px; padding: 13px 14px; border: 1px solid #e7ebf2; background: #fbfcfe; border-radius: 10px; }
.shield { color: #4f6d9f; font-size: 17px; line-height: 1; }
.security-note p { color: #8792a6; font-size: 12px; line-height: 1.6; margin: 0; }
.login-form-side footer { position: absolute; bottom: 24px; color: #9da7b9; font-size: 12px; }
@media (max-width: 900px) {
  .login-page { grid-template-columns: 1fr; }
  .login-visual { display: none; }
  .login-form-side { min-height: 100vh; padding: 28px; background: radial-gradient(circle at 50% 0, #e8effd, transparent 42%), #f8faff; }
  .mobile-brand { display: flex; }
}
</style>

