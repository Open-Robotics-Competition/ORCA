import {
  PlayoffBoard,
  phase,
  selectionPage,
  bracketPage,
  resultsPage,
} from "./playoffs";
import { Workspace } from "./events";
import { Inspection, Checklist } from "./inspection";
import { outcome, useResultAnimation } from "./resultAnimation";
import games from "../games/seasons.json";
import { Board } from "./board";
import { Queue, inMatchPhase, upcoming } from "./queue";
import { useRef, useState } from "react";
import { displayKey, hostedId } from "./session";
import { LiveControl } from "./venue";
import { createRoot } from "react-dom/client";
import {
  isInfo,
  isInspection,
  displays,
  useSession,
  useCues,
  type State,
  type Send,
  type Entry,
  type Tournament,
} from "./session";
import "./style.css";
import "./events.css";

document.title =
  "ORCA · " +
  (isInfo ? "Info display" : isInspection ? "Inspection" : "Match control");
const sides = ["red", "blue"];
const logo = (game: string) => (
  <img
    className="logo"
    src={"/" + game.toLowerCase() + "_logo.png"}
    alt={game}
  />
);
const brand = (
  <strong className="brand">
    <img src="/ORC_logo.png" alt="" />
    ORCA
  </strong>
);
const scales = [1, 2, 3];
const labels: Record<string, string> = {
  goal: "Goals",
  exc: "Exclusion zone",
  p1: "Park 1",
  p2: "Park 2",
  major_foul: "Major fouls",
  minor_foul: "Minor fouls",
  scale1_blocks: "Scale 1",
  scale2_blocks: "Scale 2",
  scale3_blocks: "Scale 3",
  ground: "Ground",
  walls: "Walls",
};

function Alliance({ s, side, send }: { s: State; side: string; send: Send }) {
  const score = s.scores![side];
  return (
    <section className={"alliance " + side}>
      <header>
        <div>
          <b>{s.lineup[side].map((r) => r.id).join("  /  ")}</b>
          {s.elim ? (
            <div>
              Alliance {seed(s, side)}
              {series(s)}
            </div>
          ) : (
            <Indicators s={s} side={side} />
          )}
        </div>
        <div className="total">
          {score.total} {!s.elim && <small>{score.rp} RP</small>}
        </div>
      </header>
      <fieldset disabled={["countdown", "results"].includes(s.stage)}>
        {Object.entries(score.values)
          .filter(([key]) => key in labels)
          .map(([key, value]) => {
            const edit = (n: number) => send("set", { side, key, value: n });
            const adjust = (n: number) =>
              send("adjust", { side, key, value: n });
            const id = side + " " + labels[key];
            return (
              <div key={key} className="row" data-score={key}>
                <label>{labels[key]}</label>
                {key === "p1" || key === "p2" ? (
                  ["None", "Partial", "Full"].map((name, i) => (
                    <button
                      key={name}
                      aria-pressed={i === value}
                      onClick={() => edit(i)}
                    >
                      {name}
                    </button>
                  ))
                ) : (
                  <>
                    <button
                      aria-label={"Decrease " + id}
                      disabled={!value}
                      onClick={() => adjust(-1)}
                    >
                      −
                    </button>
                    <input
                      aria-label={id}
                      key={value}
                      defaultValue={value}
                      type="number"
                      min="0"
                      max={key === "walls" ? 4 : 9999}
                      inputMode="numeric"
                      onFocus={(e) => e.target.select()}
                      onKeyDown={(e) => {
                        if (e.key === "Enter") e.currentTarget.blur();
                      }}
                      onBlur={(e) => {
                        const n = e.target.valueAsNumber;
                        e.target.value = String(value);
                        if (Number.isInteger(n) && n !== value) edit(n);
                      }}
                    />
                    <button
                      aria-label={"Increase " + id}
                      disabled={key === "walls" && value >= 4}
                      onClick={() => adjust(1)}
                    >
                      +
                    </button>
                  </>
                )}
              </div>
            );
          })}
      </fieldset>
    </section>
  );
}

