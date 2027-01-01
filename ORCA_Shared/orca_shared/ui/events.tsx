import {
  Selection,
  pool,
  BracketControl,
  Results,
  phase,
  selectionPage,
  bracketPage,
  resultsPage,
} from "./playoffs";
import { useState, type ReactNode } from "react";
import games from "../games/seasons.json";
import { Venue } from "./venue";
import { InspectButton } from "./inspection";
import type { State, Send, Tournament, Robot } from "./session";
import { color, pair } from "./matchRows";

type Props = { s: State; send: Send };
type EventProps = { e: Tournament; send: Send };
const statuses = ["Not started", "In progress", "Incomplete", "Passed"];
const today = () => {
  const d = new Date();
  return new Date(d.getTime() - d.getTimezoneOffset() * 60000)
    .toISOString()
    .slice(0, 10);
};
const fields = (form: HTMLFormElement) =>
  Object.fromEntries(new FormData(form));

function Details({
  e,
  test,
  legacy,
  send,
}: {
  e?: Tournament;
  test?: boolean;
  legacy?: boolean;
  send: Send;
}) {
  const [error, fail] = useState("");
  return (
    <form
      className="sheet inputs"
      onSubmit={async (ev) => {
        ev.preventDefault();
        const data = fields(ev.currentTarget);
        try {
          if (legacy)
            send("import", {
              ...data,
              teamsText: await (data.teamsFile as File).text(),
              scheduleText: await (data.scheduleFile as File).text(),
            });
          else
            send(e ? "details" : "new", {
              ...data,
              game: data.game || e?.game,
              count: Number(data.count),
              test,
            });
        } catch {
          fail("Could not read the selected files.");
        }
      }}
    >
      <label>
        Event name
        <input
          name="name"
          required
          maxLength={100}
          defaultValue={e?.name || (test ? "Test event" : "")}
        />
      </label>
      <label>
        Game
        <select
          name="game"
          disabled={!!e?.schedule.length}
          defaultValue={e?.game ?? games[0]}
        >
          {games.map((game) => (
            <option key={game}>{game}</option>
          ))}
        </select>
      </label>
      <label>
        Event date
        <input
          type="date"
          name="date"
          required
          defaultValue={e?.date || today()}
        />
      </label>
      <label>
        Event ID
        <input
          name="eventId"
          maxLength={100}
          defaultValue={e?.eventId}
          placeholder="Optional remote ID"
        />
      </label>
      <label>
        Location
        <input
          name="location"
          maxLength={150}
          defaultValue={e?.location}
          placeholder="Optional"
        />
      </label>
      {test && (
        <label>
          Number of robots
          <input
            type="number"
            name="count"
            min={4}
            required
            defaultValue={16}
          />
        </label>
      )}
      <label className="full">
        Description
        <textarea
          name="description"
          maxLength={2000}
          defaultValue={e?.description}
          placeholder="Optional"
        />
      </label>
      {legacy && (
        <>
          <label>
            team_list.txt
            <input required type="file" name="teamsFile" />
          </label>
          <label>
            schedule.txt
            <input required type="file" name="scheduleFile" />
          </label>
          <div className="full">
            Choose the original game. Entries without IDs receive local IDs such
            as L0001-1. Only qualifications are imported.
          </div>
        </>
      )}
      {error && <div role="alert">{error}</div>}
      <div className="full">
        <button className="go">
          {e
            ? "Save details"
            : legacy
              ? "Import qualifications"
              : test
                ? "Create test event"
                : "Create event"}
        </button>
      </div>
    </form>
  );
}

