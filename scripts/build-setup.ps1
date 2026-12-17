# Build LaputaSnap Windows x64 INSTALLER (NSIS)
# Output: src-tauri/target/release/bundle/nsis/LaputaSnap-Setup-x64.exe
# Default install dir: D:\Program Files\LaputaSnap (configured in tauri.conf.json)
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Write-Host "=== Building LaputaSnap SETUP (x64) ===" -ForegroundColor Cyan

Push-Location (Join-Path $root 'src-tauri')
try {
  # Ensure MSVC x64 target
  rustup target add x86_64-pc-windows-msvc
  # Build installer bundle
  npm --version 2>$null | Out-Null
  cargo tauri build --target x86_64-pc-windows-msvc --bundles nsis
  Write-Host "`nBuild finished. Looking for installer..." -ForegroundColor Green
  $exe = Get-ChildItem (Join-Path $root 'src-tauri/target/release/bundle/nsis') -Filter '*-setup.exe' -ErrorAction SilentlyContinue |
         Sort-Object LastWriteTime -Descending | Select-Object -First 1
  if ($exe) {
    $dest = Join-Path $root ('LaputaSnap-Setup-x64.exe')
    Copy-Item $exe.FullName $dest -Force
    Write-Host ("  Copied to: {0}" -f $dest) -ForegroundColor Green
  } else {
    Write-Host "  Installer not found; check build output above." -ForegroundColor Yellow
  }
} finally {
  Pop-Location
}
