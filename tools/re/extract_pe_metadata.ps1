<#
.SYNOPSIS
  Static PE triage of a binary directory: layer, size, exports, dependencies, RTTI hint.
.DESCRIPTION
  Read-only. Uses dumpbin (/exports, /dependents) and a raw byte scan for MSVC RTTI
  type descriptors (.?AV class / .?AU struct). Excludes third-party DLLs.
  Output: one CSV row per DLL.
#>
param(
    [string]$BinDir = 'C:\Program Files\AutoForm\AFplus\R12F\bin',
    [string]$OutCsv = (Join-Path $env:TEMP 'pe_metadata.csv'),
    [string]$Dumpbin = ''
)

if (-not (Test-Path -LiteralPath $BinDir)) { throw "BinDir not found: $BinDir" }

# Locate dumpbin: explicit param, PATH, then any Visual Studio install.
if (-not $Dumpbin) {
    $cmd = Get-Command dumpbin -ErrorAction SilentlyContinue
    if ($cmd) { $Dumpbin = $cmd.Source }
    else {
        $Dumpbin = (Get-ChildItem 'C:\Program Files*\Microsoft Visual Studio\*\*\VC\Tools\MSVC\*\bin\Hostx64\x64\dumpbin.exe' -ErrorAction SilentlyContinue | Sort-Object FullName -Descending | Select-Object -First 1).FullName
    }
}
if (-not $Dumpbin -or -not (Test-Path $Dumpbin)) { throw 'dumpbin not found' }

# Third-party prefixes that are excluded from profiling.
$thirdParty = '^(mkl|Qt|boost|hoops|xerces|tbb|msvcp|vcruntime|concrt|vcomp|libiomp)'

function Get-Layer([string]$name) {
    switch -Regex ($name) {
        '^Business'     { 'Business'; break }
        '^Presentation' { 'Presentation'; break }
        '^Persistence'  { 'Persistence'; break }
        '^(AFM)?Service' { 'Service'; break }
        '^AFMBusiness'  { 'Business'; break }
        '^Application'  { 'Application'; break }
        default         { 'Other' }
    }
}

$rttiRx = [regex]'\.\?A[VU][A-Za-z0-9_@$?]{1,160}?@@'
$rows = foreach ($f in Get-ChildItem $BinDir -Filter *.dll | Sort-Object Name) {
    if ($f.BaseName -match $thirdParty) { continue }

    # Exports (decorated names)
    $exp = & $Dumpbin /nologo /exports $f.FullName 2>$null
    $exports = foreach ($l in $exp) {
        if ($l -match '^\s+\d+\s+[0-9A-F]+\s+[0-9A-F]{8}\s+(\S+)') { $Matches[1] }
    }
    # Dependencies (imported DLL names)
    $dep = & $Dumpbin /nologo /dependents $f.FullName 2>$null
    $deps = foreach ($l in $dep) {
        if ($l -match '^\s+(\S+\.dll)\s*$') { $Matches[1] }
    }
    # RTTI byte scan (Latin1 keeps a 1:1 byte-to-char mapping)
    $text = [Text.Encoding]::GetEncoding(28591).GetString([IO.File]::ReadAllBytes($f.FullName))
    $m = $rttiRx.Matches($text)
    $classes = $m | ForEach-Object { $_.Value } | Sort-Object -Unique
    $sample = $classes | Where-Object { $_ -notmatch '\.\?AV\?\$|std@@' } | Select-Object -First 6 |
        ForEach-Object { $_.Substring(4) -replace '@@$', '' }

    [pscustomobject]@{
        dll          = $f.Name
        layer        = Get-Layer $f.BaseName
        size_bytes   = $f.Length
        export_count = @($exports).Count
        has_rtti     = ($classes.Count -gt 0)
        rtti_count   = @($classes).Count
        rtti_sample  = ($sample -join ' | ')
        export_sample = (@($exports | Where-Object { $_ -notmatch '^\?\?[01_4]' } | Select-Object -First 6) -join ' | ')
        depends_on   = (@($deps | Where-Object { $_ -notmatch '^(KERNEL32|USER32|ADVAPI32|msvcp|VCRUNTIME|api-ms|ucrtbase|MSVCP|SHELL32|GDI32|ole32|OLEAUT32|WS2_32|bcrypt|CRYPT32|SHLWAPI|VERSION|WINMM)' }) -join ';')
    }
}
$rows | Export-Csv -Path $OutCsv -NoTypeInformation -Encoding UTF8
Write-Host "Wrote $(@($rows).Count) rows to $OutCsv"
