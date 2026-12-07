# Live Recorder

**Version: 1.0.0-beta.1**

[简体中文](#简体中文) | [English](#english)

---

## 简体中文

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
4. 解压并运行 `LiveRecorder-Setup-1.0.0-beta.1-x64.exe)，按安装向导完成安装。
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

## English

### Project overview

Live Recorder is a self-hosted, personal live-stream recording manager. It provides a local browser UI for managing channels, EPG data, scheduled recordings, active tasks, logs, and recorded files.

By default, the service listens only on `127.0.0.1:8088` and opens the browser on startup. It is a local web interface, not a native desktop media player or a cloud service.

### Features

- Manage live channels, channel groups, stream URLs, and logos.
- Import and export M3U channel lists.
- Manage EPG data, browse programmes, and schedule recordings.
- Manage instant and scheduled recordings, including task status and logs.
- Browse, play, and manage recorded files.
- Accept RTSP, HTTP/HTTPS, and HLS/M3U8 inputs, subject to source compatibility and FFmpeg support.
- Download and write HLS/M3U8 segments in sequence; other input protocols are handled by FFmpeg. Recording is designed around stream copy/raw data capture rather than video transcoding.
- Simplified Chinese, Traditional Chinese, and English UI.
- Configurable recording concurrency, HLS segment-download concurrency, buffering limits, and log display limits.

### Installation and platform support

Platform availability differs in this beta. Windows x64 has a dedicated installer workflow. Native build entry points are provided for macOS and Linux. A verified standalone Windows ARM64 installer is not available yet.

#### 1. Windows x64

**Method: Windows installer**

1. Open the repository's [Actions page](https://github.com/RealkevinRepos/Live-Recorder/actions/workflows/release.yml).
2. Manually run **Build Windows x64 test artifact** and select `windows-x64`.
3. After the workflow succeeds, download `LiveRecorder-Windows-x64-beta.1-test` from the run's Artifacts section.
4. Extract the artifact and run `LiveRecorder-Setup-1.0.0-beta.1-x64.exe`.
5. Launch Live Recorder. Your browser should open `http://127.0.0.1:8088`.

The workflow builds the pinned LGPL FFmpeg/FFprobe from source on a Windows runner before packaging the application. The installer is available only if the complete workflow succeeds. An Actions artifact is a test build, not a formal release.

#### 2. Windows ARM64

**Status: No standalone ARM64 installer yet. Source execution is experimental.**

You need native Windows ARM64 builds of Python 3.11, Node.js 20, FFmpeg, and FFprobe. Install the Python requirements and build the frontend:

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

Replace the executable paths with the actual ARM64 binaries on your system. This repository does not yet provide an automated Windows ARM64 FFmpeg or installer build, and this source-run procedure has not been platform-validated.

#### 3. macOS Apple silicon (arm64)

**Method: Build natively on an Apple silicon Mac**

Prerequisites: Xcode Command Line Tools, Homebrew, Python 3.11, Node.js 20, and the FFmpeg build dependencies.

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

The build directory is `dist/LiveRecorder`. The archive is `dist/LiveRecorder-darwin-arm64.zip`. Extract it and run the `LiveRecorder` executable inside the directory.

#### 4. macOS Intel (x86_64)

**Method: Build natively on an Intel Mac**

Use native x86_64 versions of Python 3.11 and Node.js 20, and install Xcode Command Line Tools, Homebrew, and the required tools:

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

The archive is `dist/LiveRecorder-darwin-x86_64.zip`. Build on an Intel Mac and ensure Python, Node.js, and FFmpeg are all x86_64 binaries.

#### 5. Linux amd64 (x86_64)

**Method: Build natively on the target Linux amd64 machine**

Example prerequisites for Debian/Ubuntu:

```bash
sudo apt update
sudo apt install -y build-essential pkg-config nasm yasm libgnutls28-dev python3.11 python3.11-venv
```

Install Node.js 20 as well, then run:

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

The resulting archive is `dist/LiveRecorder-linux-x86_64.tar.gz`. On other distributions, install the equivalent compiler toolchain, GnuTLS development package, Python, and Node.js packages.

#### 6. Linux ARM64 (aarch64)

**Method: Build natively on an ARM64 Linux machine**

Install native ARM64 builds of Python 3.11 and Node.js 20, plus a compiler toolchain, pkg-config, NASM/YASM, and GnuTLS development headers. Debian/Ubuntu example:

```bash
sudo apt update
sudo apt install -y build-essential pkg-config nasm yasm libgnutls28-dev python3.11 python3.11-venv
```

Then run:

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

The resulting archive is `dist/LiveRecorder-linux-aarch64.tar.gz`. Build on native ARM64 hardware and do not mix x86_64 Python, Node.js, or FFmpeg binaries into the ARM64 package.

### Runtime and data

- Default local URL: `http://127.0.0.1:8088`.
- On Windows, application data and configuration are stored under `%LOCALAPPDATA%\LiveRecorder`.
- The default Windows recording directory is `%USERPROFILE%\Videos\LiveRecorder`; it can be changed on first launch.
- On other platforms, data locations depend on the runtime environment and application configuration.
- Recording requires a reachable stream source, working FFmpeg/FFprobe binaries, and sufficient disk space.

### Version and validation

The current version is **1.0.0-beta.1**. Each platform package must be built and tested on its target operating system and CPU architecture. Passing CI, completing a build, and confirming reliable real-world recording are separate validation stages. Platforms that have not completed those steps must not be described as released or verified.

### License

The original Live Recorder project code is licensed under GNU LGPL v3.0 only (`LGPL-3.0-only`). FFmpeg and other third-party dependencies remain under their respective licenses. See `LICENSE`, `COPYING.LESSER`, `COPYING`, and `THIRD_PARTY_NOTICES.md`.
