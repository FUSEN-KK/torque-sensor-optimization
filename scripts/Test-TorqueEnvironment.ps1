[CmdletBinding()]
param()

$ErrorActionPreference = 'Stop'
$installRoots = @(
    Get-ChildItem Env:AWP_ROOT* | ForEach-Object { $_.Value }
    Get-ChildItem -LiteralPath "$env:ProgramFiles\ANSYS Inc" -Directory -ErrorAction SilentlyContinue |
        Where-Object { $_.Name -match '^v\d{3}$' } | ForEach-Object { $_.FullName }
) | Where-Object { Test-Path -LiteralPath $_ -PathType Container } | Sort-Object -Unique

$ansys = @(
    foreach ($installRoot in $installRoots) {
        $revision = (Split-Path -Path $installRoot -Leaf) -replace '^v', ''
        $runWB = Join-Path $installRoot 'Framework\bin\Win64\RunWB2.exe'
        $mapdl = Join-Path $installRoot "ansys\bin\winx64\ANSYS$revision.exe"
        $act = Join-Path $env:APPDATA "Ansys\v$revision\ACT\extensions\WorkbenchMCP.xml"
        [ordered]@{
            revision = $revision
            install_root = $installRoot
            workbench_exe = if (Test-Path -LiteralPath $runWB -PathType Leaf) { $runWB }
            mapdl_exe = if (Test-Path -LiteralPath $mapdl -PathType Leaf) { $mapdl }
            workbench_mcp_act_manifest = if (Test-Path -LiteralPath $act -PathType Leaf) { $act }
        }
    }
)

$cad_key = Get-Item -LiteralPath 'Registry::HKEY_CLASSES_ROOT\SldWorks.Application\CLSID' -ErrorAction SilentlyContinue
$cad_exe = $null
if ($null -ne $cad_key) {
    $clsid = $cad_key.GetValue('')
    $server = Get-Item -LiteralPath "Registry::HKEY_CLASSES_ROOT\CLSID\$clsid\LocalServer32" -ErrorAction SilentlyContinue
    if ($null -ne $server -and [string]$server.GetValue('') -match '^\s*"?([^"]+\.exe)') {
        $cad_exe = $Matches[1]
    }
}

$mcp = Join-Path $env:LOCALAPPDATA 'CAE-Agent-Hub\MCP\Ansys\Workbench MCP'
$cadVersion = if ($cad_exe -and (Test-Path -LiteralPath $cad_exe -PathType Leaf)) {
    (Get-Item -LiteralPath $cad_exe).VersionInfo.ProductVersion
}
$result = [ordered]@{
    solidworks_exe = $cad_exe
    solidworks_version = $cadVersion
    ansys = $ansys
    workbench_mcp_install_hint = if (Test-Path -LiteralPath "$mcp\server.py" -PathType Leaf) { $mcp }
    mechanical_cli = if (Test-Path -LiteralPath "$mcp\.venv\Scripts\ansys-mechanical.exe" -PathType Leaf) {
        "$mcp\.venv\Scripts\ansys-mechanical.exe"
    }
    processes = @(Get-Process SLDWORKS,RunWB2,AnsysWBU,AnsysMech -ErrorAction SilentlyContinue |
        Select-Object ProcessName,Id)
}
$result | ConvertTo-Json -Depth 5

