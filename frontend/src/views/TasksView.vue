<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { api, errorMessage } from '../api/client'
import type { InspectionTask, InspectionTemplate, Page } from '../types'
import { formatDate } from '../utils/format'
import { useAuthStore } from '../stores/auth'
import BaseModal from '../components/BaseModal.vue'
import StatusBadge from '../components/StatusBadge.vue'

const router = useRouter()
const auth = useAuthStore()
const tasks = ref<InspectionTask[]>([])
const templates = ref<InspectionTemplate[]>([])
const loading = ref(true)
const saving = ref(false)
const runningId = ref<number | null>(null)
const error = ref('')
const toast = ref('')
const modalOpen = ref(false)
const editingId = ref<number | null>(null)
const form = reactive({
  name: '',
  description: '',
  template_id: 0,
  schedule_enabled: true,
  cron_expression: '0 */6 * * *',
  timezone: 'Asia/Shanghai',
  enabled: true,
})

const modalTitle = computed(() => (editingId.value ? '编辑巡检任务' : '新建巡检任务'))

function showToast(message: string) {
  toast.value = message
  window.setTimeout(() => (toast.value = ''), 2600)
}

async function load() {
  loading.value = true
  error.value = ''
  try {
    const [taskResponse, templateResponse] = await Promise.all([
      api.get<Page<InspectionTask>>('/tasks', { params: { page_size: 100 } }),
      api.get<Page<InspectionTemplate>>('/templates', { params: { page_size: 100, enabled: true } }),
    ])
    tasks.value = taskResponse.data.items
    templates.value = templateResponse.data.items
  } catch (reason) {
    error.value = errorMessage(reason)
  } finally {
    loading.value = false
  }
}

function resetForm() {
  form.name = ''
  form.description = ''
  form.template_id = templates.value[0]?.id || 0
  form.schedule_enabled = true
  form.cron_expression = '0 */6 * * *'
  form.timezone = 'Asia/Shanghai'
  form.enabled = true
}

function openCreate() {
  editingId.value = null
  resetForm()
  modalOpen.value = true
}

function openEdit(task: InspectionTask) {
  editingId.value = task.id
  form.name = task.name
  form.description = task.description || ''
  form.template_id = task.template_id
  form.schedule_enabled = task.schedule_enabled
  form.cron_expression = task.cron_expression || '0 */6 * * *'
  form.timezone = task.timezone
  form.enabled = task.enabled
  modalOpen.value = true
}

async function save() {
  saving.value = true
  error.value = ''
  try {
    const payload = { ...form, description: form.description || null, cron_expression: form.cron_expression || null }
    if (editingId.value) {
      await api.patch(`/tasks/${editingId.value}`, payload)
      showToast('巡检任务已更新')
    } else {
      await api.post('/tasks', payload)
      showToast('巡检任务已创建')
    }
    modalOpen.value = false
    await load()
  } catch (reason) {
    error.value = errorMessage(reason)
  } finally {
    saving.value = false
  }
}

async function runNow(task: InspectionTask) {
  runningId.value = task.id
  try {
    const response = await api.post(`/tasks/${task.id}/run`)
    await router.push(`/runs/${response.data.id}`)
  } catch (reason) {
    showToast(errorMessage(reason))
  } finally {
    runningId.value = null
  }
}

onMounted(load)
</script>

