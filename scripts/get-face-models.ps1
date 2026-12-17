# Downloads OpenCV's face models (opencv_zoo: YuNet face detector, MIT; SFace face recognizer, Apache 2.0)
# into vendor\faces (bundled with the app for Photos › People), and U2-Net's small subject finder (u2netp,
# Apache 2.0) for Edit's Blur background.
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$dest = Join-Path $root "vendor\faces"
New-Item -ItemType Directory -Force -Path $dest | Out-Null
$models = @{
    "face_detection_yunet_2023mar.onnx" = @(
        "https://github.com/opencv/opencv_zoo/raw/main/models/face_detection_yunet/face_detection_yunet_2023mar.onnx",
        "https://huggingface.co/opencv/face_detection_yunet/resolve/main/face_detection_yunet_2023mar.onnx")
    "face_recognition_sface_2021dec.onnx" = @(
        "https://github.com/opencv/opencv_zoo/raw/main/models/face_recognition_sface/face_recognition_sface_2021dec.onnx",
        "https://huggingface.co/opencv/face_recognition_sface/resolve/main/face_recognition_sface_2021dec.onnx")
    "u2netp.onnx" = @(
        "https://github.com/danielgatis/rembg/releases/download/v0.0.0/u2netp.onnx")
}
foreach ($name in $models.Keys) {
    $out = Join-Path $dest $name
    if ((Test-Path $out) -and (Get-Item $out).Length -gt 100000) { continue }
    $ok = $false
    foreach ($url in $models[$name]) {
        for ($i = 1; $i -le 3 -and -not $ok; $i++) {
            try {
                Write-Host "Downloading $url"
                Invoke-WebRequest $url -OutFile $out -UseBasicParsing -TimeoutSec 300
                if ((Get-Item $out).Length -gt 100000) { $ok = $true } else { throw "too small (a Git LFS pointer?)" }
            } catch {
                Write-Host "  attempt $i failed: $($_.Exception.Message)"
                Start-Sleep -Seconds (5 * $i)
            }
        }
        if ($ok) { break }
    }
    if (-not $ok) { throw "Couldn't download $name" }
    Write-Host "$name $((Get-Item $out).Length) bytes"
}
