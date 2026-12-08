Live Recorder 1.0.0-beta.1 - Windows x64 build kit

This repository contains the application source and a Windows x64 build kit, not a prebuilt Setup.exe. The current target is Windows 10/11 x64.

For a local build, install MSYS2 from https://www.msys2.org/ (the default C:\msys64 location is detected automatically), then run windows\build-oneclick.bat. The one-click script prepares Python 3.11 x64, Node.js 24 x64 and Inno Setup 6 in the project-local .tools directory. It checks the staged FFmpeg bundle first; if missing or invalid, it installs the required MSYS2 UCRT64 compiler packages and builds the pinned FFmpeg source with the project's LGPL-only configuration. It never substitutes an arbitrary FFmpeg found on PATH or a third-party prebuilt build.

If MSYS2 is installed in a non-standard location, set MSYS2_ROOT_OVERRIDE to its installation folder before running the script. If MSYS2 reports that its package database or core packages need updating, open the MSYS2 UCRT64 terminal, run pacman -Syu, restart the terminal if requested, then rerun windows\build-oneclick.bat.

The lower-level windows\build.bat command expects the verified FFmpeg bundle to have already been built and staged under third_party\ffmpeg\windows-x64. For a complete local build, use windows\build-oneclick.bat.

The GitHub Actions Windows workflow builds the same pinned FFmpeg source before packaging; the one-click script verifies that bundle and skips a redundant rebuild.

The installer launches a local web service at http://127.0.0.1:8088. User data is stored in %LOCALAPPDATA%\LiveRecorder\data. The recording directory defaults to %USERPROFILE%\Videos\LiveRecorder and can be selected on first launch or changed in System Settings.

The application is a local web interface, not a native Windows desktop UI. Closing its console window stops the local service.

Build validation boundary: the Windows x64 PE executable and installer are not considered tested until the complete Windows build succeeds and the generated installer has been installed and launched on Windows.
