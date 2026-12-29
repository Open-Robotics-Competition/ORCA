# ORCA Gen2

Offline tournament server for ORC robotics events. This repository is independent of the desktop application.

## Delivery plan

1. Standalone LIFTOFF and OVERLOAD matches with a server clock, isolated scoring, networked control and audience views, reconnect and controller presence.
2. Local event management, one active event, solo mode, manual and generated rosters, scheduling, qualifications, rankings and legacy import/export.
3. Alliance selection, single and double elimination, placements and replay history. Bracket rules decide ties. Display SF1 until a replay is necessary, then SF1-1, SF1-2 and so on.
4. Reproducible test events, simulation of current or remaining matches and full event regression tests. Package for Windows and verify recovery.

Keep game selection and state scoped to the session. Official match activity through unsaved results must exclude standalone tests. Future cloud hosting will support multiple events and offline results upload.
