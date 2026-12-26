<template>
  <el-config-provider :locale="elementLocale">
  <div class="app-shell">
    <header class="topbar">
      <div class="brand"><ImageWithFallback :src="'/static/logo.png'" alt="Live Recorder" class-name="brand-logo" /><div><strong>Live Recorder</strong><small>{{tr('直播录制管理平台')}}</small></div></div>
      <div class="top-actions"><UpdateCenter /><el-tooltip :content="healthText" placement="bottom"><span class="health-indicator" :class="healthHealthy?'healthy':'unhealthy'" role="status" :aria-label="healthText"><el-icon><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M4 17a9 9 0 1 1 16 0H4Z"/><path d="m12 13 4-5"/><circle cx="12" cy="13" r="1.5" fill="currentColor"/><path d="M6 12h1m5-7v1m5 6h1"/></svg></el-icon></span></el-tooltip><el-dropdown trigger="hover" :show-timeout="100" :hide-timeout="180" @command="setLocale"><button class="locale-toggle" type="button" :aria-label="`Language: ${localeLabel}`" :title="localeLabel"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 5h10M9 3v2c0 5-2 8-5 10m2-6c1 2 3 4 6 5M14 19l3.5-9 3.5 9m-5.8-2h4.6"/><path d="M17 3v3m-2-1h4"/></svg></button><template #dropdown><el-dropdown-menu><el-dropdown-item command="zh-CN">简体中文{{locale==='zh-CN'?' ✓':''}}</el-dropdown-item><el-dropdown-item command="zh-TW">繁體中文{{locale==='zh-TW'?' ✓':''}}</el-dropdown-item><el-dropdown-item command="en">English{{locale==='en'?' ✓':''}}</el-dropdown-item></el-dropdown-menu></template></el-dropdown><ThemeToggle /></div>
    </header>
    <main class="page-wrap">
      <section class="stats-grid dashboard-grid">
        <button class="dashboard-card" @click="selectView('recordings')">
          <span class="dashboard-icon recording-icon"><VideoCamera /></span>
          <span class="dashboard-content"><span class="dashboard-label">{{tr('正在录制')}}</span><strong>{{dashboard?.running ?? '—'}}</strong><small>{{tr('录制任务')}}</small></span>
        </button>
        <button class="dashboard-card" @click="selectView('schedules')">
          <span class="dashboard-icon"><Clock /></span>
          <span class="dashboard-content"><span class="dashboard-label">{{tr('即将开始')}}</span><strong>{{nextTime}}</strong><small :title="dashboard?.next?.source_name || ''">{{dashboard?.next?.source_name || tr('暂无即将开始的任务')}}</small></span>
        </button>
        <button class="dashboard-card" @click="selectView('files')">
          <span class="dashboard-icon"><FolderOpened /></span>
          <span class="dashboard-content"><span class="dashboard-label">{{tr('录像文件')}}</span><strong>{{dashboard?.file_count ?? '—'}}</strong><small>{{tr('已保存文件')}}</small></span>
        </button>
        <button class="dashboard-card" :class="diskTone" @click="selectView('settings')">
          <span class="dashboard-icon"><PieChart /></span>
          <span class="dashboard-content"><span class="dashboard-label">{{tr('磁盘剩余空间')}}</span><strong>{{diskFree}}</strong><span class="disk-bar" v-if="diskPercent !== null"><i :style="{width:diskPercent+'%'}"></i></span><small>{{diskPercent === null ? '—' : tr('已使用')+' '+diskPercent.toFixed(1)+'%'}}</small></span>
        </button>
      </section>
      <el-menu mode="horizontal" :default-active="active" class="main-menu" @select="selectView">
        <el-menu-item index="channels">{{tr('频道管理')}}</el-menu-item><el-menu-item index="recordings">{{tr('录制任务')}}</el-menu-item><el-menu-item index="schedules">{{tr('定时任务')}}</el-menu-item><el-menu-item index="epg">{{tr('节目单 EPG')}}</el-menu-item><el-menu-item index="files">{{tr('录像文件')}}</el-menu-item><el-menu-item index="monitoring">{{tr('实时监控')}}</el-menu-item><el-menu-item index="logs">{{tr('系统日志')}}</el-menu-item><el-menu-item index="settings">{{tr('系统设置')}}</el-menu-item>
      </el-menu>
      <div class="view-heading"><div><h2>{{ titles[active] }}</h2><p>{{ descriptions[active] }}</p></div></div>
      <ChannelsView v-if="active==='channels'" :sources="sources" @refresh="refreshAll" />
      <RecordingsView v-else-if="active==='recordings'" :refresh-token="recordingsToken" @refresh="refreshAll" />
      <SchedulesView v-else-if="active==='schedules'" :sources="sources" :refresh-token="schedulesToken" @refresh="refreshAll" />
      <EpgView v-else-if="active==='epg'" :sources="sources" @refresh="refreshAll" />
      <FilesView v-else-if="active==='files'" :refresh-token="filesToken" @refresh="refreshAll" />
      <MonitoringView v-else-if="active==='monitoring'" />
      <LogsView v-else-if="active==='logs'" :refresh-token="logsToken" />
      <SettingsView v-else :health="health" @refresh="refreshAll" />
    </main>
    <footer>Live Recorder · {{ health.version || '—' }} · {{ health.timezone || 'Asia/Shanghai' }}</footer>
  </div>
  </el-config-provider>
