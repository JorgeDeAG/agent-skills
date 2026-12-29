<#
setup.ps1 - One-time setup of the explainer-video environment (Windows).

Creates a private Python environment in %USERPROFILE%\.cache\explainer-video\venv and installs
the packages in requirements.txt. Voices are downloaded separately with get_voice.ps1.

  & .\setup.ps1      (in PowerShell; never bypass the execution policy: if local scripts are not allowed, ask IT)
#>
$ErrorActionPreference = "Stop"
$root = if ($env:EXPLAINER_VIDEO_HOME) { $env:EXPLAINER_VIDEO_HOME } else { Join-Path $HOME ".cache\explainer-video" }
$venv = Join-Path $root "venv"
$py = Join-Path $venv "Scripts\python.exe"
New-Item -ItemType Directory -Force $root | Out-Null

if (-not (Test-Path $py)) {
    $base = $null
    foreach ($v in "3.13", "3.12", "3.11", "3.10") {
        try { & py "-$v" -c "import sys" 2>$null; if ($LASTEXITCODE -eq 0) { $base = @("py", "-$v"); break } } catch {}
    }
    if (-not $base) {
        $ver = & python -c "import sys; print('%d.%d' % sys.version_info[:2])" 2>$null
        if ($ver -and [version]$ver -ge [version]"3.10" -and [version]$ver -lt [version]"3.14") { $base = @("python") }
    }
    if (-not $base) { throw "Python 3.10 to 3.13 not found. Install it (python.org or the Microsoft Store) and run this again." }
    Write-Host "Creating environment in $venv ..."
    if ($base.Count -eq 2) { & $base[0] $base[1] -m venv $venv } else { & $base[0] -m venv $venv }
}
& $py -m pip install --upgrade pip --quiet
& $py -m pip install -r (Join-Path $PSScriptRoot "requirements.txt") --quiet
if ($LASTEXITCODE -ne 0) { throw "pip install failed" }
Write-Host "OK. Python for videos: $py"
