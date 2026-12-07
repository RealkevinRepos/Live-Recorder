<template>
  <div class="panel-stack">
    <el-card shadow="never">
      <template #header><b>{{t('运行环境')}}</b></template>
      <el-descriptions :column="2" border>
        <el-descriptions-item :label="t('版本')">{{health.version||'—'}}</el-descriptions-item>
        <el-descriptions-item :label="t('时区')">{{health.timezone||'—'}}</el-descriptions-item>
        <el-descriptions-item :label="t('正在录制')">{{health.running??'—'}}</el-descriptions-item>
        <el-descriptions-item label="FFmpeg">{{health.engines?.ffmpeg?t('可用'):t('不可用')}}</el-descriptions-item>
        <el-descriptions-item label="FFprobe">{{health.engines?.ffprobe?t('可用'):t('不可用')}}</el-descriptions-item>
        <el-descriptions-item :label="t('最大并发')">{{health.max_concurrent??'不限'}}</el-descriptions-item>
      </el-descriptions>
    </el-card>
    <el-card shadow="never">
      <template #header><b>{{t('服务设置')}}</b></template>
      <el-form label-position="top">
        <el-form-item :label="t('Web 管理端口')">
          <el-input-number v-model="port" :min="1024" :max="65535" :disabled="!portEditable" />
          <div class="subtext">{{portEditable?t('修改后需要重启 Live Recorder 服务才能生效。'):t('Docker 部署请在 Container Manager 的端口映射中修改外部端口。')}}</div>
        </el-form-item>
        <el-form-item :label="t('录像保存目录')">
          <el-input v-model="recordDir" :placeholder="t('例如 D:\\LiveRecordings')" />
          <div class="subtext">{{t('只影响新开始的录制任务，不会自动移动已有录像。')}}</div>
        </el-form-item>
      </el-form>
    </el-card>
    <el-card shadow="never">
      <template #header><b>{{t('录制设置')}}</b></template>
      <el-form label-position="top">
        <el-form-item :label="t('最大并发录制任务')">
          <el-input-number v-model="limit" :min="0" :max="100" />
          <div class="subtext">{{t('0 表示不限制；修改后对新启动的任务生效。')}}</div>
        </el-form-item>
        <el-form-item :label="t('单频道分片下载并发数')"><el-input-number v-model="hlsWorkers" :min="1" :max="12" /></el-form-item>
        <el-form-item :label="t('全局下载缓存上限')"><el-input-number v-model="bufferMb" :min="128" :max="2048" :step="128"/><div class="subtext">{{t('MB；每个分片按 128MB 预留，所有录制任务共享。')}}</div></el-form-item>
        <el-form-item :label="t('全局待写入队列上限')"><el-input-number v-model="queueLimit" :min="1" :max="256"/><div class="subtext">{{t('包括排队、下载中和等待顺序写入的分片。')}}</div></el-form-item>
        <el-form-item :label="t('前端日志显示缓存')"><el-input-number v-model="logCache" :min="20" :max="1000"/><div class="subtext">{{t('条；只限制前端读取窗口，不截断磁盘日志。')}}</div></el-form-item>
        <el-button type="primary" :loading="saving" @click="save">{{t('保存设置')}}</el-button>
      </el-form>
    </el-card>
  </div>
</template>
<script setup>
import { inject, onMounted, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { api, json } from '../lib/api'
const t=inject('t',x=>x)
const props=defineProps({health:{type:Object,default:()=>({})}}),emit=defineEmits(['refresh'])
const limit=ref(0),hlsWorkers=ref(3),bufferMb=ref(512),queueLimit=ref(18),logCache=ref(100),recordDir=ref(''),port=ref(8088),portEditable=ref(false),saving=ref(false)
onMounted(async()=>{try{const r=await api('/settings');limit.value=r.max_concurrent??0;hlsWorkers.value=r.hls_workers_per_channel??3;bufferMb.value=r.hls_global_buffer_mb??512;queueLimit.value=r.hls_global_queue??18;logCache.value=r.frontend_log_cache??100;recordDir.value=r.record_dir||'';port.value=r.listen_port??8088;portEditable.value=!!r.port_editable}catch(e){ElMessage.error(e.message)}})
async function save(){saving.value=true;try{const r=await api('/settings',json('PUT',{max_concurrent:limit.value,hls_workers_per_channel:hlsWorkers.value,hls_global_buffer_mb:bufferMb.value,hls_global_queue:queueLimit.value,frontend_log_cache:logCache.value,record_dir:recordDir.value,...(portEditable.value?{listen_port:port.value}:{})}));ElMessage.success(t('设置已保存'));emit('refresh');if(r.restart_required){await ElMessageBox.alert(`${t('端口已保存为')} ${r.listen_port}。${t('请退出并重新启动 Live Recorder，之后从')} http://127.0.0.1:${r.listen_port} ${t('访问。')}`,t('需要重启服务'),{confirmButtonText:t('知道了')})}}catch(e){ElMessage.error(e.message)}finally{saving.value=false}}
</script>
