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
        <h1>系统管理</h1>
        <p>管理巡检依赖的数据连接与消息通知，让平台接入保持清晰、可靠。</p>
      </div>
    </div>
    <nav class="section-tabs panel" aria-label="系统管理目录">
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
:deep(.page-head h1) { letter-spacing: -.03em; }
:deep(.page-head p) { max-width: 620px; line-height: 1.7; }
.section-tabs {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 10px;
  padding: 8px;
  margin-bottom: 22px;
  background: linear-gradient(135deg, rgba(255,255,255,.94), rgba(246,250,255,.94));
  box-shadow: 0 10px 32px rgba(37, 67, 119, .06);
}
.section-tabs button {
  border: 0;
  border-radius: 12px;
  background: transparent;
  padding: 15px 17px;
  display: flex;
  align-items: center;
  gap: 13px;
  text-align: left;
  color: #68758c;
  transition: background .2s ease, box-shadow .2s ease, color .2s ease;
}
.section-tabs button:hover { background: #f5f8fd; }
.section-tabs button.active {
  background: linear-gradient(135deg, #eaf2ff, #f3f8ff);
  color: #275fca;
  box-shadow: inset 0 0 0 1px rgba(116, 155, 225, .26), 0 6px 18px rgba(43, 103, 232, .08);
}
.section-tabs button > span {
  width: 40px;
  height: 40px;
  flex: 0 0 40px;
  border-radius: 12px;
  display: grid;
  place-items: center;
  background: linear-gradient(145deg, #f1f4f9, #e9eef6);
  color: #77859c;
  font-size: 12px;
  font-weight: 800;
}
.section-tabs button.active > span {
  background: linear-gradient(145deg, #3d79ed, #4f92fa);
  color: white;
  box-shadow: 0 6px 15px rgba(49, 110, 229, .22);
}
.section-tabs strong { display: block; font-size: 13px; }
.section-tabs small { display: block; margin-top: 5px; color: #8d98aa; font-size: 12px; line-height: 1.45; }
@media (max-width: 700px) {
  .section-tabs { grid-template-columns: 1fr; }
}
</style>
