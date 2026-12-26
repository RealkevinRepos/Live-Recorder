<template>
  <el-card shadow="never">
    <template #header><div class="card-head"><b>{{t('录像文件')}}（{{filtered.length}}）</b></div></template>
    <div class="toolbar list-filters">
      <el-input v-model="query" clearable :placeholder="t('搜索文件名或路径')"/>
      <el-select v-model="folder" clearable filterable :placeholder="t('所有路径')"><el-option v-for="f in folders" :key="f" :value="f" :label="f"/></el-select>
      <el-date-picker v-model="dates" type="daterange" value-format="YYYY-MM-DD" :start-placeholder="t('开始日期')" :end-placeholder="t('结束日期')"/>
      <ActionIcon label="批量删除" :disabled="!selected.length" @click="remove(selected)"/>
      <span class="subtext">{{t('已选')}} {{selected.length}}</span><el-button class="selection-clear" v-if="selected.length" @click="clear()">{{t('取消选择')}}</el-button>
    </div>
    <el-table ref="table" :data="paged" row-key="path" stripe size="small" @selection-change="change" :empty-text="t('暂无录像文件')">
      <el-table-column type="selection" width="45" :selectable="r=>!r.recording"/>
      <el-table-column prop="name" :label="t('文件名')" min-width="230"/>
      <el-table-column prop="path" :label="t('相对路径')" min-width="260"/>
      <el-table-column :label="t('文件大小')" width="115"><template #default="{row}">{{formatSize(row.size)}}</template></el-table-column>
      <el-table-column prop="modified" :label="t('修改时间')" min-width="175"/>
      <el-table-column :label="t('操作')" width="150" fixed="right"><template #default="{row}">
        <div class="table-actions">
          <ActionIcon label="下载" @click="download(row)"/>
          <ActionIcon label="删除" :disabled="row.recording" @click="remove([row])"/>
          <el-dropdown trigger="click" @command="cmd=>fileAction(cmd,row)"><span><ActionIcon label="更多操作" :icon="MoreVertical"/></span><template #dropdown><el-dropdown-menu>
            <el-dropdown-item command="info"><MenuGlyph name="info"/>{{t('MediaInfo 文件信息')}}</el-dropdown-item>
            <el-dropdown-item command="iina" divided><MenuGlyph name="iina"/>IINA</el-dropdown-item>
            <el-dropdown-item command="vlc"><MenuGlyph name="vlc"/>VLC</el-dropdown-item>
            <el-dropdown-item command="potplayer"><MenuGlyph name="potplayer"/>PotPlayer</el-dropdown-item>
            <el-dropdown-item command="custom"><MenuGlyph name="custom"/>{{t('自定义播放器')}}</el-dropdown-item>
            <el-dropdown-item command="copy"><MenuGlyph name="copy"/>{{t('复制播放地址')}}</el-dropdown-item>
          </el-dropdown-menu></template></el-dropdown>
        </div>
      </template></el-table-column>
    </el-table>
    <ListPager v-model:page="page" v-model:size="size" :total="filtered.length" />
    <el-dialog v-model="infoOpen" :title="t('MediaInfo 文件信息')" width="min(850px, 95vw)" v-loading="infoLoading">
      <div v-for="(track,i) in tracks" :key="i" class="media-track">
        <b>{{track['@type']}} {{track.StreamKindPos||''}}</b>
        <el-descriptions :column="2" border size="small">
          <el-descriptions-item v-for="([key,value]) in entries(track)" :key="key" :label="key">{{value}}</el-descriptions-item>
        </el-descriptions>
      </div>
    </el-dialog>
  </el-card>
</template>
<script setup>
import ListPager from '../components/ListPager.vue'
import { usePagination, usePageSelection } from '../lib/pagination' 
import { computed, inject, onMounted, ref, watch } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { api, formatSize } from '../lib/api'
import { MoreVertical } from '../lib/menuIcons'
import MenuGlyph from '../components/MenuGlyph.vue'
import { openPlayer } from '../lib/players'
const t=inject('t',x=>x)
const props=defineProps({refreshToken:{type:Number,default:0}}),emit=defineEmits(['refresh'])
const table=ref(),rows=ref([]),query=ref(''),folder=ref(''),dates=ref([]),infoOpen=ref(false),infoLoading=ref(false),tracks=ref([])
const folders=computed(()=>[...new Set(rows.value.map(r=>r.path.split('/').slice(0,-1).join('/')))].filter(Boolean).sort())
const filtered=computed(()=>rows.value.filter(r=>{
  const day=String(r.modified||'').slice(0,10),q=query.value.toLowerCase()
  return (!q||(r.name+' '+r.path).toLowerCase().includes(q))&&(!folder.value||r.path.split('/').slice(0,-1).join('/')===folder.value)&&(!dates.value?.length||(day>=dates.value[0]&&day<=dates.value[1]))
}))
function fileUrl(r){return location.origin+'/api/files/download?path='+encodeURIComponent(r.path)}
function download(r){location.href=fileUrl(r)}
function fileAction(cmd,r){return cmd==='info'?info(r):openPlayer(cmd,fileUrl(r),t)}
const {page,size,paged}=usePagination(filtered,'files')
const {selected,change,clear}=usePageSelection(paged,rows,'path',table)
watch([query,folder,dates],()=>page.value=1,{deep:true})
async function load(){try{rows.value=await api('/files')}catch(e){ElMessage.error(e.message)}}
async function remove(list){
  try{
    await ElMessageBox.confirm(t('确定永久删除所选文件？')+' ('+list.length+')',t('确认删除'),{type:'warning'})
    const errors=[]
    for(const r of list){try{await api('/files?path='+encodeURIComponent(r.path),{method:'DELETE'})}catch(e){errors.push(e.message)}}
    if(errors.length)ElMessage.error(errors.join('；'));else ElMessage.success(t('文件已删除'))
    await load();emit('refresh')
  }catch(e){if(e!=='cancel'&&e!=='close')ElMessage.error(e.message)}
}
async function info(r){tracks.value=[];infoOpen.value=true;infoLoading.value=true;try{const d=await api('/files/mediainfo?path='+encodeURIComponent(r.path));tracks.value=d.media?.track||[]}catch(e){ElMessage.error(e.message)}finally{infoLoading.value=false}}
function entries(track){return Object.entries(track).filter(([k,v])=>!k.startsWith('@')&&['string','number'].includes(typeof v))}
watch(()=>props.refreshToken,load);onMounted(load)
</script>
