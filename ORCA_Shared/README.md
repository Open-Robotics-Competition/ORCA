# ORCA Shared

Both server entry points load `orca_shared` directly from this directory and serve the same Vite build from `dist/`. Follow the [repository setup](../README.md) first. Keep this directory beside `ORCA_Local` and `ORCA_Cloud`.

## Where to make changes

| Path under `orca_shared/` | Responsibility |
| --- | --- |
| `runtime.py`, `tournament.py`, `match.py` | WebSocket sessions, commands, tournament state, match clocks and snapshots |
| `games/`, `qualification/`, `playoffs.py` | Game definitions, scoring, scheduling, rankings, selection, replay handling and brackets |
| `inspection.py`, `events.py` | Inspection state, rosters, validation, storage and backup formats |
| `projection.py`, `venue_code.py`, `venue_cache.py` | Publication bundles, venue code handling and local credential storage |
| `ui/` | React Control, Info and Inspector displays, reports and tournament setup |

The `public/` folder provides fonts, images, animations and sound cues. Keep the current season first in `orca_shared/games/seasons.json`. The shared test team name list is `orca_shared/test_teams.txt`.

## Development

From `ORCA_Shared`, run the following after changing the engine or UI.

```powershell
..\.venv\Scripts\python.exe -B -m unittest
npm.cmd run build
node ..\ORCA_Cloud\build-display.mjs
```

The last command rebuilds the separate public standings bundle, which imports the shared bracket. On this development PC, `node ../.venv/package/bin/npm-cli.js run build` also works when npm is absent from PATH.

Keep platform-specific authorization, storage integration and deployment in the two server folders. Run [both integration suites](../README.md#verification) when changing a shared command or snapshot.
