# ORCA Gen2 cloud handoff

Start in the **ORCA_Gen2** repository. Read [the operator and development guide](README.md) for commands and event workflows. The sibling `field_display` directory is the legacy desktop project. The sibling release directories contain previously built Windows packages. Source changes require a fresh build.

## Next milestone

The agreed priorities are cloud hosting for multiple independent events and the ability to publish results from events run offline. Preserve the local server, including offline operation throughout an event. The local human-readable report is complete. **Publish results** in `ui/playoffs.tsx` is still disabled. No cloud provider, authentication service, deployment architecture, URL scheme or sync protocol has been selected.

Defer standalone and tournament solo modes, additional legacy imports, reproducible simulation seeds, automated backup improvements and large event stress testing until after cloud functionality. The existing single-robot playoff seed remains supported.

## Where the local application lives

| Files | Responsibility |
| --- | --- |
| `run_tournament_manager.py` | Uvicorn, Django ASGI and Channels. Serves Vite assets and pages. One global `Room` owns the tournament, clients, inspection sessions, clock loop, generation task and animation state. |
| `tournament.py`, `match.py` | Event transitions, score review, simulation, recovery, match clock, commands and role-specific snapshots. The server owns match timing and scoring. |
| `games/`, `qualification/`, `playoffs.py` | Season rules, scoring, scheduling, rankings, OPR, selection, bracket dependencies, replay labels and placements. Keep these rules shared between local and hosted operation. |
| `events.py`, `event_storage.py` | Metadata, roster validation, SQLite persistence, backups, legacy transfers and local folder management. |
| `inspection.py`, `ui/inspection.tsx` | Separate inspection invitations, per-connection reservations, checklist and submission. |
| `ui/main.tsx`, `ui/session.ts` | React entry point, match UI, routing, WebSocket reconnect and commands, shared TypeScript snapshot types. |
| `ui/events.tsx`, `ui/playoffs.tsx`, `ui/report.ts`, `ui/report.css` | Event library, setup, qualifications, playoff controls and standalone HTML report download. |
| `ui/board.tsx`, `ui/bracket.tsx`, `ui/queue.tsx`, `ui/resultAnimation.ts` | Audience boards, bracket, queue, and game-specific result reveal. |
| `tests/`, `build_app.ps1` | Python regressions, end-to-end Edge workflow and Windows packaging. |

## Contracts to preserve

- **Clients.** HTTP pages `/control`, `/info` and `/inspection` connect to `/ws/control`, `/ws/info` and `/ws/inspection`. Each info tab chooses Automatic, Field, Pit or Queue independently. Inspectors receive a reduced snapshot. A disconnected inspector releases the active reservation. The saved incomplete checklist persists.
- **Commands.** The room coalesces snapshot updates per connection. Controls send increasing sequence numbers. Live match commands use a run ID and revision, with special handling for concurrent adjustments. These values do not identify a durable event version or deduplicate uploads across reconnects.
- **Persistence.** One process owns a local SQLite library with `events` (UID, JSON body, update time), `archived` and one `current` slot. Only one event is active. A restart restores an interrupted official match in review. Standalone practice is in memory. Local folder selection and local filesystem operations belong only on the desktop server.
- **Identity.** Local `uid` is generated on creation and regenerated on import. Optional `eventId` is organizer-entered metadata. Neither establishes remote ownership. Qualification assignments reference one-based robot positions. Playoff rows reference one-based alliance seeds. Preserve array order, surrogate flags, individual robot IDs, game, test designation, and replay history.
- **Results.** Posting reveals provisional scores to displays. Saving commits the match. Finalization locks placements and reopening permits corrections. The HTML report uses the controller snapshot, including derived ratings, and labels provisional, finalized and test results. It contains no sync state. Version 1 JSON from `events.backup` excludes draft assignments, metrics and active match state. `events.restore` validates and creates a local copy. Use the validated domain data for publication. Avoid exposing private event fields or inspection details in a public result.

## Suggested first cloud work

1. Decide who creates, administers, scores, inspects and views a hosted event. Define which fields are public, how an offline event links to a hosted event, and how corrections after publication work. Decide whether live local-to-cloud mirroring is needed beyond the agreed offline upload.
2. Isolate the existing room and storage behind an event-scoped interface. Preserve the single-event local entry point. Choose a durable store and one authoritative writer and timer per active hosted event. Ensure two simultaneous events cannot exchange snapshots, clocks, commands, pairing credentials or inspection locks.
3. Add hosted authentication and event-level authorization for HTTP and WebSockets. Local assumptions include trusted loopback controls, a process-wide LAN code, HTTP origin matching, plain `ws://`, root-relative URLs and tab storage keys shared across events on one origin. Address each for HTTPS/WSS and event-scoped routing. Keep the local launcher off the public internet.
4. Define a versioned results upload with explicit authorization, stable remote identity, validation, retry deduplication and a conflict policy. Show publication success or failure independently of local finalization. Preserve local files and results on network failure.
5. Exercise concurrent events, unauthorized cross-event requests, reconnects, server restarts, upload retries and corrected results. Run the local build, unit tests and Edge suite in the README after changes. The browser suite uses a temporary library and checks both playoff formats, including provisional and finalized HTML downloads and PDF rendering.

## Prompt for a new chat

> Read ORCA_Gen2/README.md and ORCA_Gen2/CLOUD_HANDOFF.md, then inspect the current local server. Begin the cloud milestone for simultaneous hosted tournaments and offline results publication. Preserve offline Windows operation. Identify the decisions that need my input before choosing hosting, authentication or synchronization infrastructure. Keep unrelated local features deferred.
