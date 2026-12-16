<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { api, errorMessage } from '../api/client'
import type { AuditLog, Page, User, UserRole } from '../types'
import { formatFullDate } from '../utils/format'
import { useAuthStore } from '../stores/auth'
import BaseModal from '../components/BaseModal.vue'
import StatusBadge from '../components/StatusBadge.vue'

const auth = useAuthStore()
const tab = ref<'users' | 'audits'>('users')
const users = ref<User[]>([])
const audits = ref<AuditLog[]>([])
const loading = ref(true)
const error = ref('')
const toast = ref('')
const userModal = ref(false)
const saving = ref(false)
const form = reactive({ username: '', display_name: '', password: '', role: 'viewer' as UserRole, is_active: true })

function showToast(message: string) {
  toast.value = message
  window.setTimeout(() => (toast.value = ''), 2500)
}

async function load() {
  loading.value = true
  try {
    const [userResponse, auditResponse] = await Promise.all([
      api.get<Page<User>>('/users', { params: { page_size: 100 } }),
      api.get<Page<AuditLog>>('/audits', { params: { page_size: 100 } }),
    ])
    users.value = userResponse.data.items
    audits.value = auditResponse.data.items
    error.value = ''
  } catch (reason) {
    error.value = errorMessage(reason)
  } finally {
    loading.value = false
  }
}

function openUser() {
  Object.assign(form, { username: '', display_name: '', password: '', role: 'viewer', is_active: true })
  userModal.value = true
}

async function createUser() {
  saving.value = true
  try {
    await api.post('/users', form)
    userModal.value = false
    await load()
    showToast('用户已创建')
  } catch (reason) {
    error.value = errorMessage(reason)
  } finally {
    saving.value = false
  }
}

async function updateUser(user: User, patch: Record<string, unknown>) {
  try {
    await api.patch(`/users/${user.id}`, patch)
    await load()
    showToast('用户信息已更新')
  } catch (reason) {
    showToast(errorMessage(reason))
  }
}

function roleLabel(role: string) {
  return { admin: '管理员', operator: '运维工程师', viewer: '只读用户' }[role] || role
}

function actionLabel(action: string) {
  return {
    login: '登录', create: '创建', update: '更新', run: '执行巡检', retry: '重试', disable: '停用',
  }[action] || action
}

onMounted(load)
</script>

<template>
  <div>
    <div class="page-head">
      <div><h1>用户与审计</h1><p>管理平台访问权限，查看关键操作的安全审计记录。</p></div>
      <button v-if="tab === 'users'" class="btn btn-primary" @click="openUser">＋ 新建用户</button>
    </div>
    <div class="admin-tabs">
      <button :class="{ active: tab === 'users' }" @click="tab = 'users'">用户与权限 <span>{{ users.length }}</span></button>
      <button :class="{ active: tab === 'audits' }" @click="tab = 'audits'">操作审计 <span>{{ audits.length }}</span></button>
    </div>
    <div v-if="loading" class="panel loading"><div class="spinner"></div>正在加载管理数据…</div>
    <div v-else-if="error" class="panel empty"><div class="empty-mark">!</div>{{ error }}</div>
    <div v-else-if="tab === 'users'" class="panel">
      <div class="table-wrap">
        <table class="data-table">
          <thead><tr><th>用户</th><th>角色</th><th>状态</th><th>最近登录</th><th>创建时间</th><th>操作</th></tr></thead>
          <tbody>
            <tr v-for="user in users" :key="user.id">
              <td><div class="user-cell"><span class="user-avatar">{{ user.display_name.slice(0, 1) }}</span><div><strong>{{ user.display_name }}</strong><small>@{{ user.username }}</small></div></div></td>
              <td>
                <select :value="user.role" :disabled="user.id === auth.user?.id" class="inline-select" @change="updateUser(user, { role: ($event.target as HTMLSelectElement).value })">
                  <option value="admin">管理员</option><option value="operator">运维工程师</option><option value="viewer">只读用户</option>
                </select>
              </td>
              <td><StatusBadge :status="user.is_active ? 'healthy' : 'ignored'" /></td>
              <td class="subtle">{{ formatFullDate(user.last_login_at) }}</td>
              <td class="subtle">{{ formatFullDate(user.created_at) }}</td>
              <td><button class="btn btn-ghost btn-sm" :disabled="user.id === auth.user?.id" @click="updateUser(user, { is_active: !user.is_active })">{{ user.is_active ? '停用' : '启用' }}</button></td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>
    <div v-else class="panel audit-panel">
      <div v-for="log in audits" :key="log.id" class="audit-row">
        <span class="audit-dot"></span>
        <div class="audit-main">
          <div><strong>{{ log.username || 'system' }}</strong><span>{{ actionLabel(log.action) }} {{ log.resource_type }}{{ log.resource_id ? ` #${log.resource_id}` : '' }}</span></div>
          <small>{{ formatFullDate(log.created_at) }} · {{ log.ip_address || '内部任务' }} · request {{ log.request_id?.slice(0, 12) || '—' }}</small>
        </div>
        <span class="action-tag">{{ log.action }}</span>
      </div>
      <div v-if="!audits.length" class="empty">暂无审计记录</div>
    </div>

    <BaseModal v-model="userModal" title="新建平台用户" subtitle="按最小权限原则分配角色，密码至少 10 位。">
      <div v-if="error" class="form-error">{{ error }}</div>
      <div class="field-row">
        <div class="field"><label>登录名</label><input v-model.trim="form.username" placeholder="例如：zhangsan" /></div>
        <div class="field"><label>显示名称</label><input v-model.trim="form.display_name" placeholder="张三" /></div>
      </div>
      <div class="field"><label>初始密码</label><input v-model="form.password" type="password" autocomplete="new-password" /></div>
      <div class="field"><label>角色</label><select v-model="form.role"><option value="viewer">只读用户</option><option value="operator">运维工程师</option><option value="admin">系统管理员</option></select></div>
      <template #footer>
        <button class="btn btn-secondary" @click="userModal = false">取消</button>
        <button class="btn btn-primary" :disabled="saving || !form.username || !form.display_name || form.password.length < 10" @click="createUser">{{ saving ? '创建中…' : '创建用户' }}</button>
      </template>
    </BaseModal>
    <Transition name="toast"><div v-if="toast" class="toast">{{ toast }}</div></Transition>
  </div>
