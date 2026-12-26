<template>
  <el-card shadow="never">
    <template #header><div class="card-head"><b>{{t('录制任务')}}（{{filtered.length}}）</b></div></template>
    <div class="toolbar list-filters">
      <el-input v-model="query" clearable :placeholder="t('搜索频道或任务')" />
      <el-select v-model="status" clearable :placeholder="t('所有状态')"><el-option v-for="s in statuses" :key="s" :value="s" :label="statusLabel(s)"/></el-select>
      <el-select v-model="engine" clearable :placeholder="t('所有引擎')"><el-option v-for="e in engines" :key="e" :value="e" :label="t(e)"/></el-select>
      <el-date-picker v-model="dates" type="daterange" value-format="YYYY-MM-DD" :start-placeholder="t('开始日期')" :end-placeholder="t('结束日期')" />
      <ActionIcon label="批量删除" :disabled="!selected.length" @click="bulkRemove"/>
      <span class="subtext">{{t('已选')}} {{selected.length}}</span><el-button class="selection-clear" v-if="selected.length" @click="clear()">{{t('取消选择')}}</el-button>
    </div>
    <el-table ref="table" :data="paged" row-key="id" stripe size="small" @selection-change="change" :empty-text="t('暂无录制任务')">
      <el-table-column type="selection" width="45" :selectable="canDelete"/>
      <el-table-column prop="source_name" :label="t('频道')" min-width="130"/>
      <el-table-column :label="t('状态')" width="110"><template #default="{row}"><el-tag :type="tag(row.status)">{{statusLabel(row.status)}}</el-tag><div v-if="row.quality?.postcheck==='pending'" class="subtext">{{t('等待后台检查')}}</div><div v-if="row.quality?.ts?.continuity_errors||row.quality?.ts?.sync_errors" class="subtext">{{t('TS 存在警告')}}</div></template></el-table-column>
      <el-table-column :label="t('引擎')" min-width="175"><template #default="{row}">{{row.engine ? t(row.engine) : '—'}}</template></el-table-column>
      <el-table-column :label="t('文件大小')" width="110"><template #default="{row}">{{row.file_exists===false?t('录像文件已删除'):formatSize(row.file_size??row.bytes_written)}}</template></el-table-column>
      <el-table-column :label="t('媒体时长')" width="120"><template #default="{row}">{{row.quality?.media?.duration_method==='sample_pts'&&row.media_duration!=null?'≈ ':''}}{{duration(row.media_duration)}}</template></el-table-column>
      <el-table-column :label="t('录制时间')" min-width="200"><template #default="{row}"><div>{{dateText(row.started_at)}}</div><div class="subtext">{{row.end_at?dateText(row.end_at*1000):'—'}}</div></template></el-table-column>
      <el-table-column :label="t('操作')" width="220" fixed="right" align="center" header-align="center"><template #default="{row}">
        <div class="table-actions centered-actions">
          <ActionIcon v-if="['recording','paused'].includes(row.status)" label="停止" @click="stop(row)"/>
          <ActionIcon v-if="['recording','paused'].includes(row.status)" label="修改结束时间" @click="editEnd(row)"/>
          <ActionIcon label="质量摘要" :icon="DataAnalysis" @click="showQuality(row)"/>
          <ActionIcon label="查看日志" @click="action('logs',row)"/>
          <ActionIcon label="删除记录和日志" :disabled="!canDelete(row)" @click="remove([row])"/>
        </div>
      </template></el-table-column>
    </el-table>
    <ListPager v-model:page="page" v-model:size="size" :total="filtered.length" />
    <RecordingTimeDialog v-model="endOpen" :record="editing" @saved="loadAndRefresh"/>
    <el-dialog v-model="qualityOpen" :title="t('质量摘要')+' · '+(qualityRow?.source_name||'')" width="min(560px, 94vw)" v-loading="qualityLoading">
      <el-descriptions v-if="qualityData" :column="1" border>
        <el-descriptions-item :label="t('引擎')">{{qualityData.engine ? t(qualityData.engine) : '—'}}</el-descriptions-item>
        <el-descriptions-item :label="t('输入 TS 连续性异常')">{{qualityData.quality?.input?.format==='mpegts' ? qualityData.quality.input.continuity_errors : '—'}}</el-descriptions-item>
        <el-descriptions-item :label="t('输入 TS 失步')">{{qualityData.quality?.input?.format==='mpegts' ? qualityData.quality.input.sync_losses : '—'}}</el-descriptions-item>
        <el-descriptions-item :label="t('时间戳警告次数')">{{qualityData.quality?.diagnostics?.timestamp_jumps ?? '—'}}</el-descriptions-item>
        <el-descriptions-item :label="t('码流警告次数')">{{qualityData.quality?.diagnostics?.corrupt_packets ?? '—'}}</el-descriptions-item>
        <el-descriptions-item :label="t('连接次数')">{{qualityData.quality?.input?.connections ?? qualityData.segment_count ?? '—'}}</el-descriptions-item>
        <el-descriptions-item :label="t('输出抽查')">{{qualityData.quality?.ts ? [qualityData.quality.ts.continuity_errors ?? '—',qualityData.quality.ts.sync_errors ?? '—'].join(' / ') : '—'}}</el-descriptions-item>
      </el-descriptions>
      <p class="subtext">{{t('警告次数来自日志，可能包含同一异常的多条提示。')}}</p>
    </el-dialog>
    <el-dialog v-model="logOpen" :title="t('查看日志')+' · '+(logRow?.source_name||'')" width="min(900px, 95vw)">
      <div class="log-toolbar"><span>{{logData.start+1}}–{{logData.start+logData.lines.length}} / {{logData.total}}</span>
        <ActionIcon label="更早日志" :disabled="!logData.start" @click="older"/>
        <ActionIcon label="更新日志" @click="loadLog(logRow.id,'tail=500')"/></div>
      <div class="log-panel"><pre>{{logData.lines.join('\n')||t('暂无日志')}}</pre></div>
    </el-dialog>
  </el-card>
