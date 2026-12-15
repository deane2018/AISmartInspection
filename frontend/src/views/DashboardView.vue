<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { api, errorMessage } from '../api/client'
import type { Dashboard } from '../types'
import { formatDate, severityLabel } from '../utils/format'
import KpiCard from '../components/KpiCard.vue'
import StatusBadge from '../components/StatusBadge.vue'

const router = useRouter()
const data = ref<Dashboard | null>(null)
const loading = ref(true)
const error = ref('')
let timer: number | undefined

const maxTrend = computed(() => Math.max(1, ...(data.value?.run_trend.map((item) => item.success + item.warning + item.critical + item.failed) || [1])))
const gaugeStyle = computed(() => ({
  background: `conic-gradient(${riskColor.value} ${data.value?.risk_score || 0}%, #edf1f7 0)`,
}))
const riskColor = computed(() => {
  const score = data.value?.risk_score || 0
  return score >= 60 ? '#df4759' : score >= 25 ? '#e89a24' : '#17a673'
})
const overallCopy = computed(() => {
  if (data.value?.overall_status === 'critical') return '存在需立即处置的严重风险'
  if (data.value?.overall_status === 'warning') return '平台存在风险或观测缺口'
  return '所有巡检信号处于健康区间'
})

async function load(silent = false) {
  if (!silent) loading.value = true
  error.value = ''
  try {
    const response = await api.get<Dashboard>('/dashboard')
    data.value = response.data
  } catch (reason) {
    error.value = errorMessage(reason)
  } finally {
    loading.value = false
  }
}

onMounted(() => {
  load()
  timer = window.setInterval(() => load(true), 60000)
})
onBeforeUnmount(() => window.clearInterval(timer))
</script>

