<template>
  <div class="panel-stack">
    <el-card shadow="never" class="collapsible-card">
      <template #header>
        <div class="card-head">
          <div class="section-title"><b>{{t('添加频道')}}</b><el-tag size="small" effect="plain">{{ addExpanded ? t('已展开') : t('已收起') }}</el-tag></div>
          <div class="toolbar">
            <el-button @click="resetAdd">{{t('清空')}}</el-button>
            <ActionIcon :label="addExpanded?'收起':'展开'" :aria-expanded="addExpanded" @click="addExpanded=!addExpanded"/>
          </div>
        </div>
      </template>
      <div v-show="addExpanded">
      <el-form :model="form" label-position="left" label-width="104px" class="form-grid form-grid-horizontal" @submit.prevent="saveAdd">
        <el-form-item :label="t('频道名称')" required><el-input v-model="form.name" :placeholder="t('例如：CCTV-1 综合')" /></el-form-item>
        <el-form-item :label="t('直播地址')" required><el-input v-model="form.url" :placeholder="t('http(s):// 或 rtsp://')" /></el-form-item>
        <el-form-item :label="t('分组')"><el-input v-model="form.group_name" :placeholder="t('例如：央视')" /></el-form-item>
        <el-form-item label="tvg-id"><el-input v-model="form.tvg_id" /></el-form-item>
        <el-form-item label="tvg-name"><el-input v-model="form.tvg_name" /></el-form-item>
        <el-form-item :label="t('EPG 频道 ID')"><el-input v-model="form.epg_channel_id" :placeholder="t('节目单频道 ID，不填则按 tvg-id 匹配')" /></el-form-item>
        <el-form-item :label="t('台标 URL')"><el-input v-model="form.logo_url" /></el-form-item>
        <el-form-item :label="t('状态')"><el-switch v-model="form.enabled" inline-prompt :active-text="t('启用')" :inactive-text="t('禁用')" /></el-form-item>
        <el-form-item class="form-actions"><el-button :loading="savingAdd" @click="saveAdd">{{t('添加频道')}}</el-button></el-form-item>
      </el-form>
      </div>
    </el-card>
    <el-card shadow="never">
      <template #header><div class="card-head"><b>{{t('频道列表')}}（{{ filtered.length }}）</b><div class="toolbar"><el-input v-model="keyword" clearable :placeholder="t('搜索频道、分组、tvg-id')" style="width:240px"/><el-select v-model="sortBy" style="width:150px"><el-option :label="t('按频道名称')" value="name"/><el-option :label="t('按分组名称')" value="group"/></el-select><el-button @click="selectAll">{{t('全选当前结果')}}</el-button><el-button @click="clearSelection">{{t('取消选择')}}</el-button></div></div></template>
      <div class="toolbar batch-toolbar"><span>{{t('已选')}} {{ selected.length }} {{t('个')}}</span><el-button @click="batch('enable')">{{t('批量启用')}}</el-button><el-button @click="batch('disable')">{{t('批量禁用')}}</el-button><el-button @click="batchGroup">{{t('批量分组')}}</el-button><el-button @click="exportM3u">{{t('导出所选')}}</el-button><el-button @click="exportAll">{{t('导出全部')}}</el-button><el-button @click="batchDelete">{{t('批量删除')}}</el-button><el-button @click="triggerM3u">{{t('导入 M3U')}}</el-button><el-button @click="triggerLogo">{{t('导入台标 ZIP')}}</el-button><input ref="m3uInput" hidden type="file" accept=".m3u,.m3u8,text/plain" @change="importM3u"><input ref="logoInput" hidden type="file" accept=".zip" @change="importLogo"></div>
      <el-table ref="tableRef" :fit="true" :data="paged" stripe size="small" @selection-change="handleSelectionChange" row-key="id" :empty-text="t('暂无频道')" :row-class-name="({row})=>editingId===row.id?'is-editing-row':''">
        <el-table-column type="selection" width="48"/><el-table-column :label="t('台标')" width="64"><template #default="{row}"><ImageWithFallback :src="logo(row)" alt="频道台标" class-name="channel-logo"/></template></el-table-column>
        <el-table-column :label="t('频道')" min-width="125"><template #default="{row}"><el-input v-if="editingId===row.id" v-model="editDraft.name" size="small"/><span v-else>{{row.name}}</span></template></el-table-column>
        <el-table-column :label="t('分组')" width="100"><template #default="{row}"><el-input v-if="editingId===row.id" v-model="editDraft.group_name" size="small"/><span v-else>{{row.group_name||'—'}}</span></template></el-table-column>
        <el-table-column label="tvg-id" width="110"><template #default="{row}"><el-input v-if="editingId===row.id" v-model="editDraft.tvg_id" size="small"/><span v-else>{{row.tvg_id||'—'}}</span></template></el-table-column>
        <el-table-column :label="t('播放地址')" min-width="190"><template #default="{row}"><div class="url-cell"><el-input v-if="editingId===row.id" v-model="editDraft.url" size="small"/><el-tooltip v-else :content="row.url" placement="top" :show-after="500"><span class="url-text">{{row.url}}</span></el-tooltip><ActionIcon label="复制" v-if="editingId!==row.id" class="copy-url-btn" @click="copy(row.url)"/></div></template></el-table-column>
        <el-table-column prop="protocol" :label="t('协议')" width="75"/><el-table-column :label="t('状态')" width="95"><template #default="{row}"><span class="probe-dot" :class="probes[row.id]?.state || 'unknown'" :title="probeState(probes[row.id])"></span><el-switch :model-value="!!row.enabled" inline-prompt :active-text="t('启用')" :inactive-text="t('禁用')" @change="value=>toggleEnabled(row,value)" /></template></el-table-column>
        <el-table-column :label="t('检测信息')" min-width="150"><template #default="{row}">
          <button v-if="probes[row.id]" class="probe-detail" @click="showProbe(row)">
            <span>{{probeSummary(probes[row.id])}}</span>
            <small>{{probes[row.id].checked_at?.slice(0,16).replace('T',' ')}}</small>
          </button><span v-else class="subtext">—</span>
        </template></el-table-column>
        <el-table-column :label="t('操作')" width="215" fixed="right"><template #default="{row}"><div class="table-actions" v-if="editingId===row.id"><ActionIcon label="保存" :loading="savingEdit" @click="saveEdit(row)"/><ActionIcon label="取消" @click="cancelEdit"/></div><div class="table-actions" v-else><ActionIcon label="录制" :disabled="!row.enabled" @click="start(row)"/><PlayerMenu :url="row.url"/><ActionIcon label="检测" :icon="Search" :loading="checking.has(row.id)" @click="checkChannel(row)"/><ActionIcon label="编辑" @click="edit(row)"/><ActionIcon label="删除" @click="remove(row)"/></div></template></el-table-column>
      </el-table>
    <ListPager v-model:page="page" v-model:size="size" :total="filtered.length" />
    </el-card>
    <el-dialog v-model="copyDialog" :title="t('复制播放地址')" width="min(680px, 92vw)"><el-input v-model="copyValue" readonly @focus="$event.target.select()"/><template #footer><ActionIcon label="关闭" @click="copyDialog=false"/><ActionIcon label="我已复制" @click="copyDialog=false"/></template></el-dialog>
    <RecordingTimeDialog v-model="recordOpen" :source="recordSource" @saved="emit('refresh')"/>
  </div>
  <el-dialog v-model="probeOpen" :title="t('频道检测详情')" width="min(540px, 94vw)">
    <el-descriptions v-if="detail" :column="1" border>
      <el-descriptions-item :label="t('状态')">{{probeState(detail)}}</el-descriptions-item>
      <el-descriptions-item :label="t('视频')">{{detail.video ? [(detail.video.width && detail.video.height ? detail.video.width+' × '+detail.video.height : t('待识别')),detail.video.codec_name,detail.video.avg_frame_rate].join(' · ') : '—'}}</el-descriptions-item>
      <el-descriptions-item :label="t('音频')">{{detail.audio ? [detail.audio.codec_name,detail.audio.sample_rate+' Hz',detail.audio.channels+' ch'].join(' · ') : '—'}}</el-descriptions-item>
      <el-descriptions-item :label="t('估算码率')">{{bitrateText(detail.bitrate)}}</el-descriptions-item>
      <el-descriptions-item :label="t('检测耗时')">{{detail.elapsed_seconds ?? '—'}} s</el-descriptions-item>
      <el-descriptions-item :label="t('首包耗时')">{{detail.first_data_ms == null ? '—' : detail.first_data_ms+' ms'}}</el-descriptions-item>
      <el-descriptions-item :label="t('TS 连续性')">{{detail.ts ? detail.ts.continuity_errors+' / '+t('同步错误')+' '+detail.ts.sync_errors : '—'}}</el-descriptions-item>
      <el-descriptions-item :label="t('采样大小')">{{detail.ts ? (detail.ts.sample_bytes/1048576).toFixed(2)+' MiB' : '—'}}</el-descriptions-item>
      <el-descriptions-item :label="t('连续性异常率')">{{detail.ts ? (100*detail.ts.continuity_rate).toFixed(3)+'%' : '—'}}</el-descriptions-item>
      <el-descriptions-item v-if="detail.reasons?.length" :label="t('异常原因')">{{detail.reasons.map(x=>t(x)).join(' · ')}}</el-descriptions-item>
      <el-descriptions-item v-if="detail.probe_message" :label="t('探测提示')"><pre class="probe-message">{{detail.probe_message}}</pre></el-descriptions-item>
      <el-descriptions-item :label="t('检测时间')">{{detail.checked_at}}</el-descriptions-item>
      <el-descriptions-item v-if="detail.message" :label="t('详情')">{{t(detail.message)}}</el-descriptions-item>
    </el-descriptions>
    <div v-if="detail?.last_success" class="subtext">
      {{t('上次成功检测')}} · {{detail.last_success.checked_at}} · {{probeSummary(detail.last_success)}}
    </div>
    <div v-if="detail?.attempt" class="subtext">{{t('检测尝试次数')}} {{detail.attempt}}</div>
  </el-dialog>