function seed(s: State, side: string) {
  return s.elim?.[side === "red" ? "red" : "blue"];
}
function series(s: State) {
  return s.elim?.series ? " · " + s.elim.series.join("–") : "";
}
function Indicators({ s, side }: { s: State; side: string }) {
  if (s.elim) return null;
  return (
    <div className="badges">
      {s.scores![side].indicators.map(([label, on]) => (
        <small key={label} className={on ? "met" : ""}>
          {label}
        </small>
      ))}
    </div>
  );
}

function Control({ s, timer, send }: { s: State; timer: string; send: Send }) {
  const [flip, setFlip] = useState(false);
  const order = flip ? [...sides].reverse() : sides;
  const stage = s.stage;
  if (stage === "idle")
    return (
      <Workspace
        key={s.event ? s.event.uid + phase(s.event.playoff) : "library"}
        s={s}
        send={send}
        practice={
          <main className="lobby">
            <div className="eyebrow">STANDALONE TEST MATCH</div>
            <h1>Choose a game</h1>
            <p>
              Try a two-minute match with four sample teams. No event setup
              required.
            </p>
            <div className="cards">
              {games.map((game) => (
                <button key={game} onClick={() => send("create", { game })}>
                  {logo(game)}
                  <span>
                    {game}
                    <b>Open preview ↗</b>
                  </span>
                </button>
              ))}
            </div>
          </main>
        }
      />
    );
  return (
    <main className="console">
      <div className="matchbar">
        <div>
          {logo(s.game)}
          <b>
            {s.game}
            <small>
              {s.number
                ? s.editing
                  ? "EDIT"
                  : s.elim
                    ? "ELIMINATION"
                    : "QUALIFICATION"
                : "TEST MATCH"}{" "}
              · {s.elim?.label || "Q" + (s.number || 1)}
            </small>
          </b>
        </div>
        <strong>{timer}</strong>
        <div>
          <b>{stage}</b>
          <button onClick={() => setFlip(!flip)}>⇄ Flip</button>
        </div>
      </div>
      <div className={s.game === "OVERLOAD" ? "panels overload" : "panels"}>
        <Alliance key={order[0]} side={order[0]} s={s} send={send} />
        {s.game === "OVERLOAD" && (
          <fieldset
            aria-label="Scale ownership"
            disabled={["countdown", "results"].includes(stage)}
            className="owners"
          >
            {scales.map((n) => {
              const key = "scale" + n + "_owned";
              const owner =
                order.find((side) => s.scores![side].values[key]) || "neutral";
              return (
                <div key={n}>
                  {[order[0], "neutral", order[1]].map((side) => (
                    <button
                      key={side}
                      aria-label={"Scale " + n + " " + side}
                      className={side}
                      aria-pressed={owner === side}
                      onClick={() => send("set", { side, key })}
                    >
                      {side === "neutral" ? "Scale " + n : side}
                    </button>
                  ))}
                </div>
              );
            })}
          </fieldset>
        )}
        <Alliance key={order[1]} side={order[1]} s={s} send={send} />
      </div>
      <footer>
        {stage === "preview" && (
          <button onClick={() => send("exit")}>Back</button>
        )}
        {!s.editing && (
          <button
            onClick={() => {
              if (confirm("Clear scores and return to preview?")) send("reset");
            }}
          >
            Reset
          </button>
        )}
        {(!s.number || s.event?.test) &&
          ["preview", "running", "calculating"].includes(stage) && (
            <button
              onClick={() => {
                if (confirm("Replace both scores with simulated values?"))
                  send("simulate");
              }}
            >
              Simulate current match
            </button>
          )}
        {stage === "preview" && (
          <button className="go" onClick={() => send("start")}>
            Start match
          </button>
        )}
        {stage === "running" && (!s.number || s.event?.test) && (
          <button className="stop" onClick={() => send("end")}>
            End match
          </button>
        )}
        {stage === "calculating" && (
          <button className="go" onClick={() => send("post")}>
            Post results
          </button>
        )}
        {stage === "results" && (
          <button onClick={() => send("edit")}>Edit scores</button>
        )}
        {["calculating", "results"].includes(stage) &&
          (s.number ? (
            <>
              <button
                onClick={() => {
                  if (confirm("Discard unsaved changes?")) send("exit");
                }}
              >
                Discard
              </button>
              <button className="go" onClick={() => send("save")}>
                Save result
              </button>
            </>
          ) : (
            <button onClick={() => send("exit")}>Finish test</button>
          ))}
      </footer>
    </main>
  );
}

