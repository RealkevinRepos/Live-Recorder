<template>
  <el-config-provider :locale="elementLocale">
  <div class="app-shell">
    <header class="topbar">
      <div class="brand"><ImageWithFallback :src="'/static/logo.png'" alt="Live Recorder" class-name="brand-logo" /><div><strong>Live Recorder</strong><small>{{tr('直播录制管理平台')}}</small></div></div>
      <div class="top-actions"><span class="health" :class="healthHealthy ? 'ok' : 'bad'">{{ healthText }}</span><el-dropdown trigger="hover" :show-timeout="100" :hide-timeout="180" @command="setLocale"><button class="locale-toggle" type="button" :aria-label="`Language: ${localeLabel}`" :title="localeLabel"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 5h10M9 3v2c0 5-2 8-5 10m2-6c1 2 3 4 6 5M14 19l3.5-9 3.5 9m-5.8-2h4.6"/><path d="M17 3v3m-2-1h4"/></svg></button><template #dropdown><el-dropdown-menu><el-dropdown-item command="zh-CN">简体中文{{locale==='zh-CN'?' ✓':''}}</el-dropdown-item><el-dropdown-item command="zh-TW">繁體中文{{locale==='zh-TW'?' ✓':''}}</el-dropdown-item><el-dropdown-item command="en">English{{locale==='en'?' ✓':''}}</el-dropdown-item></el-dropdown-menu></template></el-dropdown><ThemeToggle /></div>
    </header>
    <main class="page-wrap">
      <section class="stats-grid">
        <el-card shadow="never" class="stat-card"><div class="stat-value">{{ sources.length }}</div><div class="stat-label">{{tr('频道总数')}}</div></el-card>
        <el-card shadow="never" class="stat-card"><div class="stat-value">{{ runningCount }}</div><div class="stat-label">{{tr('正在录制')}}</div></el-card>
        <el-card shadow="never" class="stat-card"><div class="stat-value">{{ schedules.filter(x=>x.enabled).length }}</div><div class="stat-label">{{tr('启用的定时任务')}}</div></el-card>
        <el-card shadow="never" class="stat-card"><div class="stat-value">{{ files.length }}</div><div class="stat-label">{{tr('录像文件')}}</div></el-card>
      </section>
      <el-menu mode="horizontal" :default-active="active" class="main-menu" @select="selectView">
        <el-menu-item index="channels">{{tr('频道管理')}}</el-menu-item><el-menu-item index="recordings">{{tr('录制任务')}}</el-menu-item><el-menu-item index="schedules">{{tr('定时任务')}}</el-menu-item><el-menu-item index="epg">{{tr('节目单 EPG')}}</el-menu-item><el-menu-item index="files">{{tr('录像文件')}}</el-menu-item><el-menu-item index="monitor">{{tr('实时监控')}}</el-menu-item><el-menu-item index="logs">{{tr('系统日志')}}</el-menu-item><el-menu-item index="settings">{{tr('系统设置')}}</el-menu-item>
      </el-menu>
      <div class="view-heading"><div><h2>{{ titles[active] }}</h2><p>{{ descriptions[active] }}</p></div><el-button circle plain class="global-refresh" @click="refreshAll" :loading="loading" aria-label="刷新"><el-icon><Refresh /></el-icon></el-button></div>
      <ChannelsView v-if="active==='channels'" :sources="sources" @refresh="refreshAll" />
      <RecordingsView v-else-if="active==='recordings'" :refresh-token="recordingsToken" @refresh="refreshAll" />
      <SchedulesView v-else-if="active==='schedules'" :sources="sources" :refresh-token="schedulesToken" @refresh="refreshAll" />
      <EpgView v-else-if="active==='epg'" :sources="sources" @refresh="refreshAll" />
      <FilesView v-else-if="active==='files'" :refresh-token="filesToken" @refresh="refreshAll" />
      <MonitorView v-else-if="active==='monitor'" />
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
import { Refresh } from '@element-plus/icons-vue'
import { api } from './lib/api'
import ThemeToggle from './ThemeToggle.vue'
import ImageWithFallback from './components/ImageWithFallback.vue'
import ChannelsView from './views/ChannelsView.vue'
import RecordingsView from './views/RecordingsView.vue'
import SchedulesView from './views/SchedulesView.vue'
import EpgView from './views/EpgView.vue'
import FilesView from './views/FilesView.vue'
import MonitorView from './views/MonitorView.vue'
import LogsView from './views/LogsView.vue'
import SettingsView from './views/SettingsView.vue'
const locale=ref(localStorage.getItem('lr-locale')||'zh-CN')
const localeLabel=computed(()=>({'zh-CN':'简体中文','zh-TW':'繁體中文','en':'English'}[locale.value]))
const elementLocale=computed(()=>locale.value==='zh-CN'?zhCn:locale.value==='zh-TW'?zhTw:en)
function applyDateLocale(v){dayjs.locale(v==='zh-CN'?'zh-cn':v==='zh-TW'?'zh-tw':'en')}
function setLocale(v){locale.value=v;localStorage.setItem('lr-locale',v);document.documentElement.lang=v;applyDateLocale(v)}
const active=ref('channels'),loading=ref(false),recordingsToken=ref(0),filesToken=ref(0),logsToken=ref(0),schedulesToken=ref(0),health=ref({}),sources=ref([]),schedules=ref([]),files=ref([])
const dictionaries={
 'zh-CN':{'频道管理':'频道管理','录制任务':'录制任务','定时任务':'定时任务','节目单 EPG':'节目单 EPG','录像文件':'录像文件','系统日志':'系统日志','系统设置':'系统设置','管理直播源、分组、台标及批量导入导出':'管理直播源、分组、台标及批量导入导出','查看录制状态、实时日志和录像质量':'查看录制状态、实时日志和录像质量','创建、编辑和管理自动录制计划':'创建、编辑和管理自动录制计划','导入 XMLTV 节目单并预约节目录制':'导入 XMLTV 节目单并预约节目录制','浏览、下载和删除已保存的 TS 录像':'浏览、下载和删除已保存的 TS 录像','查看最近系统运行日志':'查看最近系统运行日志','查看运行环境并调整录制并发限制':'查看运行环境并调整录制并发限制','频道总数':'频道总数','正在录制':'正在录制','启用的定时任务':'启用的定时任务','录像文件':'录像文件','刷新':'刷新','系统正常':'系统正常','系统异常':'系统异常','正在连接服务':'正在连接服务','已启用':'已启用','已禁用':'已禁用','支持 XMLTV XML / GZIP，导入后按频道 tvg-id 或手动关联 ID 匹配':'支持 XMLTV XML / GZIP，导入后按频道 tvg-id 或手动关联 ID 匹配','上次更新':'上次更新','下次更新':'下次更新','尚未更新':'尚未更新','最近错误':'最近错误','旧节目单已保留':'旧节目单已保留','该日期暂无匹配的节目单数据':'该日期暂无匹配的节目单数据','修改后需要重启 Live Recorder 服务才能生效。':'修改后需要重启 Live Recorder 服务才能生效。','服务端口由启动配置管理，请修改启动参数后重启服务。':'服务端口由启动配置管理，请修改启动参数后重启服务。','只影响新开始的录制任务，不会自动移动已有录像。':'只影响新开始的录制任务，不会自动移动已有录像。','0 表示不限制；修改后对新启动的任务生效。':'0 表示不限制；修改后对新启动的任务生效。','MB；每个分片按 128MB 预留，所有录制任务共享。':'MB；每个分片按 128MB 预留，所有录制任务共享。','包括排队、下载中和等待顺序写入的分片。':'包括排队、下载中和等待顺序写入的分片。','条；只限制前端读取窗口，不截断磁盘日志。':'条；只限制前端读取窗口，不截断磁盘日志。'},
 'zh-TW':{'频道管理':'頻道管理','录制任务':'錄製任務','定时任务':'定時任務','节目单 EPG':'節目表 EPG','录像文件':'錄影檔案','系统日志':'系統日誌','系统设置':'系統設定','管理直播源、分组、台标及批量导入导出':'管理直播來源、群組、台標及批次匯入匯出','查看录制状态、实时日志和录像质量':'查看錄製狀態、即時日誌和錄影品質','创建、编辑和管理自动录制计划':'建立、編輯和管理自動錄製排程','导入 XMLTV 节目单并预约节目录制':'匯入 XMLTV 節目表並預約節目錄製','浏览、下载和删除已保存的 TS 录像':'瀏覽、下載和刪除已儲存的 TS 錄影','查看最近系统运行日志':'查看最近系統執行日誌','查看运行环境并调整录制并发限制':'查看執行環境並調整錄製並行限制','频道总数':'頻道總數','正在录制':'正在錄製','启用的定时任务':'已啟用的定時任務','录像文件':'錄影檔案','刷新':'重新整理','系统正常':'系統正常','系统异常':'系統異常','正在连接服务':'正在連線服務','已启用':'已啟用','已禁用':'已停用','支持 XMLTV XML / GZIP，导入后按频道 tvg-id 或手动关联 ID 匹配':'支援 XMLTV XML / GZIP，匯入後依頻道 tvg-id 或手動關聯 ID 配對','上次更新':'上次更新','下次更新':'下次更新','尚未更新':'尚未更新','最近错误':'最近錯誤','旧节目单已保留':'舊節目表已保留','该日期暂无匹配的节目单数据':'該日期沒有符合條件的節目表資料','修改后需要重启 Live Recorder 服务才能生效。':'修改後需要重新啟動 Live Recorder 服務才會生效。','服务端口由启动配置管理，请修改启动参数后重启服务。':'服務連接埠由啟動設定管理，請修改啟動參數後重新啟動服務。','只影响新开始的录制任务，不会自动移动已有录像。':'僅影響新啟動的錄製任務，不會自動移動現有錄影檔案。','0 表示不限制；修改后对新启动的任务生效。':'0 代表不限制；變更後僅對新啟動的任務生效。','MB；每个分片按 128MB 预留，所有录制任务共享。':'MB；每個分片預留 128MB，由所有錄製任務共用。','包括排队、下载中和等待顺序写入的分片。':'包含排隊中、下載中及等待依序寫入的分片。','条；只限制前端读取窗口，不截断磁盘日志。':'筆；僅限制前端讀取視窗，不會截斷磁碟日誌。'},
 'en':{'频道管理':'Channels','录制任务':'Recordings','定时任务':'Schedules','节目单 EPG':'TV Guide (EPG)','录像文件':'Recording Files','系统日志':'System Logs','系统设置':'Settings','管理直播源、分组、台标及批量导入导出':'Manage sources, groups, logos, and imports/exports','查看录制状态、实时日志和录像质量':'Monitor recording status, live logs, and file quality','创建、编辑和管理自动录制计划':'Create and manage recording schedules','导入 XMLTV 节目单并预约节目录制':'Import XMLTV guides and schedule programmes','浏览、下载和删除已保存的 TS 录像':'Browse, download, and delete TS recordings','查看最近系统运行日志':'View recent application logs','查看运行环境并调整录制并发限制':'Inspect runtime and recording limits','频道总数':'Channels','正在录制':'Recording','启用的定时任务':'Enabled schedules','录像文件':'Recording Files','刷新':'Refresh','系统正常':'System healthy','系统异常':'System error','正在连接服务':'Connecting to service','已启用':'Enabled','已禁用':'Disabled','频道已启用':'Channel enabled','频道已禁用':'Channel disabled','当前节目每分钟自动刷新':'Now-playing data refreshes every minute','ID 匹配':'ID matches','名称匹配':'Name matches','正在播放':'Now playing','更新于':'Updated at','剩余':'Remaining','接下来':'Up next','当前没有节目数据':'No programme data currently','下一节目':'Next programme','节目时间轴':'Programme timeline','点击节目可预约录制':'Click a programme to schedule a recording','已启用频道名称匹配':'Channel-name matching was used','支持 XMLTV XML / GZIP；优先按 ID 匹配，未匹配时按唯一频道名称匹配':'Supports XMLTV XML/GZIP; matches IDs first, then unique channel names','暂无正在播放的节目数据':'No now-playing data available','定时任务已启用':'Schedule enabled','定时任务已禁用':'Schedule disabled','请先选择频道':'Select at least one channel first','批量操作完成':'Bulk operation completed','支持 XMLTV XML / GZIP，导入后按频道 tvg-id 或手动关联 ID 匹配':'Supports XMLTV XML/GZIP. Channels are matched by tvg-id or a manually linked ID.','上次更新':'Last sync','下次更新':'Next sync','尚未更新':'Never','最近错误':'Last error','旧节目单已保留':'The previous guide has been kept','该日期暂无匹配的节目单数据':'No matching programme data for this date','修改后需要重启 Live Recorder 服务才能生效。':'Restart Live Recorder for this change to take effect.','服务端口由启动配置管理，请修改启动参数后重启服务。':'The service port is managed by the startup configuration. Change the startup option and restart the service.','只影响新开始的录制任务，不会自动移动已有录像。':'Applies only to new recordings. Existing files are not moved.','0 表示不限制；修改后对新启动的任务生效。':'0 means unlimited. Changes apply to newly started recordings.','MB；每个分片按 128MB 预留，所有录制任务共享。':'MB. A 128 MB reservation is used per segment and shared by all recording tasks.','包括排队、下载中和等待顺序写入的分片。':'Includes queued, downloading, and downloaded segments waiting to be written in order.','条；只限制前端读取窗口，不截断磁盘日志。':'Lines. Limits only the frontend log window; disk logs are not truncated.','服务端口由启动配置管理。':'The service port is managed by the startup configuration.'}}
