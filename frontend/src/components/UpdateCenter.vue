<template>
  <template v-if="!settings">
    <el-tooltip v-if="u.notify" :content="label('发现新版本', 'Update available') + ' ' + (u.release?.tag_name || '')">
      <button type="button" class="update-indicator" @click="open = true" :aria-label="label('查看更新','View update')">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><circle cx="12" cy="12" r="9"/><path d="M12 17V7m-4 4 4-4 4 4"/></svg>
      </button>
    </el-tooltip>
  </template>
  <el-card v-else shadow="never">
    <template #header><b>{{ label('版本更新','Version updates') }}</b></template>
    <el-form label-position="top">
      <el-form-item :label="label('自动检查','Automatic checks')">
        <el-select v-model="mode" style="width:200px">
          <el-option v-for="item in options" :key="item[0]" :value="item[0]" :label="label(item[1],item[2])"/>
        </el-select>
      </el-form-item>
      <el-form-item v-if="mode === 'custom'" :label="label('检查间隔（小时）','Interval (hours)')"><el-input-number v-model="hours" :min="1" :max="8760"/></el-form-item>
      <el-form-item :label="label('当前版本','Current version')">{{ u.current || '—' }}</el-form-item>
      <el-form-item :label="label('上次检查','Last check')">{{ lastCheck }}</el-form-item>
      <el-button @click="save">{{ label('保存设置','Save settings') }}</el-button>
      <el-button :loading="busy" @click="check">{{ label('检查更新','Check for updates') }}</el-button>
      <el-button v-if="u.skipped" @click="unskip">{{ label('取消跳过','Unskip version') }} {{ u.skipped }}</el-button>
      <p v-if="u.error">{{ label('检查失败，请稍后重试','Check failed. Please try again later.') }}</p>
    </el-form>
  </el-card>
  <el-dialog v-model="open" :title="label('版本更新','Version update')" width="min(640px, 95vw)" @close="snooze">
    <p>{{ label('当前版本','Current version') }} {{ u.current }} · {{ label('最新版本','Latest version') }} {{ u.release?.tag_name }}</p>
    <p>{{ u.release?.published_at ? new Date(u.release.published_at).toLocaleDateString() : '' }}</p>
    <pre class="release-body">{{ u.release?.body }}</pre>
    <p v-if="!u.download">{{ label("未找到当前平台的安装包，请前往 GitHub 查看。","No matching package found. Open the GitHub release to view available files.") }}</p>
    <template #footer>
      <el-button @click="skip">{{ label('跳过此版本','Skip version') }}</el-button>
      <el-button @click="github">{{ label('前往 GitHub 下载','Open GitHub release') }}</el-button>
      <el-button type="primary" :disabled="!u.download" @click="download">{{ label('下载此版本','Download this version') }}</el-button>
    </template>
  </el-dialog>
</template>
<script setup>
import { computed, inject, onMounted, onBeforeUnmount, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { updateState as u, loadUpdate, updateAction } from '../lib/updates'
const props = defineProps({settings:Boolean})
const locale = inject('locale', ref('zh-CN'))
const label = (zh,en) => locale.value === 'en' ? en : zh
const mode=ref('daily'), hours=ref(24), open=ref(false), busy=ref(false)
const options=[['daily','每天','Daily'],['weekly','每周','Weekly'],['monthly','每月','Monthly'],['custom','自定义','Custom'],['off','关闭','Off']]
const lastCheck=computed(()=>u.value.last_check ? new Date(Number(u.value.last_check)*1000).toLocaleString() : label('尚未检查','Never'))
let timer
function sync() { mode.value=u.value.mode || 'daily'; hours.value=u.value.custom_hours || 24 }
async function refresh(){try {await loadUpdate(); if(props.settings) sync()}catch{}}
async function check(){busy.value=true;try{await updateAction('check'); if(u.value.notify) open.value=true; else ElMessage.info(u.value.error ? label('检查失败','Check failed') : label('当前没有可提醒的新版本','No new version to notify'))}catch(e){ElMessage.error(e.message)}finally{busy.value=false}}
async function save(){try{await updateAction('settings','PUT',{mode:mode.value,custom_hours:hours.value});ElMessage.success(label('设置已保存','Settings saved'))}catch(e){ElMessage.error(e.message)}}
async function snooze(){try{await updateAction('dismiss','POST',{skip:false})}catch{}}
async function skip(){try{await updateAction('dismiss','POST',{skip:true});open.value=false}catch(e){ElMessage.error(e.message)}}
function download(){
  if (!u.value.download?.url) return
  const link=document.createElement("a")
  link.href=u.value.download.url
  link.download=u.value.download.name
  document.body.appendChild(link)
  link.click()
  link.remove()
  open.value=false
}
function github(){if(u.value.release?.html_url) window.open(u.value.release.html_url,'_blank','noopener,noreferrer');open.value=false}
async function unskip(){try{await updateAction('unskip')}catch(e){ElMessage.error(e.message)}}
onMounted(()=>{refresh();timer=setInterval(refresh,60000)})
onBeforeUnmount(()=>clearInterval(timer))
</script>
<style scoped>
.update-indicator{border:0;background:transparent;color:#409eff;cursor:pointer;display:inline-flex;padding:5px;animation:update-glow 2s ease-in-out infinite}
.update-indicator svg{width:24px;height:24px}
@keyframes update-glow{0%,100%{opacity:1}50%{opacity:.42}}
@media(prefers-reduced-motion:reduce){.update-indicator{animation:none}}
.release-body{white-space:pre-wrap;max-height:45vh;overflow:auto;font:inherit}
</style>