</template>
<script setup>
import { computed, onMounted, onBeforeUnmount, provide, ref } from 'vue'
import { ElMessage } from 'element-plus'
import dayjs from 'dayjs'
import 'dayjs/locale/zh-cn'
import 'dayjs/locale/zh-tw'
import zhCn from 'element-plus/es/locale/lang/zh-cn'
import zhTw from 'element-plus/es/locale/lang/zh-tw'
import en from 'element-plus/es/locale/lang/en'
import { Refresh, CircleCheck, CircleClose, VideoCamera, Clock, FolderOpened, PieChart } from '@element-plus/icons-vue'
import { api, setApiErrorTranslator } from './lib/api'
import { uiTranslations } from './lib/uiTranslations'
import ThemeToggle from './ThemeToggle.vue'
import UpdateCenter from './components/UpdateCenter.vue'
import ImageWithFallback from './components/ImageWithFallback.vue'
import ChannelsView from './views/ChannelsView.vue'
import RecordingsView from './views/RecordingsView.vue'
import SchedulesView from './views/SchedulesView.vue'
import EpgView from './views/EpgView.vue'
import FilesView from './views/FilesView.vue'
import MonitoringView from './views/MonitoringView.vue'
import LogsView from './views/LogsView.vue'
import SettingsView from './views/SettingsView.vue'
const savedLocale=localStorage.getItem('lr-locale');const locale=ref(['zh-CN','zh-TW','en'].includes(savedLocale)?savedLocale:'zh-CN')
const localeLabel=computed(()=>({'zh-CN':'简体中文','zh-TW':'繁體中文','en':'English'}[locale.value]))
const elementLocale=computed(()=>locale.value==='zh-CN'?zhCn:locale.value==='zh-TW'?zhTw:en)
function applyDateLocale(v){dayjs.locale(v==='zh-CN'?'zh-cn':v==='zh-TW'?'zh-tw':'en')}
function setLocale(v){locale.value=v;localStorage.setItem('lr-locale',v);document.documentElement.lang=v;applyDateLocale(v)}
const active=ref('channels'),loading=ref(false),recordingsToken=ref(0),filesToken=ref(0),logsToken=ref(0),schedulesToken=ref(0),health=ref({}),sources=ref([]),schedules=ref([]),files=ref([])
const dictionaries={
 'zh-CN':{'频道管理':'频道管理','录制任务':'录制任务','定时任务':'定时任务','节目单 EPG':'节目单 EPG','录像文件':'录像文件','系统日志':'系统日志','系统设置':'系统设置','管理直播源、分组、台标及批量导入导出':'管理直播源、分组、台标及批量导入导出','查看录制状态、实时日志和录像质量':'查看录制状态、实时日志和录像质量','创建、编辑和管理自动录制计划':'创建、编辑和管理自动录制计划','导入 XMLTV 节目单并预约节目录制':'导入 XMLTV 节目单并预约节目录制','浏览、下载和删除已保存的 TS 录像':'浏览、下载和删除已保存的 TS 录像','查看最近系统运行日志':'查看最近系统运行日志','查看运行环境并调整录制并发限制':'查看运行环境并调整录制并发限制','频道总数':'频道总数','正在录制':'正在录制','启用的定时任务':'启用的定时任务','录像文件':'录像文件','刷新':'刷新','系统正常':'系统正常','系统异常':'系统异常','正在连接服务':'正在连接服务','已启用':'已启用','已禁用':'已禁用','支持 XMLTV XML / GZIP，导入后按频道 tvg-id 或手动关联 ID 匹配':'支持 XMLTV XML / GZIP，导入后按频道 tvg-id 或手动关联 ID 匹配','上次更新':'上次更新','下次更新':'下次更新','尚未更新':'尚未更新','最近错误':'最近错误','旧节目单已保留':'旧节目单已保留','该日期暂无匹配的节目单数据':'该日期暂无匹配的节目单数据','修改后需要重启 Live Recorder 服务才能生效。':'修改后需要重启 Live Recorder 服务才能生效。','服务端口由启动配置管理，请修改启动参数后重启服务。':'服务端口由启动配置管理，请修改启动参数后重启服务。','只影响新开始的录制任务，不会自动移动已有录像。':'只影响新开始的录制任务，不会自动移动已有录像。','0 表示不限制；修改后对新启动的任务生效。':'0 表示不限制；修改后对新启动的任务生效。','MB；每个分片按 128MB 预留，所有录制任务共享。':'MB；每个分片按 128MB 预留，所有录制任务共享。','包括排队、下载中和等待顺序写入的分片。':'包括排队、下载中和等待顺序写入的分片。','条；只限制前端读取窗口，不截断磁盘日志。':'条；只限制前端读取窗口，不截断磁盘日志。'},
 'zh-TW':{'频道管理':'頻道管理','录制任务':'錄製任務','定时任务':'定時任務','节目单 EPG':'節目表 EPG','录像文件':'錄影檔案','系统日志':'系統日誌','系统设置':'系統設定','管理直播源、分组、台标及批量导入导出':'管理直播來源、群組、台標及批次匯入匯出','查看录制状态、实时日志和录像质量':'查看錄製狀態、即時日誌和錄影品質','创建、编辑和管理自动录制计划':'建立、編輯和管理自動錄製排程','导入 XMLTV 节目单并预约节目录制':'匯入 XMLTV 節目表並預約節目錄製','浏览、下载和删除已保存的 TS 录像':'瀏覽、下載和刪除已儲存的 TS 錄影','查看最近系统运行日志':'查看最近系統執行日誌','查看运行环境并调整录制并发限制':'查看執行環境並調整錄製並行限制','频道总数':'頻道總數','正在录制':'正在錄製','启用的定时任务':'已啟用的定時任務','录像文件':'錄影檔案','刷新':'重新整理','系统正常':'系統正常','系统异常':'系統異常','正在连接服务':'正在連線服務','已启用':'已啟用','已禁用':'已停用','支持 XMLTV XML / GZIP，导入后按频道 tvg-id 或手动关联 ID 匹配':'支援 XMLTV XML / GZIP，匯入後依頻道 tvg-id 或手動關聯 ID 配對','上次更新':'上次更新','下次更新':'下次更新','尚未更新':'尚未更新','最近错误':'最近錯誤','旧节目单已保留':'舊節目表已保留','该日期暂无匹配的节目单数据':'該日期沒有符合條件的節目表資料','修改后需要重启 Live Recorder 服务才能生效。':'修改後需要重新啟動 Live Recorder 服務才會生效。','服务端口由启动配置管理，请修改启动参数后重启服务。':'服務連接埠由啟動設定管理，請修改啟動參數後重新啟動服務。','只影响新开始的录制任务，不会自动移动已有录像。':'僅影響新啟動的錄製任務，不會自動移動現有錄影檔案。','0 表示不限制；修改后对新启动的任务生效。':'0 代表不限制；變更後僅對新啟動的任務生效。','MB；每个分片按 128MB 预留，所有录制任务共享。':'MB；每個分片預留 128MB，由所有錄製任務共用。','包括排队、下载中和等待顺序写入的分片。':'包含排隊中、下載中及等待依序寫入的分片。','条；只限制前端读取窗口，不截断磁盘日志。':'筆；僅限制前端讀取視窗，不會截斷磁碟日誌。'},
 'en':{'频道管理':'Channels','录制任务':'Recordings','定时任务':'Schedules','节目单 EPG':'TV Guide (EPG)','录像文件':'Recording Files','系统日志':'System Logs','系统设置':'Settings','管理直播源、分组、台标及批量导入导出':'Manage sources, groups, logos, and imports/exports','查看录制状态、实时日志和录像质量':'Monitor recording status, live logs, and file quality','创建、编辑和管理自动录制计划':'Create and manage recording schedules','导入 XMLTV 节目单并预约节目录制':'Import XMLTV guides and schedule programmes','浏览、下载和删除已保存的 TS 录像':'Browse, download, and delete TS recordings','查看最近系统运行日志':'View recent application logs','查看运行环境并调整录制并发限制':'Inspect runtime and recording limits','频道总数':'Channels','正在录制':'Recording','启用的定时任务':'Enabled schedules','录像文件':'Recording Files','刷新':'Refresh','系统正常':'System healthy','系统异常':'System error','正在连接服务':'Connecting to service','已启用':'Enabled','已禁用':'Disabled','频道已启用':'Channel enabled','频道已禁用':'Channel disabled','当前节目每分钟自动刷新':'Now-playing data refreshes every minute','ID 匹配':'ID matches','名称匹配':'Name matches','正在播放':'Now playing','更新于':'Updated at','剩余':'Remaining','接下来':'Up next','当前没有节目数据':'No programme data currently','下一节目':'Next programme','节目时间轴':'Programme timeline','点击节目可预约录制':'Click a programme to schedule a recording','已启用频道名称匹配':'Channel-name matching was used','支持 XMLTV XML / GZIP；优先按 ID 匹配，未匹配时按唯一频道名称匹配':'Supports XMLTV XML/GZIP; matches IDs first, then unique channel names','暂无正在播放的节目数据':'No now-playing data available','定时任务已启用':'Schedule enabled','定时任务已禁用':'Schedule disabled','请先选择频道':'Select at least one channel first','批量操作完成':'Bulk operation completed','支持 XMLTV XML / GZIP，导入后按频道 tvg-id 或手动关联 ID 匹配':'Supports XMLTV XML/GZIP. Channels are matched by tvg-id or a manually linked ID.','上次更新':'Last sync','下次更新':'Next sync','尚未更新':'Never','最近错误':'Last error','旧节目单已保留':'The previous guide has been kept','该日期暂无匹配的节目单数据':'No matching programme data for this date','修改后需要重启 Live Recorder 服务才能生效。':'Restart Live Recorder for this change to take effect.','服务端口由启动配置管理，请修改启动参数后重启服务。':'The service port is managed by the startup configuration. Change the startup option and restart the service.','只影响新开始的录制任务，不会自动移动已有录像。':'Applies only to new recordings. Existing files are not moved.','0 表示不限制；修改后对新启动的任务生效。':'0 means unlimited. Changes apply to newly started recordings.','MB；每个分片按 128MB 预留，所有录制任务共享。':'MB. A 128 MB reservation is used per segment and shared by all recording tasks.','包括排队、下载中和等待顺序写入的分片。':'Includes queued, downloading, and downloaded segments waiting to be written in order.','条；只限制前端读取窗口，不截断磁盘日志。':'Lines. Limits only the frontend log window; disk logs are not truncated.','服务端口由启动配置管理。':'The service port is managed by the startup configuration.'}}
