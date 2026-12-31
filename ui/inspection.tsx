import { useLayoutEffect, useState } from "react";
import games from "../games/seasons.json";
import type { State, Send, Robot } from "./session";
import "./inspection.css";

// Indices are stored in event backups. Keep each rule's ID stable.
const sections: [string, [number, string][]][] = [
  [
    "Size",
    [
      [0, "Starting size"],
      [1, "Maximum expansion"],
    ],
  ],
  [
    "Actuators",
    [
      [2, "All motors on the robot are a legal size"],
      [3, "No more than 4 motors used for drive"],
    ],
  ],
  [
    "Gameplay",
    [
      [
        4,
        "Robot does not include geometry intended to high-center, tip, or otherwise damage or disable opponents",
      ],
      [5, "Robot does not intentionally resemble current-season game elements"],
    ],
  ],
  [
    "Identification",
    [
      [6, "Robot includes red alliance markers"],
      [7, "Robot includes blue alliance markers"],
    ],
  ],
  [
    "Safety",
    [
      [8, "Robot battery is well protected"],
      [9, "Robot power switch is accessible"],
      [10, "Robot failsafes correctly"],
      [
        11,
        "Robot does not possess any other attributes which may pose a danger to humans or other robots",
      ],
    ],
  ],
];
const all = sections.flatMap(([, items]) => items.map(([id]) => id));

type Props = { s: State; send: Send };

export function InspectButton({ s, send, robot }: Props & { robot: Robot }) {
  return (
    <button
      type="button"
      className="inspect-action"
      disabled={s.inProgress?.includes(robot.id)}
      onClick={() =>
        send("begin_inspection", { uid: s.event!.uid, id: robot.id })
      }
    >
      Inspect
    </button>
  );
}

export function Checklist({ s, send }: Props) {
  const event = s.event!;
  const robot = event.robots.find((r) => r.id === s.inspecting)!;
  const [checked, setChecked] = useState(
    () => new Set(robot.status === "Passed" ? all : robot.checks),
  );
  useLayoutEffect(() => {
    const previous = window.scrollY;
    window.scrollTo(0, 0);
    return () => {
      window.requestAnimationFrame(() => window.scrollTo(0, previous));
    };
  }, []);
  const finish = (status: string) =>
    send("finish_inspection", {
      id: robot.id,
      uid: event.uid,
      status,
      checks: [...checked],
    });
  return (
    <main className="inspector">
      <div className="inspect-toolbar">
        <button onClick={() => send("cancel_inspection", { uid: event.uid })}>
          ← Back
        </button>
        <strong>
          {checked.size} / {all.length} checked
        </strong>
      </div>
      <h1>{robot.id}</h1>
      <p>
        {robot.team} · {robot.name}
      </p>
      <progress
        value={checked.size}
        max={all.length}
        aria-label="Inspection progress"
      />
      {sections.map(([name, items]) => (
        <section key={name}>
          <h2>{name}</h2>
          {items.map(([id, text]) => (
            <label key={id}>
              <input
                type="checkbox"
                checked={checked.has(id)}
                onChange={(ev) => {
                  const next = new Set(checked);
                  if (ev.target.checked) next.add(id);
                  else next.delete(id);
                  setChecked(next);
                }}
              />
              {text}
            </label>
          ))}
        </section>
      ))}
      <div className="inspect-submit">
        <button onClick={() => finish("Incomplete")}>INCOMPLETE</button>
        <button
          className="go"
          disabled={checked.size !== all.length}
          onClick={() => finish("Passed")}
        >
          PASS
        </button>
      </div>
    </main>
  );
}

function InspectorRoster({ s, send }: Props) {
  const [query, search] = useState("");
  const e = s.event!;
  const rows = e.robots.filter((r) =>
    [r.id, r.team, r.name]
      .join(" ")
      .toLowerCase()
      .includes(query.trim().toLowerCase()),
  );
  return (
    <main className="inspector">
      <div className="eyebrow">{e.name}</div>
      <h1>Robot inspection</h1>
      <input
        type="search"
        placeholder="Find a robot or team"
        value={query}
        onChange={(ev) => search(ev.target.value)}
      />
      {!rows.length && (
        <p>{query ? "No matching robots." : "No robots registered yet."}</p>
      )}
      {rows.map((r) => {
        const status = s.inProgress?.includes(r.id) ? "In progress" : r.status;
        return (
          <article key={r.id}>
            <div>
              <b>{r.id}</b>
              <small>
                {r.team} · {r.name}
              </small>
              <strong className={status}>{status}</strong>
            </div>
            <InspectButton {...{ s, send }} robot={r} />
          </article>
        );
      })}
    </main>
  );
}

export function Inspection({
  state: s,
  online,
  pair,
  error,
  login,
  send,
}: {
  state?: State;
  online: boolean;
  pair: boolean;
  error: string;
  login: (code: string) => void;
  send: Send;
}) {
  return (
    <>
      <nav className="inspect-nav">
        <strong className="brand">
          <img src="/ORC_logo.png" alt="" /> ORCA
        </strong>{" "}
        Inspection
      </nav>
      {error && <div role="alert">{error}</div>}
      {pair ? (
        <form
          className="inspector pairing"
          onSubmit={(ev) => {
            ev.preventDefault();
            login(String(new FormData(ev.currentTarget).get("code")).trim());
          }}
        >
          <h1>Pair this inspector</h1>
          <p>
            Scan the QR code in Event setup or enter the inspection pairing
            code.
          </p>
          <label>
            Inspection pairing code
            <input
              name="code"
              inputMode="numeric"
              autoComplete="one-time-code"
              maxLength={8}
              required
            />
          </label>
          <button className="go">Connect</button>
        </form>
      ) : (
        <>
          {!online && (
            <div role="alert" className="offline">
              Connecting to server…
            </div>
          )}
          {s && (
            <fieldset disabled={!online}>
              {!s.event ? (
                <div className="inspection-idle">
                  <img
                    src={"/" + games[0].toLowerCase() + "_logo.png"}
                    alt={games[0]}
                  />
                  NO CURRENT INSPECTION PHASE
                </div>
              ) : s.inspecting ? (
                <Checklist key={s.inspecting} {...{ s, send }} />
              ) : (
                <InspectorRoster {...{ s, send }} />
              )}
            </fieldset>
          )}
        </>
      )}
    </>
  );
}