function Library({ s, send, practice }: Props & { practice: ReactNode }) {
  const [page, go] = useState("Home");
  const visible = s.saved.filter((item) => page !== "Home" || !item.archived);
  const [error, fail] = useState("");
  return (
    <div className="library">
      {page !== "Home" && <button onClick={() => go("Home")}>← Home</button>}
      {page === "Standalone test match" ? (
        practice
      ) : (
        <>
          <div className="eyebrow">ORCA / LOCAL SERVER</div>
          <h1>{page === "Home" ? "Tournament manager" : page}</h1>
          {page === "Home" && (
            <div className="launch">
              {[
                "Create event",
                "Create test event",
                "Import event",
                "Standalone test match",
                "Standalone solo match",
                "Manage saved events",
                "Download event",
              ].map((item, i) => (
                <button key={item} disabled={i === 4} onClick={() => go(item)}>
                  <b>{item}</b>
                  <span>
                    {
                      [
                        "Enter a roster and run qualifications",
                        "Generate a sample roster",
                        "Restore a backup or desktop event",
                        "Try either game with four robots",
                        "Coming later",
                        "Open a local event",
                        "Get accepted registrations from ORCA",
                      ][i]
                    }
                  </span>
                </button>
              ))}
            </div>
          )}
          {page === "Download event" && <Venue venue={s.venue} send={send} />}
          {page === "Manage saved events" && s.folder && (
            <div className="sheet strip">
              <div className="folder-path">
                <b>Events folder</b>
                <span>{s.folder.path}</span>
              </div>
              <button onClick={() => send("view_folder")}>View folder</button>
              {!s.folder.fixed && (
                <>
                  <button onClick={() => send("choose_folder")}>
                    Select folder
                  </button>
                  {!s.folder.default && (
                    <button onClick={() => send("default_folder")}>
                      Use default
                    </button>
                  )}
                </>
              )}
            </div>
          )}
          {["Home", "Manage saved events"].includes(page) && (
            <>
              <h2>
                {page === "Home" ? "Resume event" : "Saved on this computer"}
              </h2>
              {!visible.length && <p>No saved events yet.</p>}
              {visible.map((item) => (
                <div key={item.uid} className="saved">
                  <b>{item.name}</b>
                  {item.test && <em>Test</em>}
                  <span>
                    {item.game} · {item.date}
                  </span>
                  {page !== "Home" && (
                    <button
                      className="stop"
                      onClick={() => {
                        if (
                          confirm(
                            `Permanently delete “${item.name}” (${item.game} · ${item.date}) and all its results? This cannot be undone.`,
                          )
                        )
                          send("delete", { uid: item.uid, confirmed: true });
                      }}
                    >
                      Delete
                    </button>
                  )}
                  {page !== "Home" && (
                    <button
                      onClick={() =>
                        send("archive", {
                          uid: item.uid,
                          archived: !item.archived,
                        })
                      }
                    >
                      {item.archived ? "Restore" : "Archive"}
                    </button>
                  )}
                  {!item.archived && (
                    <button onClick={() => send("open", { uid: item.uid })}>
                      Resume
                    </button>
                  )}
                </div>
              ))}
            </>
          )}
          {page.startsWith("Create") && (
            <Details test={page === "Create test event"} send={send} />
          )}
          {page === "Import event" && (
            <>
              <label className="sheet">
                ORCA event backup
                <input
                  type="file"
                  accept=".json"
                  onChange={async (ev) => {
                    const file = ev.target.files?.[0];
                    if (file)
                      try {
                        send("import", {
                          bundle: JSON.parse(await file.text()),
                        });
                      } catch {
                        fail("Invalid JSON backup.");
                      }
                  }}
                />
              </label>
              {error && <div role="alert">{error}</div>}
              <h2>Desktop event</h2>
              <Details legacy send={send} />
            </>
          )}
        </>
      )}
    </div>
  );
}

