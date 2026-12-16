<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { api, errorMessage } from '../api/client'
import type { ComparisonOperator, DataSource, InspectionTemplate, Page, Rule, Severity } from '../types'
import { useAuthStore } from '../stores/auth'
import BaseModal from '../components/BaseModal.vue'
import StatusBadge from '../components/StatusBadge.vue'

const auth = useAuthStore()
const templates = ref<InspectionTemplate[]>([])
const selectedId = ref<number | null>(null)
const loading = ref(true)
const error = ref('')
const toast = ref('')
const templateModal = ref(false)
const ruleModal = ref(false)
const editingRuleId = ref<number | null>(null)
const saving = ref(false)

const selected = computed(() => templates.value.find((item) => item.id === selectedId.value) || null)
const templateForm = reactive({ code: '', name: '', description: '', tags: '', enabled: true })
const ruleForm = reactive({
  name: '',
  category: '服务可用性',
  data_source: 'prometheus' as DataSource,
  query: '',
  comparison_operator: 'gt' as ComparisonOperator,
  threshold: '0',
  severity: 'warning' as Severity,
  weight: 10,
  evaluation_window_seconds: 300,
  aggregation: 'max',
  description: '',
  suggestion: '',
  enabled: true,
  sort_order: 10,
})

function showToast(message: string) {
  toast.value = message
  window.setTimeout(() => (toast.value = ''), 2500)
}

async function load(preserve = true) {
  loading.value = true
  error.value = ''
  try {
    const response = await api.get<Page<InspectionTemplate>>('/templates', { params: { page_size: 100 } })
    templates.value = response.data.items
    if (!preserve || !templates.value.some((item) => item.id === selectedId.value)) {
      selectedId.value = templates.value[0]?.id || null
    }
  } catch (reason) {
    error.value = errorMessage(reason)
  } finally {
    loading.value = false
  }
}

function openTemplate() {
  Object.assign(templateForm, { code: '', name: '', description: '', tags: '', enabled: true })
  templateModal.value = true
}

async function createTemplate() {
  saving.value = true
  error.value = ''
  try {
    const response = await api.post('/templates', {
      code: templateForm.code,
      name: templateForm.name,
      description: templateForm.description || null,
      tags: templateForm.tags.split(',').map((item) => item.trim()).filter(Boolean),
      enabled: templateForm.enabled,
      rules: [],
    })
    selectedId.value = response.data.id
    templateModal.value = false
    await load()
    showToast('巡检模板已创建')
  } catch (reason) {
    error.value = errorMessage(reason)
  } finally {
    saving.value = false
  }
}

function resetRuleForm() {
  Object.assign(ruleForm, {
    name: '', category: '服务可用性', data_source: 'prometheus', query: '',
    comparison_operator: 'gt', threshold: '0', severity: 'warning', weight: 10,
    evaluation_window_seconds: 300, aggregation: 'max', description: '', suggestion: '',
    enabled: true, sort_order: (selected.value?.rules.length || 0) * 10 + 10,
  })
}

function openRule(rule?: Rule) {
  editingRuleId.value = rule?.id || null
  if (rule) {
    Object.assign(ruleForm, {
      name: rule.name, category: rule.category, data_source: rule.data_source, query: rule.query,
      comparison_operator: rule.comparison_operator, threshold: String(rule.threshold),
      severity: rule.severity, weight: rule.weight, evaluation_window_seconds: rule.evaluation_window_seconds,
      aggregation: rule.aggregation, description: rule.description || '', suggestion: rule.suggestion || '',
      enabled: rule.enabled, sort_order: rule.sort_order,
    })
  } else {
    resetRuleForm()
  }
  ruleModal.value = true
}

async function saveRule() {
  if (!selected.value) return
  saving.value = true
  error.value = ''
  try {
    const payload = {
      ...ruleForm,
      threshold: ruleForm.threshold,
      description: ruleForm.description || null,
      suggestion: ruleForm.suggestion || null,
    }
    if (editingRuleId.value) {
      await api.patch(`/templates/rules/${editingRuleId.value}`, payload)
    } else {
      await api.post(`/templates/${selected.value.id}/rules`, payload)
    }
    ruleModal.value = false
    await load()
    showToast(editingRuleId.value ? '规则已更新' : '规则已添加')
  } catch (reason) {
    error.value = errorMessage(reason)
  } finally {
    saving.value = false
  }
}

