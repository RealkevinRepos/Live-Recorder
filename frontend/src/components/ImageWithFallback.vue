<template>
  <img :src="currentSrc" :alt="alt" :class="className" @error="useFallback" />
</template>

<script setup>
import { ref, watch } from 'vue'

const props = defineProps({
  src: { type: String, default: '' },
  fallback: { type: String, default: '/static/default-logo.svg' },
  alt: { type: String, default: '' },
  className: { type: String, default: '' }
})

const currentSrc = ref(props.src || props.fallback)
watch(() => props.src, value => {
  currentSrc.value = value || props.fallback
})
function useFallback() {
  if (currentSrc.value !== props.fallback) currentSrc.value = props.fallback
}
</script>
