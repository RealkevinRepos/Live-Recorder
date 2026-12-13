<template>
  <div class="monitor-view">
    <section class="monitor-summary">
      <el-card shadow="never" class="monitor-stat">
        <div class="monitor-stat-value">{{ summary.active_recordings || 0 }}</div>
        <div class="monitor-stat-label">{{ t('活动录制任务') }}</div>
      </el-card>
      <el-card shadow="never" class="monitor-stat">
        <div class="monitor-stat-value">{{ summary.hls_channels || 0 }}</div>
        <div class="monitor-stat-label">{{ t('HLS 频道') }}</div>
      </el-card>
      <el-card shadow="never" class="monitor-stat">
        <div class="monitor-stat-value">{{ formatRate(summary.total_bytes_per_second) }}</div>
        <div class="monitor-stat-label">{{ t('总写入速度') }}</div>
      </el-card>
      <el-card shadow="never" class="monitor-stat">
        <div class="monitor-stat-value">{{ formatSize(summary.total_bytes_written) }}</div>
        <div class="monitor-stat-label">{{ t('当前累计写入') }}</div>
      </el-card>
    </section>

    <el-card shadow="never">
      <template #header>
        <div class="monitor-card-header">
          <b>{{ t('实时录制监控') }}</b>
          <span class="monitor-muted">{{ t('实时采样') }} · {{ lastUpdated ? formatTime(lastUpdated) : '—' }}</span>
        </div>
      </template>
      <el-table :data="recordings" size="small" stripe :empty-text="t('当前没有正在录制的任务')">
        <el-table-column prop="channel" :label="t('频道')" min-width="130" show-overflow-tooltip />
        <el-table-column :label="t('状态')" width="100">
          <template #default="{row}"><el-tag size="small" :type="row.status==='recording'?'success':row.status==='paused'?'warning':'info'">{{ statusLabel(row.status) }}</el-tag></template>
        </el-table-column>
        <el-table-column :label="t('引擎')" min-width="180" show-overflow-tooltip>
          <template #default="{row}">{{ t(row.engine) }}</template>
        </el-table-column>
        <el-table-column :label="t('录制时长')" width="110">
          <template #default="{row}">{{ formatDuration(row.elapsed_seconds, locale.value) }}</template>
        </el-table-column>
        <el-table-column :label="t('文件大小')" width="110">
          <template #default="{row}">{{ formatSize(row.bytes_written) }}</template>
        </el-table-column>
        <el-table-column :label="t('当前写入速度')" width="130">
          <template #default="{row}">{{ formatRate(row.current_bytes_per_second) }}</template>
        </el-table-column>
        <el-table-column prop="file_name" :label="t('当前录像文件')" min-width="190" show-overflow-tooltip />
      </el-table>
    </el-card>

    <el-card shadow="never">
      <template #header><b>{{ t('HLS 分片资源监控') }}</b></template>
      <div class="monitor-global-grid">
        <div class="monitor-resource">
          <div class="monitor-resource-head"><span>{{ t('全局缓存预留') }}</span><b>{{ summary.global_buffer_reserved_mb || 0 }} / {{ summary.global_buffer_limit_mb || 512 }} MB</b></div>
          <el-progress :percentage="bufferPercent" :stroke-width="9" :show-text="false" />
          <small>{{ t('按分片预留容量估算，不代表操作系统实际内存占用') }}</small>
        </div>
        <div class="monitor-resource">
          <div class="monitor-resource-head"><span>{{ t('全局待处理名额') }}</span><b>{{ summary.global_pending_slots_used || 0 }} / {{ summary.global_pending_slots_limit || 18 }}</b></div>
          <el-progress :percentage="pendingPercent" :stroke-width="9" :show-text="false" />
          <small>{{ t('包含排队、下载中和等待顺序写入的分片') }}</small>
        </div>
      </div>
      <el-table :data="hlsChannels" size="small" stripe :empty-text="t('当前没有 HLS 录制任务')">
        <el-table-column prop="channel" :label="t('频道')" min-width="120" show-overflow-tooltip />
        <el-table-column :label="t('下载并发')" width="110">
          <template #default="{row}">{{ row.active_downloads || 0 }} / {{ row.workers || 0 }}</template>
        </el-table-column>
        <el-table-column :label="t('下载队列')" width="95">
          <template #default="{row}">{{ row.queue_size || 0 }} / {{ row.queue_limit || 18 }}</template>
        </el-table-column>
        <el-table-column :label="t('缓存等待')" width="90">
          <template #default="{row}">{{ row.buffer_waiting_workers || 0 }}</template>
        </el-table-column>
        <el-table-column :label="t('队列受限次数')" width="110">
          <template #default="{row}">{{ row.queue_backpressure_events || 0 }}</template>
        </el-table-column>
        <el-table-column :label="t('待处理分片')" width="105">
          <template #default="{row}">{{ row.pending_segments || 0 }}</template>
        </el-table-column>
        <el-table-column :label="t('等待写入')" width="95">
          <template #default="{row}">{{ row.waiting_write_segments || 0 }}</template>
        </el-table-column>
        <el-table-column :label="t('已写入分片')" width="105">
          <template #default="{row}">{{ row.downloaded_segments || 0 }}</template>
        </el-table-column>
        <el-table-column :label="t('失败 / 丢失')" width="105">
          <template #default="{row}"><span :class="(row.failed_segments||0)+(row.lost_segments||0)>0?'monitor-warning':''">{{ row.failed_segments || 0 }} / {{ row.lost_segments || 0 }}</span></template>
        </el-table-column>
        <el-table-column :label="t('播放列表序号')" min-width="140">
          <template #default="{row}">{{ row.playlist_min_seq ?? '—' }} – {{ row.playlist_max_seq ?? '—' }}</template>
        </el-table-column>
        <el-table-column :label="t('恢复次数')" width="90">
          <template #default="{row}">{{ row.playlist_recoveries || 0 }}</template>
        </el-table-column>
        <el-table-column :label="t('最近错误')" min-width="190" show-overflow-tooltip>
          <template #default="{row}"><span :class="row.last_error?'monitor-warning':'monitor-muted'">{{ row.last_error || '—' }}</span></template>
        </el-table-column>
      </el-table>
    </el-card>

    <el-card shadow="never">
      <template #header>
        <div class="monitor-card-header">
          <b>{{ t('监控日志') }}</b>
          <div class="monitor-log-actions">
            <el-select v-model="selectedDate" size="small" :placeholder="t('选择日期')" style="width:160px">
              <el-option v-for="date in logDates" :key="date" :label="date" :value="date" />
            </el-select>
            <el-button size="small" type="primary" plain :disabled="!selectedDate || !logDates.includes(selectedDate)" @click="downloadLog">{{ t('下载日志') }}</el-button>
          </div>
        </div>
      </template>
      <div class="monitor-log-note">{{ t('监控日志每 60 秒记录一次资源快照，并在任务状态或异常变化时记录事件；日志按日期保存，保留最近 7 天。') }}</div>
      <el-empty v-if="!logDates.length" :description="t('暂无监控日志')" :image-size="64" />
      <div v-else class="monitor-log-dates">{{ t('可下载日期') }}：{{ logDates.join(' · ') }}</div>
    </el-card>
  </div>