<template>
  <div>
    <div class="page-head">
      <div><h1>巡检任务</h1><p>配置巡检周期并主动发起检查，任务与模板分离便于统一复用。</p></div>
      <button v-if="auth.canOperate" class="btn btn-primary" @click="openCreate">＋ 新建任务</button>
    </div>

    <div v-if="loading" class="panel loading"><div class="spinner"></div>正在加载巡检任务…</div>
    <div v-else-if="error && !modalOpen" class="panel empty"><div class="empty-mark">!</div>{{ error }}</div>
    <div v-else class="task-grid">
      <article v-for="task in tasks" :key="task.id" class="task-card panel">
        <div class="task-head">
          <div class="task-icon" :class="{ paused: !task.enabled || !task.schedule_enabled }">◷</div>
          <div class="task-title">
            <h2>{{ task.name }}</h2>
            <p>{{ task.description || '暂无任务说明' }}</p>
          </div>
          <StatusBadge :status="task.enabled ? (task.schedule_enabled ? 'healthy' : 'info') : 'ignored'" />
        </div>
        <div class="task-meta">
          <div><span>巡检模板</span><strong>{{ task.template.name }}</strong></div>
          <div><span>执行计划</span><strong class="mono">{{ task.schedule_enabled ? task.cron_expression : '仅手动触发' }}</strong></div>
          <div><span>下次执行</span><strong>{{ task.schedule_enabled ? formatDate(task.next_run_at) : '—' }}</strong></div>
          <div><span>最近执行</span><strong>{{ formatDate(task.last_run_at) }}</strong></div>
        </div>
        <div class="task-foot">
          <span class="timezone">{{ task.timezone }}</span>
          <div class="actions">
            <button v-if="auth.canOperate" class="btn btn-secondary btn-sm" @click="openEdit(task)">编辑</button>
            <button v-if="auth.canOperate" class="btn btn-primary btn-sm" :disabled="runningId === task.id || !task.enabled" @click="runNow(task)">
              {{ runningId === task.id ? '正在发起…' : '立即巡检' }}
            </button>
          </div>
        </div>
      </article>
      <button v-if="auth.canOperate" class="new-card" @click="openCreate">
        <span>＋</span>
        <strong>创建新的巡检计划</strong>
        <small>关联模板并配置 Cron 周期</small>
      </button>
      <div v-if="!tasks.length" class="panel empty full"><div class="empty-mark">任</div>还没有巡检任务</div>
    </div>

    <BaseModal v-model="modalOpen" :title="modalTitle" subtitle="任务可仅手动触发，也可配置 Cron 周期自动执行。">
      <div v-if="error" class="form-error">{{ error }}</div>
      <div class="field"><label>任务名称</label><input v-model.trim="form.name" placeholder="例如：核心平台每 6 小时巡检" required /></div>
      <div class="field"><label>任务说明</label><textarea v-model="form.description" placeholder="说明巡检范围和适用场景" /></div>
      <div class="field">
        <label>巡检模板</label>
        <select v-model.number="form.template_id">
          <option v-for="template in templates" :key="template.id" :value="template.id">{{ template.name }}（{{ template.rules.length }} 条规则）</option>
        </select>
      </div>
      <label class="switch-row">
        <div><strong>启用定时执行</strong><small>关闭后仍可通过“立即巡检”手动执行</small></div>
        <input v-model="form.schedule_enabled" type="checkbox" />
      </label>
      <template v-if="form.schedule_enabled">
        <div class="field-row">
          <div class="field"><label>Cron 表达式</label><input v-model.trim="form.cron_expression" class="mono" placeholder="0 */6 * * *" /></div>
          <div class="field"><label>时区</label><select v-model="form.timezone"><option value="Asia/Shanghai">Asia/Shanghai</option><option value="UTC">UTC</option></select></div>
        </div>
        <p class="hint">格式：分 时 日 月 周。示例：<span class="mono">0 */6 * * *</span> 表示每 6 小时执行一次。</p>
      </template>
      <label class="switch-row compact">
        <div><strong>任务启用</strong><small>停用后不会产生新的巡检记录</small></div>
        <input v-model="form.enabled" type="checkbox" />
      </label>
      <template #footer>
        <button class="btn btn-secondary" @click="modalOpen = false">取消</button>
        <button class="btn btn-primary" :disabled="saving || !form.name || !form.template_id" @click="save">{{ saving ? '保存中…' : '保存任务' }}</button>
      </template>
    </BaseModal>
    <Transition name="toast"><div v-if="toast" class="toast">{{ toast }}</div></Transition>
  </div>
</template>

<style scoped>
.task-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 15px; }
.task-card { padding: 20px; display: flex; flex-direction: column; }
.task-head { display: flex; align-items: flex-start; gap: 12px; }
.task-icon { flex: 0 0 39px; height: 39px; border-radius: 11px; background: #edf3ff; color: #2c67d9; display: grid; place-items: center; font-size: 20px; }
.task-icon.paused { background: #f0f3f8; color: #8290a6; }
.task-title { flex: 1; min-width: 0; }
.task-title h2 { margin: 1px 0 5px; font-size: 14px; }
.task-title p { margin: 0; color: var(--muted); font-size: 12px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.task-meta { display: grid; grid-template-columns: 1fr 1fr; gap: 15px 20px; margin: 20px 0; padding: 16px; background: #f8fafd; border-radius: 10px; }
.task-meta span { display: block; color: #8c97aa; font-size: 12px; margin-bottom: 4px; }
.task-meta strong { display: block; font-size: 12px; color: #3f4d66; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.task-foot { display: flex; justify-content: space-between; align-items: center; margin-top: auto; padding-top: 13px; border-top: 1px solid var(--line); }
.timezone { color: var(--muted); font-size: 12px; }
.new-card { border: 1px dashed #cbd5e5; border-radius: var(--radius); background: rgba(255,255,255,.45); min-height: 230px; display: grid; place-content: center; justify-items: center; gap: 7px; color: #64748b; }
.new-card span { width: 38px; height: 38px; border-radius: 12px; background: #eaf0fa; color: #4872b7; display: grid; place-items: center; font-size: 20px; }
.new-card strong { font-size: 12px; }.new-card small { color: #96a0b2; font-size: 12px; }
.new-card:hover { border-color: #8facdc; background: #f9fbff; }
.full { grid-column: 1 / -1; }
.form-error { background: #fdecef; color: #b82f42; padding: 10px 12px; border-radius: 8px; font-size: 12px; margin-bottom: 15px; }
.switch-row { display: flex; justify-content: space-between; align-items: center; background: #f7f9fc; border: 1px solid var(--line); border-radius: 10px; padding: 12px 14px; margin: 5px 0 18px; }
.switch-row.compact { margin: 12px 0 0; }
.switch-row strong { display: block; font-size: 12px; }.switch-row small { display: block; color: var(--muted); font-size: 12px; margin-top: 3px; }
.switch-row input { width: 34px; height: 19px; accent-color: var(--blue-600); }
.toast { position: fixed; top: 22px; right: 22px; background: #17223c; color: white; border-radius: 10px; padding: 12px 16px; z-index: 1000; font-size: 12px; box-shadow: var(--shadow); }
@media (max-width: 900px) { .task-grid { grid-template-columns: 1fr; } }
</style>

