<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { api, errorMessage } from '../api/client'
import type { InspectionRun, InspectionTask, InspectionTemplate, Page } from '../types'
import { formatDate } from '../utils/format'
import { useAuthStore } from '../stores/auth'
import BaseModal from '../components/BaseModal.vue'
import StatusBadge from '../components/StatusBadge.vue'

const router = useRouter()
const auth = useAuthStore()
const loading = ref(true)
const error = ref('')
const runs = ref<InspectionRun[]>([])
const total = ref(0)
const page = ref(1)
const templates = ref<InspectionTemplate[]>([])
const tasks = ref<InspectionTask[]>([])
const filters = reactive({ status: '', keyword: '' })
const modalOpen = ref(false)
const creating = ref(false)
const triggerMode = ref<'template' | 'task'>('template')
const selectedTemplate = ref(0)
const selectedTask = ref(0)

async function load() {
  loading.value = true
  error.value = ''
  try {
    const params: Record<string, unknown> = { page: page.value, page_size: 20 }
    if (filters.status) params.status = filters.status
    const response = await api.get<Page<InspectionRun>>('/runs', { params })
    runs.value = response.data.items
    total.value = response.data.total
  } catch (reason) {
    error.value = errorMessage(reason)
  } finally {
    loading.value = false
  }
}

async function loadOptions() {
  const [templateResponse, taskResponse] = await Promise.all([
    api.get<Page<InspectionTemplate>>('/templates', { params: { page_size: 100, enabled: true } }),
    api.get<Page<InspectionTask>>('/tasks', { params: { page_size: 100, enabled: true } }),
  ])
  templates.value = templateResponse.data.items
  tasks.value = taskResponse.data.items
  selectedTemplate.value = templates.value[0]?.id || 0
  selectedTask.value = tasks.value[0]?.id || 0
}

async function openCreate() {
  modalOpen.value = true
  error.value = ''
  try { await loadOptions() } catch (reason) { error.value = errorMessage(reason) }
}

async function createRun() {
  creating.value = true
  error.value = ''
  try {
    let response
    if (triggerMode.value === 'task') {
      response = await api.post(`/tasks/${selectedTask.value}/run`)
    } else {
      response = await api.post('/runs', { template_id: selectedTemplate.value })
    }
    modalOpen.value = false
    await router.push(`/runs/${response.data.id}`)
  } catch (reason) {
    error.value = errorMessage(reason)
  } finally {
    creating.value = false
  }
}

function search() {
  page.value = 1
  load()
}

function changePage(next: number) {
  page.value = next
  load()
}

onMounted(load)
</script>