<template>
  <div>
    <div class="page-head">
      <div>
        <h1>运行总览</h1>
        <p>汇总核心系统当前状态、巡检结果与待处置风险。</p>
      </div>
      <div class="actions">
        <button class="btn btn-secondary" @click="load()">刷新数据</button>
        <button class="btn btn-primary" @click="router.push('/runs')">发起巡检 <span>→</span></button>
      </div>
    </div>

    <div v-if="loading" class="panel loading"><div class="spinner"></div>正在汇聚观测数据…</div>
    <div v-else-if="error" class="panel empty"><div class="empty-mark">!</div>{{ error }}</div>
    <template v-else-if="data">
      <section class="hero panel" :class="`hero-${data.overall_status}`">
        <div class="hero-copy">
          <div class="hero-label"><span class="radar"></span> 平台健康态势</div>
          <h2>{{ overallCopy }}</h2>
          <p>最近数据同步于 {{ formatDate(data.generated_at, true) }}，综合观测接入、活跃风险与最近巡检结果生成。</p>
          <div class="hero-meta">
            <span><i></i> {{ data.integration_status.filter((item) => item.reachable).length }}/{{ data.integration_status.length }} 数据源在线</span>
            <span>{{ data.schedule_enabled }} 个定时计划运行中</span>
          </div>
        </div>
        <div class="risk-gauge-wrap">
          <div class="risk-gauge" :style="gaugeStyle">
            <div><strong>{{ data.risk_score }}</strong><small>风险评分</small></div>
          </div>
          <p>{{ data.risk_score >= 60 ? '高风险' : data.risk_score >= 25 ? '需关注' : '低风险' }}</p>
        </div>
      </section>

      <section class="kpis">
        <KpiCard label="待处置风险" :value="data.active_issues" hint="包含处理中问题" tone="amber" mark="险" />
        <KpiCard label="严重问题" :value="data.critical_issues" hint="需优先处理" tone="red" mark="!" />
        <KpiCard label="今日巡检" :value="data.today_runs" hint="手动与定时任务合计" tone="blue" mark="巡" />
        <KpiCard label="24h 失败" :value="data.failed_runs_24h" hint="执行失败需排查" tone="green" mark="执" />
      </section>

      <section class="main-grid">
        <div class="panel trend-panel">
          <div class="panel-head">
            <div><h2>近 7 日巡检趋势</h2><p class="subtle">每日巡检结果分布</p></div>
            <div class="legend"><span class="ok">通过</span><span class="warn">风险</span><span class="bad">严重/失败</span></div>
          </div>
          <div class="chart-body">
            <div class="y-labels"><span>{{ maxTrend }}</span><span>{{ Math.round(maxTrend / 2) }}</span><span>0</span></div>
            <div class="bars">
              <div v-for="item in data.run_trend" :key="item.date" class="bar-column">
                <div class="bar-track">
                  <div class="bar" :style="{ height: `${Math.max(4, (item.success + item.warning + item.critical + item.failed) / maxTrend * 100)}%` }">
                    <span class="b-critical" :style="{ flex: Math.max(item.critical, 0.001) }"></span>
                    <span class="b-warning" :style="{ flex: Math.max(item.warning, 0.001) }"></span>
                    <span class="b-failed" :style="{ flex: Math.max(item.failed, 0.001) }"></span>
                    <span class="b-success" :style="{ flex: Math.max(item.success, 0.001) }"></span>
                  </div>
                </div>
                <small>{{ item.date.slice(5) }}</small>
              </div>
            </div>
          </div>
        </div>

        <div class="panel integration-panel">
          <div class="panel-head"><h2>观测源接入</h2><span class="subtle">实时健康检查</span></div>
          <div class="integration-list">
            <div v-for="item in data.integration_status" :key="item.name" class="integration-row">
              <div class="source-icon" :class="`source-${item.name.toLowerCase()}`">{{ item.name.slice(0, 2) }}</div>
              <div class="source-copy">
                <strong>{{ item.name }}</strong>
                <small>{{ item.message }}</small>
              </div>
              <div class="source-latency">{{ item.latency_ms !== null ? `${item.latency_ms}ms` : '—' }}</div>
              <StatusBadge :status="item.reachable ? 'healthy' : item.configured ? 'critical' : 'unknown'" />
            </div>
          </div>
        </div>
      </section>

      <section class="lower-grid">
        <div class="panel recent-panel">
          <div class="panel-head"><h2>最近巡检</h2><button class="btn btn-ghost btn-sm" @click="router.push('/runs')">查看全部 →</button></div>
          <div class="table-wrap">
            <table class="data-table">
              <thead><tr><th>巡检编号</th><th>模板</th><th>触发方式</th><th>风险</th><th>状态</th><th>时间</th></tr></thead>
              <tbody>
                <tr v-for="run in data.recent_runs" :key="run.id" class="clickable" @click="router.push(`/runs/${run.id}`)">
                  <td><span class="mono">{{ run.run_no }}</span></td>
                  <td>{{ run.template.name }}</td>
                  <td>{{ { manual: '手动', scheduled: '定时', retry: '重试' }[run.trigger_type] }}</td>
                  <td><span :class="['risk-num', run.risk_score >= 60 ? 'high' : run.risk_score >= 25 ? 'mid' : '']">{{ run.risk_score }}</span></td>
                  <td><StatusBadge :status="run.status" /></td>
                  <td class="subtle">{{ formatDate(run.created_at) }}</td>
                </tr>
                <tr v-if="!data.recent_runs.length"><td colspan="6" class="empty">暂无巡检记录</td></tr>
              </tbody>
            </table>
          </div>
        </div>

        <div class="panel issues-panel">
          <div class="panel-head"><h2>风险关注</h2><button class="btn btn-ghost btn-sm" @click="router.push('/issues')">风险中心 →</button></div>
          <div v-if="data.top_issues.length" class="issue-list">
            <div v-for="issue in data.top_issues" :key="issue.id" class="issue-row" @click="router.push('/issues')">
              <span class="severity-bar" :class="issue.severity"></span>
              <div><strong>{{ issue.title }}</strong><small>{{ severityLabel(issue.severity) }} · 出现 {{ issue.occurrence_count }} 次 · {{ formatDate(issue.last_seen_at) }}</small></div>
              <span class="arrow">›</span>
            </div>
          </div>
          <div v-else class="empty"><div class="empty-mark">✓</div>当前没有活跃风险</div>
        </div>
      </section>

      <section v-if="data.components.length" class="component-strip panel">
        <div class="component-title"><span>组件巡检状态</span><small>基于最近一次完整巡检</small></div>
        <div v-for="item in data.components" :key="item.name" class="component-item">
          <span class="component-dot" :class="item.status"></span>
          <div><strong>{{ item.name }}</strong><small>{{ item.scope }} · {{ item.active_alerts }} 项异常</small></div>
          <StatusBadge :status="item.status" />
        </div>
      </section>
    </template>
  </div>
