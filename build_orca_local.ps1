param(
	[Parameter(Position = 0)]
	[string]$OutputDirectory,
	[string]$Python,
	[string]$Node
)

$ErrorActionPreference = "Stop"
& (Join-Path $PSScriptRoot "ORCA_Shared\build_windows.ps1") -Target local @PSBoundParameters
