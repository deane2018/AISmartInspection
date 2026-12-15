<script setup lang="ts">
import { useRoute, useRouter } from 'vue-router'

const route = useRoute()
const router = useRouter()

const tabs = [
  {
    to: '/settings/data-sources',
    label: '观测数据源',
    description: 'Prometheus、Alertmanager 与 Elasticsearch 连接配置',
    mark: '源',
  },
  {
    to: '/settings/channels',
    label: '通知渠道',
    description: '企业微信与钉钉机器人及通知策略',
    mark: '通',
  },
]
</script>

<template>
  <div>
    <div class="page-head">
      <div>
        <h1>系统集成</h1>
        <p>统一管理巡检依赖的观测数据源与通知渠道。</p>
      </div>
    </div>
    <nav class="section-tabs panel" aria-label="系统集成目录">
      <button
        v-for="tab in tabs"
        :key="tab.to"
        :class="{ active: route.path === tab.to }"
        @click="router.push(tab.to)"
      >
        <span>{{ tab.mark }}</span>
        <div>
          <strong>{{ tab.label }}</strong>
          <small>{{ tab.description }}</small>
        </div>
      </button>
    </nav>
    <router-view />
  </div>
</template>

<style scoped>
.section-tabs {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 4px;
  padding: 5px;
  margin-bottom: 18px;
}
.section-tabs button {
  border: 0;
  border-radius: 10px;
  background: transparent;
  padding: 12px 14px;
  display: flex;
  align-items: center;
  gap: 11px;
  text-align: left;
  color: #68758c;
}
.section-tabs button:hover { background: #f5f8fd; }
.section-tabs button.active { background: #edf3ff; color: #255fca; box-shadow: inset 0 0 0 1px #d7e4fc; }
.section-tabs button > span {
  width: 34px;
  height: 34px;
  flex: 0 0 34px;
  border-radius: 9px;
  display: grid;
  place-items: center;
  background: #f0f3f8;
  color: #77859c;
  font-size: 10px;
  font-weight: 800;
}
.section-tabs button.active > span { background: #dbe8ff; color: #2e67cb; }
.section-tabs strong { display: block; font-size: 12px; }
.section-tabs small { display: block; margin-top: 4px; color: #909bad; font-size: 9px; }
@media (max-width: 700px) {
  .section-tabs { grid-template-columns: 1fr; }
}
</style>
