<template>
  <el-dialog :model-value="modelValue" :title="t(record?'修改结束时间':'选择录制时间')" width="min(580px, 94vw)" @update:model-value="v=>$emit('update:modelValue',v)">
    <div class="time-presets">
      <span>{{t(record?'快捷延长':'快捷录制')}}</span>
      <el-button v-for="n in [10,20,30,60]" :key="n" size="small" @click="preset(n)">{{n===60?t('1小时'):n+' '+t('分钟')}}</el-button>
    </div>
    <el-form label-position="top">
      <el-form-item v-if="!record" :label="t('开始时间')"><DateClock v-model="start" :label="t('开始时间')" /></el-form-item>
      <el-form-item :label="t('结束时间')"><DateClock v-model="end" :label="t('结束时间')" /></el-form-item>
    </el-form>
    <div v-if="!record" class="subtext">{{t('开始时间早于或等于当前时间时立即录制。')}}</div>
    <template #footer><ActionIcon label="取消" @click="$emit('update:modelValue',false)"/><ActionIcon label="保存" :loading="saving" @click="save"/></template>
  </el-dialog>
</template>
<script setup>
import { inject, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import { api, json } from '../lib/api'
import DateClock from './DateClock.vue'
const props=defineProps({modelValue:Boolean,source:Object,record:Object})
const emit=defineEmits(['update:modelValue','saved'])
const t=inject('t',x=>x), start=ref(''),end=ref(''),saving=ref(false)
const pad=n=>String(n).padStart(2,'0')
function local(d){return d.getFullYear()+'-'+pad(d.getMonth()+1)+'-'+pad(d.getDate())+'T'+pad(d.getHours())+':'+pad(d.getMinutes())}
function add(value,n){const d=new Date(value);d.setMinutes(d.getMinutes()+n);return local(d)}
watch(()=>props.modelValue,open=>{if(!open)return;const now=new Date();start.value=local(now);end.value=props.record?.end_at?local(new Date(props.record.end_at*1000)):add(start.value,60)})
function preset(n){end.value=props.record?add(end.value||local(new Date()),n):add(new Date(start.value)>new Date()?start.value:local(new Date()),n)}
async function save(){
  const now=new Date(),finish=new Date(end.value),begin=new Date(start.value)
  if(!end.value||!Number.isFinite(finish.getTime())||finish<=now||(!props.record&&finish<=begin))return ElMessage.warning(t('结束时间必须晚于开始时间和当前时间'))
  saving.value=true
  try{
    const result=props.record?await api('/recordings/'+props.record.id+'/end',json('PUT',{end_at:end.value})):await api('/sources/'+props.source.id+'/record-window',json('POST',{start_at:start.value,end_at:end.value}))
    ElMessage.success(t(result.scheduled?'定时任务已创建':props.record?'已更新':'已启动'))
    emit('update:modelValue',false);emit('saved')
  }catch(e){ElMessage.error(e.message)}finally{saving.value=false}
}
</script>
