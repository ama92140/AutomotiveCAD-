<#
.SYNOPSIS
  Import a binary into a Ghidra project (headless) and export its function list.
.PARAMETER Binary   Path to the .dll/.exe to import (read-only use).
.PARAMETER Project  Ghidra project name (default: autoform-re).
.PARAMETER OutDir   Directory receiving <binary>.functions.txt.
.PARAMETER ProjectDir Directory holding the Ghidra project (kept outside the repo).
#>
param(
    [Parameter(Mandatory = $true)][string]$Binary,
    [string]$Project = 'autoform-re',
    [Parameter(Mandatory = $true)][string]$OutDir,
    [string]$ProjectDir = 'C:/Users/ama92/AppData/Local/Temp/claude/6593de856647d261/3e7d7bea-d0ce-49c9-9a30-e4165f4dcc89/scratchpad/ghidra-projects',
    [string]$GhidraHome = 'C:/Tools/ghidra1214/ghidra_12.1.4_PUBLIC',
    [string]$JavaHome = 'C:/Tools/jdk25/jdk-25.0.5.1+2'
)
$ErrorActionPreference = 'Stop'

$Binary = (Resolve-Path -LiteralPath $Binary).Path
$analyze = Join-Path $GhidraHome 'support/analyzeHeadless.bat'
if (-not (Test-Path $analyze)) { throw "analyzeHeadless not found: $analyze" }
New-Item -ItemType Directory -Force -Path $ProjectDir, $OutDir | Out-Null
$OutDir = (Resolve-Path $OutDir).Path

$env:JAVA_HOME = $JavaHome
$scriptPath = Join-Path $PSScriptRoot 'ghidra_scripts'
$outFile = Join-Path $OutDir ((Split-Path $Binary -Leaf) + '.functions.txt')

& $analyze $ProjectDir $Project `
    -import $Binary -overwrite `
    -scriptPath $scriptPath `
    -postScript ExportFunctions.java $outFile
if ($LASTEXITCODE -ne 0) { throw "analyzeHeadless failed (exit $LASTEXITCODE)" }

$gpr = Join-Path $ProjectDir "$Project.gpr"
if (-not (Test-Path $gpr)) { throw "project file missing: $gpr" }
if (-not (Test-Path $outFile) -or (Get-Item $outFile).Length -eq 0) { throw "empty export: $outFile" }
Write-Host "OK project=$gpr functions=$((Get-Content $outFile).Count) export=$outFile"
