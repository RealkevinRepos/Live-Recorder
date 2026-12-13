@echo off
setlocal EnableExtensions
cd /d "%~dp0\.."
set "APP_VERSION=1.0.0-beta.2"
echo ==============================================
echo Live Recorder %APP_VERSION% - Windows x64 build
echo ==============================================

if not defined PYTHON_CMD set "PYTHON_CMD=py -3.11"
%PYTHON_CMD% -c "import struct,sys; assert struct.calcsize('P')==8; print(sys.version)" || (echo [ERROR] Python 3.11 x64 is required.& pause& exit /b 1)
where node >nul 2>nul || (echo [ERROR] Node.js 20+ is required to build Vue frontend.& pause& exit /b 1)
where npm >nul 2>nul || (echo [ERROR] npm not found.& pause& exit /b 1)

if not exist windows\.venv %PYTHON_CMD% -m venv windows\.venv
call windows\.venv\Scripts\activate.bat
python -m pip install --upgrade pip
pip install -r windows\requirements-build.txt
if errorlevel 1 goto :failed

if not exist windows\vendor mkdir windows\vendor
set "FFMPEG_BUNDLE=third_party\ffmpeg\windows-x64\bin"
if not exist "%FFMPEG_BUNDLE%\ffmpeg.exe" (echo [ERROR] Missing project-built LGPL FFmpeg. Stage it under %FFMPEG_BUNDLE%.& goto :failed)
if not exist "%FFMPEG_BUNDLE%\ffprobe.exe" (echo [ERROR] Missing project-built LGPL FFprobe.& goto :failed)
python tools\ffmpeg\verify.py windows-x64
if errorlevel 1 goto :failed
if not exist windows\vendor mkdir windows\vendor
if exist windows\vendor\ffmpeg rmdir /s /q windows\vendor\ffmpeg
xcopy /e /i /y "third_party\ffmpeg\windows-x64" windows\vendor\ffmpeg >nul

pushd frontend
if exist package-lock.json (
  call npm ci --no-audit --no-fund
) else (
  call npm install --no-audit --no-fund --package-lock=false
)
if errorlevel 1 (popd& goto :failed)
call npm run build
if errorlevel 1 (popd& goto :failed)
popd

if exist build rmdir /s /q build
if exist dist rmdir /s /q dist
for /d /r app %%D in (__pycache__) do @if exist "%%D" rmdir /s /q "%%D"
pyinstaller --noconfirm --clean --onedir --name LiveRecorder --noconsole ^
  --icon windows\assets\LiveRecorder.ico ^
  --paths . ^
  --add-data "app;app" ^
  --add-data "frontend\dist;frontend\dist" ^
  --add-data "windows\vendor\ffmpeg;vendor\ffmpeg" ^
  --collect-all uvicorn --collect-all fastapi --collect-all starlette ^
  --collect-all pydantic --collect-all pydantic_core --collect-all cryptography ^
  --hidden-import python_multipart --hidden-import multipart ^
  --hidden-import uvicorn.logging --hidden-import uvicorn.loops.auto ^
  --hidden-import uvicorn.protocols.http.auto --hidden-import uvicorn.lifespan.on ^
  windows\launcher.py
if errorlevel 1 goto :failed
for %%F in (VERSION LICENSE COPYING.LESSER COPYING THIRD_PARTY_NOTICES.md) do copy /y "%%F" "dist\LiveRecorder\%%F" >nul
if not exist Output mkdir Output
powershell -NoProfile -ExecutionPolicy Bypass -Command "Compress-Archive -Path 'dist\LiveRecorder\*' -DestinationPath 'Output\LiveRecorder-Windows-x64-portable.zip' -Force"
if errorlevel 1 goto :failed

where ISCC >nul 2>nul
if errorlevel 1 (
  if exist "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" (
    "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" windows\installer.iss
  ) else if exist "%ProgramFiles%\Inno Setup 6\ISCC.exe" (
    "%ProgramFiles%\Inno Setup 6\ISCC.exe" windows\installer.iss
  ) else (
    echo [WARN] Inno Setup 6 not found. Portable app is in dist\LiveRecorder.
    echo Install Inno Setup 6 and run: ISCC windows\installer.iss
    goto :done
  )
) else (
  ISCC windows\installer.iss
)
if errorlevel 1 goto :failed
:done
echo.
echo Build completed. Installer: Output\LiveRecorder-Setup-%APP_VERSION%-x64.exe
if not defined CI pause
exit /b 0

:failed
echo [ERROR] Build failed. Review the messages above.
if not defined CI pause
exit /b 1
