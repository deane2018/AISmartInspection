<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { api, errorMessage } from '../api/client'
import type { Dashboard } from '../types'
import { formatDate, severityLabel } from '../utils/format'
import StatusBadge from '../components/StatusBadge.vue'

const router = useRouter()
const data = ref<Dashboard | null>(null)
const loading = ref(true)
const error = ref('')
let timer: number | undefined

const severityRank: Record<string, number> = { critical: 0, warning: 1, info: 2 }
const componentRank: Record<string, number> = {
  critical: 0,
  warning: 1,
  unknown: 2,
  healthy: 3,
}

const prioritizedIssues = computed(() =>
  [...(data.value?.top_issues || [])].sort(
    (left, right) =>
      (severityRank[left.severity] ?? 9) - (severityRank[right.severity] ?? 9) ||
      new Date(right.last_seen_at).getTime() - new Date(left.last_seen_at).getTime(),
  ),
)
const prioritizedComponents = computed(() =>
  [...(data.value?.components || [])].sort(
    (left, right) =>
      (componentRank[left.status] ?? 9) - (componentRank[right.status] ?? 9) ||
      right.active_alerts - left.active_alerts ||
      right.critical_rule_count - left.critical_rule_count,
  ),
)
const integrationCoverage = computed(() => {
  const enabled = (data.value?.integration_status || []).filter((item) => item.enabled)
  return {
    passed: enabled.filter((item) => item.configured && item.reachable).length,
    total: enabled.length,
  }
})
const sourceSummary = computed(() => {
  const { passed, total } = integrationCoverage.value
  if (total === 0) {
    return { text: '观测数据源已全部停用', tone: 'neutral' as const }
  }
  if (passed === total) {
    return { text: `观测数据源正常（${passed}/${total}）`, tone: 'healthy' as const }
  }
  return {
    text: `观测数据源异常（${passed}/${total} 通过）`,
    tone: 'critical' as const,
  }
})
const attentionSignals = computed(() => {
  const dashboard = data.value
  if (!dashboard) return []
  const signals: Array<{
    text: string
    tone: 'critical' | 'warning' | 'neutral' | 'healthy'
  }> = [sourceSummary.value]
  if (dashboard.critical_issues > 0) {
    signals.push({ text: `${dashboard.critical_issues} 个严重问题`, tone: 'critical' })
  }
  if (dashboard.failed_runs_24h > 0) {
    signals.push({ text: `24 小时 ${dashboard.failed_runs_24h} 次巡检失败`, tone: 'warning' })
  }
  const warningCount = dashboard.active_issues - dashboard.critical_issues
  if (warningCount > 0) {
    signals.push({ text: `${warningCount} 个一般风险待处理`, tone: 'warning' })
  }
  return signals
})
const attentionTitle = computed(() => {
  const dashboard = data.value
  if (!dashboard) return ''
  if (dashboard.critical_issues > 0) {
    return `${dashboard.critical_issues} 个严重问题需要立即处理`
  }
  if (dashboard.failed_runs_24h > 0) {
    return `${dashboard.failed_runs_24h} 次巡检执行失败，需要检查数据源`
  }
  if (integrationCoverage.value.total === 0) {
    return '观测数据源已全部停用'
  }
  if (integrationCoverage.value.passed < integrationCoverage.value.total) {
    return `观测数据源存在异常，${integrationCoverage.value.passed}/${integrationCoverage.value.total} 通过`
  }
  if (dashboard.active_issues > 0) {
    return `${dashboard.active_issues} 个风险问题等待处理`
  }
  return '当前系统运行稳定，没有发现待处理问题'
})
const attentionDescription = computed(() => {
  const dashboard = data.value
  if (!dashboard) return ''
  if (dashboard.critical_issues > 0) {
    return '请先处理严重问题，再检查巡检失败项和观测接入缺口。'
  }
  if (dashboard.active_issues > 0) {
    return '问题已按严重程度和最近发现时间排序，可以直接进入风险中心跟进。'
  }
  if (integrationCoverage.value.total === 0) {
    return '所有观测数据源均已停用，当前无法持续获取外部观测数据。'
  }
  if (
    dashboard.failed_runs_24h > 0 ||
    integrationCoverage.value.passed < integrationCoverage.value.total
  ) {
    return '没有活跃业务风险，但巡检或观测接入存在缺口，可能产生检测盲区。'
  }
  return `最近同步于 ${formatDate(dashboard.generated_at, true)}，组件状态与巡检记录均保持正常。`
})
const riskLabel = computed(() => {
  const score = data.value?.risk_score || 0
  return score >= 60 ? '高风险' : score >= 25 ? '需要关注' : '低风险'
})
const riskColor = computed(() => {
  const score = data.value?.risk_score || 0
  return score >= 60 ? '#df4759' : score >= 25 ? '#e89a24' : '#17a673'
})
const riskStyle = computed(() => ({
  background: `conic-gradient(${riskColor.value} ${data.value?.risk_score || 0}%, #edf1f7 0)`,
}))
const maxTrend = computed(() =>
  Math.max(
    1,
    ...(data.value?.run_trend.map(
      (item) => item.success + item.warning + item.critical + item.failed,
    ) || [1]),
  ),
)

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
        <p>先看需要处理的问题，再看组件状态、巡检趋势和执行历史。</p>
      </div>
      <button class="btn btn-secondary" @click="load()">刷新数据</button>
    </div>

    <div v-if="loading" class="panel loading">
      <div class="spinner"></div>
      正在聚合系统问题与巡检状态…
    </div>
    <div v-else-if="error" class="panel empty">
      <div class="empty-mark">!</div>
      {{ error }}
    </div>

    <template v-else-if="data">
      <section class="command-bar panel" :class="`command-${data.overall_status}`">
        <div class="command-copy">
          <div class="command-kicker">
            <span class="radar"></span>
            当前系统状态
          </div>
          <h2>{{ attentionTitle }}</h2>
          <p>{{ attentionDescription }}</p>
          <div v-if="attentionSignals.length" class="signal-list">
            <span v-for="signal in attentionSignals" :key="signal.text" :class="signal.tone">
              <i></i>{{ signal.text }}
            </span>
          </div>
        </div>
        <div class="risk-summary">
          <span>综合风险评分</span>
          <div class="risk-gauge" :style="riskStyle">
            <div><strong>{{ data.risk_score }}</strong><small>/ 100</small></div>
          </div>
          <b>{{ riskLabel }}</b>
        </div>
      </section>

      <section class="focus-metrics">
        <article :class="{ danger: data.critical_issues > 0 }">
          <div><span>严重问题</span><small>立即处理</small></div>
          <strong>{{ data.critical_issues }}</strong>
        </article>
        <article :class="{ warning: data.active_issues > data.critical_issues }">
          <div><span>待处置问题</span><small>包含处理中</small></div>
          <strong>{{ data.active_issues }}</strong>
        </article>
        <article :class="{ danger: data.failed_runs_24h > 0 }">
          <div><span>24h 巡检失败</span><small>检测链路异常</small></div>
          <strong>{{ data.failed_runs_24h }}</strong>
        </article>
        <article
          :class="{
            warning: integrationCoverage.passed < integrationCoverage.total,
            danger: integrationCoverage.total === 0,
          }"
        >
          <div><span>数据源通过</span><small>已启用源 · 最近测试快照</small></div>
          <strong>{{ integrationCoverage.passed }}<em>/{{ integrationCoverage.total }}</em></strong>
        </article>
      </section>

      <section class="problem-grid">
        <div class="panel issue-focus">
          <div class="panel-head">
            <div>
              <h2>需要优先处理的问题</h2>
              <p class="subtle">按严重程度和最近发现时间排序</p>
            </div>
            <button class="btn btn-ghost btn-sm" @click="router.push('/issues')">
              风险中心 →
            </button>
          </div>
          <div v-if="prioritizedIssues.length" class="priority-list">
            <button
              v-for="issue in prioritizedIssues"
              :key="issue.id"
              class="priority-row"
              :class="issue.severity"
              @click="router.push('/issues')"
            >
              <span class="priority-severity">
                {{ severityLabel(issue.severity) }}
              </span>
              <div class="priority-copy">
                <div>
                  <strong>{{ issue.title }}</strong>
                  <StatusBadge :status="issue.status" />
                </div>
                <p>{{ issue.description }}</p>
                <small>
                  出现 {{ issue.occurrence_count }} 次 · 最近发现
                  {{ formatDate(issue.last_seen_at) }}
                </small>
              </div>
              <span class="priority-arrow">›</span>
            </button>
          </div>
          <div v-else class="clear-state">
            <span>✓</span>
            <strong>当前没有活跃问题</strong>
            <p>巡检发现的异常会按严重程度显示在这里。</p>
          </div>
        </div>

        <aside class="panel component-focus">
          <div class="panel-head">
            <div>
              <h2>组件巡检状态</h2>
              <p class="subtle">异常组件优先展示</p>
            </div>
          </div>
          <div v-if="prioritizedComponents.length" class="component-list">
            <article
              v-for="item in prioritizedComponents"
              :key="item.name"
              class="component-row"
              :class="item.status"
            >
              <span class="component-state"></span>
              <div class="component-name">
                <strong>{{ item.name }}</strong>
                <small>{{ item.scope }}</small>
              </div>
              <div class="component-count">
                <span>异常 {{ item.active_alerts }}</span>
                <b v-if="item.critical_rule_count">严重 {{ item.critical_rule_count }}</b>
              </div>
              <StatusBadge :status="item.status" />
            </article>
          </div>
          <div v-else class="clear-state compact">
            <span>组</span>
            <strong>暂无组件巡检结果</strong>
            <p>完成一次巡检后会自动生成。</p>
          </div>
        </aside>
      </section>

      <section class="history-grid">
        <div class="panel recent-panel">
          <div class="panel-head">
            <div>
              <h2>最近巡检</h2>
              <p class="subtle">今日 {{ data.today_runs }} 次 · {{ data.schedule_enabled }} 个定时计划运行中</p>
            </div>
            <button class="btn btn-ghost btn-sm" @click="router.push('/runs')">
              查看全部 →
            </button>
          </div>
          <div class="table-wrap">
            <table class="data-table">
              <thead>
                <tr>
                  <th>巡检编号</th>
                  <th>模板</th>
                  <th>触发</th>
                  <th>风险</th>
                  <th>状态</th>
                  <th>时间</th>
                </tr>
              </thead>
              <tbody>
                <tr
                  v-for="run in data.recent_runs"
                  :key="run.id"
                  class="clickable"
                  @click="router.push(`/runs/${run.id}`)"
                >
                  <td><span class="mono">{{ run.run_no }}</span></td>
                  <td>{{ run.template.name }}</td>
                  <td>{{ { manual: '手动', scheduled: '定时', retry: '重试' }[run.trigger_type] }}</td>
                  <td>
                    <span :class="['risk-num', run.risk_score >= 60 ? 'high' : run.risk_score >= 25 ? 'mid' : '']">
                      {{ run.risk_score }}
                    </span>
                  </td>
                  <td><StatusBadge :status="run.status" /></td>
                  <td class="subtle">{{ formatDate(run.created_at) }}</td>
                </tr>
                <tr v-if="!data.recent_runs.length">
                  <td colspan="6" class="empty">暂无巡检记录</td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>

        <div class="panel trend-panel">
          <div class="panel-head">
            <div>
              <h2>近 7 日巡检趋势</h2>
              <p class="subtle">每日结果分布</p>
            </div>
          </div>
          <div class="trend-chart">
            <div class="bars">
              <div v-for="item in data.run_trend" :key="item.date" class="bar-column">
                <div class="bar-track">
                  <div
                    class="bar"
                    :style="{
                      height: `${Math.max(4, (item.success + item.warning + item.critical + item.failed) / maxTrend * 100)}%`,
                    }"
                  >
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
      </section>
    </template>
  </div>
