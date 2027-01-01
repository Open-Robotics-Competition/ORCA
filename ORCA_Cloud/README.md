# ORCA Cloud

The Django site supports email accounts, public team and event directories, team permissions, registration, venue downloads, live standings, result publication and review. The site can also run several tournaments directly. It imports the tournament library and serves the same compiled Control, Inspector and Info application as the Windows venue server. The [repository setup](../README.md) installs the dependencies for all three folders. The venue server remains independent.

## Milestone 5 · Remote tournaments

For the first run, use the Python environment and development administrator setup in the Milestone 3 walkthrough. Build the shared browser application once from ORCA_Shared with `npm ci` and `npm run build`. Repeat the build after editing the shared UI. For an existing dev installation, stop the previous website and run these commands from ORCA_Cloud.

```powershell
$py = "..\.venv\Scripts\python.exe"
& $py ..\run_orca_cloud.py --migrate --dev
& $py ..\run_orca_cloud.py --dev
```

1. Open http://127.0.0.1:8101/ and sign in as the dev administrator. Select **Create test event**, then **Start event** and **Initialize remote event**. No venue process is needed. Official events require approval, closed registration and at least four confirmed robots. Only the organizer or a platform administrator can initialize or resume a tournament.
2. Choose **Open Control** and enter the displayed passcode or scan its QR code. Open **Display access** in Control to share separate Inspector and Info logins. Paths are `/<public-event-id>/control/`, `/<public-event-id>/inspection/` and `/<public-event-id>/info/`. Codes ignore case and hyphens. A browser can sign in to several events and roles independently. Keep login codes and QR images private. Spectators use the public live standings page.
3. Try opening a second Control and inspecting robots on separate displays. In dev, mark all robots passed, generate and finalize a schedule, and simulate remaining matches. Select alliances, finalize, start the bracket, simulate and finalize the event. The platform publishes the results and ends role access. Reopening rotates credentials and keeps the published revision visible pending administrator review of changed results.
4. Create two more events before finishing the first to exercise three independent tournaments. For a restart test, start a scheduled match and interrupt the site. Leave the displays open. Restart on the same database and port. Timers count down through the interruption. After a server restart Control waits for zero before allowing review or replay. An ordinary display reconnect follows the running server. Unsent scores cannot be recovered.
5. To run locally instead, choose **Start event** and **Connect local server**. Downloading reserves local hosting. Remote initialization invalidates unused venue codes. Switching between hosting modes during competition is unsupported.

Run one ASGI process per database. Each event has a separate room, timer, revision checks and SQLite snapshot. The site restores rooms on connection. Shared code lives in `ORCA_Shared/orca_shared`, including the WebSocket protocol, game rules, scheduling, inspection, publication bundle and React UI. The cloud-specific adapters are `registry/hosting.py` and `registry/remote.py`. The public spectator pages keep their own refresh rate and never require display credentials.

For trusted LAN testing, run `& $py ..\run_orca_cloud.py --dev --lan` from ORCA_Cloud. The launcher listens on all IPv4 interfaces and adds the detected IPs to the HTTP and WebSocket allowlist for this process. If multiple addresses appear, choose the one on the same Wi-Fi or Ethernet network as your devices. Open that URL on the organizer PC too so the QR codes point to the LAN address. If Windows Firewall prompts, allow access only on private networks.

Use `--port` to change the port. For a single specific interface, use `--host` instead of `--lan` and include that IP in `ORCA_HOSTS`. HTTP sends passcodes in clear text. Use test data only. These development settings have debug enabled. Keep the server off the public internet. Internet deployment still needs production settings, HTTPS/WSS, backups and capacity testing on the target hardware.

## Milestone 4 · Local competition with live updates

Use the startup commands and steps 1–3 in the download walkthrough below. For an existing development database run the migration and skip creating another administrator. On a fresh checkout build the browser assets once with `npm ci` and `npm run build` inside ORCA_Shared. No Windows packaging is required.

