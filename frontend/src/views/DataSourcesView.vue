<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { api, errorMessage } from '../api/client'
import type {
  DataSource,
  IntegrationAuthType,
  IntegrationConfig,
  IntegrationTestResult,
} from '../types'
import { formatDate } from '../utils/format'
import { useAuthStore } from '../stores/auth'
import StatusBadge from '../components/StatusBadge.vue'

const auth = useAuthStore()
const configs = ref<IntegrationConfig[]>([])
const selectedSource = ref<DataSource>('prometheus')
const loading = ref(true)
const saving = ref(false)
const testing = ref(false)
const error = ref('')
const toast = ref('')
const testResult = ref<IntegrationTestResult | null>(null)
const form = reactive({
  base_url: '',
  enabled: false,
  auth_type: 'none' as IntegrationAuthType,
  username: '',
  credential: '',
  verify_tls: true,
  timeout_seconds: 8,
})

const selected = computed(
  () => configs.value.find((item) => item.source === selectedSource.value) || null,
)
const allowedAuthTypes = computed<IntegrationAuthType[]>(() =>
  selectedSource.value === 'elasticsearch'
    ? ['none', 'basic', 'api_key']
    : ['none', 'bearer'],
)
const credentialLabel = computed(() => {
  return {
    bearer: 'Bearer Token',
    basic: 'Basic 认证密码',
    api_key: 'Elasticsearch API Key',
    none: '',
  }[form.auth_type]
})

function showToast(message: string) {
  toast.value = message
  window.setTimeout(() => (toast.value = ''), 2800)
}

function hydrate(config: IntegrationConfig) {
  form.base_url = config.base_url
  form.enabled = config.enabled
  form.auth_type = allowedAuthTypes.value.includes(config.auth_type)
    ? config.auth_type
    : 'none'
  form.username = config.username || ''
  form.credential = ''
  form.verify_tls = config.verify_tls
  form.timeout_seconds = config.timeout_seconds
  testResult.value = null
  error.value = ''
}

async function load() {
  loading.value = true
  error.value = ''
  try {
    const response = await api.get<IntegrationConfig[]>('/integrations/configs')
    configs.value = response.data
    const active = configs.value.find((item) => item.source === selectedSource.value)
    if (active) hydrate(active)
  } catch (reason) {
    error.value = errorMessage(reason)
  } finally {
    loading.value = false
  }
}

function selectSource(source: DataSource) {
  selectedSource.value = source
}

function payload() {
  const data: Record<string, unknown> = {
    base_url: form.base_url,
    enabled: form.enabled,
    auth_type: form.auth_type,
    username: form.auth_type === 'basic' ? form.username : null,
    verify_tls: form.verify_tls,
    timeout_seconds: form.timeout_seconds,
  }
  if (form.credential.trim()) data.credential = form.credential.trim()
  return data
}

async function save(andTest = false) {
  if (!selected.value || !auth.isAdmin) return
  saving.value = true
  error.value = ''
  try {
    const response = await api.put<IntegrationConfig>(
      `/integrations/configs/${selectedSource.value}`,
      payload(),
    )
    const index = configs.value.findIndex((item) => item.source === response.data.source)
    if (index >= 0) configs.value[index] = response.data
    form.credential = ''
    testResult.value = null
    showToast('数据源配置已保存')
    if (andTest) await runTest()
  } catch (reason) {
    error.value = errorMessage(reason)
  } finally {
    saving.value = false
  }
}

async function runTest() {
  testing.value = true
  error.value = ''
  try {
    const response = await api.post<IntegrationTestResult>(
      `/integrations/configs/${selectedSource.value}/test`,
    )
    testResult.value = response.data
    const index = configs.value.findIndex((item) => item.source === selectedSource.value)
    if (index >= 0) {
      configs.value[index] = {
        ...configs.value[index],
        last_test_at: response.data.tested_at,
        last_test_ok: response.data.reachable,
        last_test_latency_ms: response.data.latency_ms,
        last_test_message: response.data.message,
      }
    }
    showToast(response.data.reachable ? '连通性测试通过' : '连通性测试未通过')
  } catch (reason) {
    error.value = errorMessage(reason)
  } finally {
    testing.value = false
  }
}