</template>

<style scoped>
.command-bar {
  position: relative;
  overflow: hidden;
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 28px;
  padding: 26px 28px;
  margin-bottom: 14px;
  border-left: 4px solid var(--green);
  background:
    radial-gradient(circle at 88% 10%, rgba(33, 172, 127, .08), transparent 28%),
    linear-gradient(120deg, #fff, #f8fbff);
}
.command-warning { border-left-color: var(--amber); background: radial-gradient(circle at 88% 10%, rgba(232, 154, 36, .1), transparent 28%), linear-gradient(120deg, #fff, #fffbf5); }
.command-critical { border-left-color: var(--red); background: radial-gradient(circle at 88% 10%, rgba(223, 71, 89, .11), transparent 29%), linear-gradient(120deg, #fff, #fff8f9); }
.command-copy { min-width: 0; }
.command-kicker { display: flex; align-items: center; gap: 8px; color: #66758d; font-size: 12px; font-weight: 700; letter-spacing: .03em; }
.radar { width: 8px; height: 8px; border-radius: 50%; background: var(--green); box-shadow: 0 0 0 5px rgba(23,166,115,.1); }
.command-warning .radar { background: var(--amber); box-shadow: 0 0 0 5px rgba(232,154,36,.11); }
.command-critical .radar { background: var(--red); box-shadow: 0 0 0 5px rgba(223,71,89,.11); }
.command-copy h2 { margin: 11px 0 7px; font-size: 23px; letter-spacing: -.45px; }
.command-copy > p { margin: 0; color: #68758c; font-size: 12px; line-height: 1.7; }
.signal-list { display: flex; flex-wrap: wrap; gap: 7px; margin-top: 15px; }
.signal-list span { display: inline-flex; align-items: center; gap: 6px; border-radius: 999px; padding: 5px 9px; background: #eef2f7; color: #647189; font-size: 12px; font-weight: 650; }
.signal-list i { width: 5px; height: 5px; border-radius: 50%; background: currentColor; }
.signal-list .critical { background: #fdebed; color: #be3447; }
.signal-list .warning { background: #fff3df; color: #ad6d0b; }
.signal-list .healthy { background: #e8f8f2; color: #16815f; }
.risk-summary { flex: 0 0 120px; text-align: center; }
.risk-summary > span { display: block; color: #8793a7; font-size: 12px; }
.risk-gauge { width: 82px; height: 82px; border-radius: 50%; padding: 7px; margin: 8px auto 5px; }
.risk-gauge > div { width: 100%; height: 100%; border-radius: 50%; background: white; display: grid; place-content: center; box-shadow: inset 0 0 0 1px #eef1f5; }
.risk-gauge strong { font-size: 24px; line-height: 1; }
.risk-gauge small { color: #98a2b4; font-size: 12px; }
.risk-summary b { font-size: 12px; color: #647188; }

.focus-metrics { display: grid; grid-template-columns: repeat(4, 1fr); gap: 11px; margin-bottom: 14px; }
.focus-metrics article { display: flex; align-items: center; justify-content: space-between; padding: 14px 16px; border: 1px solid #e5eaf2; border-radius: 12px; background: white; box-shadow: 0 7px 24px rgba(31,52,93,.045); }
.focus-metrics article.danger { border-color: #f2ced3; background: linear-gradient(135deg, #fff, #fff7f8); }
.focus-metrics article.warning { border-color: #f1dfc1; background: linear-gradient(135deg, #fff, #fffaf2); }
.focus-metrics span { display: block; color: #536078; font-size: 12px; font-weight: 700; }
.focus-metrics small { display: block; margin-top: 3px; color: #99a3b4; font-size: 12px; }
.focus-metrics strong { font-size: 25px; letter-spacing: -.5px; }
.focus-metrics em { font-size: 12px; color: #8b96a9; font-style: normal; }
.focus-metrics .danger strong { color: var(--red); }
.focus-metrics .warning strong { color: #c17e16; }

.problem-grid { display: grid; grid-template-columns: minmax(0, 1.35fr) minmax(360px, .85fr); gap: 14px; margin-bottom: 14px; align-items: stretch; }
.issue-focus, .component-focus { min-width: 0; display: flex; flex-direction: column; }
.panel-head p { margin: 4px 0 0; }
.priority-list { flex: 1; padding: 3px 18px 10px; }
.priority-row { width: 100%; border: 0; border-bottom: 1px solid #edf0f5; background: transparent; padding: 15px 2px; display: flex; align-items: center; gap: 12px; text-align: left; }
.priority-row:last-child { border-bottom: 0; }
.priority-row:hover { background: #fbfcff; }
.priority-severity { width: 37px; height: 37px; flex: 0 0 37px; border-radius: 10px; display: grid; place-items: center; background: #fff3df; color: #b6740e; font-size: 12px; font-weight: 800; }
.priority-row.critical .priority-severity { background: #fdebed; color: #c23749; }
.priority-row.info .priority-severity { background: #eef2f7; color: #6d7b92; }
.priority-copy { flex: 1; min-width: 0; }
.priority-copy > div { display: flex; align-items: center; gap: 8px; }
.priority-copy strong { font-size: 12px; }
.priority-copy p { margin: 5px 0; color: #6e7a90; font-size: 12px; line-height: 1.55; display: -webkit-box; -webkit-line-clamp: 1; -webkit-box-orient: vertical; overflow: hidden; }
.priority-copy small { color: #98a2b4; font-size: 12px; }
.priority-arrow { color: #a3adbd; font-size: 21px; }
.clear-state { flex: 1; min-height: 230px; display: flex; flex-direction: column; align-items: center; justify-content: center; text-align: center; color: var(--muted); }
.clear-state > span { width: 42px; height: 42px; border-radius: 13px; background: #e9f8f2; color: #16835f; display: grid; place-items: center; font-weight: 800; margin-bottom: 10px; }
.clear-state strong { font-size: 12px; color: #4c5b73; }
.clear-state p { margin: 5px 0 0; font-size: 12px; }
.clear-state.compact { min-height: 180px; }

.component-list { flex: 1; padding: 6px 17px 14px; }
.component-row { display: flex; align-items: center; gap: 10px; padding: 13px 1px; border-bottom: 1px solid #edf0f5; }
.component-row:last-child { border-bottom: 0; }
.component-state { width: 8px; height: 8px; flex: 0 0 8px; border-radius: 50%; background: #20b17f; box-shadow: 0 0 0 4px rgba(32,177,127,.1); }
.component-row.warning .component-state { background: var(--amber); box-shadow: 0 0 0 4px rgba(232,154,36,.1); }
.component-row.critical .component-state { background: var(--red); box-shadow: 0 0 0 4px rgba(223,71,89,.1); }
.component-row.unknown .component-state { background: #8e9aad; box-shadow: 0 0 0 4px rgba(142,154,173,.1); }
.component-name { flex: 1; min-width: 0; }
.component-name strong { display: block; font-size: 12px; }
.component-name small { display: block; margin-top: 3px; color: #959fb0; font-size: 12px; }
.component-count { text-align: right; }
.component-count span { display: block; color: #7b879b; font-size: 12px; }
.component-count b { display: block; margin-top: 3px; color: #c03a4b; font-size: 12px; }

.history-grid { display: grid; grid-template-columns: minmax(0, 1.5fr) minmax(300px, .7fr); gap: 14px; }
.clickable { cursor: pointer; }
.risk-num { font-family: "Cascadia Code", monospace; font-weight: 700; }
.risk-num.mid { color: var(--amber); }
.risk-num.high { color: var(--red); }
.trend-panel { min-width: 0; }
.trend-chart { height: 205px; padding: 22px 20px 14px; }
.bars { height: 100%; display: flex; align-items: flex-end; gap: clamp(7px, 2vw, 20px); padding-bottom: 22px; border-bottom: 1px solid var(--line); }
.bar-column { flex: 1; min-width: 0; height: 100%; display: flex; flex-direction: column; align-items: center; }
.bar-track { flex: 1; width: min(27px, 65%); display: flex; align-items: flex-end; }
.bar { width: 100%; min-height: 3px; border-radius: 5px 5px 2px 2px; display: flex; flex-direction: column-reverse; overflow: hidden; }
.bar span { display: block; width: 100%; min-height: 1px; }
.b-success { background: linear-gradient(#35c999, #1eaa7a); }
.b-warning { background: #edab3e; }
.b-critical { background: #e85668; }
.b-failed { background: #7a8499; }
.bar-column small { margin-top: 7px; color: #8e98aa; font-size: 12px; }

@media (max-width: 1050px) {
  .problem-grid, .history-grid { grid-template-columns: 1fr; }
  .focus-metrics { grid-template-columns: repeat(2, 1fr); }
}
@media (max-width: 650px) {
  .command-bar { align-items: flex-start; flex-direction: column; }
  .risk-summary { align-self: center; }
  .focus-metrics { grid-template-columns: 1fr; }
}
</style>
