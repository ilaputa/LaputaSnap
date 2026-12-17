# LaputaSnap build environment check (Windows x64)
$ErrorActionPreference = "Continue"
Write-Host "=== LaputaSnap build environment ===" -ForegroundColor Cyan

function Test-Cmd($name) {
  $c = Get-Command $name -ErrorAction SilentlyContinue
  if ($c) { Write-Host ("  [OK]   {0,-12} {1}" -f $name, $c.Source) -ForegroundColor Green; return $true }
  else    { Write-Host ("  [MISS] {0,-12}" -f $name) -ForegroundColor Red; return $false }
}

$results = @{}
$results['node']    = Test-Cmd 'node'
$results['npm']     = Test-Cmd 'npm'
$results['rustc']   = Test-Cmd 'rustc'
$results['cargo']   = Test-Cmd 'cargo'
$results['rustup']  = Test-Cmd 'rustup'
$results['git']     = Test-Cmd 'git'

Write-Host "`n=== Rust target ===" -ForegroundColor Cyan
if ($results['rustup']) {
  rustup show active-toolchain 2>$null
  $targets = rustup target list --installed 2>$null
  if ($targets -match 'x86_64-pc-windows-msvc') {
    Write-Host "  [OK]   x86_64-pc-windows-msvc installed" -ForegroundColor Green
  } else {
    Write-Host "  [MISS] x86_64-pc-windows-msvc not installed -> rustup target add x86_64-pc-windows-msvc" -ForegroundColor Red
  }
}

Write-Host "`n=== MSVC linker (cl.exe) ===" -ForegroundColor Cyan
$cl = Get-Command cl -ErrorAction SilentlyContinue
if ($cl) { Write-Host ("  [OK]   {0}" -f $cl.Source) -ForegroundColor Green }
else {
  Write-Host "  [MISS] cl.exe not on PATH. Install VS Build Tools with:" -ForegroundColor Red
  Write-Host "         winget install Microsoft.VisualStudio.2022.BuildTools --override '--wait --add Microsoft.VisualStudio.Workload.VCTools --includeRecommended'" -ForegroundColor Yellow
}

Write-Host "`n=== WebView2 Runtime ===" -ForegroundColor Cyan
$wv = Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7C4E5}' -ErrorAction SilentlyContinue
if ($wv -or (Test-Path 'C:\Program Files (x86)\Microsoft\EdgeWebView\Application')) {
  Write-Host "  [OK]   WebView2 Runtime detected" -ForegroundColor Green
} else {
  Write-Host "  [WARN] WebView2 Runtime not detected (Win11 has it built-in; Win10 needs install)" -ForegroundColor Yellow
}

Write-Host "`n=== Summary ===" -ForegroundColor Cyan
$critical = 'node','npm','rustc','cargo','rustup'
$missing = @()
foreach ($k in $critical) { if (-not $results[$k]) { $missing += $k } }
if ($missing.Count -eq 0) { Write-Host "  Core toolchain present. 'cl.exe' + Windows SDK still required for Tauri." -ForegroundColor Green }
else { Write-Host ("  Missing: {0}" -f ($missing -join ', ')) -ForegroundColor Red }
