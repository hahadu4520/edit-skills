# 依赖自检（Windows）：powershell -ExecutionPolicy Bypass -File check.ps1
$D = Split-Path -Parent $MyInvocation.MyCommand.Path
$Miss = @()
foreach ($c in @("ffmpeg", "ffprobe")) {
    if (-not (Get-Command $c -ErrorAction SilentlyContinue)) { $Miss += $c }
}
$Cands = @(
    (Join-Path $D "venv\Scripts\python.exe"),
    (Join-Path $env:USERPROFILE ".codex\skills\pixel-edit\venv\Scripts\python.exe"),
    (Join-Path $env:USERPROFILE ".codex\skills\koubo-edit\venv\Scripts\python.exe"),
    (Join-Path $env:USERPROFILE ".claude\skills\pixel-edit\venv\Scripts\python.exe"),
    (Join-Path $env:USERPROFILE ".claude\skills\koubo-edit\venv\Scripts\python.exe")
)
$Py = $Cands | Where-Object { Test-Path $_ } | Select-Object -First 1
if ($Py) {
    foreach ($m in @("numpy", "PIL")) {
        & $Py -c "import $m" 2>$null
        if ($LASTEXITCODE -ne 0) { $Miss += "python:$m" }
    }
    & $Py -c "import sherpa_onnx" 2>$null
    $HasSherpa = ($LASTEXITCODE -eq 0)
    & $Py -c "import faster_whisper" 2>$null
    $HasWhisper = ($LASTEXITCODE -eq 0)
    if (-not ($HasSherpa -or $HasWhisper)) { $Miss += "asr(sherpa_onnx或faster_whisper)" }
} else {
    $Miss += "venv"
}
if ($Miss.Count -eq 0) { Write-Host "OK：style-deconstruct 拆解依赖已就绪 ($Py)"; exit 0 }
Write-Host ("缺少：" + ($Miss -join " "))
Write-Host "运行 powershell -ExecutionPolicy Bypass -File `"$D\install.ps1`" 安装"
exit 1
