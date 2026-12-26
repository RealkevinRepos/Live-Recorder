<template>
  <el-tooltip :content="`${labels[mode]}（${t('点击切换主题')}）`" placement="bottom">
    <button class="theme-toggle" type="button" :aria-label="`${labels[mode]} · ${t('点击切换')}${t('主题')}`" @click="cycle">
      <svg v-if="mode === 'light'" class="sun-icon" viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="4"/><path d="M12 2v2m0 16v2M4.93 4.93l1.42 1.42m11.3 11.3 1.42 1.42M2 12h2m16 0h2M4.93 19.07l1.42-1.42m11.3-11.3 1.42-1.42"/></svg>
      <svg v-else-if="mode === 'dark'" class="moon-icon" viewBox="0 0 24 24" aria-hidden="true"><path d="M20.4 15.4A8.8 8.8 0 0 1 8.6 3.6 8.9 8.9 0 1 0 20.4 15.4Z"/></svg>
      <svg v-else class="auto-icon" viewBox="0 0 24 24" aria-hidden="true"><path class="auto-sun" d="M12 3a9 9 0 0 0 0 18V3Z"/><path class="auto-moon" d="M12 3a9 9 0 0 1 0 18"/><path d="M12 1v22"/></svg>
    </button>
  </el-tooltip>
</template>
<script setup>
import { inject, computed, onMounted, onBeforeUnmount, ref } from 'vue'
const t=inject('t',x=>x)
const labels = computed(() => ({ light: t('浅色模式'), dark: t('深色模式'), auto: t('跟随系统') }))
const mode = ref('auto')
const media = window.matchMedia?.('(prefers-color-scheme: dark)')
function apply(save = true) {
  const resolved = mode.value === 'auto' ? (media?.matches ? 'dark' : 'light') : mode.value
  document.documentElement.dataset.theme = resolved
  document.documentElement.dataset.themeMode = mode.value
  if (save) { try { localStorage.setItem('live-recorder-theme', mode.value) } catch {} }
}
function cycle() { mode.value = ({ auto: 'light', light: 'dark', dark: 'auto' })[mode.value]; apply(true) }
function systemChanged() { if (mode.value === 'auto') apply(false) }
onMounted(() => { try { mode.value = localStorage.getItem('live-recorder-theme') || 'auto' } catch {} apply(false); media?.addEventListener?.('change', systemChanged) })
onBeforeUnmount(() => media?.removeEventListener?.('change', systemChanged))
</script>
