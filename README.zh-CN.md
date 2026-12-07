<div align="center">
  <h1>Live Recorder</h1>
  <p><strong>Version 1.0.0-beta.1</strong></p>
  <p><a href="README.md">English</a> | <strong>简体中文</strong></p>
</div>

---

# Live Recorder

### 项目介绍

Live Recorder 是一个供个人使用的本地直播流录制管理工具。它通过浏览器界面管理频道、节目单、定时任务和录制文件，并在本机运行录制服务。

应用默认仅监听本机地址 `127.0.0.1:8088`，启动后会自动打开浏览器。它是本地 Web 管理界面，不是原生桌面播放器，也不提供云端服务。

### 主要功能

- 管理直播频道、频道分组、播放地址和台标。
- 导入、导出 M3U 频道列表。
- 管理节目单（EPG），查看节目并安排定时录制。
- 管理即时录制和定时录制任务，查看运行状态与日志。
- 浏览、播放和管理已录制的文件。
- 支持 RTSP、HTTP/HTTPS 和 HLS/M3U8 等直播输入协议；实际可用性取决于源站和 FFmpeg 支持情况。
- HLS/M3U8 使用分片下载与顺序写入；其他协议由 FFmpeg 处理。录制过程以流复制/原始数据保存为主，不进行视频转码。
- 简体中文、繁体中文和英文界面。
- 可调整录制并发、HLS 分片下载并发、缓存和日志显示数量。

### 安装与平台支持

当前版本的各平台状态并不相同。Windows x64 有专用安装包构建流程；macOS 和 Linux 提供本机原生构建入口；Windows ARM64 暂无已验证的独立安装包。

#### 1. Windows x64

**方式：Windows 安装包**

1. 打开 GitHub 仓库的 [Actions](https://github.com/RealkevinRepos/Live-Recorder/actions/workflows/release.yml)。
2. 手动运行 **Build Windows x64 test artifact** 工作流，选择 `windows-x64`。
3. 工作流成功后，在该次运行的 Artifacts 中下载 `LiveRecorder-Windows-x64-beta.1-test`。
4. 解压并运行 `LiveRecorder-Setup-1.0.0-beta.1-x64.exe`，按安装向导完成安装。
5. 启动 Live Recorder，浏览器会打开 `http://127.0.0.1:8088`。

工作流会在 Windows runner 上先构建固定版本的 LGPL FFmpeg/FFprobe，再打包应用。安装包只有在工作流完整成功后才可下载；Actions 测试产物不等于正式发布版。

#### 2. Windows ARM64

**状态：暂无独立 ARM64 安装包，源码运行方式属于实验性方案。**

需要 Windows ARM64 原生版本的 Python 3.11、Node.js 20，以及 ARM64 版本的 FFmpeg/FFprobe。安装项目 Python 依赖并构建前端：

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

将上面的 FFmpeg/FFprobe 路径替换为本机 ARM64 可执行文件的实际路径。当前仓库没有 Windows ARM64 FFmpeg 自动构建脚本，以上方式尚未完成平台验证。

#### 3. macOS Apple silicon（arm64）

**方式：在 Apple silicon Mac 上本机构建**

前置条件：Xcode Command Line Tools、Homebrew、Python 3.11、Node.js 20，以及 FFmpeg 构建工具依赖。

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

成功后，打包目录位于 `dist/LiveRecorder`，压缩包为 `dist/LiveRecorder-darwin-arm64.zip`。解压后运行目录中的 `LiveRecorder`。

#### 4. macOS Intel（x86_64）

**方式：在 Intel Mac 上本机构建**

需要 Intel 原生的 Python 3.11、Node.js 20、Xcode Command Line Tools、Homebrew 和以下工具：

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

另需安装 Node.js 20。然后执行：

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

成功后，压缩包为 `dist/LiveRecorder-linux-x86_64.tar.gz`。其他 Linux 发行版请安装对应的编译工具、GnuTLS 开发包和 Python/Node.js。

#### 6. Linux ARM64（aarch64）

**方式：在 ARM64 Linux 机器上本机构建**

请在原生 ARM64 Linux 环境安装 Python 3.11、Node.js 20、编译工具链、pkg-config、NASM/YASM 和 GnuTLS 开发包。Debian/Ubuntu 示例：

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
- Windows 默认录制目录为 `%USERPROFILE%\Videos\LiveRecorder)，首次启动时可以选择其他目录。
- 其他平台的用户数据目录由当前运行环境及应用配置决定。
- 录制需要稳定可访问的直播源、可用的 FFmpeg/FFprobe 和足够的磁盘空间。

### 版本与验证说明

当前版本为 **1.0.0-beta.1**。不同平台的安装包必须分别在对应操作系统和 CPU 架构上构建并测试。CI 通过、构建成功和实际录制稳定是不同的验证阶段；请勿将尚未完成的平台构建描述为已发布或已验证。

### 许可证

Live Recorder 原创项目代码采用 GNU LGPL v3.0 only（`LGPL-3.0-only`）。FFmpeg 和其他第三方依赖遵循各自许可证。详情见 `LICENSE`、`COPYING.LESSER`、`COPYING` 和 `THIRD_PARTY_NOTICES.md`。

---
