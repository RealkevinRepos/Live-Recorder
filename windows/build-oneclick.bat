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

set "SYSTEM_NODE_DIR="
for /f "delims=" %%N in ('where node.exe 2^>nul') do if not defined SYSTEM_NODE_DIR set "SYSTEM_NODE_DIR=%%~dpN"
if defined SYSTEM_NODE_DIR set "NODEDIR=!SYSTEM_NODE_DIR!"
if not exist "%NODEDIR%\node.exe" (
  echo [2/3] Downloading portable Node.js 20 x64...
  powershell -NoProfile -ExecutionPolicy Bypass -Command "$ProgressPreference='SilentlyContinue'; Invoke-WebRequest 'https://nodejs.org/dist/v20.19.5/node-v20.19.5-win-x64.zip' -OutFile '%TOOLS%\node20.zip'; Expand-Archive -Force '%TOOLS%\node20.zip' '%TOOLS%\node-unpack'; Move-Item '%TOOLS%\node-unpack\node-v20.19.5-win-x64' '%NODEDIR%'; Remove-Item '%TOOLS%\node-unpack' -Recurse -Force; Remove-Item '%TOOLS%\node20.zip' -Force"
  if errorlevel 1 goto :failed
)

if not exist "%INNODIR%\ISCC.exe" (
  echo [3/3] Downloading pinned Inno Setup 6.7.4...
  powershell -NoProfile -ExecutionPolicy Bypass -Command "$ErrorActionPreference='Stop'; $ProgressPreference='SilentlyContinue'; $uri='https://github.com/jrsoftware/issrc/releases/download/is-6_7_4/innosetup-6.7.4.exe'; $out='%TOOLS%\innosetup-6.7.4.exe'; for($i=1; $i -le 3; $i++){ try { Invoke-WebRequest -Uri $uri -OutFile $out; break } catch { if($i -eq 3){ throw }; Start-Sleep -Seconds (5*$i) } }; if(!(Test-Path $out) -or (Get-Item $out).Length -lt 1MB){ throw 'Inno Setup download is missing or incomplete.' }; $sig=Get-AuthenticodeSignature -FilePath $out; if($sig.Status -ne 'Valid' -or $sig.SignerCertificate.Subject -notmatch 'Pyrsys B.V.'){ throw ('Inno Setup signature verification failed: ' + $sig.Status + ' / ' + $sig.SignerCertificate.Subject) }"
  if errorlevel 1 goto :failed
  "%TOOLS%\innosetup-6.7.4.exe" /VERYSILENT /SUPPRESSMSGBOXES /NORESTART /DIR="%INNODIR%"
  if errorlevel 1 goto :failed
  if not exist "%INNODIR%\ISCC.exe" (echo [ERROR] Inno Setup installation did not produce ISCC.exe.& goto :failed)
)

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
echo [ERROR] Dependency download or build failed. Check your network and the messages above.
if not defined CI pause
exit /b 1
