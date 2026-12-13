<template>
  <el-card shadow="never">
    <template #header><div class="card-head"><b>{{t('录制任务')}}</b></div></template>
    <el-table ref="tableRef" :data="rows" stripe size="small" row-key="id"
      :expand-row-keys="expandedKeys" :empty-text="t('暂无录制任务')" @expand-change="onExpand">
      <el-table-column prop="source_name" :label="t('频道')" min-width="130" />
      <el-table-column :label="t('状态')" width="110">
        <template #default="{row}">
          <el-tag :type="tagType(row.status)">{{ displayStatus(row.status) }}</el-tag>
          <div class="subtext">{{ qualityText(row) }}</div>
        </template>
      </el-table-column>
      <el-table-column :label="t('引擎')" width="180"><template #default="{row}">{{ engineText(row.engine) }}</template></el-table-column>
      <el-table-column :label="t('文件大小')" width="110">
        <template #default="{row}">{{ formatSize(row.file_size ?? row.bytes_written) }}</template>
      </el-table-column>
      <el-table-column :label="t('媒体时长')" width="150">
        <template #default="{row}">
          {{ formatDuration(row.media_duration ?? row.actual_duration,locale.value) }}
          <span v-if="row.planned_duration" class="subtext"> / {{ t('计划') }} {{ formatDuration(row.planned_duration,locale.value) }}</span>
        </template>
      </el-table-column>
      <el-table-column prop="started_at" :label="t('开始时间')" min-width="165" />
      <el-table-column :label="t('操作')" min-width="250" fixed="right">
        <template #default="{row}">
          <div class="table-actions">
            <el-button v-if="['recording','paused','stopping'].includes(row.status)" link type="danger" @click="stop(row)">{{t('停止')}}</el-button>
            <el-button link type="danger" @click="remove(row,false)">{{t('删记录')}}</el-button>
            <el-button link type="danger" @click="remove(row,true)">{{t('删+文件')}}</el-button>
          </div>
        </template>
      </el-table-column>
      <el-table-column type="expand">
        <template #default="{row}">
          <div class="log-panel">
            <div class="log-toolbar">
              <span>{{ logInfo(row.id) }}</span>
              <div class="table-actions">
                <el-button v-if="logs[row.id]?.start > 0" link type="primary" :loading="logs[row.id]?.loading" @click="loadOlder(row.id)">{{t('更早日志')}}</el-button>
                <el-button v-if="logs[row.id]?.start + logs[row.id]?.lines?.length < logs[row.id]?.total" link type="primary" :loading="logs[row.id]?.loading" @click="loadNewer(row.id)">{{t('更新日志')}}</el-button>
              </div>
            </div>
            <pre>{{ logs[row.id]?.lines?.join('\n') || t('暂无日志') }}</pre>
            <div v-if="row.error" class="error-text">{{ row.error }}</div>
          </div>
        </template>
      </el-table-column>
    </el-table>
  </el-card>
</template>
<script setup>
import { inject, onMounted, ref, watch } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { api, formatDuration, formatSize, statusText } from '../lib/api'
const t=inject('t',x=>x)
const locale=inject('locale',{value:'zh-CN'})
const props=defineProps({refreshToken:{type:Number,default:0}}),emit=defineEmits(['refresh'])
const rows=ref([]),logs=ref({}),expandedKeys=ref([]),tableRef=ref()
async function load(){try{rows.value=await api('/recordings')}catch(e){ElMessage.error(e.message)}}
function logInfo(id){const x=logs.value[id];return x?`${t('日志')} ${x.start+1}-${x.start+x.lines.length} / ${x.total} ${t('行')}`:t('正在读取日志…')}
async function fetchLog(id,query,mode='replace'){
  const old=logs.value[id]||{lines:[],start:0,total:0}
  logs.value={...logs.value,[id]:{...old,loading:true}}
  try{
    const d=await api(`/recordings/${id}/logs?${query}`)
    let next
    if(mode==='prepend')next={lines:[...d.lines,...old.lines],start:d.start,total:d.total}
    else if(mode==='append')next={lines:[...old.lines,...d.lines],start:old.start,total:d.total}
    else next={lines:d.lines,start:d.start,total:d.total}
    logs.value={...logs.value,[id]:{...next,loading:false}}
  }catch(e){logs.value={...logs.value,[id]:{...old,loading:false}};ElMessage.error(e.message)}
}
async function refreshOpenLogs(){for(const id of expandedKeys.value)await fetchLog(id,'tail=500')}
async function loadOlder(id){const x=logs.value[id];if(!x||x.start<=0)return;const size=Math.max(500,x.lines.length);await fetchLog(id,`offset=${Math.max(0,x.start-size)}&limit=${size}`,'prepend')}
async function loadNewer(id){const x=logs.value[id];if(!x)return;const next=x.start+x.lines.length;if(next>=x.total){await fetchLog(id,'tail=500');return}await fetchLog(id,`offset=${next}&limit=500`,'append')}
async function stop(r){try{await api(`/recordings/${r.id}/stop`,{method:'POST'});r.status='stopping';ElMessage.success(t('停止请求已发送'));await load();emit('refresh')}catch(e){ElMessage.error(e.message)}}
async function remove(r,del){try{await ElMessageBox.confirm(del?t('同时删除录像文件？'):t('只删除录制记录，不删除录像文件？'),t('确认操作'),{type:'warning'});await api(`/recordings/${r.id}?delete_file=${del}`,{method:'DELETE'});ElMessage.success(t('已删除'));await load();emit('refresh')}catch(e){if(e!=='cancel')ElMessage.error(e.message)}}
async function onExpand(r,expandedRows){
  expandedKeys.value=Array.isArray(expandedRows)?expandedRows.map(x=>x.id):[]
  if(!expandedKeys.value.includes(r.id))return
  await fetchLog(r.id,'tail=500')
}
function engineText(value){
  if(!value)return '—'
  if(value==='HLS 原始 TS 分片下载 · 不解码')return t('HLS 原始 TS 分片下载 · 不解码')
  if(value==='FFmpeg RTSP/TCP · 实时合并')return t('FFmpeg RTSP/TCP · 实时合并')
  if(value==='FFmpeg HTTP · 实时合并')return t('FFmpeg HTTP · 实时合并')
  return value
}
function displayStatus(s){return t(({recording:'录制中',paused:'已暂停',stopping:'停止中',completed:'已完成',stopped:'已停止',error:'错误',interrupted:'异常中断',partial:'录制不完整'})[s]||statusText(s))}
function tagType(s){return s==='recording'?'success':s==='paused'?'warning':['error','interrupted','partial'].includes(s)?'danger':s==='stopping'?'warning':'info'}
function qualityText(r){const q=r.quality?.ts||{};return t(q.sync_errors||q.continuity_errors?'TS 存在警告':r.quality?'已检测':'待检测')}
watch(()=>props.refreshToken,async()=>{await load();await refreshOpenLogs()})
onMounted(load)
</script>