Object.assign(dictionaries['zh-TW'],{
 '录制实时监控':'錄製即時監控','HLS 分片资源监控':'HLS 分片資源監控',
 '监控日志每分钟记录一次汇总；队列拥塞、录制停滞和恢复等状态变化即时记录，保留最近 7 天。':'監控日誌每分鐘記錄一次摘要；佇列壅塞、錄製停滯及恢復等狀態變化會即時記錄，保留最近 7 天。',
 '下载 HLS 监控日志':'下載 HLS 監控日誌',
 'HLS 录制频道数':'HLS 錄製頻道數','正在下载分片':'正在下載分片','等待缓存预算的 Worker':'等待快取預算的 Worker',
 '频道队列中等待下载':'頻道佇列中等待下載','已下载、等待顺序写入':'已下載、等待依序寫入',
 '全局待处理名额':'全域待處理名額','全局缓存占用 / 预算':'全域快取佔用／預算',
 '分片写入耗时':'分片寫入耗時','平均':'平均','峰值':'峰值',
 '队列/结果缓冲满载次数':'佇列／結果緩衝滿載次數','待处理名额等待次数':'待處理名額等待次數',
 '缓存预算等待次数':'快取預算等待次數','累计等待时间':'累計等待時間',
 '统计说明：缓存占用按分片实际字节数动态核算；下载中的分片按响应长度预留，未知长度按单片安全上限预留，写入完成后释放。等待次数和写入耗时为本次服务启动后的累计值。':'統計說明：快取佔用依分片實際位元組數動態計算；下載中的分片依回應長度預留，未知長度則依單片安全上限預留，寫入完成後釋放。等待次數及寫入耗時為本次服務啟動後的累計值。'
})
Object.assign(dictionaries.en,{
 '录制实时监控':'Recording monitor','HLS 分片资源监控':'HLS segment resource monitor',
 '监控日志每分钟记录一次汇总；队列拥塞、录制停滞和恢复等状态变化即时记录，保留最近 7 天。':'A summary is logged every minute. Queue congestion, recording stalls, and recovery transitions are logged immediately. Logs are retained for 7 days.',
 '下载 HLS 监控日志':'Download HLS monitor log',
 'HLS 录制频道数':'Active HLS channels','正在下载分片':'Segments downloading','等待缓存预算的 Worker':'Workers waiting for buffer budget',
 '频道队列中等待下载':'Queued segments','已下载、等待顺序写入':'Downloaded, awaiting ordered write',
 '全局待处理名额':'Global pending slots','全局缓存占用 / 预算':'Global buffer used / budget',
 '分片写入耗时':'Segment write time','平均':'Average','峰值':'Peak',
 '队列/结果缓冲满载次数':'Queue/result buffer saturation events','待处理名额等待次数':'Pending-slot waits',
 '缓存预算等待次数':'Buffer-budget waits','累计等待时间':'Total wait time',
 '统计说明：缓存占用按分片实际字节数动态核算；下载中的分片按响应长度预留，未知长度按单片安全上限预留，写入完成后释放。等待次数和写入耗时为本次服务启动后的累计值。':'Buffer usage is accounted by actual segment bytes. In-flight downloads reserve the response length; unknown lengths reserve the per-segment safety limit. Reservations are released after ordered writes. Wait counters and write times are cumulative since service start.'
})
const extraTranslations={
 'zh-TW':{'频道':'頻道','状态':'狀態','引擎':'引擎','文件大小':'檔案大小','媒体时长':'媒體時長','开始时间':'開始時間','操作':'操作','暂停':'暫停','继续':'繼續','停止':'停止','删除记录和日志':'刪除記錄及日誌','删除记录、日志和文件':'刪除記錄、日誌及檔案','录像文件已删除':'錄影檔案已刪除','删+文件':'刪除記錄及檔案','更早日志':'較早日誌','更新日志':'更新日誌','暂无录制任务':'目前沒有錄製任務','录制中':'錄製中','已暂停':'已暫停','停止中':'停止中','已完成':'已完成','已停止':'已停止','错误':'錯誤','异常中断':'異常中斷','录制不完整':'錄製不完整','TS 存在警告':'TS 有警告','已检测':'已檢查','待检测':'待檢查','新建定时任务':'新增定時任務','任务名称':'任務名稱','重复方式':'重複方式','单次':'單次','每天':'每天','每周':'每週','日期':'日期','开始日期':'開始日期','星期':'星期','开始时间':'開始時間','录制时长':'錄製時長','创建任务':'建立任務','重置':'重設','任务':'任務','重复':'重複','日期 / 星期':'日期／星期','时长':'時長','下次执行':'下次執行','运行中':'啟用中','保存':'儲存','取消':'取消','编辑':'編輯','删除':'刪除','启用':'啟用','节目单自动更新':'節目表自動更新','XMLTV 地址':'XMLTV 位址','更新间隔':'更新間隔','小时':'小時','保存设置':'儲存設定','立即更新':'立即更新','手动导入节目单':'手動匯入節目表','选择 XMLTV 文件':'選擇 XMLTV 檔案','开始导入':'開始匯入','节目单':'節目表','所有频道':'所有頻道','查询':'查詢','开始':'開始','结束':'結束','节目':'節目','简介':'簡介','预约录制':'預約錄製','运行环境':'執行環境','版本':'版本','时区':'時區','可用':'可用','不可用':'不可用','最大并发':'最大並行數','服务设置':'服務設定','Web 管理端口':'Web 管理連接埠','录像保存目录':'錄影儲存目錄','录制设置':'錄製設定','最大并发录制任务':'最大並行錄製任務','单频道分片下载并发数':'單頻道分片下載並行數','全局下载缓存上限':'全域下載快取上限','全局待写入队列上限':'全域待寫入佇列上限','前端日志显示缓存':'前端日誌顯示快取','添加频道':'新增頻道','清空':'清空','频道名称':'頻道名稱','分组':'群組','EPG 频道 ID':'EPG 頻道 ID','状态':'狀態','搜索频道、分组、tvg-id':'搜尋頻道、群組、tvg-id','按频道名称':'依頻道名稱','按分组名称':'依群組名稱','全选当前结果':'全選目前結果','取消选择':'取消選取','批量启用':'批次啟用','批量禁用':'批次停用','批量分组':'批次群組','导出所选':'匯出所選','导出全部':'匯出全部','批量删除':'批次刪除','导入 M3U':'匯入 M3U','导入台标 ZIP':'匯入台標 ZIP','台标':'台標','播放地址':'播放位址','复制':'複製','协议':'協定','录制':'錄製','外部播放器':'外部播放器','编辑':'編輯','删除':'刪除','关闭':'關閉','我已复制':'我已複製','文件名':'檔案名稱','相对路径':'相對路徑','大小':'大小','修改时间':'修改時間','下载':'下載','系统日志 · 最近 250 行':'系統日誌 · 最近 250 行','直播录制管理平台':'直播錄製管理平台','已展开':'已展開','已收起':'已收合','收起':'收合','展开':'展開','频道列表':'頻道清單','已选':'已選','个':'個','暂无频道':'目前沒有頻道','启用':'啟用','禁用':'停用','台标 URL':'台標 URL','直播地址':'直播位址','例如：CCTV-1 综合':'例如：CCTV-1 綜合','例如：央视':'例如：央視','节目单频道 ID，不填则按 tvg-id 匹配':'節目表頻道 ID，留空則依 tvg-id 配對','暂无录像文件':'目前沒有錄影檔案','暂无日志':'目前沒有日誌'},
 'en':{'频道':'Channel','状态':'Status','引擎':'Engine','文件大小':'File size','媒体时长':'Media duration','开始时间':'Start time','操作':'Actions','暂停':'Pause','继续':'Resume','停止':'Stop','删除记录和日志':'Delete record + log','删除记录、日志和文件':'Delete record + log + file','录像文件已删除':'Recording file deleted','删+文件':'Delete + file','更早日志':'Older logs','更新日志':'Refresh logs','暂无录制任务':'No recording tasks','录制中':'Recording','已暂停':'Paused','停止中':'Stopping','已完成':'Completed','已停止':'Stopped','错误':'Error','异常中断':'Interrupted','录制不完整':'Partial','TS 存在警告':'TS warnings','已检测':'Checked','待检测':'Pending','新建定时任务':'New schedule','任务名称':'Task name','重复方式':'Repeat','单次':'Once','每天':'Daily','每周':'Weekly','日期':'Date','开始日期':'Start date','星期':'Weekdays','开始时间':'Start time','录制时长':'Duration','创建任务':'Create schedule','重置':'Reset','任务':'Task','重复':'Repeat','日期 / 星期':'Date / weekdays','时长':'Duration','下次执行':'Next run','运行中':'Enabled','保存':'Save','取消':'Cancel','编辑':'Edit','删除':'Delete','启用':'Enable','节目单自动更新':'Automatic EPG updates','XMLTV 地址':'XMLTV URL','更新间隔':'Update interval','小时':'hours','保存设置':'Save settings','立即更新':'Sync now','手动导入节目单':'Import EPG manually','选择 XMLTV 文件':'Choose XMLTV file','开始导入':'Import','节目单':'TV guide','所有频道':'All channels','查询':'Search','开始':'Start','结束':'End','节目':'Programme','简介':'Description','预约录制':'Schedule recording','运行环境':'Runtime','版本':'Version','时区':'Timezone','可用':'Available','不可用':'Unavailable','最大并发':'Max concurrency','服务设置':'Service settings','Web 管理端口':'Web port','录像保存目录':'Recording directory','录制设置':'Recording settings','最大并发录制任务':'Maximum concurrent recordings','单频道分片下载并发数':'Segment workers per channel','全局下载缓存上限':'Global download buffer limit','全局待写入队列上限':'Global pending-write queue','前端日志显示缓存':'Frontend log cache','添加频道':'Add channel','清空':'Clear','频道名称':'Channel name','分组':'Group','EPG 频道 ID':'EPG channel ID','状态':'Status','搜索频道、分组、tvg-id':'Search channels, groups, tvg-id','按频道名称':'Sort by channel','按分组名称':'Sort by group','全选当前结果':'Select current results','取消选择':'Clear selection','批量启用':'Enable selected','批量禁用':'Disable selected','批量分组':'Group selected','导出所选':'Export selected','导出全部':'Export all','批量删除':'Delete selected','导入 M3U':'Import M3U','导入台标 ZIP':'Import logo ZIP','台标':'Logo','播放地址':'Stream URL','复制':'Copy','协议':'Protocol','录制':'Record','外部播放器':'External player','编辑':'Edit','删除':'Delete','关闭':'Close','我已复制':'Copied','文件名':'Filename','相对路径':'Relative path','大小':'Size','修改时间':'Modified','下载':'Download','系统日志 · 最近 250 行':'System logs · Latest 250 lines','直播录制管理平台':'Live stream recording manager','已展开':'Expanded','已收起':'Collapsed','收起':'Collapse','展开':'Expand','频道列表':'Channel list','已选':'Selected','个':'items','暂无频道':'No channels','启用':'Enable','禁用':'Disable','台标 URL':'Logo URL','直播地址':'Stream URL','例如：CCTV-1 综合':'e.g. CCTV-1','例如：央视':'e.g. CCTV','节目单频道 ID，不填则按 tvg-id 匹配':'EPG channel ID; defaults to tvg-id','暂无录像文件':'No recording files','暂无日志':'No logs'}
}
Object.assign(dictionaries['zh-TW'],extraTranslations['zh-TW']);Object.assign(dictionaries.en,extraTranslations.en)
Object.assign(dictionaries['zh-TW'],{
 'HLS 原始 TS 分片下载 · 不解码':'HLS 原始 TS 分片下載 · 不解碼',
 'FFmpeg RTSP/TCP · 实时合并':'FFmpeg RTSP/TCP · 即時合併',
 'FFmpeg HTTP · 实时合并':'FFmpeg HTTP · 即時合併'
})
Object.assign(dictionaries['zh-TW'],{ '个频道':'個頻道', '正在获取节目':'正在取得節目', '确认删除':'確認刪除' })
Object.assign(dictionaries.en,{ '个频道':'channels', '正在获取节目':'Fetching programmes', '确认删除':'Confirm deletion' })
Object.assign(dictionaries.en,{
 'HLS 原始 TS 分片下载 · 不解码':'HLS raw TS segment download · no decoding',
 'FFmpeg RTSP/TCP · 实时合并':'FFmpeg RTSP/TCP · live stream remux',
 'FFmpeg HTTP · 实时合并':'FFmpeg HTTP · live stream remux'
})
const moreTranslations={
 'zh-TW':{'紧凑':'緊湊','标准':'標準','宽松':'寬鬆','定时录制':'定時錄製','分钟':'分鐘','定时任务列表':'定時任務清單','暂无定时计划':'目前沒有定時排程','复制播放地址':'複製播放位址','例如 D:\\LiveRecordings':'例如 D:\\LiveRecordings','导入完成':'匯入完成','条':'筆','计划':'計畫','匹配频道':'符合的頻道','频道已启用':'頻道已啟用','频道已禁用':'頻道已停用','当前节目每分钟自动刷新':'目前節目每分鐘自動重新整理','ID 匹配':'ID 配對','名称匹配':'名稱配對','正在播放':'正在播放','更新于':'更新於','剩余':'剩餘','接下来':'接下來','当前没有节目数据':'目前沒有節目資料','下一节目':'下一個節目','节目时间轴':'節目時間軸','点击节目可预约录制':'點選節目即可預約錄製','已启用频道名称匹配':'已啟用頻道名稱配對','支持 XMLTV XML / GZIP；优先按 ID 匹配，未匹配时按唯一频道名称匹配':'支援 XMLTV XML / GZIP；優先依 ID 配對，未配對時依唯一頻道名稱配對','暂无正在播放的节目数据':'目前沒有正在播放的節目資料','定时任务已启用':'定時任務已啟用','定时任务已禁用':'定時任務已停用','持续追剧':'持續追劇','自动跟随后续日期的同一电视剧系列':'自動追蹤後續日期的同一電視劇系列','节目名称':'節目名稱','录制前后延长':'錄製前後延長','已暂停':'已暫停','暂停':'暫停','恢复':'恢復','暂无追剧计划':'目前沒有追劇計畫','录制前后延长分钟数（5 或 10）':'錄製前後延長分鐘數（5 或 10）','请输入 5 或 10 分钟':'請輸入 5 或 10 分鐘','删除后将停止自动安排后续录制':'刪除後將停止自動安排後續錄製'},
 'en':{'紧凑':'Compact','标准':'Standard','宽松':'Spacious','定时录制':'Scheduled recording','分钟':'min','定时任务列表':'Scheduled tasks','暂无定时计划':'No scheduled tasks','复制播放地址':'Copy stream URL','例如 D:\\LiveRecordings':'e.g. D:\\LiveRecordings','导入完成':'Import complete','条':'programmes','计划':'Planned','匹配频道':'matched channels','频道已启用':'Channel enabled','频道已禁用':'Channel disabled','当前节目每分钟自动刷新':'Now-playing data refreshes every minute','ID 匹配':'ID matches','名称匹配':'Name matches','正在播放':'Now playing','更新于':'Updated at','剩余':'Remaining','接下来':'Up next','当前没有节目数据':'No programme data currently','下一节目':'Next programme','节目时间轴':'Programme timeline','点击节目可预约录制':'Click a programme to schedule a recording','已启用频道名称匹配':'Channel-name matching was used','支持 XMLTV XML / GZIP；优先按 ID 匹配，未匹配时按唯一频道名称匹配':'Supports XMLTV XML/GZIP; matches IDs first, then unique channel names','暂无正在播放的节目数据':'No now-playing data available','定时任务已启用':'Schedule enabled','定时任务已禁用':'Schedule disabled'}
}
Object.assign(dictionaries['zh-TW'],moreTranslations['zh-TW']);Object.assign(dictionaries.en,moreTranslations.en)
Object.assign(dictionaries['zh-TW'],{'持续追剧':'持續追劇','自动跟随后续日期的同一电视剧系列':'自動追蹤後續日期的同一電視劇系列','节目名称':'節目名稱','录制前后延长':'錄製前後延長','已暂停':'已暫停','暂停':'暫停','恢复':'恢復','暂无追剧计划':'目前沒有追劇計畫','录制前后延长分钟数（5 或 10）':'錄製前後延長分鐘數（5 或 10）','请输入 5 或 10 分钟':'請輸入 5 或 10 分鐘','删除后将停止自动安排后续录制':'刪除後將停止自動安排後續錄製'})
Object.assign(dictionaries.en,{'持续追剧':'Series follow-up','自动跟随后续日期的同一电视剧系列':'Automatically schedule consecutive episodes of the same TV series','节目名称':'Programme','录制前后延长':'Padding before/after','已暂停':'Paused','暂停':'Pause','恢复':'Resume','暂无追剧计划':'No follow-up plans','录制前后延长分钟数（5 或 10）':'Minutes to pad before and after (5 or 10)','请输入 5 或 10 分钟':'Enter 5 or 10 minutes','删除后将停止自动安排后续录制':'Deleting stops future automatic scheduling'})
const uiMessages={
 'zh-TW':{'请填写频道名称和直播地址':'請填寫頻道名稱和直播位址','频道已添加':'已新增頻道','频道名称和播放地址不能为空':'頻道名稱和播放位址不可空白','频道已更新':'頻道已更新','已启动':'已啟動','确定删除频道':'確定要刪除頻道','关联定时任务也会删除。':'相關的定時任務也會一併刪除。','已删除':'已刪除','输入分组名称，留空表示取消分组':'輸入群組名稱，留空則取消分組','确定删除选中的':'確定要刪除選取的','个频道？':'個頻道？','播放地址为空':'播放位址不可為空','已复制播放地址':'已複製播放位址','当前浏览器未授权剪贴板，请在弹出的地址框中手动复制':'目前瀏覽器未授權剪貼簿，請在彈出的位址欄中手動複製','节目单导入成功':'節目表匯入成功','自动更新设置已保存':'自動更新設定已儲存','更新完成':'更新完成','条节目':'個節目','确定删除录像文件':'確定要刪除錄影檔案','此操作不可恢复。':'此操作無法復原。','文件已删除':'檔案已刪除','停止请求已发送':'已送出停止要求','同时删除录像文件和录制日志？':'同時刪除錄影檔案及錄製日誌？','删除录制记录及其日志？录像文件会保留。':'刪除錄製記錄及其日誌？錄影檔案會保留。','仅删除文件，录制任务记录和日志会保留。':'僅刪除檔案，錄製任務記錄及日誌會保留。','确认操作':'確認操作','请填写任务名称':'請填寫任務名稱','请选择频道':'請選擇頻道','请选择开始时间':'請選擇開始時間','请选择开始日期':'請選擇開始日期','每周任务至少选择一天':'每週任務至少選擇一天','定时任务已创建':'已建立定時任務','定时任务已更新':'定時任務已更新','确定删除':'確定要刪除','设置已保存':'設定已儲存','端口已保存为':'連接埠已儲存為','请退出并重新启动 Live Recorder，之后从':'請結束並重新啟動 Live Recorder，之後請從','访问。':'進入。','需要重启服务':'需要重新啟動服務','知道了':'知道了'},
 'en':{'请填写频道名称和直播地址':'Enter a channel name and stream URL.','频道已添加':'Channel added.','频道名称和播放地址不能为空':'Channel name and stream URL are required.','频道已更新':'Channel updated.','已启动':'Started','确定删除频道':'Delete channel','关联定时任务也会删除。':'Associated schedules will also be deleted.','已删除':'Deleted.','输入分组名称，留空表示取消分组':'Enter a group name. Leave blank to clear the group.','确定删除选中的':'Delete selected','个频道？':'channel(s)?','播放地址为空':'Stream URL is empty.','已复制播放地址':'Stream URL copied.','当前浏览器未授权剪贴板，请在弹出的地址框中手动复制':'Clipboard access is unavailable. Copy the URL from the dialog.','节目单导入成功':'TV guide imported.','自动更新设置已保存':'Automatic update settings saved.','更新完成':'Update complete','条节目':'programmes','确定删除录像文件':'Delete recording file','此操作不可恢复。':'This action cannot be undone.','文件已删除':'File deleted.','停止请求已发送':'Stop request sent.','同时删除录像文件和录制日志？':'Delete the recording file and log as well?','删除录制记录及其日志？录像文件会保留。':'Delete the recording entry and its log? The media file will be kept.','仅删除文件，录制任务记录和日志会保留。':'Only the media file is deleted. Recording history and log are kept.','确认操作':'Confirm action','请填写任务名称':'Enter a task name.','请选择频道':'Select a channel.','请选择开始时间':'Select a start time.','请选择开始日期':'Select a start date.','每周任务至少选择一天':'Select at least one weekday.','定时任务已创建':'Schedule created.','定时任务已更新':'Schedule updated.','确定删除':'Delete','设置已保存':'Settings saved.','端口已保存为':'Port saved as','请退出并重新启动 Live Recorder，之后从':'Exit and restart Live Recorder, then open','访问。':'to access the service.','需要重启服务':'Service restart required','知道了':'OK'}
}
Object.assign(dictionaries['zh-TW'],uiMessages['zh-TW']);Object.assign(dictionaries.en,uiMessages.en)
const runtimeTranslations={
 'zh-TW':{'HLS 實時資源監控':'HLS 即時資源監控','實時採樣中':'即時取樣中','當前無 HLS 錄製':'目前沒有 HLS 錄製','HLS 錄製頻道數':'HLS 錄製頻道數','正在下載分片':'正在下載分片','等待緩存名額的 Worker':'等待快取名額的 Worker','頻道隊列中等待下載':'頻道佇列中等待下載','已下載、等待順序寫入':'已下載、等待依序寫入','全局待處理名額':'全域待處理名額','全局緩存名額':'全域快取名額','分片寫入耗時':'分片寫入耗時','平均':'平均','峰值':'峰值','隊列/結果緩衝滿載次數':'佇列／結果緩衝滿載次數','待處理名額等待次數':'待處理名額等待次數','緩存名額等待次數':'快取名額等待次數','累計等待時間':'累計等待時間','統計說明：占用量為當前值；等待次數、寫入耗時為本次服務啟動後的累計值。隊列滿載表示分片暫未入隊，不等於分片丟失。':'統計說明：佔用量為目前值；等待次數、寫入耗時為本次服務啟動後的累計值。佇列滿載表示分片暫未入列，不代表分片遺失。'},
 en:{'HLS 實時資源監控':'Live HLS Resource Monitor','實時採樣中':'Live sampling','當前無 HLS 錄製':'No active HLS recordings','HLS 錄製頻道數':'Active HLS channels','正在下載分片':'Segments downloading','等待緩存名額的 Worker':'Workers waiting for buffer slots','頻道隊列中等待下載':'Queued per-channel downloads','已下載、等待順序寫入':'Downloaded, waiting for ordered write','全局待處理名額':'Global pending slots','全局緩存名額':'Global buffer slots','分片寫入耗時':'Segment write time','平均':'avg','峰值':'max','隊列/結果緩衝滿載次數':'Queue/result-buffer full attempts','待處理名額等待次數':'Pending-slot waits','緩存名額等待次數':'Buffer-slot waits','累計等待時間':'Cumulative wait time','統計說明：占用量為當前值；等待次數、寫入耗時為本次服務啟動后的累计值。队列满载表示分片暂未入队，不等于分片丢失。':'Metrics: occupancy is current; wait counts and write times are cumulative since service startup. A full queue means a segment was deferred, not that it was lost.'}
}
Object.assign(dictionaries['zh-TW'],runtimeTranslations['zh-TW']);Object.assign(dictionaries.en,runtimeTranslations.en)
Object.assign(dictionaries['zh-TW'], {
 '全局缓存占用 / 预算':'全域快取占用／預算','等待缓存预算的 Worker':'等待快取預算的 Worker','缓存预算等待次数':'快取預算等待次數','全局 HLS 缓存预算 (MB)':'全域 HLS 快取預算 (MB)','按实际分片字节数动态分配；范围 128-2048MB，不再按固定名额折算。':'依分片實際位元組數動態分配；範圍 128-2048MB，不再按固定名額換算。','统计说明：缓存占用按分片实际字节数动态核算；下载中的分片按响应长度预留，未知长度按单片安全上限预留，写入完成后释放。等待次数和写入耗时为本次服务启动后的累计值。':'統計說明：快取占用依分片實際位元組數動態計算；下載中的分片依回應長度預留，未知長度則按單片安全上限預留，寫入完成後釋放。等待次數和寫入耗時為本次服務啟動後的累計值。'
})
Object.assign(dictionaries.en, {
 '全局缓存占用 / 预算':'Global cache used / budget','等待缓存预算的 Worker':'Workers waiting for cache budget','缓存预算等待次数':'Cache-budget waits','全局 HLS 缓存预算 (MB)':'Global HLS cache budget (MB)','按实际分片字节数动态分配；范围 128-2048MB，不再按固定名额折算。':'Allocated dynamically by actual segment bytes; range 128–2048 MB, with no fixed per-segment slots.','统计说明：缓存占用按分片实际字节数动态核算；下载中的分片按响应长度预留，未知长度按单片安全上限预留，写入完成后释放。等待次数和写入耗时为本次服务启动后的累计值。':'Cache usage is accounted by segment bytes. Downloads reserve the declared response length; unknown lengths reserve the per-segment safety maximum. Reservations are released after ordered writing. Wait counts and write times accumulate since service startup.'
})
Object.assign(dictionaries['zh-TW'], {
 '錄制实时监控':'錄製即時監控','当前没有正在录制的任务':'目前沒有正在錄製的任務','运行状态':'執行狀態','已写入':'已寫入','实时写入速度':'即時寫入速度','录制时长':'錄製時長','连接次数':'連線次數','开始录制后显示各协议的实时数据；速度为近期文件写入速度。':'開始錄製後顯示各協定的即時資料；速度為近期檔案寫入速度。','HLS 分片资源监控':'HLS 分片資源監控','全局缓存名额上限':'全域快取名額上限','每个名额按 128MB 保守核算；当前容量约':'每個名額以 128MB 保守估算；目前容量約','全局待处理名额上限':'全域待處理名額上限','所有 HLS 频道共享的待处理分片名额。':'所有 HLS 頻道共用的待處理分片名額。','单频道排队分片上限':'單頻道排隊分片上限','单频道待处理分片上限':'單頻道待處理分片上限','限制每个 HLS 频道的排队及结果缓冲，避免单频道占满资源。':'限制每個 HLS 頻道的排隊及結果緩衝，避免單一頻道占滿資源。','统计说明：占用量为当前值；等待次数、写入耗时为本次服务启动后的累计值。缓存名额按每个名额 128MB 进行保守容量核算，并非预先占用物理内存。':'統計說明：佔用量為目前值；等待次數、寫入耗時為本次服務啟動後的累計值。快取名額以每個名額 128MB 保守估算，並非預先占用實體記憶體。','当前无 HLS 录制':'目前沒有 HLS 錄製','等待媒体数据':'等待媒體資料','启动中':'啟動中','正在连接':'正在連線','接收数据中':'接收資料中','连接结束，准备重试':'連線結束，準備重試','连接已结束':'連線已結束','暂未收到新数据':'暫未收到新資料','HLS 分片下载中':'HLS 分片下載中','全局缓存及队列容量需要停止所有录制后才能修改；仅对 HLS 分片引擎生效。':'變更全域快取及佇列容量前，請先停止所有錄製；這些容量限制僅適用於 HLS 分片引擎。'
})
Object.assign(dictionaries.en, {
 '录制实时监控':'Live Recording Monitor','当前没有正在录制的任务':'No active recordings','运行状态':'State','已写入':'Written','实时写入速度':'Live write speed','录制时长':'Duration','连接次数':'Connection attempts','开始录制后显示各协议的实时数据；速度为近期文件写入速度。':'Live metrics for all protocols appear while recording. Speed is the recent file-write rate.','HLS 分片资源监控':'HLS Segment Resource Monitor','全局缓存名额上限':'Global buffer-slot limit','每个名额按 128MB 保守核算；当前容量约':'Each slot is conservatively accounted as 128 MB; current capacity about','全局待处理名额上限':'Global pending-slot limit','所有 HLS 频道共享的待处理分片名额。':'Pending segment slots shared by all HLS channels.','单频道排队分片上限':'Per-channel queued-segment limit','单频道待处理分片上限':'Per-channel pending-segment limit','限制每个 HLS 频道的排队及结果缓冲，避免单频道占满资源。':'Limits each HLS channel queue and result buffer to prevent one channel from occupying all resources.','统计说明：占用量为当前值；等待次数、写入耗时为本次服务启动后的累计值。缓存名额按每个名额 128MB 进行保守容量核算，并非预先占用物理内存。':'Metrics: occupancy is current; wait counts and write times accumulate since service startup. Each buffer slot is conservatively accounted as 128 MB; this is not preallocated physical memory.','当前无 HLS 录制':'No active HLS recordings','等待媒体数据':'Waiting for media data','启动中':'Starting','正在连接':'Connecting','接收数据中':'Receiving data','连接结束，准备重试':'Connection ended; retrying','连接已结束':'Connection ended','暂未收到新数据':'No new data','HLS 分片下载中':'Downloading HLS segments','全局缓存及队列容量需要停止所有录制后才能修改；仅对 HLS 分片引擎生效。':'Stop all recordings before changing global buffer or queue limits. These limits apply to the HLS segment engine only.'
})