function sourceMark(source: DataSource) {
  return { prometheus: 'Pr', alertmanager: 'Am', elasticsearch: 'Es' }[source]
}

function sourceSubtitle(source: DataSource) {
  return {
    prometheus: '指标查询与 PromQL 巡检',
    alertmanager: '活跃告警统计与告警闭环',
    elasticsearch: '日志检索与异常计数',
  }[source]
}

watch(selectedSource, (source) => {
  const config = configs.value.find((item) => item.source === source)
  if (config) hydrate(config)
})
watch(
  () => form.auth_type,
  (value) => {
    if (!allowedAuthTypes.value.includes(value)) form.auth_type = 'none'
  },
)
onMounted(load)
</script>

<template>
  <div>
    <div class="toolbar">
      <div>
        <h2 class="section-title">观测数据源</h2>
        <p class="subtle">配置巡检实际使用的连接地址与认证凭据；环境变量仅用于首次初始化。</p>
      </div>
      <button class="btn btn-secondary btn-sm" @click="load">刷新配置</button>
    </div>

    <div v-if="loading" class="panel loading"><div class="spinner"></div>正在加载数据源配置…</div>
    <div v-else-if="error && !selected" class="panel empty"><div class="empty-mark">!</div>{{ error }}</div>
    <div v-else class="source-layout">
      <aside class="source-list">
        <button
          v-for="config in configs"
          :key="config.source"
          class="source-card panel"
          :class="{ active: selectedSource === config.source }"
          @click="selectSource(config.source)"
        >
          <span class="source-mark" :class="config.source">{{ sourceMark(config.source) }}</span>
          <div class="source-copy">
            <strong>{{ config.name }}</strong>
            <small>{{ config.base_url || '尚未配置地址' }}</small>
          </div>
          <span
            class="source-state"
            :class="!config.enabled ? 'disabled' : config.last_test_ok === false ? 'failed' : config.last_test_ok ? 'ok' : 'unchecked'"
          ></span>
        </button>
      </aside>

      <section v-if="selected" class="config-panel panel">
        <header class="config-head">
          <div class="config-identity">
            <span class="source-mark large" :class="selected.source">{{ sourceMark(selected.source) }}</span>
            <div>
              <div class="config-title">
                <h2>{{ selected.name }}</h2>
                <StatusBadge :status="selected.enabled ? (selected.last_test_ok === false ? 'critical' : selected.last_test_ok ? 'healthy' : 'unknown') : 'ignored'" />
              </div>
              <p>{{ sourceSubtitle(selected.source) }}</p>
            </div>
          </div>
          <div class="last-test">
            <span>最近测试</span>
            <strong>{{ formatDate(selected.last_test_at) }}</strong>
            <small v-if="selected.last_test_latency_ms !== null">{{ selected.last_test_latency_ms }} ms</small>
          </div>
        </header>

        <div v-if="error" class="form-error">{{ error }}</div>
        <div class="form-grid">
          <div class="field span-2">
            <label>服务地址</label>
            <input
              v-model.trim="form.base_url"
              :disabled="!auth.isAdmin"
              class="mono"
              :placeholder="selected.source === 'elasticsearch' ? 'http://127.0.0.1:9200' : selected.source === 'prometheus' ? 'http://127.0.0.1:9090' : 'http://127.0.0.1:9093'"
            />
            <span class="hint">填写 Worker 可访问的 Base URL；不要把凭据拼在地址中。</span>
          </div>
          <div class="field">
            <label>认证方式</label>
            <select v-model="form.auth_type" :disabled="!auth.isAdmin">
              <option v-if="allowedAuthTypes.includes('none')" value="none">无认证</option>
              <option v-if="allowedAuthTypes.includes('bearer')" value="bearer">Bearer Token</option>
              <option v-if="allowedAuthTypes.includes('basic')" value="basic">用户名与密码</option>
              <option v-if="allowedAuthTypes.includes('api_key')" value="api_key">API Key</option>
            </select>
          </div>
          <div class="field">
            <label>请求超时</label>
            <select v-model.number="form.timeout_seconds" :disabled="!auth.isAdmin">
              <option :value="5">5 秒</option>
              <option :value="8">8 秒</option>
              <option :value="15">15 秒</option>
              <option :value="30">30 秒</option>
            </select>
          </div>
          <div v-if="form.auth_type === 'basic'" class="field">
            <label>用户名</label>
            <input v-model.trim="form.username" :disabled="!auth.isAdmin" autocomplete="off" placeholder="elastic" />
          </div>
          <div v-if="form.auth_type !== 'none'" class="field" :class="{ 'span-2': form.auth_type !== 'basic' }">
            <label>{{ credentialLabel }}</label>
            <input
              v-model="form.credential"
              type="password"
              :disabled="!auth.isAdmin"
              autocomplete="new-password"
              :placeholder="selected.credential_configured ? '已加密保存，留空保持不变' : `请输入${credentialLabel}`"
            />
            <span class="hint">凭据加密存储，保存后不会通过接口返回明文。</span>
          </div>
        </div>

        <div class="switches">
          <label>
            <input v-model="form.enabled" type="checkbox" :disabled="!auth.isAdmin" />
            <span><strong>启用数据源</strong><small>停用后巡检规则会记录为执行失败</small></span>
          </label>
          <label>
            <input v-model="form.verify_tls" type="checkbox" :disabled="!auth.isAdmin" />
            <span><strong>校验 HTTPS 证书</strong><small>生产环境必须保持开启</small></span>
          </label>
        </div>
        <div v-if="!form.verify_tls" class="tls-warning">已关闭 TLS 证书校验，仅应在本机开发或明确受控的测试环境中使用。</div>

        <div
          v-if="testResult || selected.last_test_message"
          class="test-result"
          :class="{ ok: (testResult?.reachable ?? selected.last_test_ok), failed: !(testResult?.reachable ?? selected.last_test_ok) }"
        >
          <span class="result-symbol">{{ (testResult?.reachable ?? selected.last_test_ok) ? '✓' : '!' }}</span>
          <div>
            <strong>{{ (testResult?.reachable ?? selected.last_test_ok) ? '连通性测试通过' : '连通性测试未通过' }}</strong>
            <p>{{ testResult?.message || selected.last_test_message }}</p>
          </div>
          <small v-if="testResult?.latency_ms !== undefined">{{ testResult.latency_ms }} ms</small>
        </div>

        <footer class="config-actions">
          <span class="hint">测试使用数据库中已保存的配置。</span>
          <div class="actions">
            <button class="btn btn-secondary" :disabled="testing || !selected.base_url" @click="runTest">
              {{ testing ? '测试中…' : '测试连通性' }}
            </button>
            <button v-if="auth.isAdmin" class="btn btn-secondary" :disabled="saving" @click="save(true)">保存并测试</button>
            <button v-if="auth.isAdmin" class="btn btn-primary" :disabled="saving" @click="save(false)">
              {{ saving ? '保存中…' : '保存配置' }}
            </button>
          </div>
        </footer>
      </section>
    </div>
    <Transition name="toast"><div v-if="toast" class="toast">{{ toast }}</div></Transition>
  </div>
