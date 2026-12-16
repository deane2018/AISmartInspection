<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { api, errorMessage } from '../api/client'
import type { NotificationChannel, Page } from '../types'
import { useAuthStore } from '../stores/auth'
import BaseModal from '../components/BaseModal.vue'
import StatusBadge from '../components/StatusBadge.vue'

const auth = useAuthStore()
const channels = ref<NotificationChannel[]>([])
const loading = ref(true)
const error = ref('')
const toast = ref('')
const modalOpen = ref(false)
const saving = ref(false)
const testingId = ref<number | null>(null)
const editingId = ref<number | null>(null)
const form = reactive({
  name: '',
  type: 'wecom' as 'wecom' | 'dingtalk',
  webhook_url: '',
  secret: '',
  dingtalk_keyword: '',
  enabled: true,
  notify_on_warning: false,
  notify_on_critical: true,
  notify_on_failed: true,
})
const modalTitle = computed(() => (editingId.value ? '编辑通知渠道' : '新增通知渠道'))

function showToast(message: string) {
  toast.value = message
  window.setTimeout(() => (toast.value = ''), 2800)
}

async function load() {
  loading.value = true
  error.value = ''
  try {
    const response = await api.get<Page<NotificationChannel>>('/integrations/channels', {
      params: { page_size: 100 },
    })
    channels.value = response.data.items
  } catch (reason) {
    error.value = errorMessage(reason)
  } finally {
    loading.value = false
  }
}

function openChannel() {
  editingId.value = null
  Object.assign(form, {
    name: '',
    type: 'wecom',
    webhook_url: '',
    secret: '',
    dingtalk_keyword: '',
    enabled: true,
    notify_on_warning: false,
    notify_on_critical: true,
    notify_on_failed: true,
  })
  error.value = ''
  modalOpen.value = true
}

function openEdit(channel: NotificationChannel) {
  editingId.value = channel.id
  Object.assign(form, {
    name: channel.name,
    type: channel.type,
    webhook_url: '',
    secret: '',
    dingtalk_keyword: channel.dingtalk_keyword || '',
    enabled: channel.enabled,
    notify_on_warning: channel.notify_on_warning,
    notify_on_critical: channel.notify_on_critical,
    notify_on_failed: channel.notify_on_failed,
  })
  error.value = ''
  modalOpen.value = true
}

async function saveChannel() {
  saving.value = true
  error.value = ''
  try {
    const payload: Record<string, unknown> = {
      name: form.name,
      dingtalk_keyword:
        form.type === 'dingtalk' ? form.dingtalk_keyword.trim() || null : null,
      enabled: form.enabled,
      notify_on_warning: form.notify_on_warning,
      notify_on_critical: form.notify_on_critical,
      notify_on_failed: form.notify_on_failed,
    }
    if (form.webhook_url.trim()) payload.webhook_url = form.webhook_url.trim()
    if (form.secret.trim()) payload.secret = form.secret.trim()
    if (editingId.value) {
      await api.patch(`/integrations/channels/${editingId.value}`, payload)
      showToast('通知渠道已更新')
    } else {
      payload.type = form.type
      await api.post('/integrations/channels', payload)
      showToast('通知渠道已创建')
    }
    modalOpen.value = false
    await load()
  } catch (reason) {
    error.value = errorMessage(reason)
  } finally {
    saving.value = false
  }
}

async function testChannel(channel: NotificationChannel) {
  testingId.value = channel.id
  try {
    await api.post(`/integrations/channels/${channel.id}/test`)
    showToast(`${channel.name} 测试消息发送成功`)
  } catch (reason) {
    showToast(errorMessage(reason))
  } finally {
    testingId.value = null
  }
}

async function toggleChannel(channel: NotificationChannel) {
  try {
    await api.patch(`/integrations/channels/${channel.id}`, {
      enabled: !channel.enabled,
    })
    await load()
    showToast(channel.enabled ? '通知渠道已停用' : '通知渠道已启用')
  } catch (reason) {
    showToast(errorMessage(reason))
  }
}

onMounted(load)
</script>