</template>

<script setup>
import { computed, inject, onBeforeUnmount, onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { api, formatDuration, formatSize, formatTime, localDate } from '../lib/api'

const t = inject('t', value => value)
const locale = inject('locale', ref('zh-CN'))
const snapshot = ref({ summary: {}, recordings: [], hls_channels: [] })
const logDates = ref([])
const selectedDate = ref(localDate())
const lastUpdated = ref('')
let pollHandle = null
let datesPollHandle = null

const summary = computed(() => snapshot.value.summary || {})
const recordings = computed(() => snapshot.value.recordings || [])
const hlsChannels = computed(() => snapshot.value.hls_channels || [])
const bufferPercent = computed(() => Math.min(100, Math.round(100 * (summary.value.global_buffer_reserved_mb || 0) / Math.max(1, summary.value.global_buffer_limit_mb || 512))))
const pendingPercent = computed(() => Math.min(100, Math.round(100 * (summary.value.global_pending_slots_used || 0) / Math.max(1, summary.value.global_pending_slots_limit || 18))))

function formatRate(value) {
  return `${formatSize(Math.max(0, Number(value) || 0))}/s`
}
function statusLabel(status) {
  return ({ recording: t('录制中'), paused: t('已暂停'), stopping: t('停止中') })[status] || status || '—'
}
async function refresh() {
  try {
    const value = await api('/monitor')
    snapshot.value = value
    lastUpdated.value = value.updated_at || ''
  } catch (error) {
    console.warn('Live monitor refresh failed', error)
  }
}
async function loadLogDates() {
  try {
    const result = await api('/monitor/logs/dates')
    logDates.value = result.dates || []
    if (!logDates.value.includes(selectedDate.value) && logDates.value.length) {
      selectedDate.value = logDates.value[0]
    }
  } catch (error) {
    console.warn('Monitor log dates unavailable', error)
  }
}
async function downloadLog() {
  if (!selectedDate.value) return
  try {
    const response = await fetch(`/api/monitor/logs/${encodeURIComponent(selectedDate.value)}`)
    if (!response.ok) {
      let message = response.statusText
      try { const data = await response.json(); message = data.detail || message } catch {}
      throw new Error(message)
    }
    const blob = await response.blob()
    const url = URL.createObjectURL(blob)
    const anchor = document.createElement('a')
    anchor.href = url
    anchor.download = `hls-monitor-${selectedDate.value}.jsonl`
    document.body.appendChild(anchor)
    anchor.click()
    anchor.remove()
    URL.revokeObjectURL(url)
  } catch (error) {
    ElMessage.error(error.message || t('下载失败'))
  }
}

onMounted(() => {
  refresh()
  loadLogDates()
  pollHandle = window.setInterval(refresh, 2000)
  datesPollHandle = window.setInterval(loadLogDates, 30000)
})
onBeforeUnmount(() => {
  if (pollHandle !== null) window.clearInterval(pollHandle)
  if (datesPollHandle !== null) window.clearInterval(datesPollHandle)
})
</script>
