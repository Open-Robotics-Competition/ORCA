# Local and hosted tournament integration

See the [repository guide](../README.md), [venue workflows](README.md), [shared engine](../ORCA_Shared/README.md) and [cloud walkthrough](../ORCA_Cloud/README.md). All paths in the table are relative to the repository root.

## Code ownership

| Files | Responsibility |
| --- | --- |
| `run_orca_local.py`, `ORCA_Local/event_storage.py` | One local room, LAN pairing, offline storage and folder selection |
| `ORCA_Local/live_sync.py`, `ORCA_Local/venue_transfer.py` | Downloads, retrying live updates and manual publication |
| `ORCA_Shared/orca_shared/` | Shared runtime, clock, games, scheduling, inspections, rankings, brackets, projections and React displays |
| `run_orca_cloud.py`, `ORCA_Cloud/registry/hosting.py`, `ORCA_Cloud/registry/remote.py` | Event preparation, role access, room lifecycle, persistence and restart recovery |
| `ORCA_Cloud/registry/transfer.py`, `ORCA_Cloud/publication.py` | Venue API, validated standings and result revisions |
| `ORCA_Cloud/registry/hosted_suite.py`, `ORCA_Cloud/registry/venue_browser.py` | Hosted isolation, access, recovery, venue integration and full event tests |

## Hosting and publication

An organizer or administrator chooses a hosting mode on the event page. Downloading reserves local hosting. Remote initialization creates the hosted room state and invalidates unused venue codes. The cloud server handles multiple events in a single process. Each event owns its clock, inspection reservations and display credentials. Hosted browser paths use `/<event-id>/<role>/` and WebSockets use `/ws/<event-id>/<role>/`.

Local tournaments continue offline. The venue sends saved changes when connected. Hosted rooms commit their own updates. Both use `orca_shared.projection.submission`. Offline publication and changed result revisions require administrator review. The prior approved revision stays public during review.

## Contracts to preserve

- **Local clients.** HTTP pages `/control`, `/info` and `/inspection` connect to `/ws/control`, `/ws/info` and `/ws/inspection`. Each info tab chooses Automatic, Field, Pit or Queue independently. Inspectors receive a reduced snapshot. A disconnected inspector releases the active reservation. The saved incomplete checklist persists.
- **Commands.** The room coalesces snapshot updates per connection. Controls send increasing sequence numbers. Live match commands use a run ID and revision, with special handling for concurrent adjustments. These values do not identify a durable event version or deduplicate uploads across reconnects.
- **Persistence.** One process owns a local SQLite library with `events` (UID, JSON body, update time), `archived` and one `current` slot. Only one event is active. A restart restores an interrupted official match in review. Standalone practice is in memory. Local folder selection and local filesystem operations belong only on the desktop server.
- **Identity.** Local `uid` is generated on creation and regenerated on import. Optional `eventId` is organizer-entered metadata. Neither establishes remote ownership. Qualification assignments reference one-based robot positions. Playoff rows reference one-based alliance seeds. Preserve array order, surrogate flags, individual robot IDs, game, test designation, and replay history.
- **Results.** Posting reveals provisional scores to displays. Saving commits the match. Finalization locks placements and reopening permits corrections. The HTML report uses the controller snapshot, including derived ratings, and labels provisional, finalized and test results. It contains no sync state. Version 1 JSON from `events.backup` excludes draft assignments, metrics and active match state. `events.restore` validates and creates a local copy. Use the validated domain data for publication. Avoid exposing private event fields or inspection details in a public result.
