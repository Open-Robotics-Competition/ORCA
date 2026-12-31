# ORCA Gen2

Offline tournament server for ORC robotics events. This repository is independent of the desktop application.

List supported games in `games/seasons.json` with the current season first. The first entry sets the default game and appears first in standalone match selection. After changing the list, rebuild the UI and restart the server. Saved events retain their selected game.

On the field display and automatic info displays, Post results plays the outcome GIF once before showing the score breakdown. The **Animation** toggle beside **Info display** controls playback for all displays and defaults to on when the server starts. Turning it off skips straight to the breakdown, including during playback.

OVERLOAD and LIFTOFF share the 7.2-second Overload animations. To add a game's own set, put the GIFs in `public` and map the game to its red, blue and tie filenames and durations in milliseconds in `ui/resultAnimation.ts`.

## Project status

The local event server is operational. **Cloud functionality is the next priority.** Start a new implementation chat with [Cloud handoff](CLOUD_HANDOFF.md) for the architecture, data contracts, remaining decisions and test plan. Keep the Windows server usable without internet access.

### Implemented locally

1. Standalone LIFTOFF and OVERLOAD matches with a server clock, isolated scoring, networked control and audience views, reconnect and controller presence.
2. Local event management, one active event, inspection tracking, manual and generated rosters, scheduling, qualifications, rankings and legacy import/export.
3. Alliance selection, single and double elimination, placements and replay history. Bracket rules decide ties. Display SF1 until a replay is necessary, then SF1-1, SF1-2 and so on.
4. Randomized test events, simulation of individual and remaining matches, tournament reports, full event regression tests, Windows packaging and restart recovery.

Game selection and state belong to the session. Official match activity through unsaved results excludes standalone tests. Cloud hosting, multiple concurrent events on one server and offline results upload are pending.

## Run the local server

The development workspace already has a virtual environment and compiled client. From ORCA_Gen2 in PowerShell run

```powershell
.\.venv\Scripts\python.exe run_tournament_manager.py
```