</template>

<style scoped>
.admin-tabs { display: flex; gap: 5px; margin-bottom: 14px; background: #e9eef6; width: fit-content; padding: 4px; border-radius: 10px; }
.admin-tabs button { border: 0; background: transparent; padding: 8px 13px; border-radius: 7px; color: #69768d; font-size: 12px; font-weight: 600; }.admin-tabs button.active { background: white; color: #245fca; box-shadow: 0 3px 8px rgba(31,52,93,.08); }.admin-tabs span { margin-left: 5px; font-size: 12px; color: #93a0b5; }
.user-cell { display: flex; align-items: center; gap: 10px; }.user-avatar { width: 33px; height: 33px; border-radius: 9px; background: #edf3ff; color: #3970d3; display: grid; place-items: center; font-weight: 800; }.user-cell strong { display: block; font-size: 12px; }.user-cell small { display: block; color: var(--muted); font-size: 12px; margin-top: 3px; }
.inline-select { border: 1px solid var(--line); background: #fbfcfe; border-radius: 7px; color: #56647a; padding: 6px 8px; font-size: 12px; }
.audit-panel { padding: 4px 20px; }.audit-row { display: flex; align-items: center; gap: 12px; border-bottom: 1px solid var(--line); padding: 14px 0; }.audit-row:last-child { border-bottom: 0; }
.audit-dot { width: 8px; height: 8px; border-radius: 50%; background: #5c87d3; box-shadow: 0 0 0 4px #edf3ff; margin: 0 5px; }.audit-main { flex: 1; }.audit-main div { display: flex; gap: 8px; align-items: baseline; }.audit-main strong { font-size: 12px; }.audit-main span { color: #5e6d84; font-size: 12px; }.audit-main small { display: block; color: #98a2b4; font-size: 12px; margin-top: 5px; }
.action-tag { background: #f0f3f8; color: #6c7890; border-radius: 5px; padding: 3px 7px; font-size: 12px; font-family: monospace; }
.form-error { background: #fdecef; color: #b82f42; padding: 10px 12px; border-radius: 8px; font-size: 12px; margin-bottom: 15px; }
.toast { position: fixed; top: 22px; right: 22px; background: #17223c; color: white; border-radius: 10px; padding: 12px 16px; z-index: 1000; font-size: 12px; box-shadow: var(--shadow); }
</style>
