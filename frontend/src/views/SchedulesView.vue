<template>
  <div class="panel-stack">
    <el-card shadow="never">
      <template #header><div class="card-head"><b>{{t('新建定时任务')}}</b></div></template>
      <el-form :model="form" label-position="left" label-width="104px" class="form-grid form-grid-horizontal schedule-form" @submit.prevent="saveNew">
        <el-form-item :label="t('任务名称')" required><el-input v-model="form.name" :placeholder="t('定时录制')" /></el-form-item>
        <el-form-item :label="t('频道')" required><el-select v-model="form.source_id" filterable style="width:100%"><el-option v-for="s in sources" :key="s.id" :label="s.name" :value="s.id" /></el-select></el-form-item>
        <el-form-item :label="t('重复方式')"><el-select v-model="form.repeat" style="width:100%"><el-option :label="t('单次')" value="once"/><el-option :label="t('每天')" value="daily"/><el-option :label="t('每周')" value="weekly"/></el-select></el-form-item>
        <el-form-item :label="t(form.repeat==='once'?'日期':'开始日期')"><el-date-picker v-model="form.start_date" value-format="YYYY-MM-DD" style="width:100%"/></el-form-item>
        <el-form-item v-if="form.repeat==='weekly'" :label="t('星期')"><el-select v-model="form.weekdays" multiple collapse-tags collapse-tags-tooltip style="width:100%"><el-option v-for="d in days" :key="d.value" :label="t(d.label)" :value="d.value"/></el-select></el-form-item>
        <el-form-item :label="t('开始时间')" align="center" header-align="center"><LoopTime v-model="form.start_time" /></el-form-item>
        <el-form-item :label="t('结束时间')" align="center" header-align="center"><LoopTime v-model="form.end_time" /></el-form-item>
        <el-form-item :label="t('状态')" align="center" header-align="center"><el-switch v-model="form.enabled" inline-prompt :active-text="t('启用')" :inactive-text="t('禁用')" /></el-form-item>
        <el-form-item class="form-actions"><el-button :loading="savingNew" @click="saveNew">{{t('创建任务')}}</el-button><el-button @click="resetNew">{{t('重置')}}</el-button></el-form-item>
      </el-form>
      <div class="subtext schedule-hint">{{t('结束时间早于开始时间时，按次日结束计算；开始和结束时间相同表示录制 24 小时。')}}</div>
    </el-card>

    <el-card shadow="never">
      <template #header><div class="card-head"><b>{{t('定时任务列表')}}（{{ rows.length }}）</b></div></template>
      <el-table :fit="true" :data="paged" stripe size="small" row-key="id" :empty-text="t('暂无定时计划')" :row-class-name="({row})=>editingId===row.id?'is-editing-row':''">
        <el-table-column :label="t('任务')" min-width="150">
          <template #default="{row}"><el-input v-if="editingId===row.id" v-model="editDraft.name" :placeholder="t('任务名称')" size="small"/><span v-else>{{displayTaskName(row.name)}}</span></template>
        </el-table-column>
        <el-table-column :label="t('频道')" min-width="150">
          <template #default="{row}"><el-select v-if="editingId===row.id" v-model="editDraft.source_id" filterable size="small" style="width:100%"><el-option v-for="s in sources" :key="s.id" :label="s.name" :value="s.id"/></el-select><span v-else>{{row.source_name||sourceName(row.source_id)}}</span></template>
        </el-table-column>
        <el-table-column :label="t('重复')" align="center" header-align="center" min-width="115">
          <template #default="{row}"><el-select v-if="editingId===row.id" v-model="editDraft.repeat" size="small" style="width:100%"><el-option :label="t('单次')" value="once"/><el-option :label="t('每天')" value="daily"/><el-option :label="t('每周')" value="weekly"/></el-select><span v-else>{{repeatText(row.repeat,row.weekdays)}}</span></template>
        </el-table-column>
        <el-table-column :label="t('日期 / 星期')" align="center" header-align="center" min-width="205">
          <template #default="{row}">
            <div v-if="editingId===row.id" class="schedule-date-edit">
              <el-date-picker v-model="editDraft.start_date" value-format="YYYY-MM-DD" size="small" style="width:100%"/>
              <el-select v-if="editDraft.repeat==='weekly'" v-model="editDraft.weekdays" multiple collapse-tags size="small" style="width:100%"><el-option v-for="d in days" :key="d.value" :label="t(d.label)" :value="d.value"/></el-select>
            </div>
            <span v-else>{{row.repeat==='weekly'?`${row.start_date || '—'} · ${repeatText('weekly',row.weekdays)}`:(row.start_date||'—')}}</span>
          </template>
        </el-table-column>
        <el-table-column :label="t('开始时间')" align="center" header-align="center" width="130">
          <template #default="{row}"><LoopTime v-if="editingId===row.id" v-model="editDraft.start_time" /><span v-else>{{row.start_time}}</span></template>
        </el-table-column>
        <el-table-column :label="t('结束时间')" align="center" header-align="center" width="130">
          <template #default="{row}"><LoopTime v-if="editingId===row.id" v-model="editDraft.end_time" /><span v-else>{{row.end_time||legacyEndTime(row)}}</span></template>
        </el-table-column>
        <el-table-column :label="t('状态')" align="center" header-align="center" width="100">
          <template #default="{row}"><el-switch :model-value="!!row.enabled" inline-prompt :active-text="t('启用')" :inactive-text="t('禁用')" @change="value=>toggle(row,value)" /></template>
        </el-table-column>
        <el-table-column :label="t('下次执行')" align="center" header-align="center" min-width="170"><template #default="{row}">{{row.next_run?new Date(row.next_run*1000).toLocaleString(({ 'zh-CN':'zh-CN', 'zh-TW':'zh-TW', en:'en-US' })[locale.value] || 'zh-CN'):'—'}}</template></el-table-column>
        <el-table-column :label="t('操作')" width="120" fixed="right" align="center" header-align="center">
          <template #default="{row}"><div class="table-actions" v-if="editingId===row.id"><ActionIcon label="保存" :loading="savingEdit" @click="saveEdit(row)"/><ActionIcon label="取消" @click="cancelEdit"/></div><div class="table-actions" v-else><ActionIcon label="编辑" @click="edit(row)"/><ActionIcon label="删除" @click="remove(row)"/></div></template>
        </el-table-column>
      </el-table>
    <ListPager v-model:page="page" v-model:size="size" :total="rows.length" />
    </el-card>
  </div>
