param(
	[Parameter(Position = 0)]
	[string]$OutputDirectory,
	[string]$Python,
	[string]$Node
)

$ErrorActionPreference = "Stop"
$appRoot = $PSScriptRoot
if (-not $OutputDirectory) { $OutputDirectory = Join-Path (Split-Path -Parent $appRoot) "release" }
if (-not $Python) { $Python = Join-Path $appRoot ".venv\Scripts\python.exe" }
$releaseRoot = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($OutputDirectory)
$outputDirectory = Join-Path $releaseRoot "TournamentManager"
$temporaryDirectory = Join-Path ([System.IO.Path]::GetTempPath()) ("orc-build-" + [guid]::NewGuid().ToString("N"))

if (Test-Path $outputDirectory) {
	throw "Release already exists at $outputDirectory. Move or remove it before building again."
}

& $Python -c "import PyInstaller, channels, django, uvicorn, websockets, tkinter, segno"
if ($LASTEXITCODE -ne 0) {
	throw "Install requirements-dev.txt in the build Python and ensure Tcl/Tk is available."
}

if (-not $Node) {
	$Node = (Get-Command node.exe -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1).Source
	if (-not $Node) {
		# Playwright ships a Node runtime with the development dependencies.
		$Node = & $Python -c "import importlib.util, pathlib; p = importlib.util.find_spec('playwright'); print(pathlib.Path(p.origin).parent / 'driver' / 'node.exe' if p else '')"
	}
}
if (-not $Node -or -not (Test-Path -LiteralPath $Node -PathType Leaf)) {
	throw "Node.js not found. Install requirements-dev.txt for Playwright's bundled Node, or pass -Node C:\path\to\node.exe."
}
$Node = (Resolve-Path -LiteralPath $Node).ProviderPath
Write-Host "Using Node.js at $Node"

if (-not (Test-Path (Join-Path $appRoot "node_modules\vite\bin\vite.js"))) {
	throw "Run npm ci in $appRoot before building."
}
Push-Location -LiteralPath $appRoot
try {
	& $Node node_modules/typescript/bin/tsc --noEmit
	if ($LASTEXITCODE -ne 0) { throw "TypeScript validation failed." }
	& $Node node_modules/vite/bin/vite.js build
	if ($LASTEXITCODE -ne 0) { throw "Frontend build failed." }
}
finally {
	Pop-Location
}

try {
	New-Item -ItemType Directory -Path $temporaryDirectory | Out-Null
	$ErrorActionPreference = "Continue"
	& $Python -m PyInstaller `
		--noconfirm `
		--onedir `
		--contents-directory . `
		--name TournamentManager `
		--paths $appRoot `
		--add-data "$(Join-Path $appRoot 'dist');dist" `
		--add-data "$(Join-Path $appRoot 'games/seasons.json');games" `
		--add-data "$(Join-Path $appRoot 'test_teams.txt');." `
		--collect-submodules uvicorn `
		--collect-submodules websockets `
		--distpath $releaseRoot `
		--workpath (Join-Path $temporaryDirectory "build") `
		--specpath $temporaryDirectory `
		(Join-Path $appRoot "run_tournament_manager.py")
	$buildExitCode = $LASTEXITCODE
	$ErrorActionPreference = "Stop"
	if ($buildExitCode -ne 0) {
		throw "PyInstaller failed with exit code $buildExitCode."
	}
	Write-Host "Standalone application created at $outputDirectory"
}
finally {
	if (Test-Path $temporaryDirectory) {
		Remove-Item -LiteralPath $temporaryDirectory -Recurse -Force
	}
}
