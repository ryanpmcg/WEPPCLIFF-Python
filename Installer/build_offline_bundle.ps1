# Build an offline wheelhouse bundle for air-gapped Windows installations.
# Usage: powershell -ExecutionPolicy Bypass -File Installer\build_offline_bundle.ps1
param(
    [string]$OutDir = "wheelhouse",
    [string]$Requirements = "requirements.lock"
)

$ErrorActionPreference = "Stop"
$RepoRoot = Resolve-Path (Join-Path $PSScriptRoot "..")
Push-Location $RepoRoot
try {
    $Py = Join-Path $RepoRoot ".venv\Scripts\python.exe"
    if (-not (Test-Path $Py)) { $Py = "python" }
    New-Item -ItemType Directory -Force -Path $OutDir | Out-Null

    Write-Output "Building wheels into $OutDir from $Requirements ..."
    & $Py -m pip wheel --wheel-dir $OutDir setuptools wheel -r $Requirements
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

    & $Py -m pip wheel --no-deps --wheel-dir $OutDir .
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

    Write-Output "Offline wheelhouse ready in: $(Resolve-Path $OutDir)"
    Write-Output "Target machine install: copy wheelhouse/ alongside the repo and run Installer\Install.bat --locked"
} finally {
    Pop-Location
}