1. Download a **new** approved event. Finish reviewing the roster first. Downloading automatically connects live sync using that event's code. The first accepted snapshot closes registration and binds the event to this venue copy.
2. Wait for **Live · Synced**, then open the public event page in a separate spectator tab and choose **Live standings**. No spectator login is required. The page refreshes every 30 seconds. **Refresh now** updates it immediately.
3. In a test event, mark all robots passed. Generate and finalize the schedule. Verify Schedule appears. Save a qualification result or simulate the remaining matches to unlock Rankings. Begin alliance selection, accept partners and finalize alliances. The Bracket tab stays disabled until Control selects **Start bracket**. Only committed changes are visible. Unsaved scores, draft assignments and inspection checklists stay local.
4. Test recovery by stopping only the dev website. Save another result. Control shows **Sync behind** and continues to run the match clock and save locally. Start the platform again on the same database and port. Wait for automatic retry (2–60 seconds) or choose **Sync now**. Refresh the spectator page if the website was unavailable during its reload. If a code has expired or been replaced, generate another for the same event and choose **Reconnect**.
5. Simulate eliminations and finalize. Keep the event open until **Results · published** appears. The live URL now leads to the permanent revision with Results enabled. Later corrections use manual publication and require administrator approval.

**Disconnect** stops future sends. A request already sent may finish. Spectators retain the last saved snapshot and see a delay warning after 90 seconds without contact. On Windows the code is encrypted for the current Windows user in the venue library, separate from portable event exports. Reopening the original event resumes sync until expiry unless you disconnected. Disconnecting preserves the code for manual upload. Other operating systems keep codes in memory only. The latest saved state supersedes missed intermediate changes. Event identity and sequence numbers persist locally. No network is required to run matches.

For a three-venue test, repeat with three distinct platform events, three local server ports (8001–8003) and three distinct `--database` paths. Never run multiple servers on the same venue library. The automated transfer suite exercises concurrent updates, stale requests, different games, outages, and lost acknowledgements.

## Milestone 3 walkthrough

Use PowerShell in ORCA_Cloud. Normal mode uses registry.sqlite3 on port 8100. Dev mode uses dev.sqlite3 with separate login cookies. Keep both on loopback. Use a separate venue database so demo events stay out of the venue library.

```powershell
$py = "..\.venv\Scripts\python.exe"
& $py ..\run_orca_cloud.py --migrate --dev
& $py ..\run_orca_cloud.py --createsuperuser --dev
& $py ..\run_orca_cloud.py --dev
```

Dev migration seeds 16 teams under an inactive account using the venue test generator. Each team has one to three robots. New test events reuse these IDs. Existing events retain their original rosters. Create the dev administrator once. Subsequent launches need only `..\run_orca_cloud.py --dev` with the same interpreter. The yellow DEV MODE banner identifies this database. Omitting --dev selects the normal registry.

In a second PowerShell window in ORCA_Cloud, launch the venue server from the repository.

```powershell
..\.venv\Scripts\python.exe ..\run_orca_local.py --no-lan --port 8001 --platform http://127.0.0.1:8101 --database .\venue-dev.sqlite3
```

