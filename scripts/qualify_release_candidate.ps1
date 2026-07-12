[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][string]$FreeCADBin,
    [Parameter(Mandatory=$true)][string]$Attestation,
    [string]$RepoRoot = (Split-Path -Parent $PSScriptRoot),
    [string]$OutputRoot = (Join-Path $env:TEMP "freecad-automotive-rc-qualification")
)
$ErrorActionPreference="Stop";$RepoRoot=(Resolve-Path $RepoRoot).Path;$Attestation=(Resolve-Path $Attestation).Path
$FreeCADCmd=Join-Path $FreeCADBin "FreeCADCmd.exe";if (-not (Test-Path $FreeCADCmd)) { throw "FreeCADCmd absent" }
if (Test-Path $OutputRoot) { Remove-Item -Recurse -Force $OutputRoot };New-Item -ItemType Directory -Force $OutputRoot|Out-Null
function Run-Logged([string]$Name,[string]$Script) {
    $Log=Join-Path $OutputRoot "$Name.log";$Output=& $FreeCADCmd $Script 2>&1;$Code=$LASTEXITCODE
    $Output|Set-Content -Encoding UTF8 $Log;$Output|ForEach-Object{Write-Host $_}
    if ($Code -ne 0) { throw "$Name échoué (code $Code)" };return $Log
}
$TestLog=Run-Logged "tests" (Join-Path $RepoRoot "run_freecad_tests.py")
$SmokeNames=@("ergonomics","agent_runtime","assembly","section_comparison","section_validation","cad_interoperability",
 "simulation_federation","digital_thread","pdm","surface_quality","geometry_regression","compliance","multi_agent")
$SmokeLogs=@();foreach($Name in $SmokeNames){$SmokeLogs+=Run-Logged $Name (Join-Path $RepoRoot "scripts\${Name}_smoke.py")}
$WindowsLog=Join-Path $OutputRoot "windows_release.log"
$WindowsOutput=powershell.exe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $RepoRoot "scripts\validate_windows_release.ps1") -FreeCADBin $FreeCADBin -RepoRoot $RepoRoot 2>&1
$WindowsCode=$LASTEXITCODE;$WindowsOutput|Set-Content -Encoding UTF8 $WindowsLog;$WindowsOutput|ForEach-Object{Write-Host $_}
if($WindowsCode -ne 0 -or (($WindowsOutput-join "`n") -notmatch "WINDOWS_RELEASE_VALIDATION_OK")){throw "Validation Windows échouée"}
$SmokeLogs+=$WindowsLog;$Evidence=Join-Path $OutputRoot "evidence.json";$Args=@("--test-log",$TestLog,"--attestation",$Attestation,"--output",$Evidence)
foreach($Log in $SmokeLogs){$Args+=@("--smoke-log",$Log)};& python (Join-Path $RepoRoot "scripts\qualification.py") @Args
if($LASTEXITCODE -ne 0){throw "Collecte des preuves échouée"}
$Bundle=Join-Path $OutputRoot "freecad-automotive-rc.zip";& python (Join-Path $RepoRoot "scripts\build_release.py") --repo $RepoRoot --output $Bundle --strict
if($LASTEXITCODE -ne 0){throw "Bundle RC échoué"}
$Report=Join-Path $OutputRoot "readiness-report.json";& python (Join-Path $RepoRoot "scripts\release_candidate.py") $Bundle $Evidence --output $Report
if($LASTEXITCODE -ne 0){throw "Readiness RC bloquée"};Write-Host "RC_QUALIFICATION_OK: $OutputRoot"
