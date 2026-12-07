@echo off
setlocal EnableExtensions EnableDelayedExpansion
cd /d "%~dp0\.."
set "ROOT=%CD%"
set "APP_VERSION=1.0.0-beta.1"
set "TOOLS=%ROOT%\.tools"
set "PYDIR=%TOOLS%\Python311"
set "NODEDIR=%TOOLS%\node"
set "INNODIR=%TOOLS%\InnoSetup"
if not exist "%TOOLS%" mkdir "%TOOLS%"
echo ==============================================
echo Live Recorder %APP_VERSION% - Windows x64 build
echo ==============================================
echo This script downloads build dependencies into .tools only.
echo It does not add Python or Node.js to the system PATH.

if not exist "%PYDIR%\python.exe" (
  echo [1/3] Downloading Python 3.11 x64...
  powershell -NoProfile -ExecutionPolicy Bypass -Command "$ProgressPreference='SilentlyContinue'; Invoke-WebRequest 'https://www.python.org/ftp/python/3.11.9/python-3.11.9-amd64.exe' -OutFile '%TOOLS%\python-3.11.9-amd64.exe'; if($LASTEXITCODE -and $LASTEXITCODE -ne 0){exit 1}"
  if errorlevel 1 goto :failed
  "%TOOLS%\python-3.11.9-amd64.exe" /quiet InstallAllUsers=0 TargetDir="%PYDIR%" Include_launcher=0 Include_pip=1 Include_test=0 PrependPath=0 Shortcuts=0
  if errorlevel 1 goto :failed
)

if not exist "%NODEDIR%\node.exe" (
  echo [2/3] Downloading portable Node.js 20 x64...
  powershell -NoProfile -ExecutionPolicy Bypass -Command "$ProgressPreference='SilentlyContinue'; $base='https://nodejs.org/dist/latest-v20.x/'; $page=(Invoke-WebRequest $base).Content; $m=[regex]::Match($page,'node-v20\.[0-9]+\.[0-9]+-win-x64\.zip'); if(-not $m.Success){throw 'Could not resolve latest Node.js 20 x64 archive'}; $name=$m.Value; Invoke-WebRequest ($base+$name) -OutFile '%TOOLS%\node20.zip'; Expand-Archive -Force '%TOOLS%\node20.zip' '%TOOLS%\node-unpack'; $dir=Get-ChildItem '%TOOLS%\node-unpack' -Directory | Select-Object -First 1; Move-Item $dir.FullName '%NODEDIR%'; Remove-Item '%TOOLS%\node-unpack' -Recurse -Force; Remove-Item '%TOOLS%\node20.zip' -Force"
  if errorlevel 1 goto :failed
)

if not exist "%INNODIR%\ISCC.exe" (
  echo [3/3] Downloading Inno Setup 6...
  powershell -NoProfile -ExecutionPolicy Bypass -Command "$ProgressPreference='SilentlyContinue'; Invoke-WebRequest 'https://files.jrsoftware.org/is/6/innosetup-6.3.3.exe' -OutFile '%TOOLS%\innosetup6.exe'"
  if errorlevel 1 goto :failed
  "%TOOLS%\innosetup6.exe" /VERYSILENT /SUPPRESSMSGBOXES /NORESTART /DIR="%INNODIR%"
  if errorlevel 1 goto :failed
)

set "PYTHON_CMD="%PYDIR%\python.exe""
set "PATH=%NODEDIR%;%INNODIR%;%PATH%"
call windows\build.bat
if errorlevel 1 goto :failed

echo.
echo Build finished. Check Output\LiveRecorder-Setup-%APP_VERSION%-x64.exe
pause
exit /b 0

:failed
echo.
echo [ERROR] Dependency download or build failed. Check your network and the messages above.
pause
exit /b 1