const extraTranslations={
 'zh-TW':{'频道':'頻道','状态':'狀態','引擎':'引擎','文件大小':'檔案大小','媒体时长':'媒體時長','开始时间':'開始時間','操作':'操作','暂停':'暫停','继续':'繼續','停止':'停止','删记录':'刪除記錄','删+文件':'刪除記錄及檔案','更早日志':'較早日誌','更新日志':'更新日誌','暂无录制任务':'目前沒有錄製任務','录制中':'錄製中','已暂停':'已暫停','停止中':'停止中','已完成':'已完成','已停止':'已停止','错误':'錯誤','异常中断':'異常中斷','录制不完整':'錄製不完整','TS 存在警告':'TS 有警告','已检测':'已檢查','待检测':'待檢查','新建定时任务':'新增定時任務','任务名称':'任務名稱','重复方式':'重複方式','单次':'單次','每天':'每天','每周':'每週','日期':'日期','开始日期':'開始日期','星期':'星期','开始时间':'開始時間','录制时长':'錄製時長','创建任务':'建立任務','重置':'重設','任务':'任務','重复':'重複','日期 / 星期':'日期／星期','时长':'時長','下次执行':'下次執行','运行中':'啟用中','保存':'儲存','取消':'取消','编辑':'編輯','删除':'刪除','启用':'啟用','节目单自动更新':'節目表自動更新','XMLTV 地址':'XMLTV 位址','更新间隔':'更新間隔','小时':'小時','保存设置':'儲存設定','立即更新':'立即更新','手动导入节目单':'手動匯入節目表','选择 XMLTV 文件':'選擇 XMLTV 檔案','开始导入':'開始匯入','节目单':'節目表','所有频道':'所有頻道','查询':'查詢','开始':'開始','结束':'結束','节目':'節目','简介':'簡介','预约录制':'預約錄製','运行环境':'執行環境','版本':'版本','时区':'時區','可用':'可用','不可用':'不可用','最大并发':'最大並行數','服务设置':'服務設定','Web 管理端口':'Web 管理連接埠','录像保存目录':'錄影儲存目錄','录制设置':'錄製設定','最大并发录制任务':'最大並行錄製任務','单频道分片下载并发数':'單頻道分片下載並行數','全局下载缓存上限':'全域下載快取上限','全局待写入队列上限':'全域待寫入佇列上限','前端日志显示缓存':'前端日誌顯示快取','添加频道':'新增頻道','清空':'清空','频道名称':'頻道名稱','分组':'群組','EPG 频道 ID':'EPG 頻道 ID','状态':'狀態','搜索频道、分组、tvg-id':'搜尋頻道、群組、tvg-id','按频道名称':'依頻道名稱','按分组名称':'依群組名稱','全选当前结果':'全選目前結果','取消选择':'取消選取','批量启用':'批次啟用','批量禁用':'批次停用','批量分组':'批次群組','导出所选':'匯出所選','导出全部':'匯出全部','批量删除':'批次刪除','导入 M3U':'匯入 M3U','导入台标 ZIP':'匯入台標 ZIP','台标':'台標','播放地址':'播放位址','复制':'複製','协议':'協定','录制':'錄製','外部播放器':'外部播放器','编辑':'編輯','删除':'刪除','关闭':'關閉','我已复制':'我已複製','文件名':'檔案名稱','相对路径':'相對路徑','大小':'大小','修改时间':'修改時間','下载':'下載','系统日志 · 最近 250 行':'系統日誌 · 最近 250 行','直播录制管理平台':'直播錄製管理平台','已展开':'已展開','已收起':'已收合','收起':'收合','展开':'展開','频道列表':'頻道清單','已选':'已選','个':'個','暂无频道':'目前沒有頻道','启用':'啟用','禁用':'停用','台标 URL':'台標 URL','直播地址':'直播位址','例如：CCTV-1 综合':'例如：CCTV-1 綜合','例如：央视':'例如：央視','节目单频道 ID，不填则按 tvg-id 匹配':'節目表頻道 ID，留空則依 tvg-id 配對','暂无录像文件':'目前沒有錄影檔案','暂无日志':'目前沒有日誌'},
 'en':{'频道':'Channel','状态':'Status','引擎':'Engine','文件大小':'File size','媒体时长':'Media duration','开始时间':'Start time','操作':'Actions','暂停':'Pause','继续':'Resume','停止':'Stop','删记录':'Delete record','删+文件':'Delete + file','更早日志':'Older logs','更新日志':'Refresh logs','暂无录制任务':'No recording tasks','录制中':'Recording','已暂停':'Paused','停止中':'Stopping','已完成':'Completed','已停止':'Stopped','错误':'Error','异常中断':'Interrupted','录制不完整':'Partial','TS 存在警告':'TS warnings','已检测':'Checked','待检测':'Pending','新建定时任务':'New schedule','任务名称':'Task name','重复方式':'Repeat','单次':'Once','每天':'Daily','每周':'Weekly','日期':'Date','开始日期':'Start date','星期':'Weekdays','开始时间':'Start time','录制时长':'Duration','创建任务':'Create schedule','重置':'Reset','任务':'Task','重复':'Repeat','日期 / 星期':'Date / weekdays','时长':'Duration','下次执行':'Next run','运行中':'Enabled','保存':'Save','取消':'Cancel','编辑':'Edit','删除':'Delete','启用':'Enable','节目单自动更新':'Automatic EPG updates','XMLTV 地址':'XMLTV URL','更新间隔':'Update interval','小时':'hours','保存设置':'Save settings','立即更新':'Sync now','手动导入节目单':'Import EPG manually','选择 XMLTV 文件':'Choose XMLTV file','开始导入':'Import','节目单':'TV guide','所有频道':'All channels','查询':'Search','开始':'Start','结束':'End','节目':'Programme','简介':'Description','预约录制':'Schedule recording','运行环境':'Runtime','版本':'Version','时区':'Timezone','可用':'Available','不可用':'Unavailable','最大并发':'Max concurrency','服务设置':'Service settings','Web 管理端口':'Web port','录像保存目录':'Recording directory','录制设置':'Recording settings','最大并发录制任务':'Maximum concurrent recordings','单频道分片下载并发数':'Segment workers per channel','全局下载缓存上限':'Global download buffer limit','全局待写入队列上限':'Global pending-write queue','前端日志显示缓存':'Frontend log cache','添加频道':'Add channel','清空':'Clear','频道名称':'Channel name','分组':'Group','EPG 频道 ID':'EPG channel ID','状态':'Status','搜索频道、分组、tvg-id':'Search channels, groups, tvg-id','按频道名称':'Sort by channel','按分组名称':'Sort by group','全选当前结果':'Select current results','取消选择':'Clear selection','批量启用':'Enable selected','批量禁用':'Disable selected','批量分组':'Group selected','导出所选':'Export selected','导出全部':'Export all','批量删除':'Delete selected','导入 M3U':'Import M3U','导入台标 ZIP':'Import logo ZIP','台标':'Logo','播放地址':'Stream URL','复制':'Copy','协议':'Protocol','录制':'Record','外部播放器':'External player','编辑':'Edit','删除':'Delete','关闭':'Close','我已复制':'Copied','文件名':'Filename','相对路径':'Relative path','大小':'Size','修改时间':'Modified','下载':'Download','系统日志 · 最近 250 行':'System logs · Latest 250 lines','直播录制管理平台':'Live stream recording manager','已展开':'Expanded','已收起':'Collapsed','收起':'Collapse','展开':'Expand','频道列表':'Channel list','已选':'Selected','个':'items','暂无频道':'No channels','启用':'Enable','禁用':'Disable','台标 URL':'Logo URL','直播地址':'Stream URL','例如：CCTV-1 综合':'e.g. CCTV-1','例如：央视':'e.g. CCTV','节目单频道 ID，不填则按 tvg-id 匹配':'EPG channel ID; defaults to tvg-id','暂无录像文件':'No recording files','暂无日志':'No logs'}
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
 'zh-TW':{'紧凑':'緊湊','标准':'標準','宽松':'寬鬆','定时录制':'定時錄製','分钟':'分鐘','定时任务列表':'定時任務清單','暂无定时计划':'目前沒有定時排程','复制播放地址':'複製播放位址','例如 D:\\LiveRecordings':'例如 D:\\LiveRecordings','导入完成':'匯入完成','条':'筆','计划':'計畫','匹配频道':'符合的頻道','频道已启用':'頻道已啟用','频道已禁用':'頻道已停用','当前节目每分钟自动刷新':'目前節目每分鐘自動重新整理','ID 匹配':'ID 配對','名称匹配':'名稱配對','正在播放':'正在播放','更新于':'更新於','剩余':'剩餘','接下来':'接下來','当前没有节目数据':'目前沒有節目資料','下一节目':'下一個節目','节目时间轴':'節目時間軸','点击节目可预约录制':'點選節目即可預約錄製','已启用频道名称匹配':'已啟用頻道名稱配對','支持 XMLTV XML / GZIP；优先按 ID 匹配，未匹配时按唯一频道名称匹配':'支援 XMLTV XML / GZIP；優先依 ID 配對，未配對時依唯一頻道名稱配對','暂无正在播放的节目数据':'目前沒有正在播放的節目資料','定时任务已启用':'定時任務已啟用','定时任务已禁用':'定時任務已停用'},
 'en':{'紧凑':'Compact','标准':'Standard','宽松':'Spacious','定时录制':'Scheduled recording','分钟':'min','定时任务列表':'Scheduled tasks','暂无定时计划':'No scheduled tasks','复制播放地址':'Copy stream URL','例如 D:\\LiveRecordings':'e.g. D:\\LiveRecordings','导入完成':'Import complete','条':'programmes','计划':'Planned','匹配频道':'matched channels','频道已启用':'Channel enabled','频道已禁用':'Channel disabled','当前节目每分钟自动刷新':'Now-playing data refreshes every minute','ID 匹配':'ID matches','名称匹配':'Name matches','正在播放':'Now playing','更新于':'Updated at','剩余':'Remaining','接下来':'Up next','当前没有节目数据':'No programme data currently','下一节目':'Next programme','节目时间轴':'Programme timeline','点击节目可预约录制':'Click a programme to schedule a recording','已启用频道名称匹配':'Channel-name matching was used','支持 XMLTV XML / GZIP；优先按 ID 匹配，未匹配时按唯一频道名称匹配':'Supports XMLTV XML/GZIP; matches IDs first, then unique channel names','暂无正在播放的节目数据':'No now-playing data available','定时任务已启用':'Schedule enabled','定时任务已禁用':'Schedule disabled'}
}
Object.assign(dictionaries['zh-TW'],moreTranslations['zh-TW']);Object.assign(dictionaries.en,moreTranslations.en)
const uiMessages={
 'zh-TW':{'请填写频道名称和直播地址':'請填寫頻道名稱和直播位址','频道已添加':'已新增頻道','频道名称和播放地址不能为空':'頻道名稱和播放位址不可空白','频道已更新':'頻道已更新','已启动':'已啟動','确定删除频道':'確定要刪除頻道','关联定时任务也会删除。':'相關的定時任務也會一併刪除。','已删除':'已刪除','输入分组名称，留空表示取消分组':'輸入群組名稱，留空則取消分組','确定删除选中的':'確定要刪除選取的','个频道？':'個頻道？','播放地址为空':'播放位址不可為空','已复制播放地址':'已複製播放位址','当前浏览器未授权剪贴板，请在弹出的地址框中手动复制':'目前瀏覽器未授權剪貼簿，請在彈出的位址欄中手動複製','节目单导入成功':'節目表匯入成功','自动更新设置已保存':'自動更新設定已儲存','更新完成':'更新完成','条节目':'個節目','确定删除录像文件':'確定要刪除錄影檔案','此操作不可恢复。':'此操作無法復原。','文件已删除':'檔案已刪除','停止请求已发送':'已送出停止要求','同时删除录像文件？':'同時刪除錄影檔案？','只删除录制记录，不删除录像文件？':'只刪除錄製記錄，不刪除錄影檔案？','确认操作':'確認操作','请填写任务名称':'請填寫任務名稱','请选择频道':'請選擇頻道','请选择开始时间':'請選擇開始時間','请选择开始日期':'請選擇開始日期','每周任务至少选择一天':'每週任務至少選擇一天','定时任务已创建':'已建立定時任務','定时任务已更新':'定時任務已更新','确定删除':'確定要刪除','设置已保存':'設定已儲存','端口已保存为':'連接埠已儲存為','请退出并重新启动 Live Recorder，之后从':'請結束並重新啟動 Live Recorder，之後請從','访问。':'進入。','需要重启服务':'需要重新啟動服務','知道了':'知道了'},
 'en':{'请填写频道名称和直播地址':'Enter a channel name and stream URL.','频道已添加':'Channel added.','频道名称和播放地址不能为空':'Channel name and stream URL are required.','频道已更新':'Channel updated.','已启动':'Started','确定删除频道':'Delete channel','关联定时任务也会删除。':'Associated schedules will also be deleted.','已删除':'Deleted.','输入分组名称，留空表示取消分组':'Enter a group name. Leave blank to clear the group.','确定删除选中的':'Delete selected','个频道？':'channel(s)?','播放地址为空':'Stream URL is empty.','已复制播放地址':'Stream URL copied.','当前浏览器未授权剪贴板，请在弹出的地址框中手动复制':'Clipboard access is unavailable. Copy the URL from the dialog.','节目单导入成功':'TV guide imported.','自动更新设置已保存':'Automatic update settings saved.','更新完成':'Update complete','条节目':'programmes','确定删除录像文件':'Delete recording file','此操作不可恢复。':'This action cannot be undone.','文件已删除':'File deleted.','停止请求已发送':'Stop request sent.','同时删除录像文件？':'Delete the recording file as well?','只删除录制记录，不删除录像文件？':'Delete only the recording entry and keep the file?','确认操作':'Confirm action','请填写任务名称':'Enter a task name.','请选择频道':'Select a channel.','请选择开始时间':'Select a start time.','请选择开始日期':'Select a start date.','每周任务至少选择一天':'Select at least one weekday.','定时任务已创建':'Schedule created.','定时任务已更新':'Schedule updated.','确定删除':'Delete','设置已保存':'Settings saved.','端口已保存为':'Port saved as','请退出并重新启动 Live Recorder，之后从':'Exit and restart Live Recorder, then open','访问。':'to access the service.','需要重启服务':'Service restart required','知道了':'OK'}
}
Object.assign(dictionaries['zh-TW'],uiMessages['zh-TW']);Object.assign(dictionaries.en,uiMessages.en)
Object.assign(dictionaries['zh-TW'],{
 '未知':'未知','或':'或','不限':'不限','周一':'週一','周二':'週二','周三':'週三','周四':'週四','周五':'週五','周六':'週六','周日':'週日',
 '浅色模式':'淺色模式','深色模式':'深色模式','跟随系统':'跟隨系統','点击切换':'點擊切換','当前':'目前','点击切换主题':'點擊切換主題',
 '日志':'日誌','行':'行','正在读取日志…':'正在讀取日誌…','刷新失败':'重新整理失敗','频道台标':'頻道台標',
 '新增':'新增','更新':'更新','匹配':'符合','个台标':'個台標',
 '无法调用播放器':'無法呼叫播放器','请确认播放器已安装并注册协议处理程序。':'請確認播放器已安裝並註冊協定處理程式。',
 '未检测到播放器启动响应':'未偵測到播放器啟動回應','如果播放器没有打开，请确认已安装并注册协议处理程序；也可以复制播放地址后在播放器中手动打开。':'如果播放器沒有開啟，請確認已安裝並註冊協定處理程式；也可以複製播放位址後在播放器中手動開啟。'
})
Object.assign(dictionaries.en,{
 '未知':'Unknown','或':'or','不限':'Unlimited','周一':'Monday','周二':'Tuesday','周三':'Wednesday','周四':'Thursday','周五':'Friday','周六':'Saturday','周日':'Sunday',
 '浅色模式':'Light mode','深色模式':'Dark mode','跟随系统':'Follow system','点击切换':'Click to switch','当前':'Current','点击切换主题':'Click to change theme',
 '日志':'Logs','行':'lines','正在读取日志…':'Loading logs…','刷新失败':'Refresh failed','频道台标':'Channel logo',
 '新增':'added','更新':'updated','匹配':'Matched','个台标':'logos',
 '无法调用播放器':'Unable to launch player','请确认播放器已安装并注册协议处理程序。':'Make sure the player is installed and its URL protocol handler is registered.',
 '未检测到播放器启动响应':'No launch response detected from player','如果播放器没有打开，请确认已安装并注册协议处理程序；也可以复制播放地址后在播放器中手动打开。':'If the player did not open, check that its URL protocol handler is registered, or copy the stream URL and open it manually.'
})
Object.assign(dictionaries['zh-TW'],{
 '实时监控':'即時監控','查看实时录制状态、HLS 分片资源及历史监控日志':'查看即時錄製狀態、HLS 分片資源及歷史監控日誌',
 '活动录制任务':'執行中的錄製任務','HLS 频道':'HLS 頻道','总写入速度':'總寫入速度','当前累计写入':'目前累計寫入',
 '实时录制监控':'即時錄製監控','实时采样':'即時取樣','当前没有正在录制的任务':'目前沒有正在錄製的任務',
 '录制时长':'錄製時長','当前写入速度':'目前寫入速度','当前录像文件':'目前錄影檔案','HLS 分片资源监控':'HLS 分片資源監控',
 '全局缓存预留':'全域快取預留','全局待处理名额':'全域待處理名額','按分片预留容量估算，不代表操作系统实际内存占用':'依分片預留容量估算，不代表作業系統實際記憶體用量',
 '包含排队、下载中和等待顺序写入的分片':'包含排隊中、下載中及等待依序寫入的分片','下载并发':'下載並行數','下载队列':'下載佇列',
 '待处理分片':'待處理分片','等待写入':'等待寫入','已写入分片':'已寫入分片','失败 / 丢失':'失敗／遺失','播放列表序号':'播放清單序號',
 '最近错误':'最近錯誤','监控日志':'監控日誌','选择日期':'選擇日期','下载日志':'下載日誌',
 '监控日志每 60 秒记录一次资源快照，并在任务状态或异常变化时记录事件；日志按日期保存，保留最近 7 天。':'監控日誌每 60 秒記錄一次資源快照，並在任務狀態或異常變化時記錄事件；日誌依日期保存，保留最近 7 天。',
 '暂无监控日志':'目前沒有監控日誌','可下载日期':'可下載日期','当前没有 HLS 录制任务':'目前沒有 HLS 錄製任務','下载失败':'下載失敗'
});
Object.assign(dictionaries.en,{
 '实时监控':'Live Monitor','查看实时录制状态、HLS 分片资源及历史监控日志':'View live recording status, HLS segment resources, and monitoring history',
 '活动录制任务':'Active recordings','HLS 频道':'HLS channels','总写入速度':'Total write speed','当前累计写入':'Total bytes written',
 '实时录制监控':'Live recording monitor','实时采样':'Live sampling','当前没有正在录制的任务':'No active recording tasks',
 '录制时长':'Recording time','当前写入速度':'Current write speed','当前录像文件':'Current recording file','HLS 分片资源监控':'HLS segment resource monitor',
 '全局缓存预留':'Global buffer reserved','全局待处理名额':'Global pending slots','按分片预留容量估算，不代表操作系统实际内存占用':'Estimated from per-segment reservations; not actual operating-system memory usage',
 '包含排队、下载中和等待顺序写入的分片':'Includes queued, downloading, and downloaded segments waiting for ordered writing','下载并发':'Download workers','下载队列':'Download queue',
 '待处理分片':'Pending segments','等待写入':'Waiting to write','已写入分片':'Written segments','失败 / 丢失':'Failed / lost','播放列表序号':'Playlist sequence',
 '最近错误':'Last error','监控日志':'Monitoring logs','选择日期':'Select date','下载日志':'Download log',
 '监控日志每 60 秒记录一次资源快照，并在任务状态或异常变化时记录事件；日志按日期保存，保留最近 7 天。':'Resource snapshots are logged every 60 seconds, with additional events when task states or errors change. Logs are stored by date and retained for 7 days.',
 '暂无监控日志':'No monitoring logs yet','可下载日期':'Available dates','当前没有 HLS 录制任务':'No active HLS recording tasks','下载失败':'Download failed'
});
Object.assign(dictionaries['zh-TW'],{'缓存等待':'快取等待','队列受限次数':'佇列受限次數','恢复次数':'恢復次數'});
Object.assign(dictionaries.en,{'缓存等待':'Waiting for buffer','队列受限次数':'Queue backpressure events','恢复次数':'Recovery count'});
const tr=(s)=>dictionaries[locale.value]?.[s]||s
provide('t',tr)
provide('locale',locale)
const titles=computed(()=>Object.fromEntries(Object.entries({channels:'频道管理',recordings:'录制任务',schedules:'定时任务',epg:'节目单 EPG',files:'录像文件',monitor:'实时监控',logs:'系统日志',settings:'系统设置'}).map(([k,v])=>[k,tr(v)])))
const descriptions=computed(()=>Object.fromEntries(Object.entries({channels:'管理直播源、分组、台标及批量导入导出',recordings:'查看录制状态、实时日志和录像质量',schedules:'创建、编辑和管理自动录制计划',epg:'导入 XMLTV 节目单并预约节目录制',files:'浏览、下载和删除已保存的 TS 录像',monitor:'查看实时录制状态、HLS 分片资源及历史监控日志',logs:'查看最近系统运行日志',settings:'查看运行环境并调整录制并发限制'}).map(([k,v])=>[k,tr(v)])))
const runningCount=computed(()=>health.value.running||0)
const healthHealthy=computed(()=>!!health.value.ok&&Object.values(health.value.engines||{}).every(Boolean))
const healthText=computed(()=>{if(!health.value.ok)return tr('系统异常');const missing=Object.entries(health.value.engines||{}).filter(([,ok])=>!ok).map(([name])=>name.toUpperCase());return missing.length?`${tr('系统异常')}：${missing.join(', ')}`:tr('系统正常')})
function selectView(key){active.value=key}
async function refreshAll(){recordingsToken.value++;filesToken.value++;logsToken.value++;schedulesToken.value++;loading.value=true;try{const [h,s,q,f]=await Promise.all([api('/health'),api('/sources'),api('/schedules'),api('/files')]);health.value=h;sources.value=s;schedules.value=q;files.value=f}catch(e){ElMessage.error(`${tr('刷新失败')}：${e.message}`)}finally{loading.value=false}}
async function refreshChanged(changed){
  const jobs=[]
  if(changed.includes('sources'))jobs.push(api('/sources').then(v=>sources.value=v))
  if(changed.includes('schedules'))jobs.push(api('/schedules').then(v=>schedules.value=v))
  const filesChanged=changed.includes('files')||(active.value==='files'&&changed.includes('recordings'))
  if(filesChanged)jobs.push(api('/files').then(v=>files.value=v))
  if(changed.includes('recordings'))recordingsToken.value++
  if(filesChanged)filesToken.value++
  if(changed.includes('logs'))logsToken.value++
  if(changed.includes('schedules'))schedulesToken.value++
  if(changed.includes('recordings')||changed.includes('settings')||changed.includes('sources'))jobs.push(api('/health').then(v=>health.value=v))
  try{await Promise.all(jobs)}catch(e){console.warn('自动更新失败',e)}
}
let eventSource
onMounted(()=>{document.documentElement.lang=locale.value;applyDateLocale(locale.value);refreshAll();eventSource=new EventSource('/api/events');eventSource.onmessage=(event)=>{try{const data=JSON.parse(event.data);if(Array.isArray(data.changed)&&data.changed.length)refreshChanged(data.changed)}catch(e){console.warn('变更事件解析失败',e)}};eventSource.onerror=()=>{/* EventSource 自动重连；不进行全页轮询 */}})
onBeforeUnmount(()=>eventSource?.close())
</script>