Object.assign(dictionaries['zh-TW'], {
  '无法调用播放器':'無法呼叫播放器','请确认播放器已安装并注册协议处理程序。':'請確認播放器已安裝並註冊通訊協定處理程式。',
  '未检测到播放器的启动响应。':'未偵測到播放器的啟動回應。','如果播放器没有打开，请确认已安装并注册协议处理程序；也可以复制播放地址后在播放器中手动打开。':'如果播放器沒有開啟，請確認已安裝並註冊通訊協定處理程式；也可以複製播放位址後在播放器中手動開啟。'
})
Object.assign(dictionaries['zh-TW'], {
  '周一':'週一','周二':'週二','周三':'週三','周四':'週四','周五':'週五','周六':'週六','周日':'週日',
  '实时采样中':'即時取樣中','不限':'不限','浅色模式':'淺色模式','深色模式':'深色模式','跟随系统':'跟隨系統',
  '点击切换':'點擊切換','点击切换主题':'點擊切換主題','主题':'主題','http(s):// 或 rtsp://':'http(s):// 或 rtsp://','刷新失败':'重新整理失敗','http(s):// or rtsp://':'http(s):// 或 rtsp://',
  '正在读取日志…':'正在讀取日誌…','日志':'日誌','行':'行'
})
Object.assign(dictionaries.en, {
  '无法调用播放器':'Unable to launch player','请确认播放器已安装并注册协议处理程序。':'Make sure the player is installed and its URL protocol handler is registered.',
  '未检测到播放器的启动响应。':'No launch response detected.','如果播放器没有打开，请确认已安装并注册协议处理程序；也可以复制播放地址后在播放器中手动打开。':'If the player did not open, make sure it is installed and its URL protocol handler is registered. You can also copy the stream URL and open it manually in the player.'
})
Object.assign(dictionaries.en, {
  '周一':'Monday','周二':'Tuesday','周三':'Wednesday','周四':'Thursday','周五':'Friday','周六':'Saturday','周日':'Sunday',
  '实时采样中':'Live sampling','不限':'Unlimited','浅色模式':'Light mode','深色模式':'Dark mode','跟随系统':'System',
  '点击切换':'Click to switch','点击切换主题':'Click to switch theme','主题':'theme','http(s):// 或 rtsp://':'http(s):// or rtsp://','刷新失败':'Refresh failed','http(s):// or rtsp://':'http(s):// or rtsp://',
  '正在读取日志…':'Loading logs…','日志':'Log','行':'lines'
})

