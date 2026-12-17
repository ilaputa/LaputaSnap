# Build LaputaSnap Windows x64 PORTABLE (green) package
# Output: LaputaSnap-Portable-x64.zip
# Data goes to <exe dir>\data (falls back to %APPDATA%\LaputaSnap-Portable if not writable)
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Write-Host "=== Building LaputaSnap PORTABLE (x64) ===" -ForegroundColor Cyan

Push-Location (Join-Path $root 'src-tauri')
try {
  rustup target add x86_64-pc-windows-msvc
  # portable feature: data -> program dir\data
  cargo tauri build --target x86_64-pc-windows-msvc --features portable --no-bundle
} finally {
  Pop-Location
}

$releaseExe = Join-Path $root 'src-tauri/target/x86_64-pc-windows-msvc/release/laputasnap.exe'
if (-not (Test-Path $releaseExe)) {
  $releaseExe = Join-Path $root 'src-tauri/target/release/laputasnap.exe'
}
if (-not (Test-Path $releaseExe)) { throw "Release exe not found. Build may have failed." }

$stage = Join-Path $root '.portable-stage'
if (Test-Path $stage) { Remove-Item $stage -Recurse -Force }
New-Item -ItemType Directory -Path $stage | Out-Null
Copy-Item $releaseExe (Join-Path $stage 'LaputaSnap.exe') -Force
New-Item -ItemType Directory -Path (Join-Path $stage 'data') | Out-Null

# WebView2 bootstrapper note (Win10 without runtime)
$readme = Join-Path $stage '使用说明.txt'
@'
LaputaSnap 绿色便携版 (x64)

1. 双击 LaputaSnap.exe 即可运行，无需安装。
2. 配置、缓存、日志、贴图缓存保存在本目录 data\ 文件夹。
   若本目录不可写（如放在 Program Files），自动回退到
   %APPDATA%\LaputaSnap-Portable。
3. Windows 10 如提示缺少 WebView2，请先安装 Microsoft Edge WebView2 Runtime。
   Windows 11 已内置，无需安装。
4. 卸载：直接删除本文件夹即可，不会残留系统级配置（除回退目录外）。
'@ | Set-Content -Path $readme -Encoding UTF8

$zip = Join-Path $root 'LaputaSnap-Portable-x64.zip'
if (Test-Path $zip) { Remove-Item $zip -Force }
Compress-Archive -Path (Join-Path $stage '*') -DestinationPath $zip -CompressionLevel Optimal
Write-Host ("  Portable package: {0}" -f $zip) -ForegroundColor Green
Remove-Item $stage -Recurse -Force
