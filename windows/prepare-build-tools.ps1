param(
  [Parameter(Mandatory=$true)][string]$ToolsDir,
  [Parameter(Mandatory=$true)][string]$NodeDir,
  [Parameter(Mandatory=$true)][string]$InnoDir
)
$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"
New-Item -ItemType Directory -Force -Path $ToolsDir | Out-Null
# Resolve and install the latest Node.js 24.x win-x64 ZIP locally.
$nodeExe = Join-Path $NodeDir "node.exe"
$npmCmd = Join-Path $NodeDir "npm.cmd"
$nodeOk = $false
if (Test-Path $nodeExe) { $v = (& $nodeExe --version).Trim(); if ($v -match "^v24\.") { $nodeOk = $true } }
if (-not $nodeOk) {
  Write-Host "[Build tools] Resolving latest Node.js 24.x..."
  $index = Invoke-RestMethod -Uri "https://nodejs.org/dist/index.json"
  $release = $index | Where-Object { $_.version -match "^v24\." -and $_.files -contains "win-x64-zip" } | Select-Object -First 1
  if (-not $release) { throw "Could not find Node.js 24.x win-x64 ZIP." }
  $version = $release.version
  $zipName = "node-$version-win-x64.zip"
  $zipPath = Join-Path $ToolsDir $zipName
  Invoke-WebRequest -Uri "https://nodejs.org/dist/$version/$zipName" -OutFile $zipPath
  $unpack = Join-Path $ToolsDir "node24-unpack"
  if (Test-Path $unpack) { Remove-Item $unpack -Recurse -Force }
  Expand-Archive -Path $zipPath -DestinationPath $unpack -Force
  if (Test-Path $NodeDir) { Remove-Item $NodeDir -Recurse -Force }
  Move-Item (Join-Path $unpack "node-$version-win-x64") $NodeDir
  Remove-Item $unpack -Recurse -Force; Remove-Item $zipPath -Force
}
if (-not (Test-Path $nodeExe) -or -not (Test-Path $npmCmd)) { throw "Node.js 24 installation incomplete." }
Write-Host "Node.js: $(& $nodeExe --version)"
Write-Host "npm: $(& $npmCmd --version)"
# Download and verify pinned Inno Setup 6.7.4.
$innoCompiler = Join-Path $InnoDir "ISCC.exe"
if (-not (Test-Path $innoCompiler)) {
  $uri = "https://github.com/jrsoftware/issrc/releases/download/is-6_7_4/innosetup-6.7.4.exe"
  $installer = Join-Path $ToolsDir "innosetup-6.7.4.exe"
  Write-Host "[Build tools] Downloading pinned Inno Setup 6.7.4..."
  $downloaded = $false
  for ($attempt=1; $attempt -le 3; $attempt++) { try { Invoke-WebRequest -Uri $uri -OutFile $installer; $downloaded=$true; break } catch { if ($attempt -eq 3) { throw }; Start-Sleep -Seconds (5*$attempt) } }
  if (-not $downloaded -or -not (Test-Path $installer)) { throw "Inno Setup download failed." }
  if ((Get-Item $installer).Length -lt 1MB) { throw "Inno Setup installer is incomplete." }
  $signature = Get-AuthenticodeSignature -FilePath $installer
  if ($signature.Status -ne "Valid") { throw "Inno Setup signature invalid: $($signature.Status)" }
  if ($signature.SignerCertificate.Subject -notmatch "Pyrsys B\.V\.") { throw "Unexpected Inno Setup signer: $($signature.SignerCertificate.Subject)" }
  $installArgs = "/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /DIR=" + [char]34 + $InnoDir + [char]34
  $process = Start-Process -FilePath $installer -ArgumentList $installArgs -Wait -PassThru
  if ($process.ExitCode -ne 0) { throw "Inno Setup installer exited with code $($process.ExitCode)." }
}
if (-not (Test-Path $innoCompiler)) { throw "Inno Setup installation did not produce ISCC.exe." }
Write-Host "Inno Setup compiler: $innoCompiler"