1. Sign in to [My teams/events](http://127.0.0.1:8101/my-teams-events/) as the dev administrator. Choose a game and **Create test event**. Each click creates a new approved test tournament with all robots from the 16 simulated teams.
2. On the event page, select **Start event** and **Connect local server** and generate a code like **1A7N-BHY6-154C**. Entry ignores case and accepts omitted hyphens. Migration 0004 invalidates all account-wide codes. Keep the code private. The organizer or a platform administrator can replace or revoke the code for this event without affecting other events. A code lasts 24 hours and the first download starts a fresh 24-hour window. An accepted upload retires the code, even for submissions pending review. Only an identical upload may recover a lost receipt. Generate a new code for status checks or corrections.
3. On the same PC open [Control](http://127.0.0.1:8001/control). Choose **Download event**, select **Dev** (8101) when offered, paste the code, then **FIND EVENT** and **Download**. A new local event opens with the accepted robots. For this manual walkthrough, wait for **Live · Synced**, open that menu and choose **Disconnect**. You can now stop the platform during competition.
4. Mark all as passed, generate and finalize a standard schedule, simulate remaining matches, begin alliance selection and accept eight partners. Finalize alliances, start the bracket, simulate remaining matches and finalize the event.
5. With the platform online, choose **Publish results**, verify the prefilled code, choose **Submit results** and confirm. Open **View on platform** and **View results**. Test scores appear only on the dev site and are excluded from official team histories.
6. Reopen locally, edit the last final, save and finalize again. Generate a new event code and submit the change. Review it under **Approvals** on the platform. Compare it with the current revision before approving or rejecting. Use a fresh code and **Check status** in Control for the latest decision.

### Public event IDs

The platform assigns IDs such as `ORC-OVERLOAD-12-31-2026-2` when an event is created or first uploaded. The season is the game name. The final number starts at 1 for each competition date and counts all games in that database, including pending events. Dev and normal databases have separate counters. Search by ID or share `/events/ORC-OVERLOAD-12-31-2026-2/`.

Changing the game updates the season prefix. Rescheduling allocates the next number for the new date. Previous public links continue to resolve, subject to the same visibility rules. UUIDs remain the identifiers for transfers and existing integrations. Migration 0005 assigns IDs to existing SQLite events in row insertion order.

### Results display

Published revisions open on Schedule. Rankings, Alliance Selection, Bracket and Results show the complete lists in the venue Info display style without automatic scrolling. Bracket includes elimination scores and replay history. Live boards share these views and reveal tabs as the event progresses.

After changing the shared venue UI, run `node build-display.mjs` from ORCA_Cloud with the ORCA_Shared npm dependencies installed. Ship the generated files in registry/static with the website.

### Official events

Use the normal registry, an organizer login and the default venue platform address http://127.0.0.1:8100. Only loopback HTTP or a configured HTTPS origin is accepted. Download after registration closes. A code lists only its own approved, unpublished event. Check accepted robot IDs before downloading. The venue starts inspections from scratch. The platform checks roster identity, date, game and test status before publishing. Publication closes further registrations. The first linked venue copy to submit owns subsequent corrections.

For a fully offline competition, create a regular local event and after finalization choose **Publish results → Get venue code** in Control. Sign in as the organizer and generate a code for that local tournament ID. Once uploaded, manage codes from the new platform event page. An administrator must approve the event and its initial results together. The organizer-entered Event ID does not bind an upload to an online account. Review the roster carefully. Offline results link to existing profiles by exact robot ID at first upload. Unknown robots remain in the result without a profile link.

The platform replays v1 validation and recomputes rankings, scores, OPR and brackets. It receives event metadata, names, inspection eligibility, saved assignments, alliance decisions and scores. Checklist details and venue codes are excluded from results. Only finalized competitions with complete score breakdowns are supported. A receipt is separate from local finalization. If the connection fails, retry unchanged from the same venue copy. The latest identical submission returns its existing receipt. Pending changes cannot be overwritten. Approved revisions remain visible until replaced. Preserve the original venue SQLite library for corrections. Importing a JSON export intentionally creates a separate event without publication authority.

## Run the website locally on Windows

Complete the [repository setup](../README.md), then open PowerShell in `ORCA_Cloud`.

```powershell
$py = "..\.venv\Scripts\python.exe"
```

Initialize the database and create your own administrator account. Use a separate email for ordinary sign-up.

```powershell
& $py ..\run_orca_cloud.py --migrate
& $py ..\run_orca_cloud.py --createsuperuser
```

Start the site from this folder with the chosen interpreter. Set `$py` again in each new PowerShell window.

```powershell
& $py ..\run_orca_cloud.py
```

Open [Events](http://127.0.0.1:8100/). Ctrl+C stops the server. Data persists in ORCA_Cloud/registry.sqlite3. Sessions expire on process restart with the temporary development secret. Use this development configuration on loopback only. Debug output is enabled. Do not expose it through a tunnel or port forwarding.

### Windows build

From the repository root, run `.\build_orca_cloud.ps1` after [first setup](../README.md#first-setup). It compiles the shared displays and public spectator bundle and packages the Django application, migrations, static assets and templates. Distribute the whole `release\ORCA_Cloud` directory. The build excludes local account and tournament databases.

For an initial simulation, run the following from the repository root.

```powershell
$cloud = ".\release\ORCA_Cloud\ORCA_Cloud.exe"
& $cloud --dev --migrate
& $cloud --dev --createsuperuser
& $cloud --dev
```

Omit `--dev` on all three commands for normal mode. On subsequent launches use only the final command, running migrations first when upgrading. The Windows executable uses `%LOCALAPPDATA%\ORCA_Cloud`. The Python launcher uses `ORCA_Cloud` inside the checkout. Both accept `--data-dir` to choose a database folder. Use the same directory and mode for setup and launch. Run only one server per database.

The launcher binds to loopback by default. Use `--port` to change the port or `--host` to choose a bind address. Keep the development configuration private. Use `manage.py` from source for advanced Django maintenance.

### Walkthrough

1. Use **Sign up** to create an ordinary account. Open **My teams/events**, create a team and add robots with digits 0–9. The team prefix is permanent. Team and robot names are public.
2. To test delegation, create a second ordinary account in another browser profile. On the owner's team page, enter that email under **Team access**. Choose full access or a subset. Saving replaces prior grants. Managers of selected robots can rename and register them. Team-wide managers can also rename the team, add robots and remove unregistered robots.
3. Choose **Create event**. Set the date and check the registration window in UTC. Default opening is the current minute. Turn off automatic acceptance to exercise organizer review. Submit and check **My teams/events**. The event stays private.
4. In a separate browser or private window, log in with your superuser email. Under **Approvals**, open the submission and approve it or request changes. The organizer can edit and resubmit before approval. Approved event details are locked in this version.
5. Open the approved event as a team member. Choose a robot and select **Register robot**. The organizer can accept or decline requests on the same page. Test capacity with a per-team limit of one and a second robot. Withdraw while registration is open to free a place. The organizer explicitly promotes waitlisted entries.
6. Sign out to verify the public calendar, confirmed entries and team directory. No email verification or password recovery service is configured.

## Development

Use Python 3.12 and the dependencies in the repository root environment. The registry imports the shared library. The integration tests also launch ORCA_Local from source.

From ORCA_Cloud in PowerShell run

```powershell
..\.venv\Scripts\python.exe -B manage.py test registry.checks_suite registry.web_suite registry.transfer_suite test_cloud
..\.venv\Scripts\python.exe -B manage.py test registry.browser_suite registry.venue_browser registry.hosted_suite
```

To preview an official event, finalize it locally, use **Export event**, then run the following with the path to the private JSON file.

```powershell
..\.venv\Scripts\python.exe -B publication.py "C:\path\to\event.json"
```

The preview prints to the terminal. Keep the backup private. No data is sent, no receipt is written by this command and local finalization is unaffected. An HTML report cannot restore the competition rules or match history.

The hosted suite uses an isolated database. It covers role and event access, concurrent match starts with 24 in-process ASGI clients across three tournaments, interrupted match recovery and a full browser simulation. The synthetic timing, traced Python allocations and snapshot byte counts are development diagnostics. They exclude browser memory, transport overhead and external traffic.

`rooms.Host` and `publication.Staging` are test fixtures only. The registry stores published results as revisions.

## Platform registry

Run the combined tests above before changing the schema. Use the same Python command with -B manage.py migrate to create the private development registry.sqlite3. The development settings generate a temporary secret on each invocation. Configure persistent deployment secrets and a production database before enabling web sessions.

The registry package contains the initial migration, email/password account model, owner and manager grants, event visibility query and robot registration services. Feed these services an authenticated actor. Public event listings exclude pending events and organizer identity. Each event starts pending, including an offline event with no registration policy. Platform administrators are Django superusers. Only accepted entries consume capacity. Waitlisted entries require explicit organizer promotion. No fees are collected.

The browser suite requires Playwright and Microsoft Edge. Both commands use temporary test data. Set ORCA_TEST_EXE to an absolute packaged executable path to run the venue browser test against the Windows release. The registry uses Revision records for real publication. The Staging class is for prototype tests only. Pending work includes account verification and recovery, ownership transfer and production deployment.

## Deployment and synchronization decisions

- Target a dedicated Windows 11 PC with a 2016 i5, 32 GB RAM, 250 GB available on SSD, a separate 100 GB backup drive and approximately 500 Mbps upload. Validate three simultaneous hosted competitions at eight connected devices each plus website traffic. Capacity is unmeasured. Choose between direct HTTPS and a tunnel after private testing. No DNS or ingress configuration yet.
- One private owner per team, multiple teams per user, globally unique prefixes, full-team or selected robot delegation. Individual robots register within a time window with overall and per-team caps, optional manual acceptance and a waitlist. Payment stays offline.
- Event ID and independent shared Control, Inspector and Info passcodes support concurrent sessions. The organizer gets Control and can share the others from that display. Venue Info remains open locally. Hosted Info requires a passcode.
- Anonymous visitors can view public team details, approved events and published results. Keep accounts and inspection details private. Require admin review for offline event creation and corrected publications. Keep the prior approved result visible during review.
- Offline publication and venue-authoritative live updates are supported. Remote hosting is separate. Push changes at save time, queue during outages and refresh public pages every 30–60 seconds or manually. No continuous public field stream. The Windows venue application must remain fully offline-capable.
