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
    if (expanded.value === null) {
      const firstFinding = response.data.results.find((item) =>
        ['warning', 'critical'].includes(item.status),
      )
      if (firstFinding) expanded.value = firstFinding.id
    }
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

function labelEntries(labels: Record<string, string>) {
  return Object.entries(labels).filter(([key]) => !['_id', '_index'].includes(key))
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
                <div class="result-meta">
                  <span>数据源 {{ result.data_source }}</span>
                  <span>耗时 {{ result.duration_ms }}ms</span>
                  <span v-if="result.resource_values.length">{{ result.resource_values.length }} 个资源</span>
                </div>
              </div>
              <div class="values">
                <div><span>实际值</span><strong>{{ result.actual_value ?? '—' }}</strong></div>
                <div><span>期望</span><strong class="expected">{{ result.expected_value }}</strong></div>
              </div>
              <span class="expand">{{ expanded === result.id ? '−' : '+' }}</span>
            </button>
            <div v-if="expanded === result.id" class="result-detail">
              <div v-if="result.resource_values.length" class="resource-block">
                <div class="resource-head">
                  <div>
                    <span>资源明细</span>
                    <p>规则命中的具体资源及其实际值</p>
                  </div>
                  <small v-if="result.raw_data?.resources_truncated">仅展示部分资源</small>
                </div>
                <div class="resource-table-wrap">
                  <table class="resource-table">
                    <thead>
                      <tr><th>资源</th><th>实际值</th><th>标签与属性</th></tr>
                    </thead>
                    <tbody>
                      <tr
                        v-for="resource in result.resource_values"
                        :key="`${resource.name}-${JSON.stringify(resource.labels)}`"
                        :class="{ 'resource-triggered': resource.triggered }"
                      >
                        <td>
                          <div class="resource-name">
                            <strong>{{ resource.name }}</strong>
                            <span v-if="resource.triggered">触发</span>
                          </div>
                        </td>
                        <td><span class="resource-value">{{ resource.actual_value }}</span></td>
                        <td>
                          <div class="label-list">
                            <span v-for="[key, value] in labelEntries(resource.labels)" :key="key">
                              <b>{{ key }}</b>{{ value }}
                            </span>
                            <small v-if="!labelEntries(resource.labels).length">无附加标签</small>
                          </div>
                        </td>
                      </tr>
                    </tbody>
                  </table>
                </div>
              </div>
              <div v-else-if="['warning', 'critical'].includes(result.status)" class="no-resource">
                该历史巡检结果未采集资源明细；重新执行巡检后可查看具体资源。
              </div>
              <div v-if="result.suggestion"><span>处置建议</span><p>{{ result.suggestion }}</p></div>
              <details v-if="result.raw_data" class="raw-data">
                <summary>查看原始响应数据</summary>
                <pre>{{ JSON.stringify(result.raw_data, null, 2) }}</pre>
              </details>
            </div>
          </article>
        </div>
      </section>
    </template>
  </div>
</template>

<style scoped>
.back { border: 0; background: transparent; color: #6480aa; font-size: 12px; padding: 0; margin-bottom: 10px; }
.run-hero { display: grid; grid-template-columns: minmax(260px,1fr) 130px minmax(340px,.9fr); gap: 30px; align-items: center; padding: 25px 28px; margin-bottom: 16px; }
.status-copy h2 { margin: 13px 0 7px; font-size: 20px; }.status-copy p { margin: 0; color: var(--muted); font-size: 12px; }
.error-detail { margin-top: 12px; background: #fdf0f2; color: #a83a4a; border-radius: 8px; padding: 9px 11px; font-size: 12px; line-height: 1.6; max-height: 70px; overflow: auto; }
.score-gauge { width: 105px; height: 105px; border-radius: 50%; padding: 8px; }
.score-gauge > div { background: white; width: 100%; height: 100%; border-radius: 50%; display: grid; place-content: center; text-align: center; box-shadow: inset 0 0 0 1px #edf0f4; }
.score-gauge strong { font-size: 30px; line-height: 1; }.score-gauge small { color: var(--muted); font-size: 12px; margin-top: 4px; }
.counts { display: grid; grid-template-columns: repeat(5, 1fr); border-left: 1px solid var(--line); }
.counts div { text-align: center; border-right: 1px solid var(--line); }.counts div:last-child { border-right: 0; }
.counts span { display: block; color: var(--muted); font-size: 12px; }.counts strong { display: block; font-size: 21px; margin-top: 5px; }
.counts .green { color: var(--green); }.counts .amber { color: var(--amber); }.counts .red { color: var(--red); }
.result-list { padding: 4px 20px 12px; }
.result-row { border-bottom: 1px solid var(--line); }.result-row:last-child { border-bottom: 0; }
.result-main { border: 0; background: transparent; width: 100%; padding: 17px 0; display: flex; align-items: center; gap: 14px; text-align: left; }
.result-icon { flex: 0 0 31px; height: 31px; border-radius: 9px; display: grid; place-items: center; background: #e8f8f2; color: #14976b; font-weight: 800; }
.result-row.warning .result-icon { background: #fff4e2; color: #c38316; }.result-row.critical .result-icon, .result-row.error .result-icon { background: #fdebed; color: #cb3d50; }
.result-copy { flex: 1; min-width: 0; }.result-title { display: flex; gap: 9px; align-items: center; }.result-title strong { font-size: 14px; }
.result-copy p { font-size: 12px; color: #6d7890; margin: 6px 0; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.result-meta { display: flex; gap: 15px; color: #9aa4b6; font-size: 12px; }
.values { display: flex; gap: 24px; width: 250px; }.values div { min-width: 80px; }.values span { display: block; color: #98a2b3; font-size: 12px; margin-bottom: 4px; }
.values strong { font-family: "Cascadia Code", monospace; font-size: 12px; }.values .expected { color: #6f7d94; font-size: 12px; }
.expand { color: #8995aa; font-size: 17px; width: 22px; text-align: center; }
.result-detail { background: #f8fafd; border-radius: 9px; padding: 13px 16px; margin: 0 0 14px 45px; font-size: 12px; }
.result-detail span { color: #71809a; font-weight: 700; }.result-detail p { color: #536078; line-height: 1.65; margin: 5px 0 0; }
.result-detail pre { background: #111c35; color: #cbd7ea; border-radius: 7px; padding: 10px; overflow: auto; font-size: 12px; max-height: 180px; }
.resource-block { margin-bottom: 16px; }
.resource-head { display: flex; justify-content: space-between; align-items: flex-end; margin-bottom: 9px; }
.resource-head span { color: #4e5f7c; font-size: 14px; }
.resource-head p { margin: 3px 0 0; color: #8995aa; font-size: 12px; }
.resource-head small { color: #9a84b8; background: #f3eef9; border-radius: 5px; padding: 3px 6px; font-size: 12px; }
.resource-table-wrap { overflow-x: auto; border: 1px solid #e5eaf2; border-radius: 9px; background: white; }
.resource-table { width: 100%; border-collapse: collapse; min-width: 620px; }
.resource-table th { text-align: left; padding: 8px 10px; background: #f5f8fc; color: #8490a5; font-size: 12px; text-transform: uppercase; letter-spacing: .04em; border-bottom: 1px solid #e8edf4; }
.resource-table td { padding: 11px 10px; border-bottom: 1px solid #eef1f6; vertical-align: top; font-size: 13px; }
.resource-table tr:last-child td { border-bottom: 0; }
.resource-table td:first-child { width: 25%; }
.resource-table td:nth-child(2) { width: 18%; }
.resource-table td strong { color: #3e4d67; font-size: 13px; font-weight: 650; }
.resource-name { display: flex; align-items: center; gap: 6px; }
.resource-name span { border-radius: 5px; padding: 2px 5px; background: #fdebed; color: #bf3548; font-size: 12px; font-weight: 700; }
.resource-triggered { background: #fffafb; }
.resource-value { display: inline-flex; padding: 4px 8px; border-radius: 6px; background: #edf3ff; color: #2d63c7; font-family: "Cascadia Code", monospace; font-weight: 700; font-size: 13px; }
.label-list { display: flex; flex-wrap: wrap; gap: 5px; }
.label-list span { display: inline-flex; gap: 4px; padding: 3px 6px; background: #f2f5f9; color: #65738a; border-radius: 5px; font-size: 12px; font-weight: 500; }
.label-list b { color: #8894a7; font-weight: 600; }
.label-list small { color: #9da7b8; }
.no-resource { margin-bottom: 13px; border-radius: 8px; padding: 10px 12px; background: #fff7e9; color: #956419; font-size: 12px; }
.raw-data { margin-top: 12px; }
.raw-data summary { cursor: pointer; color: #748199; font-size: 12px; font-weight: 600; }
.raw-data pre { margin-top: 8px; }
.executing { padding: 35px; display: flex; gap: 15px; justify-content: center; align-items: center; }
.exec-pulse { width: 42px; height: 42px; border-radius: 50%; background: #eaf2ff; display: grid; place-items: center; }
.exec-pulse span { width: 12px; height: 12px; border-radius: 50%; background: var(--blue-500); animation: pulse 1.4s infinite; }
@keyframes pulse { 50% { transform: scale(.65); opacity: .6; } }
.executing strong { font-size: 12px; }.executing p { color: var(--muted); font-size: 12px; margin: 5px 0 0; }
@media (max-width: 1000px) { .run-hero { grid-template-columns: 1fr; }.score-gauge { margin: auto; }.counts { border-left: 0; border-top: 1px solid var(--line); padding-top: 18px; }.values { width: auto; }.result-main { flex-wrap: wrap; }.result-detail { margin-left: 0; } }
</style>

