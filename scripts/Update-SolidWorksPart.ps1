[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$Source,
    [Parameter(Mandatory)][string]$OutputDirectory,
    [Parameter(Mandatory)][ValidatePattern('^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$')][string]$Tag,
    [Parameter(Mandatory)][string]$Configuration,
    [Parameter(Mandatory)][string]$DimensionsJson,
    [string]$InteropDirectory,
    [ValidateRange(1, 1000)][int]$ExpectedSolidBodies = 1,
    [ValidateRange(0.00000001, 0.1)][double]$ReadbackToleranceMm = 0.0001
)

$ErrorActionPreference = 'Stop'
if ($PSVersionTable.PSEdition -ne 'Desktop') {
    throw 'Use Windows PowerShell 5.1 powershell.exe with -STA for the registered SOLIDWORKS COM instance.'
}
$sourcePath = (Get-Item -LiteralPath $Source).FullName
if ([IO.Path]::GetExtension($sourcePath) -ine '.sldprt') {
    throw 'Source must be a saved SLDPRT.'
}
$assignment = Get-Content -LiteralPath $DimensionsJson -Raw -Encoding UTF8 | ConvertFrom-Json
if ($assignment -isnot [PSCustomObject] -or !$assignment.PSObject.Properties.Name) {
    throw 'Supply a nonempty JSON object of full SOLIDWORKS dimension names and numerical lengths in mm.'
}

$names = [System.Collections.Generic.List[string]]::new()
$values = [System.Collections.Generic.List[double]]::new()
foreach ($item in $assignment.PSObject.Properties) {
    if ($item.Name -notmatch '@' -or $item.Value -isnot [ValueType] -or $item.Value -is [bool]) {
        throw "Invalid dimension input $($item.Name)."
    }
    $value = [double]$item.Value
    if ([double]::IsNaN($value) -or [double]::IsInfinity($value)) {
        throw "Nonfinite dimension $($item.Name)."
    }
    $names.Add($item.Name)
    $values.Add($value)
}

if (!$InteropDirectory) {
    $InteropDirectory = Join-Path $env:ProgramFiles 'SOLIDWORKS Corp\SOLIDWORKS'
}
$interop = @(
    (Join-Path $InteropDirectory 'SolidWorks.Interop.sldworks.dll')
    (Join-Path $InteropDirectory 'SolidWorks.Interop.swconst.dll')
)
foreach ($dll in $interop) {
    if (!(Test-Path -LiteralPath $dll -PathType Leaf)) {
        throw "Missing interop DLL $dll. Supply -InteropDirectory for the selected installation."
    }
    [Reflection.Assembly]::LoadFrom($dll) | Out-Null
}
if (!(Test-Path -LiteralPath $OutputDirectory)) {
    New-Item -ItemType Directory -Path $OutputDirectory | Out-Null
}
$root = (Get-Item -LiteralPath $OutputDirectory).FullName
$target = Join-Path $root "$Tag.SLDPRT"
$neutral = Join-Path $root "$Tag.x_t"

Add-Type -Path (Join-Path $PSScriptRoot 'SolidWorksDimensionCopy.cs') -ReferencedAssemblies $interop
$sourceHash = (Get-FileHash -Algorithm SHA256 -LiteralPath $sourcePath).Hash
$report = [SolidWorksDimensionCopy]::Run(
    $sourcePath, $target, $neutral, $Configuration, $names.ToArray(), $values.ToArray(),
    $ExpectedSolidBodies, $ReadbackToleranceMm
)
if ((Get-FileHash -Algorithm SHA256 -LiteralPath $sourcePath).Hash -ne $sourceHash) {
    throw 'The source hash changed during the operation. Recheck CAD provenance.'
}
[ordered]@{
    source = $sourcePath
    source_sha256 = $sourceHash
    source_mode = 'saved_disk'
    cad = $target
    geometry = $neutral
    cad_sha256 = (Get-FileHash -Algorithm SHA256 -LiteralPath $target).Hash
    geometry_sha256 = (Get-FileHash -Algorithm SHA256 -LiteralPath $neutral).Hash
    readback = $report
} | ConvertTo-Json -Depth 6

