<script setup lang="ts">
defineProps<{
  label: string
  value: string | number
  hint?: string
  tone?: 'blue' | 'green' | 'amber' | 'red'
  mark?: string
}>()
</script>

<template>
  <article class="kpi panel" :class="`kpi-${tone || 'blue'}`">
    <div class="kpi-top">
      <span>{{ label }}</span>
      <span class="kpi-mark">{{ mark || '·' }}</span>
    </div>
    <strong>{{ value }}</strong>
    <p>{{ hint || '&nbsp;' }}</p>
  </article>
</template>

<style scoped>
.kpi {
  padding: 18px 19px;
  position: relative;
  overflow: hidden;
}
.kpi::after {
  content: "";
  position: absolute;
  width: 90px;
  height: 90px;
  border-radius: 50%;
  right: -38px;
  bottom: -54px;
  background: var(--accent);
  opacity: .08;
}
.kpi-top { display: flex; align-items: center; justify-content: space-between; color: var(--muted); font-size: 12px; }
.kpi-mark {
  width: 28px;
  height: 28px;
  border-radius: 9px;
  background: color-mix(in srgb, var(--accent) 12%, white);
  color: var(--accent);
  display: grid;
  place-items: center;
  font-weight: 800;
}
strong { font-size: 28px; display: block; margin: 12px 0 4px; letter-spacing: -.8px; }
p { margin: 0; color: var(--muted); font-size: 12px; min-height: 16px; }
.kpi-blue { --accent: #2b67e8; }
.kpi-green { --accent: #17a673; }
.kpi-amber { --accent: #e89a24; }
.kpi-red { --accent: #df4759; }
</style>