</template>
<script setup>
import ListPager from '../components/ListPager.vue'
import { usePagination, usePageSelection } from '../lib/pagination' 
import { computed, inject, onMounted, nextTick, reactive, ref, watch } from 'vue'
import { Search } from '@element-plus/icons-vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { api, json, upload } from '../lib/api'
import ImageWithFallback from '../components/ImageWithFallback.vue'
import RecordingTimeDialog from '../components/RecordingTimeDialog.vue'
import PlayerMenu from '../components/PlayerMenu.vue'
const t=inject('t',x=>x)
const props=defineProps({sources:{type:Array,default:()=>[]}}),emit=defineEmits(['refresh'])
const ADD_EXPANDED_KEY='live-recorder.channels.addExpanded';const initialAddExpanded=()=>{try{return localStorage.getItem(ADD_EXPANDED_KEY)!=='false'}catch{return true}};const tableRef=ref(),addExpanded=ref(initialAddExpanded()),empty=()=>({id:'',name:'',url:'',group_name:'',tvg_id:'',tvg_name:'',logo_url:'',epg_channel_id:'',enabled:true})
const form=reactive(empty()),editDraft=reactive(empty()),editingId=ref(''),keyword=ref(''),sortBy=ref('name'),savingAdd=ref(false),savingEdit=ref(false),m3uInput=ref(),logoInput=ref(),copyDialog=ref(false),copyValue=ref('')
watch(addExpanded,value=>{try{localStorage.setItem(ADD_EXPANDED_KEY,String(value))}catch{}})
async function toggleEnabled(row,value){const previous=!!row.enabled;row.enabled=!!value;try{const d=await api(`/sources/${row.id}/toggle`,{method:'POST'});row.enabled=!!d.enabled;ElMessage.success(row.enabled?t('频道已启用'):t('频道已禁用'));emit('refresh')}catch(e){row.enabled=previous;ElMessage.error(e.message)}}
const filtered=computed(()=>props.sources.filter(s=>(`${s.name} ${s.group_name||''} ${s.tvg_id||''}`).toLowerCase().includes(keyword.value.toLowerCase())).sort((a,b)=>String(sortBy.value==='group'?(a.group_name||''):(a.name||'')).localeCompare(String(sortBy.value==='group'?(b.group_name||''):(b.name||'')),'zh-CN')))
const {page,size,paged}=usePagination(filtered,'channels')
const allChannels=computed(()=>props.sources)
const {ids:selectedIds,selected,change:handleSelectionChange,clear}=usePageSelection(paged,allChannels,'id',tableRef)
watch([keyword,sortBy],()=>page.value=1)
const probes=ref({}),checking=ref(new Set()),probeOpen=ref(false),detail=ref(null)
onMounted(async()=>{try{probes.value=await api('/source-probes')}catch(e){console.warn(e)}})
function bitrateText(n){return n ? (n/1e6).toFixed(1)+' Mbps' : '—'}
function probeSummary(p){return p.video ? [(p.video.width && p.video.height ? p.video.width+'×'+p.video.height : t('待识别')),p.video.codec_name,bitrateText(p.bitrate)].join(' · ') : t('检测失败')}
function probeState(p){return t(({ok:'检测正常',warning:'轻微异常',severe:'明显异常',incomplete:'探测不完整',error:'检测失败'})[p?.state]||'尚未检测')}
function showProbe(row){detail.value=probes.value[row.id];probeOpen.value=true}
async function checkChannel(row){
  checking.value.add(row.id)
  try{probes.value[row.id]=await api('/sources/'+row.id+'/probe',{method:'POST'})}
  catch(e){ElMessage.error(e.message)}
  finally{checking.value.delete(row.id)}
}
function resetAdd(){Object.assign(form,empty())}
function edit(s){Object.assign(editDraft,{...empty(),...s,enabled:!!s.enabled});editingId.value=s.id}
function cancelEdit(){editingId.value='';Object.assign(editDraft,empty())}
async function saveAdd(){if(!form.name.trim()||!form.url.trim())return ElMessage.warning(t('请填写频道名称和直播地址'));savingAdd.value=true;try{const saved=await api('/sources',json('POST',form));if(form.epg_channel_id)await api(`/sources/${saved.id}/epg-link`,json('PUT',{epg_channel_id:form.epg_channel_id}));ElMessage.success(t('频道已添加'));resetAdd();emit('refresh')}catch(e){ElMessage.error(e.message)}finally{savingAdd.value=false}}
async function saveEdit(row){if(!editDraft.name.trim()||!editDraft.url.trim())return ElMessage.warning(t('频道名称和播放地址不能为空'));savingEdit.value=true;try{const payload={...row,...editDraft};await api(`/sources/${row.id}`,json('PUT',payload));if(editDraft.epg_channel_id!==undefined)await api(`/sources/${row.id}/epg-link`,json('PUT',{epg_channel_id:editDraft.epg_channel_id}));ElMessage.success(t('频道已更新'));cancelEdit();emit('refresh')}catch(e){ElMessage.error(e.message)}finally{savingEdit.value=false}}
const recordOpen=ref(false),recordSource=ref(null)
function start(s){recordSource.value=s;recordOpen.value=true}
async function remove(s){try{await ElMessageBox.confirm(`${t('确定删除频道')}“${s.name}”？${t('关联定时任务也会删除。')}`,t('确认删除'),{type:'warning'});await api(`/sources/${s.id}`,{method:'DELETE'});ElMessage.success(t('已删除'));emit('refresh')}catch(e){if(e!=='cancel')ElMessage.error(e.message)}}
async function batch(action,extra={}){if(!selectedIds.value.length)return ElMessage.warning(t('请先选择频道'));try{await api('/sources/bulk',json('POST',{ids:selectedIds.value,action,...extra}));ElMessage.success(t('批量操作完成'));clear();emit('refresh')}catch(e){ElMessage.error(e.message)}}
async function batchGroup(){try{const {value}=await ElMessageBox.prompt(t('输入分组名称，留空表示取消分组'),t('批量分组'),{inputValue:''});await batch('group',{group_name:value})}catch{}}
async function batchDelete(){try{await ElMessageBox.confirm(`${t('确定删除选中的')} ${selected.value.length} ${t('个频道？')}`,t('批量删除'),{type:'warning'});await batch('delete')}catch{}}
function selectAll(){selectedIds.value=[...new Set([...selectedIds.value,...filtered.value.map(r=>r.id)])];for(const row of paged.value)tableRef.value?.toggleRowSelection(row,true)}
function clearSelection(){clear()}
function exportM3u(){if(!selected.value.length)return ElMessage.warning(t('请先选择频道'));location.href='/api/sources/export-m3u?ids='+encodeURIComponent(selectedIds.value.join(','))}function exportAll(){location.href='/api/sources/export-m3u'}
function triggerM3u(){m3uInput.value?.click()}function triggerLogo(){logoInput.value?.click()}
async function importM3u(e){const f=e.target.files?.[0];if(!f)return;try{const r=await upload('/sources/import-m3u',f);ElMessage.success(`导入完成：新增 ${r.added}，更新 ${r.updated}`);emit('refresh')}catch(err){ElMessage.error(err.message)}finally{e.target.value=''}}
async function importLogo(e){const f=e.target.files?.[0];if(!f)return;try{const r=await upload('/logos/import',f);ElMessage.success(r.message||`匹配 ${r.matched} 个台标`);emit('refresh')}catch(err){ElMessage.error(err.message)}finally{e.target.value=''}}
function logo(s){return s.logo_path?`/api/logos/${encodeURIComponent(String(s.logo_path).split(/[\\/]/).pop())}`:(s.logo_url||'/static/default-logo.svg')}
async function copy(v){copyValue.value=String(v||'');if(!copyValue.value)return ElMessage.warning(t('播放地址为空'));try{if(navigator.clipboard?.writeText&&window.isSecureContext){await navigator.clipboard.writeText(copyValue.value);ElMessage.success(t('已复制播放地址'));return}}catch{}copyDialog.value=true;ElMessage.info(t('当前浏览器未授权剪贴板，请在弹出的地址框中手动复制'))}
function play(row,player){const encoded=encodeURIComponent(row.url);const protocolUrl=player==='potplayer'?'potplayer://'+row.url:player==='iina'?'iina://weblink?url='+encoded:'vlc://'+row.url;let leftPage=false;const onHide=()=>{if(document.visibilityState==='hidden')leftPage=true};document.addEventListener('visibilitychange',onHide,{once:true});try{window.location.href=protocolUrl}catch{ElMessage.error(`${t('无法调用播放器')} ${playerName(player)}。${t('请确认播放器已安装并注册协议处理程序。')}`)}window.setTimeout(()=>{document.removeEventListener('visibilitychange',onHide);if(!leftPage&&document.visibilityState==='visible')ElMessage.warning(`${t('未检测到播放器的启动响应。')} ${playerName(player)}。${t('如果播放器没有打开，请确认已安装并注册协议处理程序；也可以复制播放地址后在播放器中手动打开。')} (${player}://)`)},1800)}
function playerName(p){return ({potplayer:'PotPlayer',iina:'IINA',vlc:'VLC'})[p]||p}
</script>
