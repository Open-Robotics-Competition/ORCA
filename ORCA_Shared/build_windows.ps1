param(
    [Parameter(Mandatory)][ValidateSet("local","cloud")][string]$Target,
    [Parameter(Position = 0)]
    [string]$OutputDirectory,
    [string]$Python,
    [string]$Node
)

$ErrorActionPreference = "Stop"
$sharedRoot = $PSScriptRoot
$repoRoot = Split-Path -Parent $sharedRoot
$cloud = $Target -eq "cloud"
$appRoot = Join-Path $repoRoot $(if ($cloud) { "ORCA_Cloud" } else { "ORCA_Local" })
$appName = if ($cloud) { "ORCA_Cloud" } else { "TournamentManager" }
$launcher = Join-Path $repoRoot "run_orca_$Target.py"
if (-not $OutputDirectory) { $OutputDirectory = Join-Path $repoRoot "release" }
if (-not $Python) { $Python = Join-Path $repoRoot ".venv\Scripts\python.exe" }
$releaseRoot = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($OutputDirectory)
$outputDirectory = Join-Path $releaseRoot $appName
$temporaryDirectory = Join-Path ([System.IO.Path]::GetTempPath()) ("orc-build-" + [guid]::NewGuid().ToString("N"))

if (Test-Path $outputDirectory) {
    throw "Release already exists at $outputDirectory. Move or remove it before building again."
}

$imports = "import PyInstaller, channels, django, uvicorn, websockets, segno"
if (-not $cloud) { $imports += ", tkinter" }
& $Python -c $imports
if ($LASTEXITCODE -ne 0) {
    throw "Install ORCA_Local/requirements-dev.txt in the build Python and ensure Tcl/Tk is available for local builds."
}

if (-not $Node) {
    $Node = (Get-Command node.exe -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1).Source
    if (-not $Node) {
        # Playwright ships a Node runtime with the development dependencies.
        $Node = & $Python -c "import importlib.util, pathlib; p = importlib.util.find_spec('playwright'); print(pathlib.Path(p.origin).parent / 'driver' / 'node.exe' if p else '')"
    }
}
if (-not $Node -or -not (Test-Path -LiteralPath $Node -PathType Leaf)) {
    throw "Node.js not found. Install ORCA_Local/requirements-dev.txt for Playwright's bundled Node, or pass -Node C:\path\to\node.exe."
}
$Node = (Resolve-Path -LiteralPath $Node).ProviderPath
Write-Host "Using Node.js at $Node"

if (-not (Test-Path (Join-Path $sharedRoot "node_modules\vite\bin\vite.js"))) {
    throw "Run npm ci in $sharedRoot before building."
}
Push-Location -LiteralPath $sharedRoot
try {
    & $Node node_modules/typescript/bin/tsc --noEmit
    if ($LASTEXITCODE -ne 0) { throw "TypeScript validation failed." }
    & $Node node_modules/vite/bin/vite.js build
    if ($LASTEXITCODE -ne 0) { throw "Frontend build failed." }
}
finally {
    Pop-Location
}

$extra = @()
if ($cloud) {
    & $Node (Join-Path $appRoot "build-display.mjs")
    if ($LASTEXITCODE -ne 0) { throw "Cloud spectator build failed." }
    & $Python $launcher --check
    if ($LASTEXITCODE -ne 0) { throw "Cloud system check failed." }
    $extra = @(
        "--add-data", "$(Join-Path $appRoot 'registry/templates');registry/templates",
        "--add-data", "$(Join-Path $appRoot 'registry/static');registry/static"
    )
    # Django discovers settings, URL routes, migration modules and commands by name.
    foreach ($file in Get-ChildItem -LiteralPath (Join-Path $appRoot "registry") -Recurse -File -Filter "*.py") {
        if ($file.BaseName -match '(_suite$|^venue_browser$|^__init__$)') { continue }
        $relative = $file.FullName.Substring($appRoot.Length + 1)
        $module = $relative.Substring(0, $relative.Length - 3) -replace '[\\/]', '.'
        $extra += @("--hidden-import", $module)
    }
}

try {
    New-Item -ItemType Directory -Path $temporaryDirectory | Out-Null
    $ErrorActionPreference = "Continue"
    & $Python -m PyInstaller `
        --noconfirm `
        --onedir `
        --contents-directory . `
        --name $appName `
        --paths $appRoot `
        --paths $sharedRoot `
        --add-data "$(Join-Path $sharedRoot 'dist');dist" `
        --add-data "$(Join-Path $sharedRoot 'orca_shared/games/seasons.json');orca_shared/games" `
        --add-data "$(Join-Path $sharedRoot 'orca_shared/test_teams.txt');orca_shared" `
        --collect-submodules uvicorn `
        --collect-submodules websockets `
        --distpath $releaseRoot `
        --workpath (Join-Path $temporaryDirectory "build") `
        --specpath $temporaryDirectory `
        @extra $launcher
    $buildExitCode = $LASTEXITCODE
    $ErrorActionPreference = "Stop"
    if ($buildExitCode -ne 0) {
        throw "PyInstaller failed with exit code $buildExitCode."
    }
    if ($cloud) {
        & (Join-Path $outputDirectory "ORCA_Cloud.exe") --check --data-dir $temporaryDirectory
        if ($LASTEXITCODE -ne 0) { throw "Packaged cloud system check failed." }
    }
    Write-Host "Standalone application created at $outputDirectory"
}
finally {
    if (Test-Path $temporaryDirectory) {
        $resolved = (Resolve-Path -LiteralPath $temporaryDirectory).ProviderPath
        if ($resolved -eq [System.IO.Path]::GetFullPath($temporaryDirectory) -and
            (Split-Path -Leaf $resolved) -match '^orc-build-[0-9a-f]{32}$') {
            Remove-Item -LiteralPath $resolved -Recurse -Force
        }
    }
}
