# LaputaSnap C# 版构建脚本（无 VS / 无 dotnet SDK，直接用系统内置 csc 编译）
# 用法：powershell -ExecutionPolicy Bypass -File build.ps1
$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $PSScriptRoot
$src = Join-Path $root "src"
$out = Join-Path $root "out"
$csc = "C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe"
if (-not (Test-Path $csc)) { throw "找不到 csc.exe: $csc" }

New-Item -ItemType Directory -Force -Path $out | Out-Null

$refs = @("System.dll", "System.Core.dll", "System.Windows.Forms.dll", "System.Drawing.dll",
          "System.Web.Extensions.dll", "System.Xml.dll") | ForEach-Object { "/r:$_" }
$refs += "/r:" + (Join-Path $root "lib\Microsoft.Web.WebView2.Core.dll")
$refs += "/r:" + (Join-Path $root "lib\Microsoft.Web.WebView2.WinForms.dll")

$files = Get-ChildItem (Join-Path $src "*.cs") | ForEach-Object { $_.FullName }
$exe = Join-Path $out "LaputaSnap.exe"

& $csc /nologo /target:winexe /platform:x64 /langversion:5 /optimize+ "/out:$exe" `
    ("/win32icon:" + (Join-Path $src "res\app.ico")) $refs $files
if ($LASTEXITCODE -ne 0) { throw "编译失败，退出码 $LASTEXITCODE" }
Write-Host ("编译成功: {0} ({1:N0} 字节)" -f $exe, (Get-Item $exe).Length)

# ---- 组装便携目录 ----
$dist = Join-Path $root "out\LaputaSnap"
# 先把运行时数据（设置、历史）搬到临时目录，避免每次编译把用户的主题色和偏好清空
$keep = $null
if (Test-Path (Join-Path $dist "data")) {
    $keep = Join-Path $env:TEMP ("ls_keep_" + [guid]::NewGuid().ToString("N"))
    robocopy (Join-Path $dist "data") $keep /E /XD webview2 /NFL /NDL /NJH /NJS | Out-Null
}
if (Test-Path $dist) { Remove-Item $dist -Recurse -Force -ErrorAction SilentlyContinue }
New-Item -ItemType Directory -Force -Path $dist | Out-Null

Copy-Item $exe $dist
Copy-Item (Join-Path $root "lib\*.dll") $dist
New-Item -ItemType Directory -Force -Path (Join-Path $dist "frontend") | Out-Null
Copy-Item (Join-Path $root "frontend\*") (Join-Path $dist "frontend") -Recurse -Force
New-Item -ItemType Directory -Force -Path (Join-Path $dist "res") | Out-Null
Copy-Item (Join-Path $src "res\*.json") (Join-Path $dist "res") -Force
Copy-Item (Join-Path $src "res\*.ps1") (Join-Path $dist "res") -Force
New-Item -ItemType File -Path (Join-Path $dist "portable") -Force | Out-Null

# 把运行时数据放回去（设置、历史、日志都保留）
if ($keep -and (Test-Path $keep)) {
    robocopy $keep (Join-Path $dist "data") /E /NFL /NDL /NJH /NJS | Out-Null
    Remove-Item $keep -Recurse -Force -ErrorAction SilentlyContinue
}

$total = (Get-ChildItem $dist -Recurse -File | Measure-Object -Sum Length).Sum
$count = (Get-ChildItem $dist -Recurse -File).Count
Write-Host ("便携目录: {0}  文件 {1} 个  合计 {2:N1} MB" -f $dist, $count, ($total / 1MB))
