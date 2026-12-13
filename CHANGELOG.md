# Changelog

All notable changes to Live Recorder are documented here.

## [1.0.0-beta.2] - 2026-12-13

### Features and improvements

1. Added real-time monitoring, with detailed logs retained for download and review.
2. Added multiple recording settings at both the individual-channel and global levels.
3. Added dynamic catch-up recording. Recognition capabilities are currently limited and require EPG data.
4. Changed scheduled recording from a duration setting to an end-time setting. The start-time setting remains unchanged.
5. Deleting a recording file no longer deletes its recording task. The Recording Tasks page now allows recording files and task records to be deleted separately.
6. Improved Traditional Chinese and English interface translations and display.
7. Added a dedicated Live Monitor module combining live recording status and HLS segment resource monitoring, including download concurrency, queue pressure, pending writes, cache reservations, playlist recovery counts, and segment failures/losses.
8. Added date-based JSONL monitor logs with 60-second snapshots, task-state/error events, downloadable history, and 7-day retention. Live statistics clear when the final recording task stops.

---

## [1.0.0-beta.2] - 2026-12-13（简体中文）

### 新增功能与优化

1. 新增实时监控功能，并保留详细日志，支持下载查看。
2. 新增单频道及全局多项录制设置。
3. 新增动态追录功能。目前识别能力有限，需要 EPG 信息支持。
4. 定时任务由设置录制时长改为设置结束时间，开始时间设置保持不变。
5. 删除录像文件时不再同时删除录制任务；录制任务界面支持单独删除录像文件或任务记录。
6. 优化繁体中文和英文界面显示。
7. 新增独立实时监控模块，整合实时录制状态与 HLS 分片资源监控，涵盖下载并发、队列压力、待写入分片、缓存预留、播放列表恢复次数及分片失败/丢失情况。
8. 新增按日期保存的 JSONL 监控日志，每 60 秒记录资源快照，并在任务状态或异常变化时记录事件；日志支持下载并保留 7 天。最后一个录制任务停止后清空实时统计。
