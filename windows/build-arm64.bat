@echo off
setlocal EnableExtensions
cd /d "%~dp0\.."
set "ROOT=%CD%"
set "APP_VERSION=1.0.0-beta.2"
echo ==============================================
echo Live Recorder %APP_VERSION% - Windows ARM64 build
echo ==============================================

python -c "import platform,struct,sys; assert platform.machine().lower() in ('arm64','aarch64'), platform.machine(); assert struct.calcsize('P')==8; print(sys.version)"
if errorlevel 1 (echo [ERROR] Native ARM64 Python is required.& exit /b 1)
where node >nul 2>nul || (echo [ERROR] Node.js 24 ARM64 is required.& exit /b 1)
where npm >nul 2>nul || (echo [ERROR] npm not found.& exit /b 1)

if not exist windows\.venv-arm64 python -m venv windows\.venv-arm64
call windows\.venv-arm64\Scripts\activate.bat
python -m pip install --upgrade pip
pip install -r windows\requirements-build.txt
if errorlevel 1 goto :failed

set "FFMPEG_BUNDLE=third_party\ffmpeg\windows-arm64\bin"
if not exist "%FFMPEG_BUNDLE%\ffmpeg.exe" (echo [ERROR] Missing project-built LGPL FFmpeg under %FFMPEG_BUNDLE%.& goto :failed)
if not exist "%FFMPEG_BUNDLE%\ffprobe.exe" (echo [ERROR] Missing project-built LGPL FFprobe.& goto :failed)
python tools\ffmpeg\verify.py windows-arm64
if errorlevel 1 goto :failed

if not exist windows\vendor mkdir windows\vendor
if exist windows\vendor\ffmpeg rmdir /s /q windows\vendor\ffmpeg
xcopy /e /i /y "third_party\ffmpeg\windows-arm64" windows\vendor\ffmpeg >nul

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
python -m PyInstaller --noconfirm --clean --onedir --name LiveRecorder --console ^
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
powershell -NoProfile -ExecutionPolicy Bypass -Command "Compress-Archive -Path 'dist\LiveRecorder\*' -DestinationPath 'Output\LiveRecorder-Windows-arm64-portable.zip' -Force"
if errorlevel 1 goto :failed
if not defined ISCC set "ISCC=C:\InnoSetup\ISCC.exe"
if not exist "%ISCC%" (echo [ERROR] Inno Setup compiler not found at %ISCC%.& goto :failed)
"%ISCC%" windows\installer-arm64.iss
if errorlevel 1 goto :failed
echo Build completed: Output\LiveRecorder-Setup-%APP_VERSION%-arm64.exe
exit /b 0

:failed
echo [ERROR] Windows ARM64 build failed. Review the first error above.
exit /b 1
