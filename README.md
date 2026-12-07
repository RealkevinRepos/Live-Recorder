<div align="center">
  <h1>Live Recorder</h1>
  <p><strong>Version 1.0.0-beta.1</strong></p>
  <p><strong>English</strong> | <a href="README.zh-CN.md">简体中文</a></p>
</div>

---

# Live Recorder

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

The resulting archive is `dist/LiveRecorder-linux-x86_64.tar.gz`. On other distributions, install the equivalent compiler toolchain, `patchelf`, GnuTLS development package, Python, and Node.js packages.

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
