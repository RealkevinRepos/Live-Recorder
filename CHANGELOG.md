# Changelog

All notable changes to Live Recorder are documented here.

## [1.0.0]

### Features and improvements

1. Integrated the updated recording pipeline with protocol-level runtime diagnostics, TS continuity/synchronization summaries and bounded post-recording checks.
2. Improved channel probing with retry and media details, including resolution, bitrate and codecs.
3. Added searchable, filterable, paginated channel, recording, schedule and file lists, with bulk deletion where supported.
4. Refined recording time selection, quick duration extensions, schedule ordering and enable/disable handling.
5. Added file information and external player actions, refined icons and tooltips, and improved table alignment and translations.
6. Reduced unnecessary page traffic and refined live monitoring and daily diagnostic logs.

### 1.0.0（简体中文）

1. 整合新版录制流程，增加各协议运行诊断、TS 连续性与同步质量摘要，并限制录制结束后的检查范围。
2. 优化频道检测与重试，显示分辨率、码率和音视频编码等信息。
3. 频道、录制任务、定时任务及录像文件列表支持查找、筛选和分页，支持的列表可批量删除。
4. 优化录制时间选择、快捷延长、定时任务排序及启用状态处理。
5. 增加文件信息和外部播放器操作，完善图标提示、表格对齐及界面翻译。
6. 减少页面不必要的请求，优化实时监控与按日保存的诊断日志。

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