<template>
  <div>
    <div class="toolbar">
      <div>
        <h2 class="section-title">通知渠道</h2>
        <p class="subtle">维护企业微信与钉钉机器人；Webhook 和加签密钥加密存储。</p>
      </div>
      <div class="actions">
        <button class="btn btn-secondary btn-sm" @click="load">刷新</button>
        <button v-if="auth.isAdmin" class="btn btn-primary btn-sm" @click="openChannel">＋ 新增通知渠道</button>
      </div>
    </div>

    <div v-if="loading" class="panel loading"><div class="spinner"></div>正在加载通知渠道…</div>
    <div v-else-if="error" class="panel empty"><div class="empty-mark">!</div>{{ error }}</div>
    <section v-else class="panel channels-panel">
      <div v-if="channels.length" class="channel-list">
        <article v-for="channel in channels" :key="channel.id" class="channel-row">
          <div class="channel-icon" :class="channel.type">
            {{ channel.type === 'wecom' ? '企' : '钉' }}
          </div>
          <div class="channel-copy">
            <div>
              <strong>{{ channel.name }}</strong>
              <StatusBadge :status="channel.enabled ? 'healthy' : 'ignored'" />
            </div>
            <small>
              {{ channel.type === 'wecom' ? '企业微信群机器人' : '钉钉自定义机器人' }}
              <span v-if="channel.notify_on_critical">· 严重结果</span>
              <span v-if="channel.notify_on_failed">· 执行失败</span>
              <span v-if="channel.notify_on_warning">· 一般风险</span>
              <span v-if="channel.dingtalk_keyword">· 关键词 {{ channel.dingtalk_keyword }}</span>
            </small>
          </div>
          <div v-if="auth.isAdmin" class="channel-actions">
            <button class="btn btn-ghost btn-sm" @click="openEdit(channel)">编辑</button>
            <button
              class="btn btn-secondary btn-sm"
              :disabled="testingId === channel.id"
              @click="testChannel(channel)"
            >
              {{ testingId === channel.id ? '发送中…' : '发送测试消息' }}
            </button>
            <button class="btn btn-ghost btn-sm" @click="toggleChannel(channel)">
              {{ channel.enabled ? '停用' : '启用' }}
            </button>
          </div>
        </article>
      </div>
      <div v-else class="empty">
        <div class="empty-mark">通</div>
        尚未配置通知渠道
      </div>
    </section>

    <BaseModal
      v-model="modalOpen"
      :title="modalTitle"
      subtitle="支持企业微信群机器人与钉钉自定义机器人。"
    >
      <div v-if="error" class="form-error">{{ error }}</div>
      <div class="field-row">
        <div class="field">
          <label>渠道名称</label>
          <input v-model.trim="form.name" placeholder="例如：运维值班群" />
        </div>
        <div class="field">
          <label>渠道类型</label>
          <select v-model="form.type" :disabled="Boolean(editingId)">
            <option value="wecom">企业微信</option>
            <option value="dingtalk">钉钉</option>
          </select>
        </div>
      </div>
      <div class="field">
        <label>Webhook 地址{{ editingId ? '（留空保持不变）' : '' }}</label>
        <input
          v-model.trim="form.webhook_url"
          type="password"
          :placeholder="editingId ? '已加密保存，留空保持不变' : 'https://...'"
          autocomplete="off"
        />
      </div>
      <div v-if="form.type === 'dingtalk'" class="field">
        <label>自定义关键词（可选）</label>
        <input
          v-model.trim="form.dingtalk_keyword"
          placeholder="必须与钉钉机器人安全设置中的关键词完全一致"
        />
        <span class="hint">启用“自定义关键词”时必须填写，系统会在测试和巡检消息中自动包含该关键词。</span>
      </div>
      <div v-if="form.type === 'dingtalk'" class="field">
        <label>加签密钥{{ editingId ? '（留空保持不变）' : '（可选）' }}</label>
        <input
          v-model.trim="form.secret"
          type="password"
          :placeholder="editingId ? '已加密保存，留空保持不变' : 'SEC...'"
          autocomplete="off"
        />
      </div>
      <div class="notify-options">
        <label><input v-model="form.notify_on_critical" type="checkbox" /> 严重巡检结果</label>
        <label><input v-model="form.notify_on_failed" type="checkbox" /> 巡检执行失败</label>
        <label><input v-model="form.notify_on_warning" type="checkbox" /> 一般风险结果</label>
      </div>
      <template #footer>
        <button class="btn btn-secondary" @click="modalOpen = false">取消</button>
        <button
          class="btn btn-primary"
          :disabled="saving || !form.name || (!editingId && !form.webhook_url)"
          @click="saveChannel"
        >
          {{ saving ? '保存中…' : '保存渠道' }}
        </button>
      </template>
    </BaseModal>
    <Transition name="toast"><div v-if="toast" class="toast">{{ toast }}</div></Transition>
  </div>
</template>

<style scoped>
.section-title { margin: 0; font-size: 16px; }
.toolbar p { margin: 6px 0 0; }
.channels-panel { overflow: hidden; background: linear-gradient(145deg, #fff, #fafcff); }
.channel-list { padding: 15px; display: grid; gap: 11px; }
.channel-row { display: flex; align-items: center; gap: 14px; padding: 18px 17px; border: 1px solid #e8edf4; border-radius: 13px; background: rgba(255,255,255,.88); transition: border-color .18s ease, box-shadow .18s ease, transform .18s ease; }
.channel-row:hover { border-color: #c8d9f2; box-shadow: 0 9px 25px rgba(31,52,93,.06); transform: translateY(-1px); }
.channel-icon { width: 43px; height: 43px; flex: 0 0 43px; border-radius: 13px; display: grid; place-items: center; background: linear-gradient(145deg, #e5f8f1, #d9f4ea); color: #16835f; font-weight: 800; }
.channel-icon.dingtalk { background: #edf3ff; color: #2865ce; }
.channel-copy { flex: 1; min-width: 0; }
.channel-copy > div { display: flex; align-items: center; gap: 9px; }
.channel-copy strong { font-size: 12px; }
.channel-copy small { display: block; color: var(--muted); font-size: 12px; margin-top: 5px; }
.channel-copy small span { margin-left: 4px; }
.channel-actions { display: flex; gap: 7px; }
.form-error { background: #fdecef; color: #b82f42; padding: 10px 12px; border-radius: 8px; font-size: 12px; margin-bottom: 15px; }
.notify-options { display: flex; flex-wrap: wrap; gap: 17px; background: #f7f9fc; border-radius: 9px; padding: 13px; font-size: 12px; color: #5e6c84; }
.notify-options input { accent-color: var(--blue-600); margin-right: 5px; }
.toast { position: fixed; top: 22px; right: 22px; background: #17223c; color: white; border-radius: 10px; padding: 12px 16px; z-index: 1000; font-size: 12px; box-shadow: var(--shadow); max-width: 420px; }
@media (max-width: 760px) {
  .channel-row { flex-wrap: wrap; }
  .channel-actions { width: 100%; margin-left: 52px; }
}
</style>
