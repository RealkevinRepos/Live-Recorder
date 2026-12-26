<template>
  <div class="panel-stack">
    <el-card shadow="never">
      <template #header>
        <div class="card-head">
          <b>{{t('录制实时监控')}}</b>
          <el-tag size="small" :type="runtime.active_recordings ? 'success' : 'info'">{{runtime.active_recordings ? t('实时采样中') : t('当前没有正在录制的任务')}}</el-tag>
        </div>
      </template>
      <el-table :data="runtime.tasks || []" size="small" stripe>
        <el-table-column prop="source_name" :label="t('频道')" min-width="130" show-overflow-tooltip />
        <el-table-column prop="protocol" :label="t('协议')" width="85" />
        <el-table-column :label="t('运行状态')" min-width="110"><template #default="{row}">{{t(row.state || '等待媒体数据')}}</template></el-table-column>
        <el-table-column :label="t('已写入')" min-width="100"><template #default="{row}">{{formatBytes(row.bytes_written)}}</template></el-table-column>
        <el-table-column :label="t('实时写入速度')" min-width="110"><template #default="{row}">{{formatRate(row.throughput_bps)}}</template></el-table-column>
        <el-table-column :label="t('录制时长')" min-width="90"><template #default="{row}">{{formatElapsed(row.elapsed_seconds)}}</template></el-table-column>
        <el-table-column :label="t('连接次数')" width="85"><template #default="{row}">{{row.connection_attempts || '—'}}</template></el-table-column>
        <template #empty><el-empty :description="t('开始录制后显示各协议的实时数据；速度为近期文件写入速度。')" :image-size="64" /></template>
      </el-table>
    </el-card>

    <el-card shadow="never">
      <template #header>
        <div class="card-head">
          <b>{{t('HLS 分片资源监控')}}</b>
          <el-tag size="small" :type="runtime.active_hls_tasks ? 'success' : 'info'">{{runtime.active_hls_tasks ? t('实时采样中') : t('当前无 HLS 录制')}}</el-tag>
        </div>
      </template>
      <template v-if="runtime.active_hls_tasks">
        <el-descriptions :column="2" border>
          <el-descriptions-item :label="t('HLS 录制频道数')">{{runtime.active_hls_tasks}}</el-descriptions-item>
          <el-descriptions-item :label="t('正在下载分片')">{{runtime.active_downloads ?? 0}}</el-descriptions-item>
          <el-descriptions-item :label="t('等待缓存预算的 Worker')">{{runtime.workers_waiting_payload ?? 0}}</el-descriptions-item>
          <el-descriptions-item :label="t('频道队列中等待下载')">{{runtime.queued_downloads ?? 0}} / {{runtime.per_channel_queue_limit ?? 0}}</el-descriptions-item>
          <el-descriptions-item :label="t('已下载、等待顺序写入')">{{runtime.waiting_write ?? 0}}</el-descriptions-item>
          <el-descriptions-item :label="t('全局待处理名额')">{{runtime.global_pending_used ?? 0}} / {{runtime.global_pending_limit ?? 0}}</el-descriptions-item>
          <el-descriptions-item :label="t('全局缓存占用 / 预算')">{{formatBytes(runtime.global_payload_used ?? 0)}} / {{formatBytes(runtime.global_payload_limit ?? 0)}}</el-descriptions-item>
          <el-descriptions-item :label="t('分片写入耗时')">{{runtime.write_avg_ms ?? 0}} ms {{t('平均')}} / {{runtime.write_max_ms ?? 0}} ms {{t('峰值')}}</el-descriptions-item>
          <el-descriptions-item :label="t('队列/结果缓冲满载次数')">{{runtime.queue_full_events ?? 0}}</el-descriptions-item>
          <el-descriptions-item :label="t('待处理名额等待次数')">{{runtime.pending_slot_waits ?? 0}}</el-descriptions-item>
          <el-descriptions-item :label="t('缓存预算等待次数')">{{runtime.payload_budget_waits ?? runtime.payload_slot_waits ?? 0}}</el-descriptions-item>
          <el-descriptions-item :label="t('累计等待时间')">{{runtime.pending_wait_ms ?? 0}} ms / {{runtime.payload_budget_wait_ms ?? runtime.payload_wait_ms ?? 0}} ms</el-descriptions-item>
        </el-descriptions>
        <div class="subtext monitor-note">{{t('统计说明：缓存占用按分片实际字节数动态核算；下载中的分片按响应长度预留，未知长度按单片安全上限预留，写入完成后释放。等待次数和写入耗时仅统计当前仍在运行的录制会话。')}}</div>
      </template>
      <el-empty v-else :description="t('录制停止后实时资源数据会清空，完整停止前数据已写入监控日志。')" :image-size="64" />
      <el-divider />
      <div class="monitor-log-toolbar">
        <div>
          <b>{{t('HLS 监控日志')}}</b>
          <div class="subtext">{{t('日志按日期分别保存，保留最近 7 天；可以选择日期下载。')}}</div>
        </div>
        <div class="toolbar">
          <el-select v-model="selectedLogDate" :placeholder="t('选择日志日期')" clearable style="width:170px" size="small">
            <el-option v-for="day in logDates" :key="day" :label="day" :value="day" />
          </el-select>
          <el-button :disabled="!selectedLogDate" @click="downloadMonitorLog">{{t('下载监控日志')}}</el-button>
        </div>
      </div>
    </el-card>
  </div>
