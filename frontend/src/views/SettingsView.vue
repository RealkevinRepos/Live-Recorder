<template>
  <div class="panel-stack">
    <UpdateCenter settings />
    <el-card shadow="never">
      <template #header><b>{{t('运行环境')}}</b></template>
      <el-descriptions :column="2" border>
        <el-descriptions-item :label="t('版本')">{{health.version||'—'}}</el-descriptions-item>
        <el-descriptions-item :label="t('时区')">{{health.timezone||'—'}}</el-descriptions-item>
        <el-descriptions-item :label="t('正在录制')">{{health.running??'—'}}</el-descriptions-item>
        <el-descriptions-item label="FFmpeg">{{health.engines?.ffmpeg?t('可用'):t('不可用')}}</el-descriptions-item>
        <el-descriptions-item label="FFprobe">{{health.engines?.ffprobe?t('可用'):t('不可用')}}</el-descriptions-item>
        <el-descriptions-item :label="t('最大并发')">{{health.max_concurrent===0?t('不限'):(health.max_concurrent??'—')}}</el-descriptions-item>
      </el-descriptions>
    </el-card>

    <el-card shadow="never">
      <template #header><b>{{t('服务设置')}}</b></template>
      <el-descriptions :column="1" border class="settings-descriptions">
        <el-descriptions-item :label="t('Web 管理端口')">
          <div class="settings-value-row">
            <el-input-number v-model="port" :min="1024" :max="65535" :disabled="!portEditable" />
            <span class="subtext">{{portEditable?t('修改端口后需要重启服务才会生效。'):t('当前运行方式不支持在此修改服务端口。')}}</span>
          </div>
        </el-descriptions-item>
        <el-descriptions-item :label="t('录像保存目录')">
          <div class="settings-value-row settings-directory-row">
            <el-input v-model="recordDir" :placeholder="t('例如 D:\\LiveRecordings')" />
            <span class="subtext">{{t('只影响新开始的录制任务；已有录像不会自动移动。')}}</span>
          </div>
        </el-descriptions-item>
      </el-descriptions>
    </el-card>

    <el-card shadow="never">
      <template #header><b>{{t('录制设置')}}</b></template>
      <el-descriptions :column="1" border class="settings-descriptions">
        <el-descriptions-item :label="t('HTTP 录制模式')">
          <div class="settings-value-row">
            <el-select v-model="httpMode" style="width:210px">
              <el-option value="remux" :label="t('FFmpeg 实时合并')"/>
              <el-option value="raw" :label="t('原始 TS 直写')"/>
            </el-select>
            <span class="subtext">{{t('建议实时合并；更改仅影响新录制任务。')}}</span>
          </div>
        </el-descriptions-item>
        <el-descriptions-item :label="t('最大并发录制任务')">
          <div class="settings-value-row"><el-input-number v-model="limit" :min="0" :max="100"/><span class="subtext">{{t('0 表示不限制；仅影响之后启动的录制任务。')}}</span></div>
        </el-descriptions-item>
        <el-descriptions-item :label="t('单频道分片下载并发数')">
          <div class="settings-value-row"><el-input-number v-model="hlsWorkers" :min="1" :max="12"/><span class="subtext">{{t('每个 HLS 频道同时下载的分片数。')}}</span></div>
        </el-descriptions-item>
        <el-descriptions-item :label="t('全局 HLS 缓存预算 (MB)')">
          <div class="settings-value-row"><el-input-number v-model="bufferMb" :min="128" :max="2048" :step="64"/><span class="subtext">{{t('按分片实际字节数动态分配；所有 HLS 录制任务共享。')}}</span></div>
        </el-descriptions-item>
        <el-descriptions-item :label="t('全局待处理名额上限')">
          <div class="settings-value-row"><el-input-number v-model="queueLimit" :min="1" :max="256"/><span class="subtext">{{t('限制所有 HLS 频道的排队、下载和待写入分片总量。')}}</span></div>
        </el-descriptions-item>
        <el-descriptions-item :label="t('单频道待处理分片上限')">
          <div class="settings-value-row"><el-input-number v-model="perChannelQueue" :min="1" :max="18"/><span class="subtext">{{t('限制单个 HLS 频道的排队、下载中和等待顺序写入的分片总量。')}}</span></div>
        </el-descriptions-item>
        <el-descriptions-item :label="t('前端日志显示缓存')">
          <div class="settings-value-row"><el-input-number v-model="logCache" :min="20" :max="1000"/><span class="subtext">{{t('仅限制页面显示的日志行数，不删除磁盘上的日志文件。')}}</span></div>
        </el-descriptions-item>
      </el-descriptions>
      <div class="settings-footer">
        <span class="subtext">{{t('HLS 缓存与队列容量需要停止所有录制后才能修改；并发和日志显示设置会应用于后续任务或页面刷新。')}}</span>
        <el-button :loading="saving" @click="save">{{t('保存设置')}}</el-button>
      </div>
    </el-card>
  </div>
</template>
<script setup>
import { inject, onMounted, ref } from 'vue'
import UpdateCenter from '../components/UpdateCenter.vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { api, json } from '../lib/api'
const t=inject('t',x=>x)
const props=defineProps({health:{type:Object,default:()=>({})}}),emit=defineEmits(['refresh'])
const httpMode=ref('remux')
const limit=ref(0),hlsWorkers=ref(3),bufferMb=ref(512),queueLimit=ref(18),perChannelQueue=ref(18),logCache=ref(100),recordDir=ref(''),port=ref(8088),portEditable=ref(false),saving=ref(false)
onMounted(async()=>{try{const r=await api('/settings');httpMode.value=r.http_record_mode||'remux';limit.value=r.max_concurrent??0;hlsWorkers.value=r.hls_workers_per_channel??3;bufferMb.value=r.hls_global_buffer_mb??512;queueLimit.value=r.hls_global_queue??18;perChannelQueue.value=r.hls_per_channel_queue??18;logCache.value=r.frontend_log_cache??100;recordDir.value=r.record_dir||'';port.value=r.listen_port??8088;portEditable.value=!!r.port_editable}catch(e){ElMessage.error(e.message)}})
async function save(){saving.value=true;try{const r=await api('/settings',json('PUT',{http_record_mode:httpMode.value,max_concurrent:limit.value,hls_workers_per_channel:hlsWorkers.value,hls_global_buffer_mb:bufferMb.value,hls_global_queue:queueLimit.value,hls_per_channel_queue:perChannelQueue.value,frontend_log_cache:logCache.value,record_dir:recordDir.value,...(portEditable.value?{listen_port:port.value}:{})}));ElMessage.success(t('设置已保存'));emit('refresh');if(r.restart_required){await ElMessageBox.alert(`${t('端口已保存为')} ${r.listen_port}。${t('请退出并重新启动 Live Recorder，之后从')} http://127.0.0.1:${r.listen_port} ${t('访问。')}`,t('需要重启服务'),{confirmButtonText:t('知道了')})}}catch(e){ElMessage.error(e.message)}finally{saving.value=false}}
</script>
