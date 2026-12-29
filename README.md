# ORCA Gen2

Offline tournament server for ORC robotics events. This repository is independent of the desktop application.

## Delivery plan

1. Standalone LIFTOFF and OVERLOAD matches with a server clock, isolated scoring, networked control and audience views, reconnect and controller presence.
2. Local event management, one active event, solo mode, manual and generated rosters, scheduling, qualifications, rankings and legacy import/export.
3. Alliance selection, single and double elimination, placements and replay history. Bracket rules decide ties. Display SF1 until a replay is necessary, then SF1-1, SF1-2 and so on.
4. Reproducible test events, simulation of current or remaining matches and full event regression tests. Package for Windows and verify recovery.

Keep game selection and state scoped to the session. Official match activity through unsaved results must exclude standalone tests. Future cloud hosting will support multiple events and offline results upload.

## Run the first milestone

The development workspace already has a virtual environment and compiled client. From ORCA_Gen2 in PowerShell run

```powershell
.\.venv\Scripts\python.exe run_tournament_manager.py
```

Open [control](http://localhost:8000/control) and [field](http://localhost:8000/field) in separate tabs. Use Ctrl+C in the terminal to stop. Append `--port 8080` to change the port.

For devices on a trusted private network run

```powershell
.\.venv\Scripts\python.exe run_tournament_manager.py --lan
```

Use the network URL printed by the launcher with /field or /control. Remote control tabs require the code printed at startup. Multiple controls can score concurrently. If Windows asks about firewall access, restrict it to the intended private network. This development server uses plain HTTP and a single process. Keep it off public networks.

1. Choose LIFTOFF or OVERLOAD. Open as many field and control tabs as needed.
2. Select Sound off on one device to enable cues. Move the pointer to the top of the field display for the view selector on the left and sound/fullscreen on the right.
3. Start the countdown, score with the buttons or type counts and press Enter. Flip changes just the local control layout.
4. Wait two minutes or choose End match. Simulate current match replaces scores and jumps to review. Scores are hidden from the field during review.
5. Post results, edit if needed, then Finish test to discard the temporary match. Reset clears the scores and returns to preview.

The practice session survives browser refreshes and closed tabs. It is held in memory and ends on server shutdown. No official events, solo sessions, database or tournament history yet.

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

The browser test uses installed Microsoft Edge in headless mode and launches a temporary local server on a free port. Screenshots are written to test-results. Rebuild after frontend changes. This workspace also has a private npm installation accessible via `node .venv/package/bin/npm-cli.js run build`.

Game calculations and the bundled graphics, font and sound cues were copied from the sibling field_display project. No runtime connection to it is needed.
