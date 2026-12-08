param(
  [Parameter(Mandatory=$true)][string]$ProjectRoot,
  [Parameter(Mandatory=$true)][string]$PythonExe
)
$ErrorActionPreference = "Stop"
$ProjectRoot = (Resolve-Path -LiteralPath $ProjectRoot).Path
$verifyScript = Join-Path $ProjectRoot "tools\ffmpeg\verify.py"

Write-Host "[FFmpeg] Checking the staged project-built LGPL bundle..."
if (Test-Path $PythonExe) {
  & $PythonExe $verifyScript windows-x64
  if ($LASTEXITCODE -eq 0) {
    Write-Host "[FFmpeg] Existing bundle passed verification; skipping rebuild."
    exit 0
  }
  Write-Host "[FFmpeg] No complete verified bundle found. Preparing a source build."
}

$msysRoot = $env:MSYS2_ROOT_OVERRIDE
if ([string]::IsNullOrWhiteSpace($msysRoot)) {
  $candidates = @("C:\msys64", (Join-Path $env:LOCALAPPDATA "Programs\MSYS2"), (Join-Path $env:ProgramFiles "MSYS2"))
  $msysRoot = $candidates | Where-Object { Test-Path (Join-Path $_ "usr\bin\bash.exe") } | Select-Object -First 1
}
if ([string]::IsNullOrWhiteSpace($msysRoot)) {
  throw "MSYS2 was not found. Install it from https://www.msys2.org/ (default location C:\msys64), then rerun windows\build-oneclick.bat. For a custom location, set MSYS2_ROOT_OVERRIDE to the MSYS2 installation folder."
}
$msysRoot = (Resolve-Path -LiteralPath $msysRoot).Path
$bash = Join-Path $msysRoot "usr\bin\bash.exe"
$cygpath = Join-Path $msysRoot "usr\bin\cygpath.exe"
if (-not (Test-Path $bash) -or -not (Test-Path $cygpath)) { throw "MSYS2 is incomplete under '$msysRoot'. Repair or reinstall MSYS2." }
if (-not (Test-Path (Join-Path $msysRoot "ucrt64\bin\gcc.exe"))) { throw "MSYS2 UCRT64 toolchain is missing. Install the UCRT64 toolchain from the MSYS2 UCRT64 terminal, then rerun." }

$env:MSYSTEM = "UCRT64"
$env:CHERE_INVOKING = "1"
$env:MSYS2_PATH_TYPE = "inherit"
$env:PATH = (Join-Path $msysRoot "ucrt64\bin") + ";" + (Join-Path $msysRoot "usr\bin") + ";" + $env:PATH
$rootPosix = (& $cygpath -u $ProjectRoot | Select-Object -Last 1).Trim()
if ($LASTEXITCODE -ne 0 -or [string]::IsNullOrWhiteSpace($rootPosix)) { throw "Could not convert the project directory to an MSYS2 path." }
$env:LR_PROJECT_ROOT = $rootPosix

Write-Host "[FFmpeg] Installing required MSYS2 UCRT64 build packages..."
& $bash -lc "pacman -S --needed --noconfirm base-devel mingw-w64-ucrt-x86_64-toolchain mingw-w64-ucrt-x86_64-nasm mingw-w64-ucrt-x86_64-yasm mingw-w64-ucrt-x86_64-pkgconf"
if ($LASTEXITCODE -ne 0) { throw "MSYS2 dependency installation failed. Open the MSYS2 UCRT64 terminal, run 'pacman -Syu', restart it if requested, then rerun this build." }

Write-Host "[FFmpeg] Building pinned LGPL FFmpeg source for Windows x64. This can take some time..."
& $bash -lc 'cd "$LR_PROJECT_ROOT" && export PATH=/ucrt64/bin:/usr/bin:$PATH && bash tools/ffmpeg/build-windows.sh'
if ($LASTEXITCODE -ne 0) { throw "The project FFmpeg source build failed. Review the compiler/configure output above." }

Write-Host "[FFmpeg] Verifying binaries, source archive, license and LGPL build configuration..."
& $PythonExe $verifyScript windows-x64
if ($LASTEXITCODE -ne 0) { throw "The newly built FFmpeg bundle did not pass release verification." }
Write-Host "[FFmpeg] Verified project-built LGPL FFmpeg is ready."