async function disableRule(rule: Rule) {
  if (!window.confirm(`确认停用规则“${rule.name}”？历史巡检结果不会受影响。`)) return
  try {
    await api.delete(`/templates/rules/${rule.id}`)
    await load()
    showToast('规则已停用')
  } catch (reason) {
    showToast(errorMessage(reason))
  }
}

function operatorText(rule: Rule) {
  return { gt: '>', gte: '≥', lt: '<', lte: '≤', eq: '=', ne: '≠' }[rule.comparison_operator]
}

onMounted(() => load())
</script>

<template>
  <div>
    <div class="page-head">
      <div><h1>巡检模板</h1><p>将观测查询、判定阈值和处置建议封装为可复用巡检能力。</p></div>
      <button v-if="auth.canOperate" class="btn btn-primary" @click="openTemplate">＋ 新建模板</button>
    </div>
    <div v-if="loading" class="panel loading"><div class="spinner"></div>正在加载模板与规则…</div>
    <div v-else-if="error && !templateModal && !ruleModal" class="panel empty"><div class="empty-mark">!</div>{{ error }}</div>
    <div v-else class="template-layout">
      <aside class="template-list panel">
        <div class="list-head"><span>模板目录</span><strong>{{ templates.length }}</strong></div>
        <button v-for="template in templates" :key="template.id" class="template-item" :class="{ active: selectedId === template.id }" @click="selectedId = template.id">
          <span class="template-mark">{{ template.code.slice(0, 2).toUpperCase() }}</span>
          <div><strong>{{ template.name }}</strong><small>{{ template.rules.length }} 条规则 · {{ template.code }}</small></div>
          <span class="template-state" :class="{ off: !template.enabled }"></span>
        </button>
        <div v-if="!templates.length" class="empty">暂无巡检模板</div>
      </aside>
      <section v-if="selected" class="template-detail">
        <header class="panel detail-head">
          <div class="detail-main">
            <div class="detail-title"><h2>{{ selected.name }}</h2><StatusBadge :status="selected.enabled ? 'healthy' : 'ignored'" /></div>
            <p>{{ selected.description || '暂无模板说明' }}</p>
            <div class="tags"><span v-for="tag in selected.tags" :key="tag">{{ tag }}</span><span class="code-tag mono">{{ selected.code }}</span></div>
          </div>
          <button v-if="auth.canOperate" class="btn btn-primary btn-sm" @click="openRule()">＋ 添加规则</button>
        </header>
        <div class="rule-head">
          <div><h2>检查规则</h2><p class="subtle">执行顺序、数据来源与风险判定阈值</p></div>
          <span class="hint">规则变更仅影响后续巡检</span>
        </div>
        <div class="rule-list">
          <article v-for="rule in selected.rules" :key="rule.id" class="rule-card panel" :class="{ disabled: !rule.enabled }">
            <div class="rule-order">{{ String(rule.sort_order).padStart(2, '0') }}</div>
            <div class="rule-main">
              <div class="rule-title">
                <h3>{{ rule.name }}</h3>
                <span class="severity-pill" :class="rule.severity">{{ rule.severity === 'critical' ? '严重' : rule.severity === 'warning' ? '风险' : '提示' }}</span>
                <span class="source-pill">{{ rule.data_source }}</span>
              </div>
              <p>{{ rule.description || '暂无规则说明' }}</p>
              <div class="rule-expression"><code>{{ rule.query }}</code></div>
              <div class="rule-meta">
                <span>判定 <b class="mono">{{ rule.aggregation }} {{ operatorText(rule) }} {{ rule.threshold }}</b></span>
                <span>窗口 {{ rule.evaluation_window_seconds }}s</span>
                <span>权重 {{ rule.weight }}</span>
                <span>分类 {{ rule.category }}</span>
              </div>
            </div>
            <div v-if="auth.canOperate" class="rule-actions">
              <button class="btn btn-secondary btn-sm" @click="openRule(rule)">编辑</button>
              <button v-if="rule.enabled" class="btn btn-danger btn-sm" @click="disableRule(rule)">停用</button>
            </div>
          </article>
          <div v-if="!selected.rules.length" class="panel empty"><div class="empty-mark">规</div>该模板还没有规则</div>
        </div>
      </section>
      <section v-else class="panel empty"><div class="empty-mark">模</div>请选择或创建巡检模板</section>
    </div>

    <BaseModal v-model="templateModal" title="新建巡检模板" subtitle="模板用于组织一组可复用的巡检规则。">
      <div v-if="error" class="form-error">{{ error }}</div>
      <div class="field-row">
        <div class="field"><label>模板名称</label><input v-model.trim="templateForm.name" placeholder="例如：MySQL 中间件巡检" /></div>
        <div class="field"><label>模板编码</label><input v-model.trim="templateForm.code" class="mono" placeholder="mysql-middleware" /></div>
      </div>
      <div class="field"><label>模板说明</label><textarea v-model="templateForm.description" placeholder="描述覆盖范围和业务价值" /></div>
      <div class="field"><label>标签</label><input v-model="templateForm.tags" placeholder="mysql, middleware, production（逗号分隔）" /></div>
      <template #footer>
        <button class="btn btn-secondary" @click="templateModal = false">取消</button>
        <button class="btn btn-primary" :disabled="saving || !templateForm.name || !templateForm.code" @click="createTemplate">{{ saving ? '创建中…' : '创建模板' }}</button>
      </template>
    </BaseModal>

    <BaseModal v-model="ruleModal" :title="editingRuleId ? '编辑检查规则' : '添加检查规则'" subtitle="Prometheus 使用 PromQL；Alertmanager 与 Elasticsearch 使用 JSON 查询。" width="720px">
      <div v-if="error" class="form-error">{{ error }}</div>
      <div class="field-row">
        <div class="field"><label>规则名称</label><input v-model.trim="ruleForm.name" placeholder="例如：MySQL 连接数过高" /></div>
        <div class="field"><label>规则分类</label><input v-model.trim="ruleForm.category" placeholder="数据库" /></div>
      </div>
      <div class="field-row">
        <div class="field"><label>数据源</label><select v-model="ruleForm.data_source"><option value="prometheus">Prometheus</option><option value="alertmanager">Alertmanager</option><option value="elasticsearch">Elasticsearch</option></select></div>
        <div class="field"><label>风险等级</label><select v-model="ruleForm.severity"><option value="info">提示</option><option value="warning">风险</option><option value="critical">严重</option></select></div>
      </div>
      <div class="field">
        <label>查询表达式 / JSON</label>
        <textarea v-model="ruleForm.query" class="mono query-input" :placeholder="ruleForm.data_source === 'prometheus' ? 'sum(up == 0)' : ruleForm.data_source === 'alertmanager' ? '{&quot;labels&quot;:{&quot;severity&quot;:&quot;critical&quot;}}' : '{&quot;index&quot;:&quot;logs-*&quot;,&quot;query&quot;:{...}}'" />
      </div>
      <div class="field-row three">
        <div class="field"><label>聚合方式</label><select v-model="ruleForm.aggregation"><option value="max">最大值 max</option><option value="min">最小值 min</option><option value="avg">平均值 avg</option><option value="sum">求和 sum</option><option value="count">样本数 count</option></select></div>
        <div class="field"><label>比较运算</label><select v-model="ruleForm.comparison_operator"><option value="gt">大于 &gt;</option><option value="gte">大于等于 ≥</option><option value="lt">小于 &lt;</option><option value="lte">小于等于 ≤</option><option value="eq">等于 =</option><option value="ne">不等于 ≠</option></select></div>
        <div class="field"><label>告警阈值</label><input v-model="ruleForm.threshold" type="number" step="any" /></div>
      </div>
      <div class="field-row three">
        <div class="field"><label>规则权重</label><input v-model.number="ruleForm.weight" type="number" min="1" max="100" /></div>
        <div class="field"><label>时间窗口（秒）</label><input v-model.number="ruleForm.evaluation_window_seconds" type="number" min="30" /></div>
        <div class="field"><label>排序</label><input v-model.number="ruleForm.sort_order" type="number" min="0" /></div>
      </div>
      <div class="field"><label>规则说明</label><textarea v-model="ruleForm.description" /></div>
      <div class="field"><label>处置建议</label><textarea v-model="ruleForm.suggestion" placeholder="发现问题后建议执行的排查与修复动作" /></div>
      <template #footer>
        <button class="btn btn-secondary" @click="ruleModal = false">取消</button>
        <button class="btn btn-primary" :disabled="saving || !ruleForm.name || !ruleForm.query" @click="saveRule">{{ saving ? '保存中…' : '保存规则' }}</button>
      </template>
    </BaseModal>
    <Transition name="toast"><div v-if="toast" class="toast">{{ toast }}</div></Transition>
  </div>
