# Live Recorder

Live Recorder 是一个供个人使用的本地直播流录制管理工具。它通过浏览器管理录制任务，直接保存原始传输流数据，不进行视频解码或转码。

## 当前版本

**1.0.0-beta.1**

当前优先维护和验证 Windows 10/11 x64 版本。应用在本机启动 Web 服务，并自动打开浏览器访问 `http://127.0.0.1:8088`；它不是原生桌面 GUI 程序。

## 功能与默认参数

- 最大同时录制任务数：`0`（不限制）。
- 单频道 HLS 分片下载并发数：`3`。
- 全局 HLS 下载、解密及写入预留缓存：`512 MB`（不是进程或容器 RSS 总内存上限）。
- 全局待写入分片队列：`18` 个共享槽位。
- 前端日志显示缓存：`100` 条；完整日志保存在本地。
- 原始 TS 录制，不进行视频解码或转码。

## Windows x64 构建

在 Windows 10/11 x64 电脑上运行：

```bat
windows\build-oneclick.bat
```

脚本会将 Python 3.11 x64、Node.js 20 x64 和 Inno Setup 6 下载到项目目录的 `.tools`，不会修改系统 PATH。首次构建需要网络连接。

构建前还必须准备经过验证的 LGPL FFmpeg/FFprobe 文件，放置在：

```text
third_party\ffmpeg\windows-x64\
```

GitHub Actions 中的 **Build Windows test artifact** 工作流会先从固定版本源码构建 FFmpeg，再构建 Windows x64 程序和安装包。该工作流需要在 GitHub Actions 页面手动运行。

预期安装包：

```text
Output\LiveRecorder-Setup-1.0.0-beta.1-x64.exe
```

## 构建验证状态

基础 CI 已验证 Python 语法检查和前端生产构建。Windows x64 安装包必须以 Windows runner 完整执行 FFmpeg 构建、应用打包和安装包检查后，才能视为构建通过。构建通过也不替代实际安装、启动和直播录制测试。

## 许可证

Live Recorder 原创项目代码采用 GNU LGPL v3.0 only（`LGPL-3.0-only`），详见 `LICENSE`、`COPYING.LESSER` 和 `COPYING`。第三方依赖及 FFmpeg 遵循各自许可证，详见 `THIRD_PARTY_NOTICES.md`。
