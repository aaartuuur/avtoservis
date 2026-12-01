param([Parameter(Mandatory=$true)][ValidateSet('backend','frontend')][string]$Mode)
$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
if ($Mode -eq 'backend') {
    $workspaceRoot = Split-Path -Parent (Split-Path -Parent (Split-Path -Parent $projectRoot))
    $candidates = @(
        (Join-Path $projectRoot '.venv/Scripts/python.exe'),
        (Join-Path $workspaceRoot 'tmp/avtoservis_build/venv/Scripts/python.exe')
    )
    $pythonExe = $candidates | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
    if (-not $pythonExe) { throw 'Create .venv and install backend/requirements-dev.txt as described in README.' }
    Set-Location -LiteralPath (Join-Path $projectRoot 'backend')
    & $pythonExe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
} else {
    $nodeCommand = Get-Command node -ErrorAction SilentlyContinue
    $nodeExe = if ($nodeCommand) { $nodeCommand.Source } else { $null }
    if (-not $nodeExe) {
        $runtimePackage = Get-AppxPackage -Name 'OpenAI.CodexPrimaryRuntime*' | Sort-Object Version -Descending | Select-Object -First 1
        if ($runtimePackage) { $nodeExe = Join-Path $runtimePackage.InstallLocation 'dependencies/node/bin/node.exe' }
    }
    if (-not $nodeExe -or -not (Test-Path -LiteralPath $nodeExe)) { throw 'Install Node.js 22.12+ and open a new PowerShell window.' }
    Set-Location -LiteralPath (Join-Path $projectRoot 'frontend')
    if (-not (Test-Path -LiteralPath 'node_modules/vite/bin/vite.js')) { throw 'Run npm ci in frontend first.' }
    & $nodeExe './node_modules/vite/bin/vite.js' --host 127.0.0.1 --port 5173 --strictPort
}
