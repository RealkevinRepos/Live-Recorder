<template><el-card shadow="never"><template #header><div class="card-head"><b>{{t('录像文件')}}（{{rows.length}}）</b></div></template><el-table :data="rows" stripe size="small" :empty-text="t('暂无录像文件')"><el-table-column prop="name" :label="t('文件名')" min-width="230"/><el-table-column prop="path" :label="t('相对路径')" min-width="260"/><el-table-column :label="t('大小')" width="120"><template #default="{row}">{{formatSize(row.size)}}</template></el-table-column><el-table-column prop="modified" :label="t('修改时间')" min-width="180"/><el-table-column :label="t('操作')" width="160" fixed="right"><template #default="{row}"><div class="table-actions file-actions"><el-button link type="primary" @click="download(row)">{{t('下载')}}</el-button><el-button link type="danger" @click="remove(row)">{{t('删除')}}</el-button></div></template></el-table-column></el-table></el-card></template>
<script setup>
import { inject, onMounted, ref, watch } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { api, formatSize } from '../lib/api'
const t=inject('t',x=>x)
const props=defineProps({refreshToken:{type:Number,default:0}}),emit=defineEmits(['refresh']),rows=ref([])
async function load(){try{rows.value=await api('/files')}catch(e){ElMessage.error(e.message)}}
function download(r){location.href='/api/files/download?path='+encodeURIComponent(r.path)}
async function remove(r){try{await ElMessageBox.confirm(`${t('确定删除录像文件')}“${r.name}”？${t('此操作不可恢复。')}`,t('确认删除'),{type:'warning'});await api('/files?path='+encodeURIComponent(r.path),{method:'DELETE'});ElMessage.success(t('文件已删除'));await load();emit('refresh')}catch(e){if(e!=='cancel')ElMessage.error(e.message)}}
watch(()=>props.refreshToken,()=>load());onMounted(load)
</script>
