Live Recorder 2.6.7 - Windows x64 build kit

This is a reproducible build kit, not a prebuilt Setup.exe. The application source and Vue frontend in this repository are the 2.6.7 unified source tree.

For release builds, GitHub Actions first builds and stages the pinned LGPL FFmpeg bundle, then runs windows\build-oneclick.bat. For a local build, stage a verified bundle under third_party\ffmpeg\windows-x64 before running the script. It downloads Python 3.11 x64, Node.js 20 x64 and Inno Setup 6 into the project-local .tools directory; it does not modify the system PATH. Release builds require a separately built LGPL FFmpeg/FFprobe bundle staged under third_party\ffmpeg\windows-x64. The release build intentionally refuses to copy arbitrary binaries from PATH or download third-party Essentials builds. Runtime users may still override FFMPEG / FFPROBE environment variables.

The installer launches a local web service at http://127.0.0.1:8088. User data is stored in %LOCALAPPDATA%\LiveRecorder\data. The recording directory defaults to %USERPROFILE%\Videos\LiveRecorder and can be selected on first launch or changed in System Settings.

The application is a local web interface, not a native Windows desktop UI. Closing its console window stops the local service.

Build validation boundary: run the script on a Windows x64 host to generate and test the PE executable and installer. A Linux-side syntax check does not establish Windows installation/runtime correctness.
