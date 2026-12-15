<script setup lang="ts">
defineProps<{
  modelValue: boolean
  title: string
  subtitle?: string
  width?: string
}>()

const emit = defineEmits<{
  'update:modelValue': [value: boolean]
}>()

function close() {
  emit('update:modelValue', false)
}
</script>

<template>
  <Teleport to="body">
    <Transition name="modal">
      <div v-if="modelValue" class="modal-backdrop" @mousedown.self="close">
        <section class="modal-card" :style="{ maxWidth: width || '580px' }">
          <header class="modal-head">
            <div>
              <h2>{{ title }}</h2>
              <p v-if="subtitle">{{ subtitle }}</p>
            </div>
            <button class="modal-close" aria-label="关闭" @click="close">×</button>
          </header>
          <div class="modal-body">
            <slot />
          </div>
          <footer v-if="$slots.footer" class="modal-footer">
            <slot name="footer" />
          </footer>
        </section>
      </div>
    </Transition>
  </Teleport>
</template>

<style scoped>
.modal-backdrop {
  position: fixed;
  inset: 0;
  z-index: 900;
  background: rgba(8, 16, 34, 0.58);
  backdrop-filter: blur(3px);
  display: grid;
  place-items: center;
  padding: 20px;
}
.modal-card {
  width: 100%;
  max-height: calc(100vh - 40px);
  background: white;
  border-radius: 17px;
  box-shadow: 0 30px 80px rgba(7, 16, 35, 0.3);
  overflow: hidden;
  display: flex;
  flex-direction: column;
}
.modal-head {
  padding: 22px 24px 18px;
  border-bottom: 1px solid var(--line);
  display: flex;
  justify-content: space-between;
  gap: 16px;
}
.modal-head h2 { margin: 0; font-size: 18px; }
.modal-head p { margin: 6px 0 0; color: var(--muted); font-size: 12px; line-height: 1.5; }
.modal-close {
  border: 0;
  width: 32px;
  height: 32px;
  border-radius: 9px;
  background: #f1f4f9;
  color: #65728a;
  font-size: 22px;
  line-height: 1;
}
.modal-body { padding: 22px 24px; overflow-y: auto; }
.modal-footer {
  padding: 15px 24px;
  border-top: 1px solid var(--line);
  display: flex;
  justify-content: flex-end;
  gap: 10px;
  background: #fbfcfe;
}
.modal-enter-active, .modal-leave-active { transition: opacity .18s ease; }
.modal-enter-active .modal-card, .modal-leave-active .modal-card { transition: transform .18s ease; }
.modal-enter-from, .modal-leave-to { opacity: 0; }
.modal-enter-from .modal-card, .modal-leave-to .modal-card { transform: translateY(12px) scale(.98); }
</style>

