<div align="center">
  <h1>Live Recorder</h1>
  <p><strong>Version 1.0.0-beta.2</strong></p>
  <p><strong>English</strong> | <a href="README.zh-CN.md">简体中文</a></p>
</div>

---

# Live Recorder

### Project overview

**Live Recorder — Live Stream Recording and Management**

Live Recorder is a live stream recording and management application designed for IPTV and network streaming sources.

It provides a graphical interface for managing channels, recording tasks, scheduled recordings, and recorded files.

The project focuses on direct stream recording while avoiding unnecessary transcoding, with an emphasis on usability, configurable recording tasks, and straightforward management.

### Core capabilities

Live Recorder is built around **direct live-stream capture, not video transcoding**. Its key capabilities are:

- **Direct recording with minimal processing** — captures the incoming stream without re-encoding the video, helping avoid unnecessary CPU load and quality loss.
- **Dedicated HLS/M3U8 segment handling** — downloads live segments and writes them in sequence; RTSP and HTTP/HTTPS inputs are handled through FFmpeg, subject to source compatibility.
- **An integrated recording workflow** — manage channels and groups, import M3U playlists, browse EPG programmes, schedule recordings, monitor live recording activity and HLS download resources, and manage recorded files from one interface.
- **Dedicated live monitoring and history** — inspect per-channel download concurrency, queues, pending writes, cache reservations, and segment failures/losses. Date-based JSONL monitor logs include 60-second snapshots and state/error events, remain available for 7 days, and can be downloaded.
- **Configurable recording engine** — adjust task concurrency, HLS download concurrency, buffering limits, and log display limits.
- **Multilingual interface** — Simplified Chinese, Traditional Chinese, and English.


### Screenshots

![Live Recorder English interface](docs/images/main-interface-en.png)

### Build on your own platform

Official beta packages are built on native GitHub Actions runners for all six targets: Windows x64 and ARM64, macOS Intel x86_64 and Apple silicon arm64, and Linux x86_64 and aarch64. Windows packages include an installer and a portable ZIP; macOS packages are standard LiveRecorder.app bundles; Linux packages include the executable, icon, and desktop-menu installation script. Download the packages from [GitHub Releases](https://github.com/RealkevinRepos/Live-Recorder/releases). The following instructions are for maintainers building locally. Use native toolchains and keep Python, Node.js, FFmpeg, and FFprobe on the same target architecture.

#### 1. Windows x64

**Build natively on Windows x64**

Install MSYS2 (UCRT64) from [msys2.org](https://www.msys2.org/). Then run `windows\\build-oneclick.bat` from a normal Command Prompt. The one-click script prepares Python 3.11 x64, Node.js 24 x64, and Inno Setup in the project-local `.tools` directory. It builds the pinned LGPL FFmpeg/FFprobe bundle with the UCRT64 toolchain when needed, then builds the frontend and packages the application. The installer is written to `Output\\LiveRecorder-Setup-1.0.0-beta.2-x64.exe`; the portable ZIP is written alongside it.

#### 2. Windows ARM64

**Build natively on Windows ARM64**

Use native ARM64 Windows, Python 3.11, Node.js 24, MSYS2 CLANGARM64, and Inno Setup 6. First open the MSYS2 CLANGARM64 terminal and install the toolchain, then build the pinned LGPL FFmpeg/FFprobe bundle:

```bash
pacman -S --needed base-devel mingw-w64-clang-aarch64-toolchain mingw-w64-clang-aarch64-pkgconf
bash tools/ffmpeg/build-windows-arm64.sh
```

Open a native ARM64 Command Prompt (not an x64-emulated shell), ensure Python 3.11 ARM64, Node.js 24 ARM64, and Inno Setup 6 are available on the machine, and run:

```bat
windows\\build-arm64.bat
```

The script installs the Python build requirements, builds the frontend, and creates the installer and portable ZIP under `Output`. If Inno Setup is installed outside `C:\\InnoSetup`, set the `ISCC` environment variable to the full path of `ISCC.exe` before running the script. Keep all tools and media binaries on ARM64; do not mix x64 executables into the package.

#### 3. macOS Apple silicon (arm64)

**Method: Build natively on an Apple silicon Mac**

Prerequisites: Xcode Command Line Tools, Homebrew, Python 3.11, Node.js 24, and the FFmpeg build dependencies.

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

The output is `dist/LiveRecorder.app`, packaged as `dist/LiveRecorder-darwin-arm64.zip`. Extract it and drag LiveRecorder.app into Applications; launch it from Finder or Launchpad. The app bundle includes the Live Recorder icon. This build is not code-signed or notarized, so macOS may show its normal first-open security warning.

#### 4. macOS Intel (x86_64)

**Method: Build natively on an Intel Mac**

Use native x86_64 versions of Python 3.11 and Node.js 24, and install Xcode Command Line Tools, Homebrew, and the required tools:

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
sudo apt install -y build-essential pkg-config nasm yasm patchelf libgnutls28-dev python3.11 python3.11-venv
```

Install Node.js 24 as well, then run:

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

The resulting archive is `dist/LiveRecorder-linux-x86_64.tar.gz`. Extract it and run `./LiveRecorder/LiveRecorder`, or run `./LiveRecorder/install-desktop-entry.sh` to add a menu entry with the application icon for the current user. On other distributions, install the equivalent compiler toolchain, `patchelf`, GnuTLS development package, Python, and Node.js packages.

#### 6. Linux ARM64 (aarch64)

**Method: Build natively on an ARM64 Linux machine**

Install native ARM64 builds of Python 3.11 and Node.js 24, plus a compiler toolchain, pkg-config, NASM/YASM, and GnuTLS development headers. Debian/Ubuntu example:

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

The current version is **1.0.0-beta.2**. See the bilingual [CHANGELOG.md](CHANGELOG.md) for release notes. Each platform package must be built and tested on its target operating system and CPU architecture. Passing CI, completing a build, and confirming reliable real-world recording are separate validation stages.
### License

The original Live Recorder project code is licensed under GNU LGPL v3.0 only (`LGPL-3.0-only`). FFmpeg and other third-party dependencies remain under their respective licenses. See `LICENSE`, `COPYING.LESSER`, `COPYING`, and `THIRD_PARTY_NOTICES.md`.