function ResultPanel({ s, side }: { s: State; side: string }) {
  return (
    <div className="breakdown">
      {s.scores![side].breakdown.map((row) => {
        const owned = row.length === 4 ? row[1] : null;
        return (
          <div
            key={String(row[0])}
            className={row.length === 4 ? "scale-line" : "score-line"}
          >
            <span>{row[0]}</span>
            {row.length === 4 && (
              <span>
                {typeof owned === "boolean" && (
                  <i
                    className={owned ? "owned" : ""}
                    aria-label={owned ? "Owned" : "Unowned"}
                  />
                )}
              </span>
            )}
            <span>{row.at(-2)}</span>
            <span>{row.at(-1)}</span>
          </div>
        );
      })}
      <Indicators s={s} side={side} />
    </div>
  );
}

function Winner({ s }: { s: State }) {
  const winner = outcome(s);
  return (
    <div className={"winner " + winner}>
      {winner === "tie" ? "TIE!" : winner.toUpperCase() + " WINS!"}
    </div>
  );
}

function TeamCard({
  robot,
  event,
  showStandings,
}: {
  robot: Entry;
  event: Tournament | null;
  showStandings: boolean;
}) {
  const record = event?.rankings.find(
    (row) => event.robots[row.number - 1].id === robot.id,
  );
  return (
    <div className="identity">
      <div>
        {robot.id}
        {showStandings && (
          <>
            <div className="record">
              <div>W/L</div>
              {record?.wins ?? 0}-{record?.losses ?? 0}
            </div>
            <small>{record?.matches_played ? robot.rank : "NR"}</small>
          </>
        )}
      </div>
      <span>{robot.team}</span>
      <span>{robot.name}</span>
    </div>
  );
}

