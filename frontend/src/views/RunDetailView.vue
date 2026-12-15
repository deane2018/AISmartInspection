<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { api, errorMessage } from '../api/client'
import type { InspectionResult, RunDetail } from '../types'
import { formatDate, formatFullDate } from '../utils/format'
import { useAuthStore } from '../stores/auth'
import StatusBadge from '../components/StatusBadge.vue'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
const run = ref<RunDetail | null>(null)
const loading = ref(true)
const error = ref('')
const retrying = ref(false)
const expanded = ref<number | null>(null)
let timer: number | undefined

const gaugeStyle = computed(() => ({
  background: `conic-gradient(${riskColor.value} ${run.value?.risk_score || 0}%, #edf1f7 0)`,
}))
const riskColor = computed(() => {
  const score = run.value?.risk_score || 0
  return score >= 60 ? '#df4759' : score >= 25 ? '#e89a24' : '#17a673'
})
const active = computed(() => run.value?.status === 'pending' || run.value?.status === 'running')

async function load(silent = false) {
  if (!silent) loading.value = true
  try {
    const response = await api.get<RunDetail>(`/runs/${route.params.id}`)
    run.value = response.data
    error.value = ''
  } catch (reason) {
    error.value = errorMessage(reason)
  } finally {
    loading.value = false
  }
}

async function retry() {
  retrying.value = true
  try {
    const response = await api.post(`/runs/${route.params.id}/retry`)
    await router.push(`/runs/${response.data.id}`)
  } catch (reason) {
    error.value = errorMessage(reason)
  } finally {
    retrying.value = false
  }
}

function resultIcon(status: InspectionResult['status']) {
  return { pass: '✓', warning: '!', critical: '×', error: '!', skipped: '—' }[status]
}

onMounted(() => {
  load()
  timer = window.setInterval(() => { if (active.value) load(true) }, 3000)
})
onBeforeUnmount(() => window.clearInterval(timer))
</script>

<template>
  <div>
    <div class="page-head">
      <div>
        <button class="back" @click="router.push('/runs')">← 返回巡检记录</button>
        <h1>巡检执行详情</h1>
        <p v-if="run"><span class="mono">{{ run.run_no }}</span> · {{ run.template.name }}</p>
      </div>
      <div v-if="run" class="actions">
        <button v-if="auth.canOperate && ['failed','partial'].includes(run.status)" class="btn btn-secondary" :disabled="retrying" @click="retry">{{ retrying ? '正在重试…' : '重新执行' }}</button>
        <button class="btn btn-primary" @click="load()">刷新</button>
      </div>
    </div>

    <div v-if="loading" class="panel loading"><div class="spinner"></div>正在加载巡检结果…</div>
    <div v-else-if="error && !run" class="panel empty"><div class="empty-mark">!</div>{{ error }}</div>
    <template v-else-if="run">
      <section class="run-hero panel">
        <div class="status-copy">
          <StatusBadge :status="run.status" />
          <h2>{{ active ? '巡检任务正在执行' : run.summary }}</h2>
          <p>{{ { manual: '用户手动发起', scheduled: '定时计划自动触发', retry: '失败后重新发起' }[run.trigger_type] }} · 发起于 {{ formatFullDate(run.created_at) }}</p>
          <div v-if="run.error_message" class="error-detail">{{ run.error_message }}</div>
        </div>
        <div class="score-gauge" :style="gaugeStyle"><div><strong>{{ run.risk_score }}</strong><small>风险评分</small></div></div>
        <div class="counts">
          <div><span>检查规则</span><strong>{{ run.total_rules }}</strong></div>
          <div><span>通过</span><strong class="green">{{ run.passed_rules }}</strong></div>
          <div><span>风险</span><strong class="amber">{{ run.warning_rules }}</strong></div>
          <div><span>严重</span><strong class="red">{{ run.critical_rules }}</strong></div>
          <div><span>异常</span><strong>{{ run.error_rules }}</strong></div>
        </div>
      </section>

      <section class="panel result-panel">
        <div class="panel-head">
          <div><h2>规则检查结果</h2><p class="subtle">按模板规则顺序展示实际值、阈值和处置建议。</p></div>
          <span class="subtle">{{ run.results.length }} 条结果</span>
        </div>
        <div v-if="run.status === 'pending' || run.status === 'running'" class="executing">
          <div class="exec-pulse"><span></span></div>
          <div><strong>正在执行巡检规则</strong><p>任务已由后端执行器接管，本页面将自动刷新。</p></div>
        </div>
        <div v-else class="result-list">
          <article v-for="result in run.results" :key="result.id" class="result-row" :class="result.status">
            <button class="result-main" @click="expanded = expanded === result.id ? null : result.id">
              <span class="result-icon">{{ resultIcon(result.status) }}</span>
              <div class="result-copy">
                <div class="result-title"><strong>{{ result.rule_name }}</strong><StatusBadge :status="result.status" /></div>
                <p>{{ result.message }}</p>
                <div class="result-meta"><span>数据源 {{ result.data_source }}</span><span>耗时 {{ result.duration_ms }}ms</span></div>
              </div>
              <div class="values">
                <div><span>实际值</span><strong>{{ result.actual_value ?? '—' }}</strong></div>
                <div><span>期望</span><strong class="expected">{{ result.expected_value }}</strong></div>
              </div>
              <span class="expand">{{ expanded === result.id ? '−' : '+' }}</span>
            </button>
            <div v-if="expanded === result.id" class="result-detail">
              <div v-if="result.suggestion"><span>处置建议</span><p>{{ result.suggestion }}</p></div>
              <div v-if="result.raw_data"><span>原始数据</span><pre>{{ JSON.stringify(result.raw_data, null, 2) }}</pre></div>
            </div>
          </article>
        </div>
      </section>
    </template>
  </div>
