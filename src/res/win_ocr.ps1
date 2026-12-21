
param([string]$Mode, [string]$ImagePath, [string]$OutPath, [string]$Lang)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$null = [Windows.Storage.StorageFile, Windows.Storage, ContentType=WindowsRuntime]
$null = [Windows.Media.Ocr.OcrEngine, Windows.Foundation, ContentType=WindowsRuntime]
$null = [Windows.Graphics.Imaging.BitmapDecoder, Windows.Graphics.Imaging, ContentType=WindowsRuntime]
$null = [Windows.Globalization.Language, Windows.Globalization, ContentType=WindowsRuntime]

$asTaskGeneric = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'
})[0]
function Await($WinRtTask, $ResultType) {
    $asTask = $asTaskGeneric.MakeGenericMethod($ResultType)
    $netTask = $asTask.Invoke($null, @($WinRtTask))
    $netTask.Wait(-1) | Out-Null
    $netTask.Result
}
function Write-Json($Path, $Obj) {
    $enc = New-Object System.Text.UTF8Encoding($false)
    [IO.File]::WriteAllText($Path, ($Obj | ConvertTo-Json -Compress -Depth 6), $enc)
}

$langs = @()
foreach ($l in [Windows.Media.Ocr.OcrEngine]::AvailableRecognizerLanguages) { $langs += $l.LanguageTag }

if ($Mode -eq 'probe') {
    $eng = $null
    try { $eng = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages() } catch {}
    if ($null -eq $eng -and $langs.Count -gt 0) {
        try { $eng = [Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage($langs[0]) } catch {}
    }
    Write-Json $OutPath @{ ok = ($null -ne $eng); languages = $langs }
    exit 0
}

$engine = $null
if ($Lang -and $Lang -ne 'mixed') {
    try {
        $langObj = New-Object Windows.Globalization.Language($Lang)
        $engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage($langObj)
    } catch {}
}
if ($null -eq $engine) {
    try { $engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages() } catch {}
}
if ($null -eq $engine) {
    foreach ($l in $langs) {
        try { $engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage((New-Object Windows.Globalization.Language($l))) } catch {}
        if ($null -ne $engine) { break }
    }
}
if ($null -eq $engine) {
    Write-Json $OutPath @{ ok = $false; error = 'no_engine'; languages = $langs }
    exit 0
}

try {
    $file = Await ([Windows.Storage.StorageFile]::GetFileFromPathAsync($ImagePath)) ([Windows.Storage.StorageFile])
    $stream = Await ($file.OpenAsync([Windows.Storage.FileAccessMode]::Read)) ([Windows.Storage.Streams.IRandomAccessStream])
    $decoder = Await ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])
    $bitmap = Await ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
    $result = Await ($engine.RecognizeAsync($bitmap)) ([Windows.Media.Ocr.OcrResult])
    $lines = @()
    $lineObjs = @()
    $pw = [double]$decoder.PixelWidth
    $ph = [double]$decoder.PixelHeight
    foreach ($line in $result.Lines) {
        $lines += $line.Text
        $minX = [double]::MaxValue; $minY = [double]::MaxValue
        $maxX = [double]::MinValue; $maxY = [double]::MinValue
        $wordObjs = @()
        foreach ($w in $line.Words) {
            $r = $w.BoundingRect
            if ($r.X -lt $minX) { $minX = $r.X }
            if ($r.Y -lt $minY) { $minY = $r.Y }
            if (($r.X + $r.Width) -gt $maxX) { $maxX = $r.X + $r.Width }
            if (($r.Y + $r.Height) -gt $maxY) { $maxY = $r.Y + $r.Height }
            # 词级矩形：前端做「点选某个词 / 框选几个词」的命中判定
            if ($r.Width -gt 0 -and $r.Height -gt 0 -and $pw -gt 0 -and $ph -gt 0 -and $w.Text) {
                $wordObjs += @{
                    text = [string]$w.Text
                    nx = [math]::Round($r.X / $pw, 5)
                    ny = [math]::Round($r.Y / $ph, 5)
                    nw = [math]::Round($r.Width / $pw, 5)
                    nh = [math]::Round($r.Height / $ph, 5)
                }
            }
        }
        if ($maxX -le $minX -or $maxY -le $minY -or $pw -le 0 -or $ph -le 0) { continue }
        # 归一化到 0~1，前端按百分比定位，缩放/DPI 都不用再换算
        $lineObjs += @{
            text = $line.Text
            nx = [math]::Round($minX / $pw, 5)
            ny = [math]::Round($minY / $ph, 5)
            nw = [math]::Round(($maxX - $minX) / $pw, 5)
            nh = [math]::Round(($maxY - $minY) / $ph, 5)
            words = $wordObjs
        }
    }
    Write-Json $OutPath @{
        ok = $true
        text = ($lines -join "`n")
        lines = $lineObjs
        lang = $engine.RecognizerLanguage.LanguageTag
    }
} catch {
    Write-Json $OutPath @{ ok = $false; error = $_.Exception.Message }
}