</template>
<script setup>
import ListPager from '../components/ListPager.vue'
import { DataAnalysis } from '@element-plus/icons-vue'
import { usePagination, usePageSelection } from '../lib/pagination' 
import { computed, inject, onMounted, onUnmounted, ref, watch } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { api, formatSize } from '../lib/api'
import RecordingTimeDialog from '../components/RecordingTimeDialog.vue'
const t=inject('t',x=>x), locale=inject('locale',{value:'zh-CN'})
const props=defineProps({refreshToken:{type:Number,default:0}}), emit=defineEmits(['refresh'])
const rows=ref([]),query=ref(''),status=ref(''),engine=ref(''),dates=ref([]),table=ref()
const qualityOpen=ref(false),qualityLoading=ref(false),qualityData=ref(null),qualityRow=ref(null)
async function showQuality(row){
  qualityRow.value=row;qualityData.value=null;qualityOpen.value=true;qualityLoading.value=true
  try{qualityData.value=await api('/recordings/'+row.id+'/quality')}catch(e){ElMessage.error(e.message)}
  finally{qualityLoading.value=false}
}
const endOpen=ref(false),editing=ref(null),logOpen=ref(false),logRow=ref(null),logData=ref({lines:[],start:0,total:0})
const statuses=['recording','paused','stopping','completed','stopped','partial','error','interrupted']
const labels={recording:'录制中',paused:'已暂停',stopping:'停止中',completed:'已完成',stopped:'已停止',partial:'录制不完整',error:'错误',interrupted:'异常中断'}
const statusLabel=s=>t(labels[s]||s)
const engines=computed(()=>[...new Set(rows.value.map(r=>r.engine).filter(Boolean))])
const filtered=computed(()=>rows.value.filter(r=>{
  const day=String(r.started_at||'').slice(0,10),range=dates.value
  return (!query.value||String(r.source_name||'').toLowerCase().includes(query.value.toLowerCase()))&&(!status.value||r.status===status.value)&&(!engine.value||r.engine===engine.value)&&(!range?.length||(day>=range[0]&&day<=range[1]))
}))
const canDelete=r=>!['recording','paused','stopping'].includes(r.status)
const tag=s=>s==='recording'?'success':['error','partial','interrupted'].includes(s)?'danger':s==='paused'?'warning':'info'
function dateText(v){return v?new Date(v).toLocaleString(locale.value):'—'}
function duration(v){if(v==null)return '—';let n=Math.max(0,Math.floor(v));return [Math.floor(n/3600),Math.floor(n%3600/60),n%60].map(x=>String(x).padStart(2,'0')).join(':')}
const {page,size,paged}=usePagination(filtered,'recordings')
const {selected,change,clear}=usePageSelection(paged,rows,'id',table)
watch([query,status,engine,dates],()=>page.value=1,{deep:true})
async function load(){try{rows.value=await api('/recordings')}catch(e){ElMessage.error(e.message)}}
async function loadAndRefresh(){await load();emit('refresh')}

function editEnd(r){editing.value=r;endOpen.value=true}
async function stop(r){try{await api('/recordings/'+r.id+'/stop',{method:'POST'});ElMessage.success(t('停止请求已发送'));await loadAndRefresh()}catch(e){ElMessage.error(e.message)}}
async function remove(list,withFile=false){
  try{
    await ElMessageBox.confirm(t(withFile?'删除记录、日志和文件':'删除记录和日志')+' ('+list.length+')？',t('确认删除'),{type:'warning'})
    const failures=[]
    for(const r of list){try{await api('/recordings/'+r.id+'?delete_file='+withFile,{method:'DELETE'})}catch(e){failures.push(e.message)}}
    if(failures.length)ElMessage.error(failures.join('；'));else ElMessage.success(t('已删除'))
    await loadAndRefresh()
  }catch(e){if(e!=='cancel'&&e!=='close')ElMessage.error(e.message)}
}
function bulkRemove(){if(selected.value.length)remove([...selected.value])}
async function action(cmd,r){if(cmd==='logs'){logRow.value=r;logOpen.value=true;await loadLog(r.id,'tail=500')}else await remove([r],cmd==='deleteFile')}
async function loadLog(id,q){try{logData.value=await api('/recordings/'+id+'/logs?'+q)}catch(e){ElMessage.error(e.message)}}
function older(){loadLog(logRow.value.id,'offset='+Math.max(0,logData.value.start-500)+'&limit=500')}
watch(()=>props.refreshToken,load);onMounted(load)
let liveTimer
onMounted(()=>{liveTimer=window.setInterval(()=>{if(!document.hidden && rows.value.some(r=>['recording','paused','stopping'].includes(r.status)))load()},15000)})
onUnmounted(()=>window.clearInterval(liveTimer))
</script>