</template>

<script setup>
import ListPager from '../components/ListPager.vue'
import { usePagination, usePageSelection } from '../lib/pagination' 
import { inject, onMounted, reactive, ref, watch } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { api, json } from '../lib/api'
import LoopTime from '../components/LoopTime.vue'

const t=inject('t',x=>x)
const locale=inject('locale',{value:'zh-CN'})
const props = defineProps({ sources: { type: Array, default: () => [] }, refreshToken: { type: Number, default: 0 } })
const emit = defineEmits(['refresh'])
const rows = ref([])
const {page,size,paged}=usePagination(rows,'schedules')
const savingNew = ref(false)
const savingEdit = ref(false)
const editingId = ref('')
const days = [
  { label: '周一', value: 0 }, { label: '周二', value: 1 }, { label: '周三', value: 2 },
  { label: '周四', value: 3 }, { label: '周五', value: 4 }, { label: '周六', value: 5 }, { label: '周日', value: 6 }
]
const localToday = () => {
  const now = new Date()
  return `${now.getFullYear()}-${String(now.getMonth()+1).padStart(2,'0')}-${String(now.getDate()).padStart(2,'0')}`
}
const fresh = () => ({ name: t('定时录制'), source_id: props.sources[0]?.id || '', repeat: 'once', start_date: localToday(), start_time: '20:00', end_time: '21:00', weekdays: [], enabled: true })
const form = reactive(fresh())
const editDraft = reactive({ ...fresh() })

watch(() => locale.value, () => {
  if (['定时录制', 'Scheduled recording', '定時錄製'].includes(form.name)) form.name = t('定时录制')
})

watch(() => props.sources, (list) => {
  if (!form.source_id && list.length) form.source_id = list[0].id
}, { deep: true })

