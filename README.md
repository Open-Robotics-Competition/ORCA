# ORCA · Open Robotics Competition Assistant

This repository contains three projects. A single checkout supplies the tournament engine and browser displays to both servers.

| Directory | Purpose |
| --- | --- |
| [ORCA_Local](ORCA_Local/README.md) | Offline Windows venue server, LAN pairing, local storage and optional synchronization |
| [ORCA_Cloud](ORCA_Cloud/README.md) | Registration, hosted tournaments, spectator pages and publication |
| [ORCA_Shared](ORCA_Shared/README.md) | Python engine, WebSocket protocol, React displays, assets and engine tests |

## First setup

Use Python 3.12 and Node.js 24 with npm. Run the following in PowerShell from the repository root. The development environment is shared. Keep local event libraries, account databases and credentials out of Git.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r ORCA_Local\requirements-dev.txt -r ORCA_Cloud\requirements.txt
Push-Location ORCA_Shared
npm.cmd ci
npm.cmd run build
Pop-Location
node ORCA_Cloud\build-display.mjs
```

Repeat the browser build after editing the shared UI. Rebuild the cloud spectator bundle after editing the bracket or spectator sources. Restart the affected servers after changing Python files. Windows packaging is a separate release step.

## Run from source

Start the offline venue server and open [Control](http://127.0.0.1:8000/control).

```powershell
.\.venv\Scripts\python.exe run_orca_local.py
```

For cloud development, initialize the simulation database and create an administrator once. Then use the last command to start [the dev site](http://127.0.0.1:8101/).

```powershell
.\.venv\Scripts\python.exe run_orca_cloud.py --dev --migrate
.\.venv\Scripts\python.exe run_orca_cloud.py --dev --createsuperuser
.\.venv\Scripts\python.exe run_orca_cloud.py --dev
```

A hosted event needs only the website. To test venue synchronization against the development site, launch the local server with `--platform http://127.0.0.1:8101 --database ORCA_Local\venue-dev.sqlite3`. See the [integration guide](ORCA_Local/CLOUD_HANDOFF.md) for hosting and persistence details.

For other devices on a trusted network, run `.\.venv\Scripts\python.exe run_orca_cloud.py --dev --lan`. Open the printed LAN URL on both the organizer PC and the other devices so QR codes use a reachable address.

Omit `--dev` for the normal registry on port 8100. The cloud launcher also accepts `--host`, `--port`, `--data-dir`, and `--check`. The Django management interface remains available at `ORCA_Cloud\manage.py`.

## Windows builds

Run either script in PowerShell at the repository root after first setup. The scripts share the TypeScript, Vite and PyInstaller steps in `ORCA_Shared\build_windows.ps1`. They refuse to overwrite an existing application folder. Use `-OutputDirectory` for a different release directory.

| Build | Windows launcher |
| --- | --- |
| `.\build_orca_local.ps1` | `release\TournamentManager\TournamentManager.exe` |
| `.\build_orca_cloud.ps1` | `release\ORCA_Cloud\ORCA_Cloud.exe` |

Distribute the entire folder for each app. The [cloud guide](ORCA_Cloud/README.md#windows-build) covers database initialization and storage. Packaging keeps the development server settings, including debug mode.

## Verification

Run these commands from the repository root. Browser tests require Microsoft Edge and built UI assets. They use temporary databases.

```powershell
$py = (Resolve-Path .\.venv\Scripts\python.exe).Path
Push-Location ORCA_Shared
& $py -B -m unittest
Pop-Location
Push-Location ORCA_Local
& $py -B -m unittest
& $py -B tests\browser.py
Pop-Location
Push-Location ORCA_Cloud
& $py -B manage.py test registry.checks_suite registry.web_suite registry.transfer_suite registry.browser_suite registry.venue_browser registry.hosted_suite test_cloud
Pop-Location
```