</template>

<style scoped>
.back { border: 0; background: transparent; color: #6480aa; font-size: 11px; padding: 0; margin-bottom: 10px; }
.run-hero { display: grid; grid-template-columns: minmax(260px,1fr) 130px minmax(340px,.9fr); gap: 30px; align-items: center; padding: 25px 28px; margin-bottom: 16px; }
.status-copy h2 { margin: 13px 0 7px; font-size: 20px; }.status-copy p { margin: 0; color: var(--muted); font-size: 10px; }
.error-detail { margin-top: 12px; background: #fdf0f2; color: #a83a4a; border-radius: 8px; padding: 9px 11px; font-size: 10px; line-height: 1.6; max-height: 70px; overflow: auto; }
.score-gauge { width: 105px; height: 105px; border-radius: 50%; padding: 8px; }
.score-gauge > div { background: white; width: 100%; height: 100%; border-radius: 50%; display: grid; place-content: center; text-align: center; box-shadow: inset 0 0 0 1px #edf0f4; }
.score-gauge strong { font-size: 30px; line-height: 1; }.score-gauge small { color: var(--muted); font-size: 8px; margin-top: 4px; }
.counts { display: grid; grid-template-columns: repeat(5, 1fr); border-left: 1px solid var(--line); }
.counts div { text-align: center; border-right: 1px solid var(--line); }.counts div:last-child { border-right: 0; }
.counts span { display: block; color: var(--muted); font-size: 9px; }.counts strong { display: block; font-size: 21px; margin-top: 5px; }
.counts .green { color: var(--green); }.counts .amber { color: var(--amber); }.counts .red { color: var(--red); }
.result-list { padding: 4px 20px 12px; }
.result-row { border-bottom: 1px solid var(--line); }.result-row:last-child { border-bottom: 0; }
.result-main { border: 0; background: transparent; width: 100%; padding: 17px 0; display: flex; align-items: center; gap: 14px; text-align: left; }
.result-icon { flex: 0 0 31px; height: 31px; border-radius: 9px; display: grid; place-items: center; background: #e8f8f2; color: #14976b; font-weight: 800; }
.result-row.warning .result-icon { background: #fff4e2; color: #c38316; }.result-row.critical .result-icon, .result-row.error .result-icon { background: #fdebed; color: #cb3d50; }
.result-copy { flex: 1; min-width: 0; }.result-title { display: flex; gap: 9px; align-items: center; }.result-title strong { font-size: 12px; }
.result-copy p { font-size: 10px; color: #6d7890; margin: 6px 0; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.result-meta { display: flex; gap: 15px; color: #9aa4b6; font-size: 8px; }
.values { display: flex; gap: 24px; width: 250px; }.values div { min-width: 80px; }.values span { display: block; color: #98a2b3; font-size: 8px; margin-bottom: 4px; }
.values strong { font-family: "Cascadia Code", monospace; font-size: 11px; }.values .expected { color: #6f7d94; font-size: 9px; }
.expand { color: #8995aa; font-size: 17px; width: 22px; text-align: center; }
.result-detail { background: #f8fafd; border-radius: 9px; padding: 13px 16px; margin: 0 0 14px 45px; font-size: 10px; }
.result-detail span { color: #71809a; font-weight: 700; }.result-detail p { color: #536078; line-height: 1.65; margin: 5px 0 0; }
.result-detail pre { background: #111c35; color: #cbd7ea; border-radius: 7px; padding: 10px; overflow: auto; font-size: 9px; max-height: 180px; }
.executing { padding: 35px; display: flex; gap: 15px; justify-content: center; align-items: center; }
.exec-pulse { width: 42px; height: 42px; border-radius: 50%; background: #eaf2ff; display: grid; place-items: center; }
.exec-pulse span { width: 12px; height: 12px; border-radius: 50%; background: var(--blue-500); animation: pulse 1.4s infinite; }
@keyframes pulse { 50% { transform: scale(.65); opacity: .6; } }
.executing strong { font-size: 12px; }.executing p { color: var(--muted); font-size: 9px; margin: 5px 0 0; }
@media (max-width: 1000px) { .run-hero { grid-template-columns: 1fr; }.score-gauge { margin: auto; }.counts { border-left: 0; border-top: 1px solid var(--line); padding-top: 18px; }.values { width: auto; }.result-main { flex-wrap: wrap; }.result-detail { margin-left: 0; } }
</style>