function Roster({
  e,
  s,
  send,
  next,
}: EventProps & { s: State; next: () => void }) {
  const [showInfo, setInfo] = useState(false);
  const invite = s.invitation;
  const [edit, setEdit] = useState(-1);
  const [search, find] = useState("");
  const [bulk, toggle] = useState(false);
  const robots = e.robots;
  const locked = !!e.schedule.length;
  const selected = robots[edit];
  const update = (rows: Robot[]) => send("roster", { robots: rows });
  const passed = robots.filter((r) => r.status === "Passed").length;
  return (
    <>
      <div className="strip">
        <b>{robots.length} robots</b>
        <span>{passed} passed inspection</span>
        <progress value={passed} max={robots.length || 1} />
        <button className="go" disabled={!locked && passed < 4} onClick={next}>
          {locked ? "Match schedule →" : "Generate schedule →"}
        </button>
      </div>
      {!locked && !s.hosted && (
        <div className="sheet">
          <div className="strip">
            <h3>{selected ? "Edit robot" : "Add robots"}</h3>
            <button
              onClick={() => {
                toggle(!bulk);
                setEdit(-1);
              }}
            >
              {bulk ? "Single entry" : "Paste roster"}
            </button>
          </div>
          {bulk ? (
            <form
              key={robots.length}
              onSubmit={(ev) => {
                ev.preventDefault();
                const lines = String(fields(ev.currentTarget).rows)
                  .trim()
                  .split(/\r?\n/);
                const incoming = lines.map((line) => {
                  const [id, team, name] = line.split(
                    line.includes("\t") ? "\t" : ",",
                  );
                  return { id, team, name, status: "Not started" };
                });
                update([...robots, ...incoming]);
              }}
            >
              <label>
                One robot per line · Separate the Team ID, team name and robot
                name with tabs or commas
                <textarea
                  name="rows"
                  required
                  placeholder="SPACE-1, Space Robotics, Voyager"
                />
              </label>
              <button>Add roster</button>
            </form>
          ) : (
            <form
              className="robot-form"
              key={edit + "-" + robots.map((r) => r.id).join()}
              onSubmit={(ev) => {
                ev.preventDefault();
                const data = fields(ev.currentTarget);
                const r = {
                  id: String(data.id).toUpperCase(),
                  team: String(data.team).trim(),
                  name: String(data.name).trim(),
                  status: selected?.status || "Not started",
                  checks: selected?.checks,
                };
                if (
                  robots.some((other, i) => i !== edit && other.id === r.id)
                ) {
                  alert("Team ID already registered.");
                  return;
                }
                const rows = selected
                  ? robots.map((old, i) => (i === edit ? r : old))
                  : [...robots, r];
                if (
                  rows.some(
                    (other) =>
                      other.id.split("-")[0] === r.id.split("-")[0] &&
                      other.team !== r.team,
                  )
                ) {
                  if (
                    !confirm(
                      "Update the team name for all robots with this Team ID prefix?",
                    )
                  )
                    return;
                  for (let i = 0; i < rows.length; i++)
                    if (rows[i].id.split("-")[0] === r.id.split("-")[0])
                      rows[i] = { ...rows[i], team: r.team };
                }
                update(rows);
                setEdit(-1);
              }}
            >
              <label>
                Team ID
                <input
                  name="id"
                  required
                  pattern="[A-Za-z0-9]{1,5}-[0-9]"
                  title="Team ID must contain 1 to 5 letters or digits, a hyphen and one digit, e.g. A-0 or SPACE-1."
                  maxLength={7}
                  placeholder="SPACE-1"
                  defaultValue={selected?.id}
                  onChange={(ev) => {
                    const input = ev.currentTarget;
                    input.value = input.value.toUpperCase();
                    if (!input.value.includes("-") && input.value.length < 5)
                      return;
                    const team = robots.find(
                      (r) => r.id.split("-")[0] === input.value.split("-")[0],
                    );
                    if (team)
                      (
                        input.form!.elements.namedItem(
                          "team",
                        ) as HTMLInputElement
                      ).value = team.team;
                  }}
                />
              </label>
              <label>
                Team name
                <input
                  name="team"
                  required
                  maxLength={30}
                  defaultValue={selected?.team}
                />
              </label>
              <label>
                Robot name
                <input
                  name="name"
                  required
                  maxLength={15}
                  defaultValue={selected?.name}
                />
              </label>
              <button>{selected ? "Save robot" : "Add robot"}</button>
              {selected && (
                <button type="button" onClick={() => setEdit(-1)}>
                  Cancel
                </button>
              )}
            </form>
          )}
        </div>
      )}
      <div className="strip">
        <h2>Inspection</h2>
        {invite && (
          <>
            <button onClick={() => setInfo(!showInfo)} aria-expanded={showInfo}>
              {showInfo ? "Hide" : "Show"} inspection info
            </button>
            <button disabled={!robots.length} onClick={() => send("pass_all")}>
              Mark all as passed
            </button>
          </>
        )}
        <input
          type="search"
          placeholder="Find a robot or team"
          value={search}
          onChange={(ev) => find(ev.target.value)}
        />
      </div>
      {invite && showInfo && (
        <div className="sheet">
          <div className="invite">
            <img src={invite.qr} alt="Scan to join inspection" />
            <div>
              <h3>Inspection pairing code</h3>
              <strong>{invite.code}</strong>
              <a href={invite.url} target="_blank" rel="noopener">
                {invite.url} ↗
              </a>
              <p>
                {s.hosted ? "Scan to sign in to this event as an inspector." : /^http:\/\/(localhost|127\.0\.0\.1)[:/]/.test(invite.url)
                  ? "Local access only. Start the server with --lan to connect phones."
                  : "Scan the QR code on a device connected to the event network."}
              </p>
            </div>
          </div>
        </div>
      )}
      <div className="scroll">
        <table>
          <thead>
            <tr>
              <th>#</th>
              <th>Team ID</th>
              <th>Team</th>
              <th>Robot</th>
              <th>Inspection</th>
              {!locked && !s.hosted && <th />}
            </tr>
          </thead>
          <tbody>
            {robots.map(
              (r, i) =>
                [r.id, r.team, r.name, r.status]
                  .join(" ")
                  .toLowerCase()
                  .includes(search.toLowerCase()) && (
                  <tr key={r.id}>
                    <td>{i + 1}</td>
                    <td>
                      <b>{r.id}</b>
                    </td>
                    <td>{r.team}</td>
                    <td>{r.name}</td>
                    <td>
                      <div className="inspection-actions">
                        <select
                          disabled={!!e.playoff}
                          aria-label={"Inspection " + r.id}
                          className={
                            s.inProgress?.includes(r.id)
                              ? "In progress"
                              : r.status
                          }
                          value={
                            s.inProgress?.includes(r.id)
                              ? "In progress"
                              : r.status
                          }
                          onChange={(ev) =>
                            send("inspect", {
                              id: r.id,
                              status: ev.target.value,
                            })
                          }
                        >
                          {statuses.map((x) => (
                            <option disabled={x === "In progress"} key={x}>
                              {x}
                            </option>
                          ))}
                        </select>
                        {invite && <InspectButton {...{ s, send }} robot={r} />}
                      </div>
                    </td>
                    {!locked && !s.hosted && (
                      <td>
                        <button
                          onClick={() => {
                            toggle(false);
                            setEdit(i);
                          }}
                        >
                          Edit
                        </button>{" "}
                        <button
                          aria-label={"Remove " + r.id}
                          onClick={() => {
                            if (confirm("Remove " + r.id + "?")) {
                              update(robots.filter((x) => x.id !== r.id));
                              setEdit(-1);
                            }
                          }}
                        >
                          ×
                        </button>
                      </td>
                    )}
                  </tr>
                ),
            )}
          </tbody>
        </table>
      </div>
      {!locked && (
        <p>
          Only robots that pass inspection will be scheduled. At least four must
          pass.
        </p>
      )}
    </>
  );
}