</template>

<style scoped>
.template-layout { display: grid; grid-template-columns: 275px minmax(0, 1fr); gap: 16px; align-items: start; }
.template-list { padding: 9px; position: sticky; top: 84px; }
.list-head { display: flex; justify-content: space-between; padding: 10px 11px 13px; color: #748097; font-size: 12px; font-weight: 700; text-transform: uppercase; letter-spacing: .08em; }
.list-head strong { background: #eef2f8; color: #5c6b84; padding: 1px 7px; border-radius: 8px; }
.template-item { border: 0; background: transparent; border-radius: 9px; width: 100%; padding: 11px 10px; display: flex; align-items: center; gap: 10px; text-align: left; color: #4c5a73; }
.template-item:hover { background: #f6f8fc; }.template-item.active { background: #edf3ff; color: #245ec7; }
.template-mark { width: 34px; height: 34px; flex: 0 0 34px; border-radius: 9px; display: grid; place-items: center; background: #eef2f8; color: #6a7890; font-size: 12px; font-weight: 800; }
.template-item.active .template-mark { background: #dbe8ff; color: #2c66ce; }
.template-item > div { flex: 1; min-width: 0; }.template-item strong { display: block; font-size: 12px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.template-item small { display: block; color: #929cad; font-size: 12px; margin-top: 4px; }
.template-state { width: 6px; height: 6px; border-radius: 50%; background: #20ad7d; }.template-state.off { background: #a3acba; }
.template-detail { min-width: 0; }
.detail-head { padding: 22px 24px; display: flex; justify-content: space-between; align-items: flex-start; gap: 20px; margin-bottom: 18px; }
.detail-title { display: flex; align-items: center; gap: 10px; }.detail-title h2 { margin: 0; font-size: 19px; }
.detail-main > p { color: var(--muted); font-size: 12px; margin: 9px 0 13px; line-height: 1.65; }
.tags { display: flex; gap: 7px; flex-wrap: wrap; }.tags span { background: #f1f4f9; color: #68758d; border-radius: 6px; padding: 4px 7px; font-size: 12px; }.tags .code-tag { background: #eaf1fd; color: #4670b4; }
.rule-head { display: flex; justify-content: space-between; align-items: flex-end; margin: 0 3px 11px; }.rule-head h2 { margin: 0; font-size: 14px; }.rule-head p { margin: 4px 0 0; }
.rule-list { display: grid; gap: 10px; }
.rule-card { padding: 17px 18px; display: flex; gap: 15px; align-items: flex-start; }.rule-card.disabled { opacity: .62; }
.rule-order { font-family: "Cascadia Code", monospace; color: #8b98ad; font-size: 12px; padding-top: 2px; }
.rule-main { flex: 1; min-width: 0; }.rule-title { display: flex; align-items: center; gap: 7px; flex-wrap: wrap; }.rule-title h3 { margin: 0 4px 0 0; font-size: 12px; }
.severity-pill, .source-pill { font-size: 12px; font-weight: 700; padding: 3px 6px; border-radius: 5px; }.severity-pill.warning { color: #bb7811; background: #fff2dc; }.severity-pill.critical { color: #ba2e41; background: #fdebed; }.severity-pill.info { color: #65738b; background: #eef1f6; }
.source-pill { background: #eef4ff; color: #4471bb; text-transform: uppercase; }
.rule-main > p { color: #737f95; font-size: 12px; margin: 8px 0; }
.rule-expression { background: #101b32; border-radius: 7px; padding: 9px 11px; overflow: hidden; }.rule-expression code { color: #bcd2f3; font-size: 12px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; display: block; }
.rule-meta { display: flex; flex-wrap: wrap; gap: 15px; margin-top: 10px; color: #909bad; font-size: 12px; }.rule-meta b { color: #5e6b82; }
.rule-actions { display: flex; gap: 7px; }
.form-error { background: #fdecef; color: #b82f42; padding: 10px 12px; border-radius: 8px; font-size: 12px; margin-bottom: 15px; }
.field-row.three { grid-template-columns: repeat(3, 1fr); }
.query-input { min-height: 120px !important; font-size: 12px; }
.toast { position: fixed; top: 22px; right: 22px; background: #17223c; color: white; border-radius: 10px; padding: 12px 16px; z-index: 1000; font-size: 12px; box-shadow: var(--shadow); }
@media (max-width: 1000px) { .template-layout { grid-template-columns: 1fr; }.template-list { position: static; display: flex; overflow-x: auto; }.list-head { display: none; }.template-item { min-width: 210px; }.rule-card { flex-wrap: wrap; }.rule-actions { margin-left: 30px; } }
@media (max-width: 650px) { .field-row.three { grid-template-columns: 1fr; }.rule-order { display: none; } }
</style>