</template>

<style scoped>
.hero { padding: 25px 28px; display: flex; justify-content: space-between; align-items: center; gap: 28px; background: linear-gradient(110deg, #fff, #f8fbff); border-left: 4px solid var(--green); margin-bottom: 16px; }
.hero-warning { border-left-color: var(--amber); }
.hero-critical { border-left-color: var(--red); }
.hero-label { display: flex; align-items: center; gap: 8px; color: #53617a; font-size: 11px; font-weight: 650; }
.radar { width: 8px; height: 8px; border-radius: 50%; background: var(--green); box-shadow: 0 0 0 5px rgba(23,166,115,.1); }
.hero-warning .radar { background: var(--amber); box-shadow: 0 0 0 5px rgba(232,154,36,.1); }
.hero-critical .radar { background: var(--red); box-shadow: 0 0 0 5px rgba(223,71,89,.1); }
.hero h2 { margin: 10px 0 7px; font-size: 22px; letter-spacing: -.4px; }
.hero p { margin: 0; color: var(--muted); font-size: 12px; line-height: 1.65; }
.hero-meta { display: flex; gap: 22px; margin-top: 16px; color: #69768d; font-size: 10px; }
.hero-meta span { display: flex; align-items: center; gap: 6px; }
.hero-meta i { width: 5px; height: 5px; border-radius: 50%; background: #22b57e; }
.risk-gauge-wrap { flex: 0 0 130px; text-align: center; }
.risk-gauge { width: 98px; height: 98px; border-radius: 50%; padding: 8px; margin: 0 auto; }
.risk-gauge > div { width: 100%; height: 100%; border-radius: 50%; background: white; display: grid; place-content: center; box-shadow: inset 0 0 0 1px #eef1f6; }
.risk-gauge strong { font-size: 27px; line-height: 1; }
.risk-gauge small { font-size: 8px; color: var(--muted); margin-top: 4px; }
.risk-gauge-wrap > p { margin: 7px 0 0; color: var(--muted); font-size: 9px; }
.kpis { display: grid; grid-template-columns: repeat(4, 1fr); gap: 14px; margin-bottom: 16px; }
.main-grid { display: grid; grid-template-columns: 1.45fr 1fr; gap: 16px; margin-bottom: 16px; }
.panel-head p { margin: 4px 0 0; }
.legend { display: flex; gap: 14px; font-size: 9px; color: var(--muted); }
.legend span::before { content: ""; display: inline-block; width: 6px; height: 6px; border-radius: 2px; margin-right: 5px; }
.legend .ok::before { background: #2bb88a; }.legend .warn::before { background: #e9a334; }.legend .bad::before { background: #df5364; }
.chart-body { height: 220px; padding: 24px 22px 16px; display: flex; gap: 12px; }
.y-labels { height: 160px; display: flex; flex-direction: column; justify-content: space-between; color: #a0aaba; font-size: 9px; }
.bars { flex: 1; display: flex; align-items: flex-end; gap: clamp(8px, 2vw, 24px); padding-bottom: 21px; border-bottom: 1px solid var(--line); }
.bar-column { flex: 1; min-width: 0; display: flex; flex-direction: column; align-items: center; height: 100%; }
.bar-track { flex: 1; width: min(32px, 65%); display: flex; align-items: flex-end; }
.bar { width: 100%; min-height: 3px; border-radius: 5px 5px 2px 2px; display: flex; flex-direction: column-reverse; overflow: hidden; transition: height .5s; }
.bar span { display: block; width: 100%; min-height: 1px; }
.b-success { background: linear-gradient(#35c999, #1eaa7a); }.b-warning { background: #edab3e; }.b-critical { background: #e85668; }.b-failed { background: #7a8499; }
.bar-column small { color: #8e98aa; font-size: 9px; margin-top: 8px; }
.integration-list { padding: 9px 18px 14px; }
.integration-row { display: flex; align-items: center; gap: 11px; padding: 14px 0; border-bottom: 1px solid #edf0f5; }
.integration-row:last-child { border-bottom: 0; }
.source-icon { width: 35px; height: 35px; border-radius: 9px; display: grid; place-items: center; font-size: 9px; font-weight: 800; color: #4370cc; background: #edf3ff; }
.source-alertmanager { color: #d27f1a; background: #fff5e6; }
.source-elasticsearch { color: #2a9d85; background: #e8f8f3; }
.source-copy { flex: 1; min-width: 0; }
.source-copy strong { display: block; font-size: 12px; }
.source-copy small { display: block; color: var(--muted); font-size: 9px; margin-top: 4px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.source-latency { color: #929db0; font-size: 9px; }
.lower-grid { display: grid; grid-template-columns: 1.6fr .85fr; gap: 16px; margin-bottom: 16px; }
.clickable { cursor: pointer; }
.risk-num { font-family: "Cascadia Code", monospace; font-weight: 700; }.risk-num.mid { color: var(--amber); }.risk-num.high { color: var(--red); }
.issue-list { padding: 7px 18px 12px; }
.issue-row { display: flex; gap: 11px; align-items: center; border-bottom: 1px solid #edf0f5; padding: 13px 0; cursor: pointer; }
.issue-row:last-child { border-bottom: 0; }
.severity-bar { width: 3px; height: 33px; border-radius: 3px; background: var(--amber); }
.severity-bar.critical { background: var(--red); }.severity-bar.info { background: #8794ab; }
.issue-row > div { flex: 1; min-width: 0; }
.issue-row strong { display: block; font-size: 11px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.issue-row small { display: block; color: var(--muted); font-size: 9px; margin-top: 4px; }
.arrow { color: #aeb7c7; font-size: 20px; }
.component-strip { display: flex; align-items: stretch; gap: 0; padding: 17px 20px; overflow-x: auto; }
.component-title { min-width: 155px; border-right: 1px solid var(--line); padding-right: 20px; display: grid; align-content: center; }
.component-title span { font-size: 12px; font-weight: 700; }.component-title small { margin-top: 5px; color: var(--muted); font-size: 9px; }
.component-item { display: flex; align-items: center; gap: 9px; padding: 0 22px; border-right: 1px solid var(--line); min-width: 190px; }
.component-item:last-child { border-right: 0; }
.component-dot { width: 8px; height: 8px; border-radius: 50%; background: var(--green); }.component-dot.warning { background: var(--amber); }.component-dot.critical { background: var(--red); }.component-dot.unknown { background: #8e99aa; }
.component-item > div { flex: 1; }.component-item strong { display: block; font-size: 11px; }.component-item small { display: block; font-size: 8px; color: var(--muted); margin-top: 3px; }
@media (max-width: 1180px) { .main-grid, .lower-grid { grid-template-columns: 1fr; } .kpis { grid-template-columns: repeat(2, 1fr); } }
@media (max-width: 650px) {
  .kpis { grid-template-columns: 1fr; }
  .hero { flex-direction: column; align-items: flex-start; }
  .risk-gauge-wrap { align-self: center; }
  .hero-meta { flex-direction: column; gap: 8px; }
  .legend { display: none; }
}
</style>