function Audience({
  s,
  send,
  timer,
  remaining,
  online,
}: {
  s: State;
  send: Send;
  timer: string;
  remaining: number;
  online: boolean;
}) {
  const display = s.display ?? "info";
  const overview = display === "pit" || display === "queue";
  const sound = useCues(s, remaining, online && !overview);
  const [view, setView] = useState("Automatic");
  const e = s.event;
  const choices: string[] = Object.values(displays);
  if (s.stage !== "idle" && !s.projected) choices.push("Match preview");
  if (e) choices.push("Team list");
  if (e?.schedule.length)
    choices.push("Schedule & rankings", "Schedule", "Rankings");
  if (e?.playoff) choices.push(selectionPage);
  if (e?.playoff?.started) choices.push(bracketPage);
  if (e?.playoff?.podium) choices.push(resultsPage);
  const selected =
    display === "info" && choices.includes(view) ? view : "Automatic";
  function selectView(choice: string) {
    const mode =
      Object.entries(displays).find(([, title]) => title === choice)?.[0] ??
      "info";
    setView(mode === "info" ? choice : "Automatic");
    sessionStorage.setItem(displayKey, mode);
    if (mode !== display) send("sync", { view: mode });
  }
  const onField = display === "pit" && !s.editing ? s.number : null;
  const onDeck =
    display === "pit" && e && inMatchPhase(s, e)
      ? upcoming(s, e).find((m) => m.status === "ON DECK")?.key
      : undefined;
  const board =
    selected !== "Automatic"
      ? selected
      : e?.playoff
        ? e.playoff.started
          ? phase(e.playoff)
          : selectionPage
        : !e?.schedule.length
          ? "Team list"
          : e.schedule.every((m) => m.result)
            ? "Rankings"
            : "Schedule & rankings";
  const stage = overview
    ? "idle"
    : selected === "Match preview"
      ? "preview"
      : selected === "Automatic"
        ? s.stage
        : "idle";
  const { animation, skip } = useResultAnimation(s, stage);
  return (
    <div className={"audience " + stage}>
      <div className="selector">
        <select
          aria-label="Display view"
          value={display === "info" ? selected : displays[display]}
          disabled={!online}
          onChange={(e) => selectView(e.target.value)}
        >
          {choices.map((x) => (
            <option key={x}>{x}</option>
          ))}
        </select>
        {!overview && <button onClick={sound.toggle}>{sound.label}</button>}
      </div>
      {display === "field" && stage === "idle" ? (
        <div className="no-queue">
          {logo(games[0])}
          NO MATCHES QUEUED
        </div>
      ) : display === "queue" && e && inMatchPhase(s, e) ? (
        <Queue s={s} e={e} />
      ) : stage === "idle" && e ? (
        [selectionPage, bracketPage, resultsPage].includes(board) ? (
          <PlayoffBoard e={e} view={board} onField={onField} onDeck={onDeck} />
        ) : (
          <Board e={e} view={board} onField={onField} onDeck={onDeck} />
        )
      ) : stage === "idle" ? (
        <div className="standby">
          {brand}
          <p>Waiting for setup</p>
        </div>
      ) : stage === "countdown" ? (
        <div className="count">{timer}</div>
      ) : animation ? (
        <img
          className="result-animation"
          src={animation.url}
          data-clip={animation.src}
          alt=""
          onError={skip}
        />
      ) : (
        <>
          <div className="match-id">
            {s.elim?.label || "Q" + (s.number || 1)}
          </div>
          {sides.map((side) => (
            <section className={side} key={side}>
              <div className="teams">
                {s.elim &&
                  ["preview", "calculating", "results"].includes(stage) && (
                    <div className="alliance-heading">
                      Alliance {seed(s, side)}
                    </div>
                  )}
                {s.lineup[side].map((r) => (
                  <div key={r.id}>
                    {stage === "preview" || stage === "calculating" ? (
                      <TeamCard
                        robot={r}
                        event={s.number ? e : null}
                        showStandings={stage === "preview" && !s.elim}
                      />
                    ) : stage === "results" ? (
                      s.elim ? (
                        <div className="rank-change elim-rank">{r.id}</div>
                      ) : (
                        <div className="rank-change">
                          <span>{r.id}</span>
                          <span>{r.newRank}</span>
                          <span>
                            {r.rank === r.newRank
                              ? "-"
                              : r.rank > r.newRank
                                ? "↑"
                                : "↓"}
                          </span>
                        </div>
                      )
                    ) : (
                      r.id
                    )}
                  </div>
                ))}
                {stage === "results" && s.elim?.steps && (
                  <span className="alliance-status">{s.elim.steps[side]}</span>
                )}
              </div>
              {s.elim && stage === "running" && (
                <div className="elim-live">Alliance {seed(s, side)}</div>
              )}
              {s.scores && (stage === "results" || stage === "running") && (
                <>
                  <strong
                    style={
                      {
                        "--digits": String(s.scores[side].total).length,
                      } as React.CSSProperties
                    }
                  >
                    {s.scores[side].total}
                  </strong>
                  {stage === "results" ? (
                    <ResultPanel s={s} side={side} />
                  ) : (
                    <Indicators s={s} side={side} />
                  )}
                </>
              )}
            </section>
          ))}
          {stage === "running" && <div className="clock">{timer}</div>}
          {stage === "calculating" && (
            <div className="calculating-label">CALCULATING SCORES</div>
          )}
          {stage === "results" ? <Winner s={s} /> : logo(s.game)}
          {stage === "preview" && s.elim?.progression && (
            <div className="progression">
              {s.elim.progression.map(([label, destination]) => (
                <div key={label}>
                  <span>{label}</span>
                  <span className="route-arrow">→</span>
                  <span>{destination}</span>
                </div>
              ))}
            </div>
          )}
        </>
      )}
    </div>
  );
}

