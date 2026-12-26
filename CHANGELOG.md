# Changelog

All notable changes to Live Recorder are documented here.

## [1.0.0]- 2026-12-26

### Features and improvements

1. Added runtime diagnostics for M3U8, HTTP, RTSP and other protocols, plus TS continuity and synchronization quality summaries. Post-recording checks now sample 1 MB from each end of the file to reduce disk I/O.
2. Added channel status checks with stability assessments, resolution, bitrate, and audio and video codec information.
3. Added search, filtering and pagination to channel, recording task, schedule and recording file lists, with bulk deletion where supported.
4. Added MediaInfo and file playback actions to the recording files module and improved action button layout.
5. Updated the dashboard cards to show active recordings, upcoming tasks, recorded files and free disk space.
6. Improved icon consistency, table alignment and interface translations.
7. Improved recording time selection, quick extensions, schedule ordering and enable/disable handling.
8. Reduced unnecessary page requests and improved live monitoring and daily diagnostic logs.
9. Added configurable automatic and manual update checks, with a notification icon and release details in the web interface.
10. Added version skipping and reminder postponement according to the selected check interval.
11. Added GitHub release navigation and browser downloads of the matching native package for the running platform.

## [1.0.0]- 2026-12-26（简体中文）

### 新增功能与优化

1. 增加 M3U8、HTTP、RTSP 等协议运行诊断、TS 连续性与同步质量摘要，并限制录制结束后的检查范围，头尾各检查 1 MB，减少磁盘性能开销。
2. 增加频道状态检测功能，提供稳定性评估、分辨率、码率和音视频编码等信息显示。
3. 频道、录制任务、定时任务及录像文件列表支持查找、筛选和分页，支持的列表可批量删除。
4. 录像文件模块增加 MediaInfo 查看和文件播放功能，同时优化操作按钮布局。
5. 顶部状态显示调整为正在录制、即将开始、录像文件和磁盘剩余空间，更加方便实用。
6. 完善全局图标统一、表格对齐及界面翻译。
7. 优化录制时间选择、快捷延长、定时任务排序及启用状态处理。
8. 减少页面不必要的请求，优化实时监控与按日保存的诊断日志。
9. 增加可配置的自动和手动版本检查，在网页右上角显示更新提醒及版本详情。
10. 支持跳过指定版本，并按所选检查周期延后提醒。
11. 支持跳转 GitHub Release，以及通过浏览器下载适配当前运行平台的安装包。

## [1.0.0-beta.2] - 2026-12-13

### Features and improvements

1. Added a dedicated Live Monitor module combining live recording status and HLS segment resource monitoring, including download concurrency, queue pressure, pending writes, cache reservations, playlist recovery counts, and segment failures/losses.
2. Added date-based JSONL monitor logs with 60-second snapshots, task-state/error events, downloadable history, and 7-day retention. 
3. Added multiple recording settings at both the individual-channel and global levels.
4. Added dynamic catch-up recording. Recognition capabilities are currently limited and require EPG data.
5. Changed scheduled recording from a duration setting to an end-time setting. The start-time setting remains unchanged.
6. Deleting a recording file no longer deletes its recording task. The Recording Tasks page now allows recording files and task records to be deleted separately.
7. Improved Traditional Chinese and English interface translations and display.
---

## [1.0.0-beta.2] - 2026-12-13（简体中文）

### 新增功能与优化

1. 新增独立实时监控模块，整合实时录制状态与 HLS 分片资源监控，涵盖下载并发、队列压力、待写入分片、缓存预留、播放列表恢复次数及分片失败/丢失情况。
2. 新增按日期保存的 JSONL 监控日志，每 60 秒记录资源快照，并在任务状态或异常变化时记录事件；日志支持下载并保留 7 天。
3. 新增单频道及全局多项录制设置。
4. 新增动态追录功能。目前识别能力有限，需要 EPG 信息支持。
5. 定时任务由设置录制时长改为设置结束时间，开始时间设置保持不变。
6. 删除录像文件时不再同时删除录制任务；录制任务界面支持单独删除录像文件或任务记录。
7. 优化繁体中文和英文界面显示。 