</template>

<style scoped>
.section-title { margin: 0; font-size: 16px; }
.toolbar p { margin: 6px 0 0; }
.source-layout { display: grid; grid-template-columns: 270px minmax(0, 1fr); gap: 20px; align-items: start; }
.source-list { display: grid; gap: 11px; }
.source-card { border: 1px solid rgba(222, 230, 241, .9); padding: 17px 15px; display: flex; align-items: center; gap: 11px; text-align: left; width: 100%; color: #4f5d75; box-shadow: 0 7px 24px rgba(31,52,93,.045); transition: transform .18s ease, border-color .18s ease, box-shadow .18s ease; }
.source-card:hover { border-color: #b9cbea; transform: translateY(-1px); }
.source-card.active { border-color: #91b2ec; background: linear-gradient(135deg, #f7faff, #edf4ff); box-shadow: 0 12px 30px rgba(43,103,232,.11); }
.source-mark { width: 39px; height: 39px; flex: 0 0 39px; border-radius: 12px; display: grid; place-items: center; background: #edf3ff; color: #3470da; font-size: 12px; font-weight: 800; }
.source-mark.alertmanager { background: #fff4e2; color: #c27f12; }
.source-mark.elasticsearch { background: #eaf8f3; color: #218f73; }
.source-mark.large { width: 43px; height: 43px; flex-basis: 43px; font-size: 12px; }
.source-copy { flex: 1; min-width: 0; }
.source-copy strong { display: block; font-size: 12px; }
.source-copy small { display: block; margin-top: 4px; color: #929caf; font-size: 12px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.source-state { width: 7px; height: 7px; border-radius: 50%; background: #c3cbd8; box-shadow: 0 0 0 4px rgba(195,203,216,.15); }
.source-state.ok { background: #1bad7c; box-shadow: 0 0 0 4px rgba(27,173,124,.12); }
.source-state.failed { background: #df4759; box-shadow: 0 0 0 4px rgba(223,71,89,.12); }
.source-state.disabled { background: #9ca6b6; }
.config-panel { overflow: hidden; box-shadow: 0 14px 38px rgba(31,52,93,.075); }
.config-head { padding: 25px 26px; display: flex; justify-content: space-between; align-items: center; gap: 20px; border-bottom: 1px solid #edf1f6; background: radial-gradient(circle at 90% 0, rgba(79,146,250,.09), transparent 35%), linear-gradient(120deg,#fff,#f8fbff); }
.config-identity { display: flex; align-items: center; gap: 12px; }
.config-title { display: flex; align-items: center; gap: 9px; }
.config-title h2 { margin: 0; font-size: 16px; }
.config-identity p { margin: 5px 0 0; color: var(--muted); font-size: 12px; }
.last-test { text-align: right; }
.last-test span { display: block; color: #929caf; font-size: 12px; }
.last-test strong { display: block; margin-top: 4px; font-size: 12px; }
.last-test small { display: inline-block; margin-top: 4px; color: var(--blue-600); font-size: 12px; }
.form-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 0 18px; padding: 26px 26px 8px; }
.span-2 { grid-column: 1 / -1; }
.switches { display: grid; grid-template-columns: repeat(2, 1fr); gap: 12px; padding: 4px 26px 18px; }
.switches label { display: flex; gap: 10px; align-items: flex-start; background: linear-gradient(145deg, #f9fbfe, #f5f8fc); border: 1px solid #e7ecf3; border-radius: 12px; padding: 14px; cursor: pointer; }
.switches input { accent-color: var(--blue-600); margin-top: 2px; }
.switches strong { display: block; font-size: 12px; }
.switches small { display: block; margin-top: 3px; color: var(--muted); font-size: 12px; }
.tls-warning { margin: 0 23px 14px; padding: 9px 11px; background: #fff5e7; color: #a96b0c; border-radius: 8px; font-size: 12px; }
.test-result { margin: 0 23px 17px; padding: 13px 14px; border-radius: 10px; display: flex; align-items: center; gap: 11px; background: #edf8f4; color: #23775d; }
.test-result.failed { background: #fdeef0; color: #ad3648; }
.result-symbol { width: 28px; height: 28px; flex: 0 0 28px; border-radius: 8px; display: grid; place-items: center; background: rgba(255,255,255,.65); font-weight: 800; }
.test-result > div { flex: 1; }
.test-result strong { display: block; font-size: 12px; }
.test-result p { margin: 4px 0 0; font-size: 12px; line-height: 1.5; opacity: .85; }
.test-result small { font-family: "Cascadia Code", monospace; font-size: 12px; }
.config-actions { padding: 17px 26px; border-top: 1px solid #edf1f6; background: linear-gradient(90deg,#fbfcfe,#f8fbff); display: flex; justify-content: space-between; align-items: center; gap: 15px; }
.form-error { margin: 18px 23px 0; background: #fdecef; color: #b82f42; padding: 10px 12px; border-radius: 8px; font-size: 12px; }
.toast { position: fixed; top: 22px; right: 22px; background: #17223c; color: white; border-radius: 10px; padding: 12px 16px; z-index: 1000; font-size: 12px; box-shadow: var(--shadow); }
@media (max-width: 900px) {
  .source-layout { grid-template-columns: 1fr; }
  .source-list { grid-template-columns: repeat(3, minmax(0, 1fr)); }
}
@media (max-width: 650px) {
  .source-list, .form-grid, .switches { grid-template-columns: 1fr; }
  .span-2 { grid-column: auto; }
  .source-card { min-width: 0; }
  .config-head, .config-actions { align-items: flex-start; flex-direction: column; }
  .last-test { text-align: left; }
}
</style>