<template>
  <div>
    <div class="page-head">
      <div><h1>巡检记录</h1><p>每次巡检均形成不可变执行记录，可追溯规则结果、风险与处置状态。</p></div>
      <button v-if="auth.canOperate" class="btn btn-primary" @click="openCreate">发起巡检</button>
    </div>
    <div class="toolbar">
      <div class="filters">
        <select v-model="filters.status" @change="search">
          <option value="">全部状态</option>
          <option value="pending">排队中</option><option value="running">执行中</option><option value="success">通过</option>
          <option value="warning">风险</option><option value="critical">严重</option><option value="partial">部分完成</option><option value="failed">失败</option>
        </select>
        <button class="btn btn-secondary btn-sm" @click="load">刷新</button>
      </div>
      <span class="subtle">共 {{ total }} 次巡检</span>
    </div>
    <div class="panel">
      <div v-if="loading" class="loading"><div class="spinner"></div>正在加载执行历史…</div>
      <div v-else-if="error" class="empty"><div class="empty-mark">!</div>{{ error }}</div>
      <div v-else class="table-wrap">
        <table class="data-table">
          <thead><tr><th>巡检编号</th><th>模板 / 任务</th><th>触发方式</th><th>规则统计</th><th>风险评分</th><th>状态</th><th>发起时间</th></tr></thead>
          <tbody>
            <tr v-for="run in runs" :key="run.id" class="clickable" @click="router.push(`/runs/${run.id}`)">
              <td><span class="mono">{{ run.run_no }}</span><div class="subtle">{{ run.task_id ? `任务 #${run.task_id}` : '临时巡检' }}</div></td>
              <td><strong>{{ run.template.name }}</strong><div class="subtle">{{ run.summary || '等待执行' }}</div></td>
              <td>{{ { manual: '手动发起', scheduled: '定时调度', retry: '失败重试' }[run.trigger_type] }}</td>
              <td><span class="rule-count"><b class="ok">{{ run.passed_rules }}</b>通过 / <b class="bad">{{ run.critical_rules + run.warning_rules }}</b>异常</span></td>
              <td><div class="score"><span :class="{ high: run.risk_score >= 60, mid: run.risk_score >= 25 }">{{ run.risk_score }}</span><div><i :style="{ width: `${run.risk_score}%` }"></i></div></div></td>
              <td><StatusBadge :status="run.status" /></td>
              <td class="subtle">{{ formatDate(run.created_at) }}</td>
            </tr>
            <tr v-if="!runs.length"><td colspan="7" class="empty"><div class="empty-mark">记</div>暂无符合条件的巡检记录</td></tr>
          </tbody>
        </table>
      </div>
      <div v-if="total > 20" class="pagination">
        <button class="btn btn-secondary btn-sm" :disabled="page === 1" @click="changePage(page - 1)">上一页</button>
        <span>第 {{ page }} 页</span>
        <button class="btn btn-secondary btn-sm" :disabled="page * 20 >= total" @click="changePage(page + 1)">下一页</button>
      </div>
    </div>

    <BaseModal v-model="modalOpen" title="发起主动巡检" subtitle="选择模板临时执行，或直接触发已配置的巡检任务。">
      <div v-if="error" class="form-error">{{ error }}</div>
      <div class="mode-tabs">
        <button :class="{ active: triggerMode === 'template' }" @click="triggerMode = 'template'"><strong>按模板发起</strong><small>不关联定时任务</small></button>
        <button :class="{ active: triggerMode === 'task' }" @click="triggerMode = 'task'"><strong>按任务发起</strong><small>使用任务关联模板</small></button>
      </div>
      <div v-if="triggerMode === 'template'" class="field">
        <label>选择巡检模板</label>
        <select v-model.number="selectedTemplate">
          <option v-for="template in templates" :key="template.id" :value="template.id">{{ template.name }}（{{ template.rules.length }} 条规则）</option>
        </select>
      </div>
      <div v-else class="field">
        <label>选择巡检任务</label>
        <select v-model.number="selectedTask">
          <option v-for="task in tasks" :key="task.id" :value="task.id">{{ task.name }}</option>
        </select>
      </div>
      <div class="notice">巡检进入队列后将由独立执行器运行；页面会自动刷新执行状态。</div>
      <template #footer>
        <button class="btn btn-secondary" @click="modalOpen = false">取消</button>
        <button class="btn btn-primary" :disabled="creating || (triggerMode === 'template' ? !selectedTemplate : !selectedTask)" @click="createRun">{{ creating ? '正在发起…' : '确认发起' }}</button>
      </template>
    </BaseModal>
  </div>
</template>

<style scoped>
.clickable { cursor: pointer; }
.rule-count { font-size: 12px; color: #758097; }.rule-count b { font-size: 12px; }.rule-count .ok { color: var(--green); }.rule-count .bad { color: var(--red); }
.score { display: flex; align-items: center; gap: 8px; }
.score > span { font-family: "Cascadia Code", monospace; font-weight: 700; width: 22px; }.score .mid { color: var(--amber); }.score .high { color: var(--red); }
.score > div { width: 48px; height: 4px; border-radius: 3px; background: #edf1f7; overflow: hidden; }.score i { display: block; height: 100%; background: linear-gradient(90deg,#25b382,#e4a435,#df4759); border-radius: inherit; }
.form-error { background: #fdecef; color: #b82f42; padding: 10px 12px; border-radius: 8px; font-size: 12px; margin-bottom: 15px; }
.mode-tabs { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; margin-bottom: 18px; }
.mode-tabs button { border: 1px solid var(--line); border-radius: 10px; background: #fbfcfe; padding: 13px; text-align: left; color: #647188; }
.mode-tabs strong { display: block; font-size: 12px; }.mode-tabs small { display: block; font-size: 12px; margin-top: 4px; color: #98a2b4; }
.mode-tabs button.active { border-color: #76a0ec; background: #f0f5ff; color: #275fc4; box-shadow: 0 0 0 2px rgba(59,130,246,.08); }
.notice { background: #f1f6ff; border-radius: 9px; padding: 11px 13px; color: #5d7192; font-size: 12px; line-height: 1.6; }
</style>