function Generate({ e, send }: EventProps) {
  const m = e.metrics;
  return (
    <>
      <p>
        {e.robots.filter((r) => r.status === "Passed").length} of{" "}
        {e.robots.length} robots passed inspection and will be scheduled · Match
        assignments stay hidden until finalization. The info display continues
        to show the roster.
      </p>
      <form
        className="sheet robot-form"
        key={JSON.stringify(m)}
        onSubmit={(ev) => {
          ev.preventDefault();
          const d = fields(ev.currentTarget);
          send("generate", {
            mode: d.mode,
            batches: Number(d.batches),
            iterations: Number(d.iterations),
          });
        }}
      >
        <label>
          Format
          <select name="mode" defaultValue={m?.mode}>
            <option>Standard</option>
            <option>Round-robin</option>
          </select>
        </label>
        <label>
          Batches
          <input
            type="number"
            name="batches"
            min="1"
            defaultValue={m?.batches || 1}
            required
          />
        </label>
        <label>
          Iterations
          <input
            type="number"
            name="iterations"
            min="1"
            defaultValue={m?.iterations || 1}
            required
          />
        </label>
        <button>{m ? "Regenerate" : "Generate"}</button>
      </form>
      <p>
        Standard gives each robot one counted match per batch. Round-robin pairs
        each robot with every other robot per batch. More iterations compare
        more schedules.
      </p>
      {m && (
        <div className="sheet">
          <h2>
            {m.mode} · {m.batches} {m.batches === 1 ? "batch" : "batches"} ·{" "}
            {m.iterations} {m.iterations === 1 ? "iteration" : "iterations"}
          </h2>
          <div className="metrics">
            {Object.entries({
              Matches: m.total_matches,
              "Counted per robot":
                m.minimum === m.maximum
                  ? m.minimum
                  : m.minimum + "–" + m.maximum,
              "Back-to-back": m.back_to_back_cases,
              "Repeat partners": m.repeat_partner_cases,
              "Repeat opponents": m.repeat_opponent_cases,
            }).map(([k, v]) => (
              <div key={k}>
                {k}
                <b>{v}</b>
              </div>
            ))}
          </div>
          <button className="go" onClick={() => send("finalize")}>
            Finalize schedule
          </button>
        </div>
      )}
    </>
  );
}

