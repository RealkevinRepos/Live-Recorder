Live Recorder 1.0.0-beta.1 - Windows x64 build kit

This repository contains the application source and a Windows x64 build kit, not a prebuilt Setup.exe. The current target is Windows 10/11 x64.

For a local build, first stage a verified LGPL FFmpeg/FFprobe bundle under third_party\ffmpeg\windows-x64. Then run windows\build-oneclick.bat. The script downloads Python 3.11 x64, Node.js 20 x64 and Inno Setup 6 into the project-local .tools directory; it does not modify the system PATH. The script does not build FFmpeg itself. The GitHub Actions workflow builds the pinned FFmpeg source before running the Windows packaging script.

The build intentionally refuses to copy arbitrary binaries from PATH or download third-party Essentials builds. Runtime users may still override FFMPEG / FFPROBE environment variables.

The installer launches a local web service at http://127.0.0.1:8088. User data is stored in %LOCALAPPDATA%\LiveRecorder\data. The recording directory defaults to %USERPROFILE%\Videos\LiveRecorder and can be selected on first launch or changed in System Settings.

The application is a local web interface, not a native Windows desktop UI. Closing its console window stops the local service.

Build validation boundary: the Windows x64 PE executable and installer are not considered tested until the complete Windows build workflow succeeds and the generated installer has been installed and launched on Windows.