function HostedAccess({hosted}: {hosted: NonNullable<State["hosted"]>}) {
  const panel = useRef<HTMLDialogElement>(null);
  return <>
    <button onClick={()=>panel.current?.showModal()}>Display access</button>
    <dialog ref={panel} className="sync-panel">
      <h2>Display access</h2>
      <p>{hostedId}</p>
      {hosted.invites.map(item=><div key={item.role} className="host-invite">
        <img width="120" src={item.qr} alt={item.role+" login QR"} />
        <div><strong>{item.code}</strong>
          <a href={item.url} target="_blank" rel="noreferrer">Open {item.role} ↗</a>
        </div>
      </div>)}
      <button onClick={()=>panel.current?.close()}>Close</button>
    </dialog>
  </>;
}

function App() {
  const { state, online, pair, error, login, send, timer, remaining } =
    useSession();
  if (isInspection)
    return <Inspection {...{ state, online, pair, error, login, send }} />;
  const fullscreen = (
    <button
      onClick={() =>
        document.fullscreenElement
          ? document.exitFullscreen()
          : document.documentElement.requestFullscreen()
      }
    >
      Fullscreen
    </button>
  );
  return (
    <>
      {isInfo ? (
        <nav className="tools">{fullscreen}</nav>
      ) : (
        <nav>
          {brand}
          {state?.hosted && <HostedAccess hosted={state.hosted} />}
          {state && <LiveControl key={state.event?.uid} state={state} send={send} online={online} />}
          <span>
            {state?.stage === "idle" ? "Tournament manager" : "Match control"}
          </span>
          <button
            disabled={!online || !state}
            aria-pressed={state?.resultAnimations ?? true}
            onClick={() =>
              send("result_animations", { enabled: !state?.resultAnimations })
            }
          >
            Animation {state?.resultAnimations === false ? "off" : "on"}
          </button>
          <a href={hostedId ? "/"+hostedId+"/info/" : "/info"} target="_blank" rel="noopener">
            Info display ↗
          </a>
          {fullscreen}
        </nav>
      )}
      {error && <div role="alert">{error}</div>}
      {pair ? (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            login(String(new FormData(e.currentTarget).get("code")).trim());
          }}
        >
          <h2>Pair this control display</h2>
          <p>Enter the code shown in the server window.</p>
          <input name="code" placeholder="Pairing code" required />
          <button>Connect</button>
        </form>
      ) : (
        <>
          {!online && (
            <div role="alert" className="offline">
              Connecting to server…
            </div>
          )}
          {state &&
            (isInfo ? (
              <Audience
                s={state}
                send={send}
                timer={timer}
                remaining={remaining}
                online={online}
              />
            ) : (
              <>
                {state.hosted?.correction && <div role="status">Correction · Changes require administrator review</div>}
                {state.hosted?.recovery && <div role="status">Interrupted match · {state.stage === "calculating"
                  ? "Review scores or reset to replay." : "Recovery unlocks at 0:00."}</div>}
                {state.controls > 1 && (
                  <div role="status">
                    ⚠ Multiple control displays connected ({state.controls}) ·
                    Changes are shared
                  </div>
                )}
                <fieldset disabled={!online || (state.hosted?.recovery && ["running","countdown"].includes(state.stage))}>
                  {state.inspecting ? (
                    <Checklist s={state} send={send} key={state.inspecting} />
                  ) : (
                    <Control s={state} send={send} timer={timer} />
                  )}
                </fieldset>
              </>
            ))}
        </>
      )}
    </>
  );
}

createRoot(document.getElementById("root")!).render(<App />);
