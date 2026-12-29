import { useState } from "react";
import { createRoot } from "react-dom/client";
import { field, useSession, useCues, type State, type Send } from "./session";
import "./style.css";

document.title = "ORCA · " + (field ? "Field display" : "Match control");
const sides = ["red", "blue"];
const teams: Record<string, string[]> = {
  red: ["Team A", "Team B"],
  blue: ["Team C", "Team D"],
};
const logo = (game: string) => (
  <img
    className="logo"
    src={"/" + game.toLowerCase() + "_logo.png"}
    alt={game}
  />
);
const brand = (
  <strong className="brand">
    <i />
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
        {s.game === "OVERLOAD" ? (
          <>
            <div className="total">
              Score {score.total} <span>RP {score.rp}</span>
            </div>
            <b title={teams[side].join(" / ")}>{side}</b>
            <Indicators s={s} side={side} />
          </>
        ) : (
          <>
            <div>
              <b>{teams[side].join("  /  ").toUpperCase()}</b>
              <Indicators s={s} side={side} />
            </div>
            <div className="total">
              {score.total} <small>{score.rp} RP</small>
            </div>
          </>
        )}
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

function Indicators({ s, side }: { s: State; side: string }) {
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
      <main className="lobby">
        <div className="eyebrow">STANDALONE TEST MATCH</div>
        <h1>Choose a game</h1>
        <p>
          Try a two-minute match with four sample teams. No event setup
          required.
        </p>
        <div className="cards">
          {["LIFTOFF", "OVERLOAD"].map((game) => (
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
    );
  return (
    <main className={s.game === "OVERLOAD" ? "console wide" : "console"}>
      <div className="matchbar">
        <div>
          {logo(s.game)}
          <b>
            {s.game}
            <small>TEST MATCH · Q1</small>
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
        <button
          onClick={() => {
            if (confirm("Clear scores and return to preview?")) send("reset");
          }}
        >
          Reset
        </button>
        {["preview", "running"].includes(stage) && (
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
        {stage === "running" && (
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
        {["calculating", "results"].includes(stage) && (
          <button onClick={() => send("exit")}>Finish test</button>
        )}
      </footer>
    </main>
  );
}

// In a standalone Q1 each pair has identical records. Initial order breaks ties.
function practiceRank(s: State, side: string, index: number, posted: boolean) {
  const before = (side === "red" ? 1 : 3) + index;
  if (!posted || !s.scores) return "#" + before;
  const { red, blue } = s.scores;
  const blueFirst =
    blue.rp > red.rp ||
    (blue.rp === red.rp && Math.max(0, blue.total) > Math.max(0, red.total));
  const change = blueFirst ? (side === "blue" ? 2 : -2) : 0;
  return (
    "#" + (before - change) + " (" + (change >= 0 ? "+" : "") + change + ")"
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
  const { red, blue } = s.scores!;
  const winner =
    red.total === blue.total ? "tie" : red.total > blue.total ? "red" : "blue";
  return (
    <div className={"winner " + winner}>
      {winner === "tie" ? "TIE!" : winner.toUpperCase() + " WINS!"}
    </div>
  );
}

function Audience({ s, timer }: { s: State; timer: string }) {
  const [view, setView] = useState("Automatic");
  const stage =
    view === "Match preview" && s.stage !== "idle" ? "preview" : s.stage;
  return (
    <div className={"audience " + stage}>
      <div className="selector">
        <select
          aria-label="Display view"
          value={stage === "idle" ? "Automatic" : view}
          onChange={(e) => setView(e.target.value)}
        >
          <option>Automatic</option>
          {s.stage !== "idle" && <option>Match preview</option>}
        </select>
      </div>
      {stage === "idle" ? (
        <div className="standby">
          {brand}
          <p>Waiting for a match</p>
        </div>
      ) : stage === "countdown" ? (
        <div className="count">{timer}</div>
      ) : (
        <>
          <div className="match-id">Q1</div>
          {sides.map((side) => (
            <section className={side} key={side}>
              <div className="teams">
                {teams[side].map((name, index) => (
                  <div key={name}>
                    {name}
                    {(stage === "preview" || stage === "results") && (
                      <small>
                        {practiceRank(s, side, index, stage === "results")}
                      </small>
                    )}
                  </div>
                ))}
              </div>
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
        </>
      )}
    </div>
  );
}

function App() {
  const { state, online, pair, error, login, send, timer, remaining } =
    useSession();
  const sound = useCues(state, remaining, online);
  const tools = (
    <>
      <button onClick={sound.toggle}>{sound.label}</button>
      <button
        onClick={() =>
          document.fullscreenElement
            ? document.exitFullscreen()
            : document.documentElement.requestFullscreen()
        }
      >
        Fullscreen
      </button>
    </>
  );
  return (
    <>
      {field ? (
        <nav className="tools">{tools}</nav>
      ) : (
        <nav>
          {brand}
          <span>Match control</span>
          <a href="/field" target="_blank" rel="noopener">
            Field display ↗
          </a>
          {tools}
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
            (field ? (
              <Audience s={state} timer={timer} />
            ) : (
              <>
                {state.controls > 1 && (
                  <div role="status">
                    ⚠ Multiple control displays connected ({state.controls}) ·
                    Changes are shared
                  </div>
                )}
                <fieldset disabled={!online}>
                  <Control s={state} send={send} timer={timer} />
                </fieldset>
              </>
            ))}
        </>
      )}
    </>
  );
}

createRoot(document.getElementById("root")!).render(<App />);
