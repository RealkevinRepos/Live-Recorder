<div align="center">
  <h1>Live Recorder</h1>
  <p><strong>版本 1.0.0-beta.2</strong></p>
  <p><a href="README.md">English</a> | <strong>简体中文</strong></p>
</div>

---

# Live Recorder

### 项目介绍

**Live Recorder — 直播流录制与管理工具**

Live Recorder 是一款面向 IPTV 和网络直播源的录制管理工具，提供直播频道管理、录制任务管理、定时录制和录制文件管理等功能。

项目重点是直接录制直播流，尽量避免不必要的转码处理，并通过图形化界面简化录制任务的配置和管理。

### 核心功能

Live Recorder 的核心是**直接录制直播流，而不是对视频进行转码**。重点功能包括：

- **直播流直录，尽量减少处理开销**：不对视频重新编码，减少不必要的 CPU 占用和画质损失。
- **专门的 HLS/M3U8 分片录制机制**：下载直播分片并按顺序写入；RTSP、HTTP/HTTPS 等输入由 FFmpeg 处理，实际支持情况取决于直播源兼容性。
- **完整的录制管理流程**：在同一界面管理频道、分组和 M3U 导入，浏览 EPG 节目并安排定时录制，查看实时录制状态与 HLS 分片资源，以及管理录制文件。
- **独立实时监控与历史记录**：查看各频道下载并发、队列、待写入分片、缓存预留和分片失败/丢失情况。监控日志按日期保存，包含每 60 秒资源快照及状态/异常变化事件，保留 7 天并支持下载。
- **可调节的录制参数**：支持配置录制任务并发、HLS 分片下载并发、缓存限制和日志显示数量。
- **多语言界面**：支持简体中文、繁体中文和英文。


### 运行截图

![Live Recorder 中文版界面](docs/images/main-interface-zh.png)

### 在自己的平台上构建

