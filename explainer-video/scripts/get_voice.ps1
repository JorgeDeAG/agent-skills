<#
get_voice.ps1 - Download a Piper voice model (about 60 to 120 MB) from the official
rhasspy/piper-voices repository on Hugging Face into %USERPROFILE%\.cache\explainer-video\voices.

  & .\get_voice.ps1 -Voice en_US-ryan-high      (in PowerShell)
Voice names: https://huggingface.co/rhasspy/piper-voices (pattern <locale>-<name>-<quality>)
#>
param([Parameter(Mandatory = $true)][string]$Voice)
$ErrorActionPreference = "Stop"
if ($Voice -notmatch '^(([a-z]{2,3})_[A-Z]{2})-([A-Za-z0-9_]+)-(x_low|low|medium|high)$') {
    throw "Voice name must look like en_US-ryan-high"
}
$locale, $lang, $name, $quality = $Matches[1], $Matches[2], $Matches[3], $Matches[4]
$root = if ($env:EXPLAINER_VIDEO_HOME) { $env:EXPLAINER_VIDEO_HOME } else { Join-Path $HOME ".cache\explainer-video" }
$dir = Join-Path $root "voices"
New-Item -ItemType Directory -Force $dir | Out-Null
$base = "https://huggingface.co/rhasspy/piper-voices/resolve/main/$lang/$locale/$name/$quality/$Voice"
foreach ($ext in ".onnx.json", ".onnx") {
    $out = Join-Path $dir ($Voice + $ext)
    if (Test-Path $out) { Write-Host "already present: $out"; continue }
    Write-Host "downloading $base$ext"
    $ProgressPreference = "SilentlyContinue"
    Invoke-WebRequest -Uri ($base + $ext) -OutFile ($out + ".part") -UseBasicParsing
    Move-Item ($out + ".part") $out
}
Write-Host "OK: $Voice in $dir"
