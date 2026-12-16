<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { api, errorMessage } from '../api/client'
import type { Issue, Page } from '../types'
import { formatDate, severityLabel } from '../utils/format'
import { useAuthStore } from '../stores/auth'
import BaseModal from '../components/BaseModal.vue'
import StatusBadge from '../components/StatusBadge.vue'

const auth = useAuthStore()
const issues = ref<Issue[]>([])
const total = ref(0)
const loading = ref(true)
const error = ref('')
const page = ref(1)
const filters = reactive({ status: 'open', severity: '', keyword: '' })
const selected = ref<Issue | null>(null)
const modalOpen = ref(false)
const actionMode = ref<'acknowledge' | 'resolve'>('acknowledge')
const resolution = ref('')
const saving = ref(false)
const counts = ref({ critical: 0, warning: 0, info: 0 })

const modalTitle = computed(() => actionMode.value === 'resolve' ? '关闭风险问题' : '认领风险问题')

async function load() {
  loading.value = true
  error.value = ''
  try {
    const params: Record<string, unknown> = { page: page.value, page_size: 20 }
    if (filters.status) params.status = filters.status
    if (filters.severity) params.severity = filters.severity
    if (filters.keyword) params.keyword = filters.keyword
    const response = await api.get<Page<Issue>>('/issues', { params })
    issues.value = response.data.items
    total.value = response.data.total
    const active = await api.get<Page<Issue>>('/issues', { params: { page_size: 100, status: 'open' } })
    counts.value = {
      critical: active.data.items.filter((item) => item.severity === 'critical').length,
      warning: active.data.items.filter((item) => item.severity === 'warning').length,
      info: active.data.items.filter((item) => item.severity === 'info').length,
    }
  } catch (reason) {
    error.value = errorMessage(reason)
  } finally {
    loading.value = false
  }
}

function openAction(issue: Issue, mode: 'acknowledge' | 'resolve') {
  selected.value = issue
  actionMode.value = mode
  resolution.value = ''
  modalOpen.value = true
}

async function submitAction() {
  if (!selected.value) return
  saving.value = true
  try {
    await api.patch(`/issues/${selected.value.id}`, {
      status: actionMode.value === 'resolve' ? 'resolved' : 'acknowledged',
      resolution: actionMode.value === 'resolve' ? resolution.value : null,
    })
    modalOpen.value = false
    await load()
  } catch (reason) {
    error.value = errorMessage(reason)
  } finally {
    saving.value = false
  }
}

function search() {
  page.value = 1
  load()
}

onMounted(load)
</script>

