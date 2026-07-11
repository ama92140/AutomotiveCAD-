[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][string]$FreeCADBin,
    [string]$RepoRoot = (Split-Path -Parent $PSScriptRoot),
    [string]$WorkRoot = (Join-Path $env:TEMP "freecad-automotive-release-validation"),
    [switch]$Keep
)
$ErrorActionPreference = "Stop"
$RepoRoot = (Resolve-Path $RepoRoot).Path
$FreeCADCmd = Join-Path $FreeCADBin "FreeCADCmd.exe"
if (-not (Test-Path $FreeCADCmd -PathType Leaf)) { throw "FreeCADCmd.exe absent : $FreeCADCmd" }
if (Test-Path $WorkRoot) { Remove-Item -Recurse -Force $WorkRoot }
New-Item -ItemType Directory -Force $WorkRoot | Out-Null
$Bundle = Join-Path $WorkRoot "freecad-automotive.zip"
$Install = Join-Path $WorkRoot "FreeCAD\v1-1"
try {
    & python (Join-Path $RepoRoot "scripts\release_smoke.py")
    if ($LASTEXITCODE -ne 0) { throw "Contrôle de reproductibilité échoué" }
    & python (Join-Path $RepoRoot "scripts\build_release.py") --repo $RepoRoot --output $Bundle --strict
    if ($LASTEXITCODE -ne 0) { throw "Construction du bundle échouée" }
    & python (Join-Path $RepoRoot "scripts\verify_release.py") $Bundle
    if ($LASTEXITCODE -ne 0) { throw "Vérification du bundle échouée" }
    & python (Join-Path $RepoRoot "scripts\windows_release.py") $Bundle $Install --clean
    if ($LASTEXITCODE -ne 0) { throw "Préparation de la copie isolée échouée" }
    $OldAppData=$env:APPDATA;$OldMod=$env:AUTOMOTIVE_INSTALLED_MOD
    try {
        $env:APPDATA=$WorkRoot
        $env:AUTOMOTIVE_INSTALLED_MOD=(Join-Path $Install "Mod")
        $SmokeOutput = & $FreeCADCmd (Join-Path $RepoRoot "scripts\installed_copy_smoke.py") 2>&1
        $SmokeExitCode = $LASTEXITCODE
        $SmokeOutput | ForEach-Object { Write-Host $_ }
        if ($SmokeExitCode -ne 0) { throw "Smoke de la copie installée échoué (code $SmokeExitCode)" }
        if (($SmokeOutput -join "`n") -notmatch "WINDOWS_INSTALLED_COPY_SMOKE_OK") {
            throw "Smoke de la copie installée sans marqueur de succès"
        }
    } finally {$env:APPDATA=$OldAppData;$env:AUTOMOTIVE_INSTALLED_MOD=$OldMod}
    Write-Host "WINDOWS_RELEASE_VALIDATION_OK"
} finally {
    if (-not $Keep -and (Test-Path $WorkRoot)) { Remove-Item -Recurse -Force $WorkRoot }
}