</template>

<script setup>
import { inject, onMounted, onBeforeUnmount, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { api } from '../lib/api'
const t=inject('t',x=>x)
const runtime=ref({active_recordings:0,active_hls_tasks:0,tasks:[]})
const logDates=ref([])
const selectedLogDate=ref('')
let runtimeTimer=null,logDaysTimer=null
const formatBytes=n=>{n=Number(n||0);return n>=1073741824?(n/1073741824).toFixed(2)+' GB':n>=1048576?(n/1048576).toFixed(1)+' MB':n>=1024?(n/1024).toFixed(0)+' KB':n+' B'}
const formatRate=n=>{n=Number(n||0);return n>=1048576?(n/1048576).toFixed(2)+' MB/s':n>=1024?(n/1024).toFixed(1)+' KB/s':n.toFixed(0)+' B/s'}
const formatElapsed=n=>{n=Math.max(0,Math.floor(Number(n||0)));const h=Math.floor(n/3600),m=Math.floor(n%3600/60),s=n%60;return h?`${h}h ${m}m`:m?`${m}m ${s}s`:`${s}s`}
async function loadRuntime(){
  try{
    const next=await api('/runtime-stats')
    runtime.value={...next,tasks:Array.isArray(next.tasks)?next.tasks:[]}
  }catch(e){runtime.value={active_recordings:0,active_hls_tasks:0,tasks:[]}}
}
async function loadLogDates(){
  try{
    const result=await api('/runtime-stats/log-days')
    logDates.value=Array.isArray(result.dates)?result.dates:[]
    if(!selectedLogDate.value||!logDates.value.includes(selectedLogDate.value))selectedLogDate.value=logDates.value[0]||''
  }catch(e){/* The recording page remains usable when diagnostics are unavailable. */}
}
function downloadMonitorLog(){
  if(!selectedLogDate.value)return ElMessage.warning(t('暂无可下载的监控日志'))
  window.location.href=`/api/runtime-stats/logs?date=${encodeURIComponent(selectedLogDate.value)}`
}
onMounted(async()=>{await Promise.all([loadRuntime(),loadLogDates()]);runtimeTimer=window.setInterval(loadRuntime,2000);logDaysTimer=window.setInterval(loadLogDates,60000)})
onBeforeUnmount(()=>{if(runtimeTimer)window.clearInterval(runtimeTimer);if(logDaysTimer)window.clearInterval(logDaysTimer)})
</script>