当前官方构建包通过 GitHub Actions 原生运行环境构建，覆盖 Windows ARM64、macOS Intel x86_64 和 Linux ARM64（aarch64）。Windows 提供安装程序和便携版 ZIP（内含带图标的 LiveRecorder.exe）；macOS 提供标准的 LiveRecorder.app 应用包及应用图标；Linux 提供可执行程序、PNG 图标和桌面菜单安装脚本。Beta 预览版可从 [GitHub Releases](https://github.com/RealkevinRepos/Live-Recorder/releases) 下载。以下步骤供需要本机构建的维护者使用，请确保工具链以及 Python、Node.js、FFmpeg 和 FFprobe 与目标系统架构匹配。

#### 1. Windows x64

**在 Windows x64 上本机构建**

请在 Windows x64 上安装 Python 3.11 x64、Node.js 24 x64、MSYS2 UCRT64 工具链和 Inno Setup。先执行 `bash tools/ffmpeg/build-windows.sh` 构建固定版本的 LGPL FFmpeg/FFprobe，再在命令提示符中运行 `windows\\build-oneclick.bat`。脚本会在本机完成前端构建和应用打包，安装程序输出到 `Output\\LiveRecorder-Setup-1.0.0-beta.2-x64.exe`。

#### 2. Windows ARM64

**在 Windows ARM64 上本机构建**

请使用原生 ARM64 版本的 Windows、Python 3.11、Node.js 24，以及 ARM64 版本的 FFmpeg/FFprobe。安装项目 Python 依赖并构建前端：

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt

cd frontend
npm install
npm run build
cd ..

$env:FFMPEG = "C:\path\to\ffmpeg.exe"
$env:FFPROBE = "C:\path\to\ffprobe.exe"
python windows\launcher.py
```

将上面的 FFmpeg/FFprobe 路径替换为本机 ARM64 可执行文件的实际路径。Python、Node.js 和媒体处理程序都应使用 ARM64 架构版本。

#### 3. macOS Apple silicon（arm64）

**方式：在 Apple silicon Mac 上本机构建**

前置条件：Xcode Command Line Tools、Homebrew、Python 3.11、Node.js 24，以及 FFmpeg 构建工具依赖。

```bash
xcode-select --install
brew install gnutls pkg-config nasm yasm
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt pyinstaller==6.11.1

cd frontend
npm install
npm run build
cd ..

bash tools/ffmpeg/build-unix.sh macos-arm64
python tools/build-native.py
```

成功后生成标准应用包 `dist/LiveRecorder.app`，压缩包为 `dist/LiveRecorder-darwin-arm64.zip`。解压后将 LiveRecorder.app 拖入“应用程序”文件夹，即可从 Finder 或 Launchpad 启动，应用包带有 Live Recorder 图标。当前构建未进行代码签名和公证，首次打开时 macOS 可能显示常规安全提示。

#### 4. macOS Intel（x86_64）

**方式：在 Intel Mac 上本机构建**

需要 Intel 原生的 Python 3.11、Node.js 24、Xcode Command Line Tools、Homebrew 和以下工具：

```bash
xcode-select --install
brew install gnutls pkg-config nasm yasm
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt pyinstaller==6.11.1

cd frontend
npm install
npm run build
cd ..

bash tools/ffmpeg/build-unix.sh macos-x64
python tools/build-native.py
```

成功后，压缩包为 `dist/LiveRecorder-darwin-x86_64.zip`。请在 Intel Mac 上构建，确保 Python、Node.js 和 FFmpeg 都是 x86_64 架构。

#### 5. Linux amd64（x86_64）

**方式：在目标 Linux amd64 机器上本机构建**

Debian/Ubuntu 示例依赖：

```bash
sudo apt update
sudo apt install -y build-essential pkg-config nasm yasm patchelf libgnutls28-dev python3.11 python3.11-venv
```

另需安装 Node.js 24。然后执行：

```bash
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt pyinstaller==6.11.1

cd frontend
npm install
npm run build
cd ..

bash tools/ffmpeg/build-unix.sh linux-x64
python tools/build-native.py
```

成功后，压缩包为 `dist/LiveRecorder-linux-x86_64.tar.gz`。解压后可直接运行 `./LiveRecorder/LiveRecorder`；也可执行 `./LiveRecorder/install-desktop-entry.sh`，将带图标的 Live Recorder 添加到当前用户的应用程序菜单。其他 Linux 发行版请安装对应的编译工具、GnuTLS 开发包和 Python/Node.js。

#### 6. Linux ARM64（aarch64）

**方式：在 ARM64 Linux 机器上本机构建**

请在原生 ARM64 Linux 环境安装 Python 3.11、Node.js 24、编译工具链、pkg-config、NASM/YASM 和 GnuTLS 开发包。Debian/Ubuntu 示例：

```bash
sudo apt update
sudo apt install -y build-essential pkg-config nasm yasm libgnutls28-dev python3.11 python3.11-venv
```

然后执行：

```bash
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt pyinstaller==6.11.1

cd frontend
npm install
npm run build
cd ..

bash tools/ffmpeg/build-unix.sh linux-arm64
python tools/build-native.py
```

成功后，压缩包为 `dist/LiveRecorder-linux-aarch64.tar.gz`。请使用原生 ARM64 环境构建，不要把 x86_64 的 Python、Node.js 或 FFmpeg 二进制混入 ARM64 包。

### 运行与数据

- 默认 Web 地址：`http://127.0.0.1:8088`。
- Windows 用户数据和配置默认保存在 `%LOCALAPPDATA%\LiveRecorder`。
- Windows 默认录制目录为 `%USERPROFILE%\Videos\LiveRecorder`，首次启动时可以选择其他目录。
- 其他平台的用户数据目录由当前运行环境及应用配置决定。
- 录制需要稳定可访问的直播源、可用的 FFmpeg/FFprobe 和足够的磁盘空间。

### 版本与验证说明

当前版本为 **1.0.0-beta.2**。中英文版本更新说明见 [CHANGELOG.md](CHANGELOG.md)。不同平台的安装包必须分别在对应操作系统和 CPU 架构上构建并测试。CI 通过、构建成功和实际录制稳定是不同的验证阶段；请勿将尚未完成的平台构建描述为已发布或已验证。

### 许可证

Live Recorder 原创项目代码采用 GNU LGPL v3.0 only（`LGPL-3.0-only`）。FFmpeg 和其他第三方依赖遵循各自许可证。详情见 `LICENSE`、`COPYING.LESSER`、`COPYING` 和 `THIRD_PARTY_NOTICES.md`。

---