Open [control](http://localhost:8000/control) and use **Info display** to open a read-only view in a separate tab. Use Ctrl+C in the terminal to stop. Append `--port 8080` to change the port.

For devices on a trusted private network run

```powershell
.\.venv\Scripts\python.exe run_tournament_manager.py --lan
```

Open [Info display](http://localhost:8000/info) on each audience screen. Hover over the upper left to select a view. Each tab remembers its choice of Automatic, Field, Pit or Queue through refreshes. Old bookmarks for the three dedicated displays redirect to the matching view on /info.

| View | Behavior |
| --- | --- |
| Automatic | The original audience display. Automatic follows tournament phases and switches to match coverage. Use the selector to pin a view. |
| Field | Shows the season logo between phases, previews the first match, follows match play, then holds the saved breakdown until the next match or phase. |
| Pit | Follows inspection, schedule and rankings, final qualification standings, alliance selection, bracket and podium without match interruptions. |
| Queue | Shows up to six upcoming matches by team ID with ON FIELD on the right and ON DECK beside it, plus the last four results. Posted scores appear when the animation ends or immediately if animations are off. Follows Pit outside match phases. |

Standalone rankings show average alliance score across counted qualifications. [Offensive Power Rating (OPR)](https://blog.thebluealliance.com/2017/10/05/the-math-behind-opr-an-introduction/) estimates each robot's contribution by fitting pairs to saved alliance scores, including surrogate appearances. Robots that always play together split their estimated contribution equally.

Use the network URLs printed by the launcher. Remote control tabs require the code printed at startup. Multiple controls can score concurrently. If Windows asks about firewall access, restrict it to the intended private network. This development server uses plain HTTP and a single process. Keep it off public networks.

## Robot inspection

Start the server with `--lan` for phones on the event network. Open **Event setup → Show inspection info** on a paired control. Scan the QR code to join or open the server's **/inspection** address and enter the eight-digit inspection pairing code. The local server generates the QR code offline and prefers the physical Wi-Fi address. With local-only networking, [inspection](http://localhost:8000/inspection) works on the server computer. The inspection code is separate from the control code and expires when the inspection phase closes or the server restarts.

Each inspector can open one robot at a time. **In progress** reserves that robot until the inspector submits, goes back or disconnects. **Incomplete** saves the checked items in the event and its JSON backup. **Pass** requires all 12 checks. Going back without submitting restores the previous status. Operators can also inspect from Event setup, override a single status or use **Mark all as passed**. An override closes affected checklists and supersedes unsaved changes.

Generating a schedule closes the inspection window, even before finalization. Invalidating the draft reopens inspection with a new pairing code.

## Qualifications

1. From Home choose **Create event** or **Create test event**. Each event has a local unique key. The optional Event ID is reserved for future remote synchronization. The date defaults to today on the control device.
   Test events generate the requested number of robots. Each team draws a prefix from `test_teams.txt` (50%), a 2–5 digit number (35%), or five random letters and digits (15%). Keep one 3–5 letter uppercase word per line in the file. Each team has a 30% chance of entering two or three robots, subject to the remaining roster space. Each robot gets a distinct digit within its team, so HAWK-7 belongs to Team HAWK and is named HAWK Robot 7.
2. Enter a robot as SPACE-1, a team name of up to 30 characters and a robot name of up to 15. Each Team ID uses one to five uppercase ASCII letters or digits, a hyphen and one digit. Multiple robots can share the team portion and team name. Paste a roster as three tab-separated columns without headers. The roster order breaks ranking ties after normalized RP and total score.
3. New robots, including test robots, start at **Not started**. Status changes appear live in Event setup and the audience team lists. Only robots marked **Passed** enter a newly generated schedule. At least four must pass. Control overrides clear a draft and leave finalized match assignments intact.
4. Generate a standard or round-robin schedule. Only aggregate statistics appear before finalization. Roster edits invalidate the draft. Finalization locks roster assignments and reveals the schedule. The automatic info display stays on the team list until then.
5. Run a qualification, then review scores. **Post results** shows provisional rank changes. **Save result** commits the result and returns to the schedule. Editing a saved result opens review directly. Discard preserves the previous result. Test events support simulation of the current match or all unplayed qualifications.
6. Close the event to return to Home on every control. Resume a saved event or archive it under Manage saved events. Archiving is reversible. Sidebar pinning is saved per browser. Each info tab can independently select available views in the upper left.

## Alliance selection and playoffs

1. Complete all qualifications, then click **Begin Alliance Selection** on **Match schedule**. Robots need a counted qualification and a current inspection pass. Robots from one team compete independently and may partner. Fill up to eight alliances in pairs. If one robot remains and a seed is open, choose **Play solo** for the last seed or **Drop** to remove it. At least two alliances must remain.
2. The top unassigned robot captains the next alliance. **Accept** pairs the selected robot with that captain. **Decline** prevents further invitations but preserves captain eligibility. If every remaining partner has declined, the system pairs the remaining robots in rank order. **Undo** reverses the triggering decision and its automatic placements. **Drop** removes a robot from consideration. Cancel selection to return to qualifications. **Finalize alliances** opens bracket configuration. Choose **Cancel** to return to selection with all picks intact.
3. Compare single and double elimination in the live bracket preview. Choose a one-match final or the extended format. Single elimination offers best of three and, with at least four alliances, an optional third-place match. Otherwise semifinal losers share third place. In double elimination, a reset gives the upper bracket winner a second chance if the lower bracket winner takes F1. Byes advance automatically.
4. **Start bracket** immediately locks qualification results, alliance selections and bracket settings. Run any ready match. A tie creates a replay of that match alone. For example, SF1 becomes SF1-1 and the replay is SF1-2. Expand History to review previous scores. Edit the latest score until a dependent match has been played. Test events can simulate the remaining bracket.
5. Automatic info tabs stay on alliance selection while the organizer previews formats on the control display. **Start bracket** makes the bracket available on info tabs. Automatic tabs then follow the bracket, matches and podium. The view selector can keep an individual tab on any available screen.
6. **Event results** opens when all placements are known. **Finalize event** locks results until **Reopen event**. **Publish results** is reserved for the cloud implementation.

## Tournament report

From **Event results**, choose **Save results** to download a self-contained HTML file on the control device. Open it in a browser without the server running. Use **Print → Save as PDF** for a printable copy. The filename identifies the date, event and result status.

The report includes event details, placements including shared third place, qualification rankings with RP, win–loss–tie records, average score and OPR, seeded alliance rosters, qualification scores with surrogate markers, and played elimination matches including tied attempts and replays. It uses bracket order for eliminations. Unplayed finals and byes have no score rows.

Reports downloaded before finalization or after reopening show **Provisional**. Finalize the event and download again for **Finalized** results. Test events carry a separate label. Previously downloaded files stay unchanged. Saving a report leaves the event open and makes no network upload. Review the event description and team names before sharing. Use **Export event** for a restorable JSON backup.

## Persistence and transfers

Each events folder contains one `events.sqlite3` library. On Windows the default is `%LOCALAPPDATA%\OpenRoboticsCompetition\events`. The previous `data/events.sqlite3` stays untouched. No events are copied.

On the server computer, open **Manage saved events**. **View folder** opens the library folder in your file manager. **Select folder** switches all displays to the selected library and remembers it across restarts. An empty folder starts a new library. **Use default** switches back. **Delete** permanently removes a saved or archived event after confirmation.

Run one server process per database. Use `--database` to pin an alternate file for separate local testing. A server restart reopens the current event. Interrupted official or test-event countdowns and running matches reopen in score review. Reset to replay or review and save the recovered scores.

Use Export event between matches for a versioned JSON copy. Import creates a separate local event. Draft assignments are intentionally omitted. Finalized schedules also support CSV and desktop ZIP downloads. To import a desktop qualification, select the correct game and the two extracted files team_list.txt and schedule.txt. Old records without Team IDs receive provisional IDs such as L0001-1. Results without score breakdowns count toward rankings but cannot be edited directly. Use JSON to preserve event metadata and the test designation. The desktop format does not carry these. Desktop elimination, alliance and solo data are outside this release.

## Standalone practice

1. Choose Standalone test match, then LIFTOFF or OVERLOAD. Open as many info and control tabs as needed.
2. Hover over the top left of the info display to find the view selector. Sound controls are available outside Pit and Queue. Select Sound off to enable match cues in that window. Sound starts off on each page load. Fullscreen is at the top right.
3. Start the countdown, score with the buttons or type counts and press Enter. Flip changes just the local control layout.
4. Wait two minutes or choose End match. Simulate current match replaces scores and jumps to review. Scores are hidden from audience displays during review.
5. Post results, edit if needed, then Finish test to discard the temporary match. Reset clears the scores and returns to preview.

The practice session survives browser refreshes and closed tabs. It is held in memory and ends on server shutdown. Practice never changes event standings. Standalone solo mode is deferred until after the cloud milestone.

## Build the Windows app

After installing the development dependencies below, run `.\build_app.ps1` from ORCA_Gen2. It checks TypeScript, rebuilds the web client and packages the server with PyInstaller. The script looks for Node.js on PATH, then uses the Node runtime bundled with Playwright in the build Python environment. To select a specific executable, pass `-Node "C:\Program Files\nodejs\node.exe"`.

The default output is `..\release\TournamentManager\TournamentManager.exe`. Distribute the entire TournamentManager folder together. Event databases stay outside the release.

Double-click `TournamentManager.exe` on a trusted private event network. The standalone app enables LAN access by default and prints control, info and inspection links for each address. Use the recommended Wi-Fi links on other devices connected to that network. Remote controls require the printed pairing code. Audience displays are read-only and require no code. Run `.\TournamentManager.exe --no-lan` for local-only access or use `--port 8080` to change the port. The target computer does not need Python or Node.js.

The script refuses to overwrite a release. Use `.\build_app.ps1 -OutputDirectory ..\release-next` for another build. Use `-Python` to specify an interpreter other than `.venv\Scripts\python.exe`.

To run the browser tests against the packaged server, use `.\.venv\Scripts\python.exe tests/browser.py ..\release\TournamentManager\TournamentManager.exe` from ORCA_Gen2.

## Fresh checkout and development

Use Python 3.12 and Node.js 24 with npm. Internet is needed for initial dependency installation only.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
npm.cmd ci
npm.cmd run build
.\.venv\Scripts\python.exe -m unittest
.\.venv\Scripts\python.exe tests/browser.py
```

The browser test uses installed Microsoft Edge in headless mode and launches a temporary local server on a free port. Screenshots and sample single- and double-elimination reports in HTML and PDF are written to `test-results/`. Rebuild after frontend changes. This workspace also has a private npm installation accessible via `node .venv/package/bin/npm-cli.js run build`.

Game calculations and the bundled graphics, font and sound cues were copied from the sibling field_display project. No runtime connection to it is needed.