<template>
  <div>
    <div class="page-head">
      <div><h1>风险问题</h1><p>聚合连续巡检发现的同类问题，支持认领、处置与自动恢复。</p></div>
      <button class="btn btn-secondary" @click="load">刷新</button>
    </div>
    <section class="severity-summary">
      <div class="sev-card critical"><span>严重风险</span><strong>{{ counts.critical }}</strong><small>需要立即处置</small></div>
      <div class="sev-card warning"><span>一般风险</span><strong>{{ counts.warning }}</strong><small>建议尽快跟进</small></div>
      <div class="sev-card info"><span>提示项</span><strong>{{ counts.info }}</strong><small>持续观察</small></div>
    </section>
    <div class="toolbar">
      <div class="filters">
        <input v-model="filters.keyword" placeholder="搜索问题名称" @keyup.enter="search" />
        <select v-model="filters.status" @change="search">
          <option value="">全部状态</option><option value="open">待处理</option><option value="acknowledged">处理中</option><option value="resolved">已解决</option><option value="ignored">已忽略</option>
        </select>
        <select v-model="filters.severity" @change="search">
          <option value="">全部级别</option><option value="critical">严重</option><option value="warning">风险</option><option value="info">提示</option>
        </select>
        <button class="btn btn-secondary btn-sm" @click="search">筛选</button>
      </div>
      <span class="subtle">共 {{ total }} 个问题</span>
    </div>
    <div class="panel">
      <div v-if="loading" class="loading"><div class="spinner"></div>正在加载风险问题…</div>
      <div v-else-if="error" class="empty"><div class="empty-mark">!</div>{{ error }}</div>
      <div v-else class="issue-list">
        <article v-for="issue in issues" :key="issue.id" class="issue-row">
          <div class="severity-icon" :class="issue.severity">{{ issue.severity === 'critical' ? '!' : issue.severity === 'warning' ? '!' : 'i' }}</div>
          <div class="issue-main">
            <div class="issue-title"><h2>{{ issue.title }}</h2><StatusBadge :status="issue.status" /></div>
            <p>{{ issue.description }}</p>
            <div class="issue-meta">
              <span class="sev" :class="issue.severity">{{ severityLabel(issue.severity) }}</span>
              <span>累计出现 {{ issue.occurrence_count }} 次</span>
              <span>首次 {{ formatDate(issue.first_seen_at) }}</span>
              <span>最近 {{ formatDate(issue.last_seen_at) }}</span>
              <span v-if="issue.last_run_id">来自巡检 #{{ issue.last_run_id }}</span>
            </div>
            <div v-if="issue.resolution" class="resolution">处理说明：{{ issue.resolution }}</div>
          </div>
          <div v-if="auth.canOperate" class="issue-actions">
            <button v-if="issue.status === 'open'" class="btn btn-secondary btn-sm" @click="openAction(issue, 'acknowledge')">认领</button>
            <button v-if="['open','acknowledged'].includes(issue.status)" class="btn btn-primary btn-sm" @click="openAction(issue, 'resolve')">关闭问题</button>
          </div>
        </article>
        <div v-if="!issues.length" class="empty"><div class="empty-mark">✓</div>当前筛选条件下没有风险问题</div>
      </div>
      <div v-if="total > 20" class="pagination">
        <button class="btn btn-secondary btn-sm" :disabled="page === 1" @click="page--; load()">上一页</button>
        <span>第 {{ page }} 页</span>
        <button class="btn btn-secondary btn-sm" :disabled="page * 20 >= total" @click="page++; load()">下一页</button>
      </div>
    </div>
    <BaseModal v-model="modalOpen" :title="modalTitle" :subtitle="selected?.title">
      <div v-if="actionMode === 'acknowledge'" class="ack-copy">认领后问题将标记为“处理中”，并记录当前操作人为负责人。</div>
      <div v-else class="field">
        <label>处理说明</label>
        <textarea v-model.trim="resolution" placeholder="说明根因、处置动作和验证结果" />
      </div>
      <template #footer>
        <button class="btn btn-secondary" @click="modalOpen = false">取消</button>
        <button class="btn btn-primary" :disabled="saving || (actionMode === 'resolve' && !resolution)" @click="submitAction">{{ saving ? '提交中…' : '确认提交' }}</button>
      </template>
    </BaseModal>
  </div>
</template>

<style scoped>
.severity-summary { display: grid; grid-template-columns: repeat(3, 1fr); gap: 13px; margin-bottom: 16px; }
.sev-card { background: white; border: 1px solid var(--line); border-radius: 13px; padding: 17px 19px; position: relative; overflow: hidden; box-shadow: var(--shadow); }
.sev-card::after { content: ""; position: absolute; width: 4px; inset: 0 auto 0 0; background: var(--accent); }
.sev-card.critical { --accent: var(--red); }.sev-card.warning { --accent: var(--amber); }.sev-card.info { --accent: #7182a0; }
.sev-card span { font-size: 12px; color: var(--muted); }.sev-card strong { display: block; font-size: 25px; margin: 7px 0 2px; }.sev-card small { color: #98a2b5; font-size: 12px; }
.issue-list { padding: 4px 22px; }
.issue-row { display: flex; gap: 14px; align-items: flex-start; padding: 19px 0; border-bottom: 1px solid var(--line); }.issue-row:last-child { border-bottom: 0; }
.severity-icon { flex: 0 0 34px; height: 34px; border-radius: 10px; display: grid; place-items: center; background: #fff3e2; color: #cc8616; font-weight: 800; }
.severity-icon.critical { background: #fdebed; color: #ca394c; }.severity-icon.info { background: #eef2f8; color: #71809a; }
.issue-main { flex: 1; min-width: 0; }.issue-title { display: flex; align-items: center; gap: 10px; }.issue-title h2 { margin: 0; font-size: 13px; }
.issue-main > p { color: #657188; font-size: 12px; line-height: 1.65; margin: 7px 0 10px; }
.issue-meta { display: flex; flex-wrap: wrap; gap: 14px; align-items: center; color: #919bad; font-size: 12px; }
.issue-meta .sev { font-weight: 700; color: var(--amber); }.issue-meta .sev.critical { color: var(--red); }
.resolution { background: #f1f8f5; color: #36725d; font-size: 12px; border-radius: 7px; padding: 8px 10px; margin-top: 10px; }
.issue-actions { display: flex; gap: 7px; align-items: center; }
.ack-copy { background: #f2f6fd; border-radius: 10px; padding: 14px; color: #556780; font-size: 12px; line-height: 1.7; }
@media (max-width: 760px) { .severity-summary { grid-template-columns: 1fr; }.issue-row { flex-wrap: wrap; }.issue-actions { margin-left: 48px; } }
</style>
