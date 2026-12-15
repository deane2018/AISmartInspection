<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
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
const form = reactive({
  name: '',
  type: 'wecom' as 'wecom' | 'dingtalk',
  webhook_url: '',
  secret: '',
  enabled: true,
  notify_on_warning: false,
  notify_on_critical: true,
  notify_on_failed: true,
})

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
  Object.assign(form, {
    name: '',
    type: 'wecom',
    webhook_url: '',
    secret: '',
    enabled: true,
    notify_on_warning: false,
    notify_on_critical: true,
    notify_on_failed: true,
  })
  error.value = ''
  modalOpen.value = true
}

async function createChannel() {
  saving.value = true
  error.value = ''
  try {
    await api.post('/integrations/channels', { ...form, secret: form.secret || null })
    modalOpen.value = false
    await load()
    showToast('通知渠道已创建')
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
            </small>
          </div>
          <div v-if="auth.isAdmin" class="channel-actions">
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
      title="新增通知渠道"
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
          <select v-model="form.type">
            <option value="wecom">企业微信</option>
            <option value="dingtalk">钉钉</option>
          </select>
        </div>
      </div>
      <div class="field">
        <label>Webhook 地址</label>
        <input
          v-model.trim="form.webhook_url"
          type="password"
          placeholder="https://..."
          autocomplete="off"
        />
      </div>
      <div v-if="form.type === 'dingtalk'" class="field">
        <label>加签密钥（可选）</label>
        <input
          v-model.trim="form.secret"
          type="password"
          placeholder="SEC..."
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
          :disabled="saving || !form.name || !form.webhook_url"
          @click="createChannel"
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
.channels-panel { overflow: hidden; }
.channel-list { padding: 5px 21px; }
.channel-row { display: flex; align-items: center; gap: 13px; padding: 17px 0; border-bottom: 1px solid var(--line); }
.channel-row:last-child { border-bottom: 0; }
.channel-icon { width: 39px; height: 39px; flex: 0 0 39px; border-radius: 11px; display: grid; place-items: center; background: #e9f7f2; color: #16835f; font-weight: 800; }
.channel-icon.dingtalk { background: #edf3ff; color: #2865ce; }
.channel-copy { flex: 1; min-width: 0; }
.channel-copy > div { display: flex; align-items: center; gap: 9px; }
.channel-copy strong { font-size: 12px; }
.channel-copy small { display: block; color: var(--muted); font-size: 9px; margin-top: 5px; }
.channel-copy small span { margin-left: 4px; }
.channel-actions { display: flex; gap: 7px; }
.form-error { background: #fdecef; color: #b82f42; padding: 10px 12px; border-radius: 8px; font-size: 11px; margin-bottom: 15px; }
.notify-options { display: flex; flex-wrap: wrap; gap: 17px; background: #f7f9fc; border-radius: 9px; padding: 13px; font-size: 10px; color: #5e6c84; }
.notify-options input { accent-color: var(--blue-600); margin-right: 5px; }
.toast { position: fixed; top: 22px; right: 22px; background: #17223c; color: white; border-radius: 10px; padding: 12px 16px; z-index: 1000; font-size: 12px; box-shadow: var(--shadow); max-width: 420px; }
@media (max-width: 760px) {
  .channel-row { flex-wrap: wrap; }
  .channel-actions { width: 100%; margin-left: 52px; }
}
</style>
