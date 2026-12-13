<template>
  <div class="panel-stack epg-view">
    <el-card shadow="never">
      <template #header><div class="card-head"><b>{{t('节目单自动更新')}}</b><span class="subtext">{{t('当前节目每分钟自动刷新')}}</span></div></template>
      <el-form :model="epgConfig" inline>
        <el-form-item :label="t('XMLTV 地址')"><el-input v-model="epgConfig.url" placeholder="http(s)://…/e.xml.gz" style="width:min(440px,70vw)"/></el-form-item>
        <el-form-item :label="t('更新间隔')"><el-input-number v-model="epgConfig.interval_hours" :min="1" :max="168"/><span class="subtext">{{t('小时')}}</span></el-form-item>
        <el-form-item><el-button type="primary" @click="saveConfig">{{t('保存设置')}}</el-button><el-button @click="syncNow" :loading="syncing" :disabled="!epgConfig.url">{{t('立即更新')}}</el-button></el-form-item>
      </el-form>
      <div class="epg-sync-meta"><span>{{t('上次更新')}}：{{epgConfig.last_sync||t('尚未更新')}}</span><span>{{t('下次更新')}}：{{epgConfig.next_sync?new Date(epgConfig.next_sync*1000).toLocaleString(({ 'zh-CN':'zh-CN', 'zh-TW':'zh-TW', en:'en-US' })[locale.value] || 'zh-CN'):'—'}}</span></div>
      <div v-if="epgConfig.last_error" class="error-text">{{t('最近错误')}}：{{epgConfig.last_error}}（{{t('旧节目单已保留')}}）</div>
    </el-card>

    <el-card shadow="never">
      <template #header><div class="card-head"><b>{{t('正在播放')}}</b><span class="subtext">{{nowUpdatedAt?`${t('更新于')} ${nowUpdatedAt}`:t('正在获取节目')}}</span></div></template>
      <div v-if="nowRows.length" class="now-grid">
        <article v-for="item in nowRows" :key="item.source_id" class="now-card">
          <div class="now-channel"><img v-if="logo(item)" :src="logo(item)" @error="$event.target.style.display='none'"/><strong>{{item.channel_name}}</strong></div>
          <template v-if="item.current">
            <div class="now-title">{{item.current.title}}</div>
            <div class="now-times">{{clock(item.current.start_ts)}} – {{clock(item.current.stop_ts)}}</div>
            <div class="now-progress"><span :style="{width:`${item.progress||0}%`}"/></div>
            <div class="now-next">{{t('剩余')}} {{duration(item.remaining_seconds)}}<span v-if="item.next"> · {{t('接下来')}}：{{item.next.title}}（{{clock(item.next.start_ts)}}）</span></div>
          </template>
          <div v-else class="now-empty">{{t('当前没有节目数据')}}<span v-if="item.next"> · {{t('下一节目')}}：{{item.next.title}}（{{clock(item.next.start_ts)}}）</span></div>
        </article>
      </div>
      <el-empty v-else :description="t('暂无正在播放的节目数据')" :image-size="72"/>
    </el-card>

    <el-card shadow="never">
      <template #header><div class="card-head"><b>{{t('节目时间轴')}}</b><div class="toolbar"><el-button-group><el-button size="small" :type="hourWidth===48?'primary':'default'" @click="hourWidth=48">{{t('紧凑')}}</el-button><el-button size="small" :type="hourWidth===72?'primary':'default'" @click="hourWidth=72">{{t('标准')}}</el-button><el-button size="small" :type="hourWidth===96?'primary':'default'" @click="hourWidth=96">{{t('宽松')}}</el-button></el-button-group><el-date-picker v-model="date" value-format="YYYY-MM-DD" @change="load"/><el-select v-model="sourceId" clearable :placeholder="t('所有频道')" filterable style="width:200px"><el-option v-for="s in sources" :key="s.id" :label="s.name" :value="s.id"/></el-select><el-button type="primary" @click="load">{{t('查询')}}</el-button></div></div></template>
      <div class="epg-timeline-scroll" v-if="timelineRows.length">
        <div class="epg-time-header"><div class="epg-channel-head">{{t('频道')}}</div><div class="epg-hours" :style="{width:`${timelineWidth}px`,gridTemplateColumns:`repeat(24,${hourWidth}px)`}"><span v-for="h in hours" :key="h">{{h}}</span></div></div>
        <div v-for="channel in timelineRows" :key="channel.id" class="epg-lane">
          <div class="epg-channel-cell"><img v-if="channel.logo" :src="channel.logo" @error="$event.target.style.display='none'"/><span>{{channel.name}}</span></div>
          <div class="epg-program-track" :style="{width:`${timelineWidth}px`,minWidth:`${timelineWidth}px`,backgroundSize:`${hourWidth}px 100%`}">
            <button v-for="program in channel.programmes" :key="program.id" class="epg-program" :class="{current:isCurrent(program),narrow:programWidth(program)<100,tiny:programWidth(program)<58}" :style="programStyle(program)" :title="`${program.title} · ${clock(program.start_ts)}-${clock(program.stop_ts)}`" @click="schedule(program)">
              <strong>{{program.title}}</strong><small>{{clock(program.start_ts)}} – {{clock(program.stop_ts)}}</small>
            </button>
          </div>
        </div>
        <div class="epg-axis-note">{{t('点击节目可预约录制')}}</div>
      </div>
      <el-empty v-else :description="t('该日期暂无匹配的节目单数据')" :image-size="72"/>
    </el-card>

    <el-card shadow="never">
      <template #header><b>{{t('手动导入节目单')}}</b></template>
      <div class="toolbar"><el-upload :auto-upload="false" :show-file-list="false" accept=".xml,.xmltv,.gz" :on-change="chooseFile"><el-button type="primary">{{t('选择 XMLTV 文件')}}</el-button></el-upload><span class="subtext">{{t('支持 XMLTV XML / GZIP；优先按 ID 匹配，未匹配时按唯一频道名称匹配')}}</span><el-button :disabled="!file" @click="doImport">{{t('开始导入')}}</el-button><span v-if="file">{{file.name}}</span></div>
      <div v-if="result" class="notice">{{t('导入完成')}}：{{t('节目')}} {{result.programmes}} {{t('条')}}，{{t('匹配频道')}} {{result.matched_channels}} {{t('个')}}<span> · {{t('ID 匹配')}} {{result.matched_by_id||0}} / {{t('名称匹配')}} {{result.matched_by_name||0}}</span></div>
    </el-card>
  </div>
