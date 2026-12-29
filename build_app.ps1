param(
	[Parameter(Position = 0)]
	[string]$OutputDirectory = (Join-Path (Split-Path -Parent $PSScriptRoot) "release"),
	[string]$Python = (Join-Path $PSScriptRoot ".venv\Scripts\python.exe")
)

$ErrorActionPreference = "Stop"
$appRoot = $PSScriptRoot
$releaseRoot = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($OutputDirectory)
$outputDirectory = Join-Path $releaseRoot "TournamentManager"
$temporaryDirectory = Join-Path ([System.IO.Path]::GetTempPath()) ("orc-build-" + [guid]::NewGuid().ToString("N"))

if (Test-Path $outputDirectory) {
	throw "Release already exists at $outputDirectory. Move or remove it before building again."
}

& $Python -c "import PyInstaller, channels, django, uvicorn, websockets, tkinter"
if ($LASTEXITCODE -ne 0) {
	throw "Install requirements-dev.txt in the build Python and ensure Tcl/Tk is available."
}

if (-not (Test-Path (Join-Path $appRoot "node_modules\vite\bin\vite.js"))) {
	throw "Run npm ci in $appRoot before building."
}
Push-Location -LiteralPath $appRoot
try {
	& node node_modules/typescript/bin/tsc --noEmit
	if ($LASTEXITCODE -ne 0) { throw "TypeScript validation failed." }
	& node node_modules/vite/bin/vite.js build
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