async function load() {
  try { rows.value = await api('/schedules') }
  catch (e) { ElMessage.error(e.message) }
}
function resetNew() { Object.assign(form, fresh()) }
function sourceName(id) { return props.sources.find(s => s.id === id)?.name || '—' }
function displayTaskName(name) { return name === '定时录制' ? t('定时录制') : name }
function legacyEndTime(row) {
  const [h,m] = String(row.start_time||'20:00').split(':').map(Number)
  const end = (h*60+m+Number(row.duration_minutes||60)) % 1440
  return `${String(Math.floor(end/60)).padStart(2,'0')}:${String(end%60).padStart(2,'0')}`
}
function edit(row) {
  if (editingId.value) cancelEdit()
  Object.assign(editDraft, {
    name: row.name === '定时录制' ? t('定时录制') : (row.name || ''), source_id: row.source_id || '', repeat: row.repeat || 'once',
    start_date: row.start_date || localToday(), start_time: row.start_time || '20:00',
    end_time: row.end_time || legacyEndTime(row),
    weekdays: String(row.weekdays || '').split(',').filter(Boolean).map(Number), enabled: !!row.enabled
  })
  editingId.value = row.id
}
function cancelEdit() { editingId.value = ''; Object.assign(editDraft, fresh()) }
function payloadFrom(draft) {
  return { name: draft.name, source_id: draft.source_id, repeat: draft.repeat, start_date: draft.start_date || '', start_time: draft.start_time, end_time: draft.end_time, weekdays: draft.repeat === 'weekly' ? [...draft.weekdays] : [], enabled: !!draft.enabled }
}
function validate(draft) {
  if (!draft.name.trim()) return ElMessage.warning(t('请填写任务名称'))
  if (!draft.source_id) return ElMessage.warning(t('请选择频道'))
  if (!draft.start_time) return ElMessage.warning(t('请选择开始时间'))
  if (!draft.end_time) return ElMessage.warning(t('请选择结束时间'))
  if (!draft.start_date) return ElMessage.warning(t('请选择开始日期'))
  if (draft.repeat === 'weekly' && !draft.weekdays.length) return ElMessage.warning(t('每周任务至少选择一天'))
  return true
}
async function saveNew() {
  if (!validate(form)) return
  savingNew.value = true
  try {
    await api('/schedules', json('POST', payloadFrom(form)))
    ElMessage.success(t('定时任务已创建'))
    resetNew(); await load(); emit('refresh')
  } catch (e) { ElMessage.error(e.message) }
  finally { savingNew.value = false }
}
async function saveEdit(row) {
  if (!validate(editDraft)) return
  savingEdit.value = true
  try {
    await api(`/schedules/${row.id}`, json('PUT', payloadFrom(editDraft)))
    ElMessage.success(t('定时任务已更新'))
    cancelEdit(); await load(); emit('refresh')
  } catch (e) { ElMessage.error(e.message) }
  finally { savingEdit.value = false }
}
async function toggle(row,value) {
  const previous=!!row.enabled;row.enabled=!!value
  try { const d=await api(`/schedules/${row.id}/toggle`,{method:'POST'});row.enabled=!!d.enabled;ElMessage.success(d.enabled?t('定时任务已启用'):t('定时任务已禁用'));await load();emit('refresh') }
  catch(e){row.enabled=previous;ElMessage.error(e.message)}
}
async function remove(row) {
  try {
    await ElMessageBox.confirm(`${t('确定删除')}“${displayTaskName(row.name)}”？`, t('确认删除'), { type: 'warning' })
    await api(`/schedules/${row.id}`, { method: 'DELETE' })
    ElMessage.success(t('已删除')); await load(); emit('refresh')
  } catch (e) { if (e !== 'cancel') ElMessage.error(e.message) }
}
function repeatText(repeat, weekdays) {
  if (repeat === 'once') return t('单次')
  if (repeat === 'daily') return t('每天')
  return `${t('每周')} ${String(weekdays || '').split(',').map(x => days[Number(x)]?.label ? t(days[Number(x)].label) : '').filter(Boolean).join(locale.value==='en'?', ': '、')}`
}
watch(() => props.refreshToken, load)
onMounted(async()=>{await load();try{const h=await api('/health');if(!form.start_date||form.start_date!==h.local_date)form.start_date=h.local_date}catch{}})
</script>
