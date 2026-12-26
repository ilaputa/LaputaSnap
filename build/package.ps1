# LaputaSnap 打包脚本：生成便携版 zip 与安装版 exe
# 用法：powershell -NoProfile -ExecutionPolicy Bypass -File build\package.ps1
$ErrorActionPreference = "Stop"
Add-Type -AssemblyName System.IO.Compression
Add-Type -AssemblyName System.IO.Compression.FileSystem

$root = Split-Path -Parent $PSScriptRoot
$src = Join-Path $root "src"
$out = Join-Path $root "out"
$dist = Join-Path $root "dist"
$csc = "C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe"
$version = "3.0.2"

# 0) 先构建最新程序
& powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot "build.ps1")

New-Item -ItemType Directory -Force -Path $dist | Out-Null
$stage = Join-Path $env:TEMP ("ls_pack_" + [guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Force -Path $stage | Out-Null

# 1) 便携版：程序目录 + portable 标记，不含运行时数据
$portableRoot = Join-Path $stage "out"
$portableDir = Join-Path $portableRoot "LaputaSnap"
robocopy (Join-Path $out "LaputaSnap") $portableDir /E /XD data /NFL /NDL /NJH /NJS | Out-Null
New-Item -ItemType File -Path (Join-Path $portableDir "portable") -Force | Out-Null
# 命名必须与线上站点 / 发布页约定一致：LaputaSnap-Setup-x64-vX.Y.Z.exe / LaputaSnap-Portable-x64-vX.Y.Z.zip
# （tools.laputa.icu 的脚本按这两个正则匹配资产、自动填下载链接，改名会导致链接 404）
$zip = Join-Path $dist ("LaputaSnap-Portable-x64-v{0}.zip" -f $version)

# .NET Framework 的 ZipFile.CreateFromDirectory 会把条目名写成反斜杠（非标准 zip），
# 用 ZipArchive 手工打包，保证条目名一律是正斜杠，Windows / 7-Zip / macOS 都能正常解压
function New-PortableZip($sourceDir, $zipPath) {
    if (Test-Path $zipPath) { Remove-Item $zipPath -Force }
    $base = (Resolve-Path -LiteralPath $sourceDir).ProviderPath
    while ($base.EndsWith('\') -or $base.EndsWith('/')) { $base = $base.Substring(0, $base.Length - 1) }
    Write-Host ("打包基准目录: " + $base)
    $fs = [System.IO.File]::Open($zipPath, [System.IO.FileMode]::Create)
    try {
        $za = New-Object System.IO.Compression.ZipArchive($fs, [System.IO.Compression.ZipArchiveMode]::Create)
        try {
            Push-Location -LiteralPath $base
            try {
                foreach ($f in (Get-ChildItem -LiteralPath "." -Recurse -File -Force)) {
                    $rel = (Resolve-Path -LiteralPath $f.FullName -Relative).Replace('\', '/')
                    while ($rel.StartsWith('./')) { $rel = $rel.Substring(2) }
                    if ($rel -eq '' -or $rel.StartsWith('/') -or $rel.StartsWith('../')) { continue }
                    $entry = $za.CreateEntry($rel, [System.IO.Compression.CompressionLevel]::Optimal)
                    $es = $entry.Open()
                    $ins = [System.IO.File]::OpenRead($f.FullName)
                    try { $ins.CopyTo($es) } finally { $ins.Dispose(); $es.Dispose() }
                }
            } finally { Pop-Location }
        } finally { $za.Dispose() }
    } finally { $fs.Dispose() }
}
New-PortableZip $portableRoot $zip

# 2) 安装版：同样的文件（不含 portable 标记 / 数据）打成 payload，嵌进安装程序
$payloadDir = Join-Path $stage "payload"
robocopy (Join-Path $out "LaputaSnap") $payloadDir /E /XD data /NFL /NDL /NJH /NJS | Out-Null
Remove-Item (Join-Path $payloadDir "portable") -Force -ErrorAction SilentlyContinue
$payload = Join-Path $stage "payload.zip"
[System.IO.Compression.ZipFile]::CreateFromDirectory($payloadDir, $payload, [System.IO.Compression.CompressionLevel]::Optimal, $false)

$setupExe = Join-Path $dist ("LaputaSnap-Setup-x64-v{0}.exe" -f $version)
$setupCs = Join-Path $PSScriptRoot "installer\Setup.cs"
$refs = @("System.dll", "System.Core.dll", "System.Windows.Forms.dll", "System.Drawing.dll",
          "System.IO.Compression.dll", "System.IO.Compression.FileSystem.dll") | ForEach-Object { "/r:$_" }
& $csc /nologo /target:winexe /platform:x64 /langversion:5 /optimize+ "/out:$setupExe" `
    ("/win32icon:" + (Join-Path $src "res\app.ico")) `
    ("/resource:" + $payload + ",LaputaSnap.payload.zip") $refs $setupCs
if ($LASTEXITCODE -ne 0) { throw "安装程序编译失败，退出码 $LASTEXITCODE" }

Remove-Item $stage -Recurse -Force -ErrorAction SilentlyContinue

Get-ChildItem $dist -Filter "LaputaSnap*" -File | ForEach-Object {
    Write-Host ("产出: {0}  {1:N2} MB ({2} 字节)" -f $_.Name, ($_.Length / 1MB), $_.Length)
}