</template>
<script setup>
import { computed, inject, onMounted, onBeforeUnmount, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import { api, json, upload } from '../lib/api'
const props=defineProps({sources:{type:Array,default:()=>[]}}),emit=defineEmits(['refresh']),t=inject('t',x=>x),locale=inject('locale',{value:'zh-CN'})
const localDate=()=>{const d=new Date();return `${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,'0')}-${String(d.getDate()).padStart(2,'0')}`}
const date=ref(localDate()),sourceId=ref(''),rows=ref([]),nowRows=ref([]),file=ref(null),result=ref(null),syncing=ref(false),epgConfig=ref({url:'',interval_hours:12,last_sync:'',last_error:'',next_sync:0}),nowUpdatedAt=ref(''),appTimezone=ref('Asia/Shanghai'),dayInfo=ref({start_ts:0,end_ts:0})
const hourWidth=ref(72),timelineWidth=computed(()=>hourWidth.value*24),hours=Array.from({length:24},(_,i)=>i%2===0?`${String(i).padStart(2,'0')}:00`:'' )
const timelineRows=computed(()=>{const grouped=new Map();for(const s of props.sources){if(sourceId.value&&s.id!==sourceId.value)continue;grouped.set(s.id,{id:s.id,name:s.name,logo:s.logo_path?`/api/logos/${encodeURIComponent(String(s.logo_path).split(/[\/]/).pop())}`:(s.logo_url||''),programmes:[]})}for(const p of rows.value){const ch=grouped.get(p.channel_id);if(ch)ch.programmes.push(p)}return [...grouped.values()].filter(x=>x.programmes.length)})
function clock(ts){return new Intl.DateTimeFormat(({ 'zh-CN':'zh-CN', 'zh-TW':'zh-TW', en:'en-US' })[locale.value] || 'zh-CN',{hour:'2-digit',minute:'2-digit',hour12:false,timeZone:appTimezone.value}).format(new Date(ts*1000))}
function duration(seconds){const n=Math.max(0,Math.floor(seconds||0));return `${Math.floor(n/3600)?`${Math.floor(n/3600)}h`:''}${String(Math.floor(n%3600/60)).padStart(2,'0')}m`}
function logo(item){return item.logo_path?`/api/logos/${encodeURIComponent(String(item.logo_path).split(/[\/]/).pop())}`:(item.logo_url||'')}
function programWidth(p){const dayStart=dayInfo.value.start_ts,dayEnd=dayInfo.value.end_ts||dayStart+86400,span=dayEnd-dayStart;const start=Math.max(dayStart,p.start_ts),end=Math.min(dayEnd,p.stop_ts);return Math.max(0,(end-start)/span*timelineWidth.value)}
function programStyle(p){const dayStart=dayInfo.value.start_ts,dayEnd=dayInfo.value.end_ts||dayStart+86400,span=dayEnd-dayStart;const start=Math.max(dayStart,p.start_ts),end=Math.min(dayEnd,p.stop_ts);return {left:`${(start-dayStart)/span*timelineWidth.value}px`,width:`${Math.max(18,(end-start)/span*timelineWidth.value)}px`}}
function isCurrent(p){const n=Date.now()/1000;return p.start_ts<=n&&p.stop_ts>n}
async function load(){try{const [programmes,info]=await Promise.all([api(`/epg?date=${encodeURIComponent(date.value)}${sourceId.value?'&source_id='+encodeURIComponent(sourceId.value):''}`),api(`/epg/day-info?date=${encodeURIComponent(date.value)}`)]);rows.value=programmes;dayInfo.value=info;appTimezone.value=info.timezone||appTimezone.value}catch(e){ElMessage.error(e.message)}}
async function loadNow(){try{const d=await api('/epg/now');nowRows.value=d.channels||[];appTimezone.value=d.timezone||appTimezone.value;nowUpdatedAt.value=new Date().toLocaleTimeString([],{hour:'2-digit',minute:'2-digit',second:'2-digit'})}catch(e){console.warn('EPG now-playing refresh failed',e)}}
function chooseFile(uploadFile){file.value=uploadFile.raw}
async function doImport(){if(!file.value)return;try{result.value=await upload('/epg/import',file.value);ElMessage.success(`${t('节目单导入成功')}：${result.value.matched_channels} ${t('个频道')}`);file.value=null;await Promise.all([load(),loadNow(),loadConfig()])}catch(e){ElMessage.error(e.message)}}
async function schedule(r){try{const d=await api(`/epg/${r.id}/schedule`,{method:'POST'});ElMessage.success(d.message);emit('refresh')}catch(e){ElMessage.error(e.message)}}
async function loadConfig(){try{epgConfig.value=await api('/epg/settings')}catch(e){ElMessage.error(e.message)}}
async function saveConfig(){try{epgConfig.value=await api('/epg/settings',json('PUT',epgConfig.value));ElMessage.success(t('自动更新设置已保存'))}catch(e){ElMessage.error(e.message)}}
async function syncNow(){syncing.value=true;try{const d=await api('/epg/sync',{method:'POST'});ElMessage.success(`${t('更新完成')}：${d.programmes} ${t('条节目')} / ${d.matched_channels} ${t('匹配频道')}`);await Promise.all([loadConfig(),load(),loadNow()])}catch(e){ElMessage.error(e.message);await loadConfig()}finally{syncing.value=false}}
let nowTimer
watch(sourceId,load)
onMounted(async()=>{try{const h=await api('/health');if(h.timezone)appTimezone.value=h.timezone;if(h.local_date)date.value=h.local_date}catch{}await Promise.all([load(),loadNow(),loadConfig()]);nowTimer=window.setInterval(loadNow,60000)})
onBeforeUnmount(()=>{if(nowTimer)window.clearInterval(nowTimer)})
</script>
