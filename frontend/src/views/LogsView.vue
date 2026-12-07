<template><el-card shadow="never"><template #header><div class="card-head"><b>{{t('系统日志 · 最近 250 行')}}</b></div></template><pre class="system-log">{{lines.join('\n')||t('暂无日志')}}</pre></el-card></template>
<script setup>
import { inject, onMounted, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import { api } from '../lib/api'
const t=inject('t',x=>x)
const props=defineProps({refreshToken:{type:Number,default:0}}),lines=ref([])
async function load(){try{const r=await api('/logs');lines.value=r.lines||[]}catch(e){ElMessage.error(e.message)}}
watch(()=>props.refreshToken,load);onMounted(load)
</script>
