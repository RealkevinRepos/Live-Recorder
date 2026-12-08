@echo off
setlocal EnableExtensions
cd /d "%~dp0\.."
set "ROOT=%CD%"
set "APP_VERSION=1.0.0-beta.1"
set "TOOLS=%ROOT%\.tools"
set "PYDIR=%TOOLS%\Python311"
set "NODEDIR=%TOOLS%\node24"
set "INNODIR=%TOOLS%\InnoSetup"
if not exist "%TOOLS%" mkdir "%TOOLS%"
echo ==============================================
echo Live Recorder %APP_VERSION% - Windows x64 build
echo ==============================================
echo This script downloads build dependencies into .tools only.
echo The project LGPL FFmpeg is built from pinned upstream source.

if not exist "%PYDIR%\python.exe" (
  echo [1/4] Downloading Python 3.11 x64...
  powershell -NoProfile -ExecutionPolicy Bypass -Command "$ErrorActionPreference='Stop'; $ProgressPreference='SilentlyContinue'; Invoke-WebRequest 'https://www.python.org/ftp/python/3.11.9/python-3.11.9-amd64.exe' -OutFile '%TOOLS%\python-3.11.9-amd64.exe'"
  if errorlevel 1 goto :failed
  "%TOOLS%\python-3.11.9-amd64.exe" /quiet InstallAllUsers=0 TargetDir="%PYDIR%" Include_launcher=0 Include_pip=1 Include_test=0 PrependPath=0 Shortcuts=0
  if errorlevel 1 goto :failed
)

powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0prepare-build-tools.ps1" -ToolsDir "%TOOLS%" -NodeDir "%NODEDIR%" -InnoDir "%INNODIR%"
if errorlevel 1 goto :failed

echo [FFmpeg] Preparing the verified project LGPL runtime...
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0prepare-ffmpeg.ps1" -ProjectRoot "%ROOT%" -PythonExe "%PYDIR%\python.exe"
if errorlevel 1 goto :failed

set "PYTHON_CMD="%PYDIR%\python.exe""
set "PATH=%NODEDIR%;%INNODIR%;%PATH%"
call windows\build.bat
if errorlevel 1 goto :failed

echo.
echo Build finished. Check Output\LiveRecorder-Setup-%APP_VERSION%-x64.exe
if not defined CI pause
exit /b 0

:failed
echo.
echo [ERROR] Dependency preparation or build failed. Review the first error above.
if not defined CI pause
exit /b 1