function downloadSchedule(e: Tournament) {
  const link = document.createElement("a");
  const lines = e.schedule.map((m, i) =>
    [
      "Q" + (i + 1),
      ...[...m.red, ...m.blue].map(
        (n) => (m.surrogates.includes(n) ? "*" : "") + e.robots[n - 1].id,
      ),
      m.result?.red,
      m.result?.blue,
    ].join(","),
  );
  link.href = URL.createObjectURL(
    new Blob(
      [
        ["Match,Red 1,Red 2,Blue 1,Blue 2,Red score,Blue score", ...lines].join(
          "\r\n",
        ),
      ],
      { type: "text/csv" },
    ),
  );
  link.download = "schedule.csv";
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 1000);
}

function Schedule({ e, send }: EventProps) {
  const left = e.schedule.filter((m) => !m.result).length;
  return (
    <>
      <div className="strip">
        <b>{left ? left + " remaining" : "Qualifications complete"}</b>
        <span>* Surrogate</span>
        {!left &&
          !e.playoff &&
          (pool(e).length >= 3 ? (
            <button className="go" onClick={() => send("select_alliances")}>
              Begin Alliance Selection
            </button>
          ) : (
            <span>
              Three eligible robots are required. Check inspection on the
              roster.
            </span>
          ))}
        <button onClick={() => downloadSchedule(e)}>Export CSV</button>
        <button onClick={() => send("desktop")}>Desktop ZIP</button>
        {e.test && left > 0 && (
          <button
            onClick={() => {
              if (confirm("Score all " + left + " remaining matches?"))
                send("remaining");
            }}
          >
            Simulate remaining matches
          </button>
        )}
      </div>
      <div className="scroll">
        <table>
          <thead>
            <tr>
              <th>Match</th>
              <th>Red alliance</th>
              <th>Blue alliance</th>
              <th>Score</th>
              <th />
              <th />
            </tr>
          </thead>
          <tbody>
            {e.schedule.map((m, i) => (
              <tr key={i} className={color(m)}>
                <td>Q{i + 1}</td>
                <td>{pair(e, m, "red")}</td>
                <td>{pair(e, m, "blue")}</td>
                <td>{m.result ? m.result.red + "–" + m.result.blue : "—"}</td>
                <td>
                  <button
                    disabled={!!e.playoff}
                    onClick={() => {
                      if (
                        !m.result ||
                        confirm(
                          "Replay Q" +
                            (i + 1) +
                            "? Saving will replace the earlier result.",
                        )
                      )
                        send("run", { number: i + 1 });
                    }}
                  >
                    Run
                  </button>
                </td>
                <td>
                  <button
                    disabled={!!e.playoff || !m.result?.editable}
                    onClick={() => send("correct", { number: i + 1 })}
                  >
                    Edit
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}

function Rankings({ e }: { e: Tournament }) {
  return (
    <div className="scroll">
      <table>
        <thead>
          <tr>
            {[
              "Rank",
              "Robot",
              "Team",
              "Played",
              "W-L-T",
              "RP / match",
              "Total score",
            ].map((x) => (
              <th key={x}>{x}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {e.rankings.map((r) => {
            const robot = e.robots[r.number - 1];
            return (
              <tr key={r.number}>
                <td>{r.rank}</td>
                <td>{robot.id}</td>
                <td>{robot.team}</td>
                <td>{r.matches_played}</td>
                <td>
                  {r.wins}-{r.losses}-{r.ties}
                </td>
                <td>{r.normalized_rp.toFixed(2)}</td>
                <td>{r.total_score}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

function ScheduleProgress({ generation }: Pick<State, "generation">) {
  const completed = generation?.completed;
  const total = generation?.total;
  return (
    <div className="schedule-progress">
      <div>
        <b>Generating schedule…</b>
        {generation && (
          <span>
            {generation.completed.toLocaleString()} /{" "}
            {generation.total.toLocaleString()} iterations
            {" · "}
            {Math.floor((100 * generation.completed) / generation.total)}%
          </span>
        )}
      </div>
      <progress
        aria-label="Schedule generation"
        value={completed}
        max={total}
      />
    </div>
  );
}

export function Workspace({
  s,
  send,
  practice,
}: Props & { practice: ReactNode }) {
  const e = s.event;
  const [page, go] = useState(
    e?.schedule.length
      ? phase(e.playoff)
      : e?.metrics
        ? "Generate schedule"
        : "Event setup",
  );
  const [pinned, pin] = useState(
    localStorage.getItem("sidebar")
      ? localStorage.getItem("sidebar") === "pin"
      : window.innerWidth > 1000,
  );
  const [open, toggle] = useState(false);
  if (!e) return <Library {...{ s, send, practice }} />;
  const pages = [
    "Event setup",
    ...(e.schedule.length
      ? ["Match schedule", "Rankings"]
      : ["Generate schedule"]),
    ...(e.playoff ? [selectionPage] : []),
    ...(e.playoff?.finalized ? [bracketPage] : []),
    ...(e.playoff?.podium ? [resultsPage] : []),
    "Event details",
    "Standalone test match",
  ];
  const current = pages.includes(page) ? page : "Match schedule";
  const navigate = (name: string) => {
    go(name);
    toggle(false);
  };
  return (
    <div
      className={
        "workspace " + (pinned ? "pinned " : "") + (open ? "expanded" : "")
      }
    >
      <aside>
        <button
          onClick={() => {
            pin(!pinned);
            localStorage.setItem("sidebar", pinned ? "collapse" : "pin");
            toggle(false);
          }}
        >
          {pinned ? "Collapse sidebar" : "Pin sidebar"}
        </button>
        {pages.map((x) => (
          <button
            key={x}
            className={current === x ? "chosen" : ""}
            disabled={
              x === "Generate schedule" &&
              e.robots.filter((r) => r.status === "Passed").length < 4
            }
            onClick={() => navigate(x)}
          >
            {x}
          </button>
        ))}
        <button onClick={() => send("export")}>Export event</button>
        {s.hosted ? <a href={"/events/"+e.eventId+"/"}>Event page</a> :
          <button onClick={() => send("close")}>Close event</button>}
      </aside>
      <main>
        <div className="strip">
          <button className="menu" onClick={() => toggle(!open)}>
            ☰ Menu
          </button>
          <div className="eyebrow">
            {e.game} / {e.name} {e.test && " · TEST"}
          </div>
          <span>{e.date}</span>
        </div>
        {current !== "Standalone test match" && <h1>{current}</h1>}
        {s.busy && <ScheduleProgress generation={s.generation} />}
        <fieldset disabled={s.busy}>
          {current === selectionPage && <Selection e={e} send={send} />}
          {current === bracketPage && <BracketControl e={e} send={send} />}
          {current === resultsPage && <Results e={e} send={send} venue={s.venue} />}
          {current === "Event setup" && (
            <Roster
              s={s}
              e={e}
              send={send}
              next={() =>
                navigate(
                  e.schedule.length ? "Match schedule" : "Generate schedule",
                )
              }
            />
          )}
          {current === "Event details" && (
            <fieldset disabled={!!e.playoff || !!s.hosted}>
              <Details e={e} send={send} />
            </fieldset>
          )}
          {current === "Generate schedule" && <Generate e={e} send={send} />}
          {current === "Match schedule" && <Schedule e={e} send={send} />}
          {current === "Rankings" && <Rankings e={e} />}
          {current === "Standalone test match" && practice}
        </fieldset>
      </main>
    </div>
  );
}