for(const [language,labels] of Object.entries(uiTranslations))Object.assign(dictionaries[language],labels)
const tr=(s)=>{
  const dict=dictionaries[locale.value]||{}
  if(dict[s])return dict[s]
  if(typeof s==='string'){
    const split=s.indexOf('：')
    if(split>0 && dict[s.slice(0,split)])return dict[s.slice(0,split)]+': '+s.slice(split+1)
  }
  return s
}
setApiErrorTranslator(tr)
provide('t',tr)
provide('locale',locale)
Object.assign(dictionaries['en'],{'即将开始':'Starting soon','暂无即将开始的任务':'No upcoming tasks','已保存文件':'Saved files','磁盘剩余空间':'Disk free space','已使用':'Used'})
Object.assign(dictionaries['zh-TW'],{'即将开始':'即將開始','暂无即将开始的任务':'暫無即將開始的任務','已保存文件':'已儲存檔案','磁盘剩余空间':'磁碟剩餘空間','已使用':'已使用'})
Object.assign(dictionaries['en'],{'HTTP 录制模式':'HTTP recording mode','FFmpeg 实时合并':'FFmpeg remux','原始 TS 直写':'Raw TS copy','建议实时合并；更改仅影响新录制任务。':'Remux is recommended. Changes apply to new recordings.'})
Object.assign(dictionaries['zh-TW'],{'HTTP 录制模式':'HTTP 錄製模式','FFmpeg 实时合并':'FFmpeg 即時合併','原始 TS 直写':'原始 TS 直寫','建议实时合并；更改仅影响新录制任务。':'建議即時合併；變更僅影響新錄製任務。'})
Object.assign(dictionaries['en'],{'检测信息':'Media info','检测':'Probe','频道检测详情':'Channel probe details','检测正常':'Healthy','媒体有警告':'Media warning','检测失败':'Probe failed','尚未检测':'Not checked','视频':'Video','音频':'Audio','估算码率':'Estimated bitrate','检测耗时':'Probe duration','检测时间':'Checked at','详情':'Details','首包耗时':'Time to first data','TS 连续性':'TS continuity','同步错误':'Sync errors'})
Object.assign(dictionaries['zh-TW'],{'检测信息':'檢測資訊','检测':'檢測','频道检测详情':'頻道檢測詳情','检测正常':'檢測正常','媒体有警告':'媒體有警告','检测失败':'檢測失敗','尚未检测':'尚未檢測','视频':'影片','音频':'音訊','估算码率':'估算位元率','检测耗时':'檢測耗時','检测时间':'檢測時間','详情':'詳情','首包耗时':'首包耗時','TS 连续性':'TS 連續性','同步错误':'同步錯誤'})
Object.assign(dictionaries['en'],{'轻微异常':'Minor anomaly','明显异常':'Significant anomaly','探测不完整':'Incomplete probe','待识别':'Undetermined','采样大小':'Sample size','连续性异常率':'Continuity error rate','异常原因':'Reasons','探测提示':'Probe messages','质量摘要':'Quality summary','输入 TS 连续性异常':'Input TS continuity errors','输入 TS 失步':'Input TS sync losses','时间戳警告次数':'Timestamp warnings','码流警告次数':'Stream warnings','连接次数':'Connections','输出抽查':'Output sample','警告次数来自日志，可能包含同一异常的多条提示。':'Log counts may include multiple messages for one anomaly.'})
Object.assign(dictionaries['zh-TW'],{'轻微异常':'輕微異常','明显异常':'明顯異常','探测不完整':'探測不完整','待识别':'待識別','采样大小':'取樣大小','连续性异常率':'連續性異常率','异常原因':'異常原因','探测提示':'探測提示','质量摘要':'品質摘要','输入 TS 连续性异常':'輸入 TS 連續性異常','输入 TS 失步':'輸入 TS 失步','时间戳警告次数':'時間戳警告次數','码流警告次数':'碼流警告次數','连接次数':'連線次數','输出抽查':'輸出抽查','警告次数来自日志，可能包含同一异常的多条提示。':'警告次數來自日誌，可能包含同一異常的多條提示。'})
Object.assign(dictionaries.en,{
 'HTTP 原始 TS 直写':'HTTP raw TS copy','FFmpeg HTTP · 实时合并':'FFmpeg HTTP · live stream remux',
 'FFmpeg RTSP/TCP · 实时合并':'FFmpeg RTSP/TCP · live stream remux','HLS 原始 TS 分片下载 · 不解码':'HLS raw TS segment download · no decoding',
 'TS 连续计数异常':'TS continuity counter anomaly','TS 包边界失步':'TS packet sync loss','FFprobe 探测提示':'FFprobe probe message',
 '视频参数尚未完整识别':'Video parameters not fully identified','上次成功检测':'Last successful probe','检测尝试次数':'Probe attempts',
 '读取录像样本超时':'Recording sample timed out','连接或采样超时':'Connection or sampling timed out','媒体识别超时':'Media identification timed out',
 '检测总耗时超限':'Probe time limit exceeded','检测超时':'Probe timed out','频道正在检测':'Channel probe already running',
 '录制记录不存在':'Recording not found','频道不存在':'Channel not found','未检测到视频流':'No video stream detected',
 '未收到有效媒体数据':'No valid media data received','尚未检测':'Not checked'
})
Object.assign(dictionaries['zh-TW'],{
 'HTTP 原始 TS 直写':'HTTP 原始 TS 直寫','FFmpeg HTTP · 实时合并':'FFmpeg HTTP · 即時合併',
 'FFmpeg RTSP/TCP · 实时合并':'FFmpeg RTSP/TCP · 即時合併','HLS 原始 TS 分片下载 · 不解码':'HLS 原始 TS 分片下載 · 不解碼',
 'TS 连续计数异常':'TS 連續計數異常','TS 包边界失步':'TS 封包邊界失步','FFprobe 探测提示':'FFprobe 探測提示',
 '视频参数尚未完整识别':'影片參數尚未完整識別','上次成功检测':'上次成功檢測','检测尝试次数':'檢測嘗試次數',
 '连接或采样超时':'連線或取樣逾時','媒体识别超时':'媒體識別逾時','检测总耗时超限':'檢測總耗時超限'
})
Object.assign(dictionaries.en,{
 '读取录像样本':'Reading recording sample','连接或采样':'Connection or sampling','媒体识别':'Media identification',
 '读取录像样本失败':'Recording sample failed','连接或采样失败':'Connection or sampling failed','媒体识别失败':'Media identification failed',
 '检测失败':'Probe failed','未收到有效媒体数据':'No valid media data received','未检测到视频流':'No video stream detected',
 '录制记录不存在':'Recording not found','频道不存在':'Channel not found','频道正在检测':'Channel probe already running',
 '刷新失败':'Refresh failed','设置已保存':'Settings saved','已删除':'Deleted','确认删除':'Confirm deletion',
 '录制中不能调整缓存或队列容量，请停止所有录制后再修改':'Stop all recordings before changing buffer or queue limits',
 '并发上限必须是整数':'Concurrency limit must be an integer','并发上限范围为 0-100，0 表示不限制':'Concurrency limit must be 0–100; 0 means unlimited'
})
Object.assign(dictionaries['zh-TW'],{'读取录像样本':'讀取錄影樣本','连接或采样':'連線或取樣','媒体识别':'媒體識別','检测失败':'檢測失敗','频道不存在':'頻道不存在','录制记录不存在':'錄製記錄不存在'})
const titles=computed(()=>Object.fromEntries(Object.entries({channels:'频道管理',recordings:'录制任务',schedules:'定时任务',epg:'节目单 EPG',files:'录像文件',monitoring:'实时监控',logs:'系统日志',settings:'系统设置'}).map(([k,v])=>[k,tr(v)])))
const descriptions=computed(()=>Object.fromEntries(Object.entries({channels:'管理直播源、分组、台标及批量导入导出',recordings:'查看录制状态、实时日志和录像质量',schedules:'创建、编辑和管理自动录制计划',epg:'导入 XMLTV 节目单并预约节目录制',files:'浏览、下载和删除已保存的 TS 录像',monitoring:'查看当前录制任务与 HLS 分片资源状态',logs:'查看最近系统运行日志',settings:'查看运行环境并调整录制并发限制'}).map(([k,v])=>[k,tr(v)])))
const dashboard=ref(null)
const nextTime=computed(()=>{
  const n=dashboard.value?.next?.next_run
  if(!n)return '—'
  return new Intl.DateTimeFormat(locale.value, {timeZone:health.value.timezone||'Asia/Shanghai',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',hourCycle:'h23'}).format(new Date(n*1000))
})
const diskFree=computed(()=>{
  const n=dashboard.value?.disk?.free
  if(n==null)return '—'
  return n>=1e12?(n/1e12).toFixed(2)+' TB':(n/1e9).toFixed(1)+' GB'
})
const diskPercent=computed(()=>dashboard.value?.disk?.total?Math.min(100,100*dashboard.value.disk.used/dashboard.value.disk.total):null)
const diskTone=computed(()=>diskPercent.value===null?'':diskPercent.value>95?'disk-danger':diskPercent.value>85?'disk-warning':'')
async function loadDashboard(){try{dashboard.value=await api('/dashboard')}catch(e){console.warn('统计更新失败',e)}}
let dashboardTimer, dashboardDelay
function queueDashboard(){clearTimeout(dashboardDelay);dashboardDelay=setTimeout(loadDashboard,1000)}
function dashboardVisibility(){if(!document.hidden)loadDashboard()}
const runningCount=computed(()=>health.value.running||0)
const healthHealthy=computed(()=>!!health.value.ok&&Object.values(health.value.engines||{}).every(Boolean))
const healthText=computed(()=>{if(!health.value.ok)return tr('系统异常');const missing=Object.entries(health.value.engines||{}).filter(([,ok])=>!ok).map(([name])=>name.toUpperCase());return missing.length?`${tr('系统异常')}：${missing.join(', ')}`:tr('系统正常')})
function selectView(key){active.value=key}
async function refreshAll(){recordingsToken.value++;filesToken.value++;logsToken.value++;schedulesToken.value++;loading.value=true;try{const [h,s,q]=await Promise.all([api('/health'),api('/sources'),api('/schedules'),loadDashboard()]);health.value=h;sources.value=s;schedules.value=q}catch(e){ElMessage.error(`${tr('刷新失败')}：${e.message}`)}finally{loading.value=false}}
async function refreshChanged(changed){
  const jobs=[]
  if(changed.includes('sources'))jobs.push(api('/sources').then(v=>sources.value=v))
  if(changed.includes('schedules'))jobs.push(api('/schedules').then(v=>schedules.value=v))
  const filesChanged=changed.includes('files') && active.value==='files'
  if(changed.some(x=>['recordings','schedules','files'].includes(x)))queueDashboard()
  if(changed.includes('recordings') && active.value==='recordings')recordingsToken.value++
  if(filesChanged)filesToken.value++
  if(changed.includes('logs'))logsToken.value++
  if(changed.includes('schedules'))schedulesToken.value++
  if(changed.includes('recordings')||changed.includes('settings')||changed.includes('sources'))jobs.push(api('/health').then(v=>health.value=v))
  try{await Promise.all(jobs)}catch(e){console.warn('自动更新失败',e)}
}
let eventSource
onMounted(()=>{document.documentElement.lang=locale.value;applyDateLocale(locale.value);refreshAll();dashboardTimer=setInterval(()=>{if(!document.hidden)loadDashboard()},60000);document.addEventListener('visibilitychange',dashboardVisibility);eventSource=new EventSource('/api/events');eventSource.onmessage=(event)=>{try{const data=JSON.parse(event.data);if(Array.isArray(data.changed)&&data.changed.length)refreshChanged(data.changed)}catch(e){console.warn('变更事件解析失败',e)}};eventSource.onerror=()=>{/* EventSource 自动重连；不进行全页轮询 */}})
onBeforeUnmount(()=>{eventSource?.close();clearInterval(dashboardTimer);clearTimeout(dashboardDelay);document.removeEventListener('visibilitychange',dashboardVisibility)})

Object.assign(dictionaries['zh-TW'], {
 '实时监控':'即時監控','查看当前录制任务与 HLS 分片资源状态':'查看目前錄製任務與 HLS 分片資源狀態','结束时间':'結束時間',
 '结束时间早于开始时间时，按次日结束计算；开始和结束时间相同表示录制 24 小时。':'結束時間早於開始時間時，按次日結束計算；開始和結束時間相同代表錄製 24 小時。',
 '录制停止后实时资源数据会清空，完整停止前数据已写入监控日志。':'錄製停止後即時資源資料會清空，停止前的完整資料已寫入監控日誌。',
 'HLS 监控日志':'HLS 監控日誌','日志按日期分别保存，保留最近 7 天；可以选择日期下载。':'日誌依日期分開保存，保留最近 7 天；可選擇日期下載。',
 '选择日志日期':'選擇日誌日期','下载监控日志':'下載監控日誌','暂无可下载的监控日志':'目前沒有可下載的監控日誌','请选择结束时间':'請選擇結束時間',
 '修改端口后需要重启服务才会生效。':'修改連接埠後需要重新啟動服務才會生效。','当前运行方式不支持在此修改服务端口。':'目前的執行方式不支援在此修改服務連接埠。',
 '只影响新开始的录制任务；已有录像不会自动移动。':'僅影響新開始的錄製任務；既有錄影不會自動移動。','0 表示不限制；仅影响之后启动的录制任务。':'0 代表不限制；僅影響之後啟動的錄製任務。',
 '每个 HLS 频道同时下载的分片数。':'每個 HLS 頻道同時下載的分片數。','按分片实际字节数动态分配；所有 HLS 录制任务共享。':'依分片實際位元組數動態分配；所有 HLS 錄製任務共用。',
 '限制所有 HLS 频道的排队、下载和待写入分片总量。':'限制所有 HLS 頻道的排隊、下載及待寫入分片總量。','限制单个 HLS 频道占用的排队和结果缓冲。':'限制單一 HLS 頻道占用的排隊及結果緩衝。','限制单个 HLS 频道的排队、下载中和等待顺序写入的分片总量。':'限制單一 HLS 頻道的排隊、下載中及等待依序寫入的分片總量。',
 '仅限制页面显示的日志行数，不删除磁盘上的日志文件。':'僅限制頁面顯示的日誌行數，不會刪除磁碟上的日誌檔案。','HLS 缓存与队列容量需要停止所有录制后才能修改；并发和日志显示设置会应用于后续任务或页面刷新。':'HLS 快取與佇列容量需要停止所有錄製後才能修改；並行與日誌顯示設定會套用於後續任務或頁面重新整理。',
 '录制实时监控':'錄製即時監控','当前无 HLS 录制':'目前沒有 HLS 錄製','统计说明：缓存占用按分片实际字节数动态核算；下载中的分片按响应长度预留，未知长度按单片安全上限预留，写入完成后释放。等待次数和写入耗时仅统计当前仍在运行的录制会话。':'統計說明：快取占用依分片實際位元組數動態計算；下載中的分片依回應長度預留，未知長度則按單片安全上限預留，寫入完成後釋放。等待次數與寫入耗時僅統計目前仍在執行的錄製工作階段。'
})
Object.assign(dictionaries.en, {
 '实时监控':'Live Monitor','查看当前录制任务与 HLS 分片资源状态':'View active recordings and HLS segment resource usage','结束时间':'End time',
 '结束时间早于开始时间时，按次日结束计算；开始和结束时间相同表示录制 24 小时。':'When the end time is earlier than the start time, it is treated as ending the next day. Matching times mean a 24-hour recording.',
 '录制停止后实时资源数据会清空，完整停止前数据已写入监控日志。':'Live resource metrics are cleared when recording stops. Final metrics are saved to the monitor log.',
 'HLS 监控日志':'HLS monitor logs','日志按日期分别保存，保留最近 7 天；可以选择日期下载。':'Logs are stored by date and retained for 7 days. Select a date to download.',
 '选择日志日期':'Select log date','下载监控日志':'Download monitor log','暂无可下载的监控日志':'No monitor logs available','请选择结束时间':'Select an end time.',
 '修改端口后需要重启服务才会生效。':'Restart the service for the port change to take effect.','当前运行方式不支持在此修改服务端口。':'This launch mode does not support changing the service port here.',
 '只影响新开始的录制任务；已有录像不会自动移动。':'Applies only to new recordings. Existing files are not moved automatically.','0 表示不限制；仅影响之后启动的录制任务。':'0 means unlimited. Applies only to recordings started afterward.',
 '每个 HLS 频道同时下载的分片数。':'Maximum simultaneous segment downloads per HLS channel.','按分片实际字节数动态分配；所有 HLS 录制任务共享。':'Allocated dynamically by actual segment bytes and shared by all HLS recordings.',
 '限制所有 HLS 频道的排队、下载和待写入分片总量。':'Limits the total queued, downloading, and pending-write segments across all HLS channels.','限制单个 HLS 频道占用的排队和结果缓冲。':'Limits the queue and result buffer used by each HLS channel.','限制单个 HLS 频道的排队、下载中和等待顺序写入的分片总量。':'Limits the total queued, downloading, and completed segments awaiting ordered writing for each HLS channel.',
 '仅限制页面显示的日志行数，不删除磁盘上的日志文件。':'Limits the number of log lines displayed in the UI; disk logs are retained.','HLS 缓存与队列容量需要停止所有录制后才能修改；并发和日志显示设置会应用于后续任务或页面刷新。':'Stop all recordings before changing HLS cache and queue limits. Concurrency and log-display settings apply to subsequent tasks or page refreshes.',
 '录制实时监控':'Live Recording Monitor','当前无 HLS 录制':'No active HLS recordings','录制停止后实时资源数据会清空，完整停止前数据已写入监控日志。':'Live resource metrics are cleared when recordings stop. Final metrics are saved to the monitor log.',
 '统计说明：缓存占用按分片实际字节数动态核算；下载中的分片按响应长度预留，未知长度按单片安全上限预留，写入完成后释放。等待次数和写入耗时仅统计当前仍在运行的录制会话。':'Cache usage is accounted by actual segment bytes. Downloads reserve the declared response length, or the per-segment safety limit if unknown. Reservations are released after writing. Wait counts and write times cover only currently active recording sessions.'
})

</script>
