[CmdletBinding(SupportsShouldProcess)]
param(
    [Parameter(Mandatory)][ValidateSet('Codex','ClaudeCode','Manual')][string]$Client,
    [ValidateSet('User','Project')][string]$Scope = 'User',
    [string]$ProjectDirectory = (Get-Location).Path,
    [string]$SkillRoot
)

$ErrorActionPreference = 'Stop'
$skillName = 'torque-sensor-optimization'
$source = (Get-Item -LiteralPath $PSScriptRoot).FullName
if (!(Test-Path -LiteralPath (Join-Path $source 'SKILL.md') -PathType Leaf)) {
    throw 'Run the installer in the extracted skill directory containing SKILL.md.'
}

if (!$SkillRoot) {
    if ($Client -eq 'Manual') {
        throw 'Specify -SkillRoot for the directory in which your client discovers skills.'
    }
    $parent = if ($Scope -eq 'User') {
        [Environment]::GetFolderPath('UserProfile')
    } else {
        (Get-Item -LiteralPath $ProjectDirectory).FullName
    }
    $relative = if ($Client -eq 'Codex') { '.agents\skills' } else { '.claude\skills' }
    $SkillRoot = Join-Path $parent $relative
}
$resolvedRoot = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($SkillRoot)
$destination = Join-Path $resolvedRoot $skillName
$comparison = [StringComparison]::OrdinalIgnoreCase
$sourcePrefix = $source.TrimEnd('\','/') + [IO.Path]::DirectorySeparatorChar
if ($destination.StartsWith($sourcePrefix, $comparison)) {
    throw 'Pick a skill root outside the extracted skill directory.'
}
if ($destination.Equals($source, $comparison)) {
    [pscustomobject]@{ status='already_at_destination'; client=$Client; path=$destination }
    return
}

$names = @(Get-Content -LiteralPath (Join-Path $source 'PACKAGE_FILES.txt') -Encoding UTF8)
if ($names.Count -eq 0 -or ($names | Sort-Object -Unique).Count -ne $names.Count) {
    throw 'The release manifest is empty or has duplicate paths.'
}
$files = @(
    foreach ($name in $names) {
        if ($name -notmatch '^[A-Za-z0-9_-]+(?:[./][A-Za-z0-9_-]+)+$') {
            throw "Invalid release path '$name'."
        }
        $file = Get-Item -LiteralPath (Join-Path $source $name)
        if ($file.PSIsContainer -or ($file.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
            throw "Expected a regular file at '$name'."
        }
        $file
    }
)
if (Test-Path -LiteralPath $destination) {
    foreach ($f in $files) {
        $existing = Join-Path $destination ($f.FullName.Substring($sourcePrefix.Length))
        if (!(Test-Path -LiteralPath $existing -PathType Leaf) -or
            (Get-FileHash -LiteralPath $f.FullName).Hash -ne (Get-FileHash -LiteralPath $existing).Hash) {
            throw "An existing skill differs at '$destination'. Preserve it and choose another root, or back up the old directory before installing."
        }
    }
    [pscustomobject]@{ status='already_installed'; client=$Client; path=$destination }
    return
}

if (!$PSCmdlet.ShouldProcess($destination, "Install $skillName")) {
    return
}
New-Item -ItemType Directory -Path $resolvedRoot -Force | Out-Null
$staging = Join-Path $resolvedRoot ('.torque-sensor-install-' + [Guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $staging | Out-Null
foreach ($f in $files) {
    $staged = Join-Path $staging ($f.FullName.Substring($sourcePrefix.Length))
    New-Item -ItemType Directory -Path (Split-Path -Path $staged -Parent) -Force | Out-Null
    [IO.File]::Copy($f.FullName, $staged, $false)
    if ((Get-FileHash -LiteralPath $f.FullName).Hash -ne (Get-FileHash -LiteralPath $staged).Hash) {
        throw "File verification failed at '$staging'."
    }
}
[IO.Directory]::Move($staging, $destination)
[pscustomobject]@{ status='installed'; client=$Client; path=$destination; files=$files.Count }
