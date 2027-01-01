import { hostedId } from "./session";
import { useState } from "react";
import type { Tournament, Send, Playoff, ElimMatch } from "./session";
import { AlliancePair, Bracket, isConditionalFinal } from "./bracket";
import "./playoffs.css";
import { saveReport } from "./report";
import { Venue } from "./venue";
import type { State } from "./session";

type Props = { e: Tournament; send: Send };
export const selectionPage = "Alliance selection",
  bracketPage = "Elimination bracket",
  resultsPage = "Event results";
export function phase(p: Playoff | null) {
  return p?.podium
    ? resultsPage
    : p?.finalized
      ? bracketPage
      : p
        ? selectionPage
        : "Match schedule";
}
function robot(e: Tournament, n: number) {
  return e.robots[n - 1];
}
function id(e: Tournament, n?: number | null) {
  return n ? robot(e, n).id : "—";
}
function seeds(p: Playoff) {
  return Array.from(
    { length: p.count },
    (_, i) => p.pairs[i] || [i === p.pairs.length ? p.captain : null, null],
  );
}
export function pool(e: Tournament) {
  return e.rankings.filter(
    (r) => r.matches_played && robot(e, r.number).status === "Passed",
  );
}
function status(p: Playoff, n: number) {
  const pair = p.pairs.findIndex((pair) => pair.includes(n));
  return pair >= 0
    ? "A" + (pair + 1)
    : n === p.captain
      ? "Captain"
      : p.dropped.includes(n)
        ? "Dropped"
        : p.declined.includes(n)
          ? "Declined"
          : "";
}

export function Selection({ e, send }: Props) {
  const p = e.playoff!;
  const ranked = pool(e);
  return (
    <>
      <div className="strip">
        <b>
          {p.started
            ? "Alliances locked"
            : p.finalized
              ? "Ready to start bracket"
              : p.full
                ? "Ready to finalize"
                : p.captain
                  ? "Selecting for A" +
                    (p.pairs.length + 1) +
                    " · " +
                    id(e, p.captain)
                  : "No remaining captain"}
        </b>
        {p.finalized && !p.started && (
          <button onClick={() => send("cancel_bracket")}>Edit alliances</button>
        )}
        {!p.finalized && (
          <>
            <button
              onClick={() =>
                confirm("Clear all picks and return to qualifications?") &&
                send("cancel_selection")
              }
            >
              Cancel selection
            </button>
            <button disabled={!p.undo} onClick={() => send("undo")}>
              Undo
            </button>
            <button
              disabled={!p.full}
              className="go"
              onClick={() => send("finalize_alliances")}
            >
              Finalize alliances
            </button>
          </>
        )}
      </div>
      {!!p.autoSeeds?.length && (
        <p>
          All remaining partners declined. Assigned by rank to{" "}
          {p.autoSeeds.map((seed) => "A" + seed).join(", ")}.
        </p>
      )}
      {p.soloAvailable && (
        <div className="strip sheet">
          <b>{id(e, p.captain)} is the last unpaired robot.</b>
          <button
            className="go"
            onClick={() => send("solo", { robot: p.captain })}
          >
            Play solo
          </button>
          {p.count > 2 ? (
            <button
              className="drop"
              onClick={() => send("drop", { robot: p.captain })}
            >
              Drop
            </button>
          ) : (
            <span>Dropping would leave fewer than two alliances.</span>
          )}
        </div>
      )}
      <div className="draft-grid">
        <div className="seed-list">
          {seeds(p).map(([a, b], i) => (
            <div key={i} className={a && a === p.captain ? "picking" : ""}>
              <b>A{i + 1}</b>
              <span>{id(e, a)}</span>
              <span>{p.pairs[i]?.length === 1 ? "Solo" : id(e, b)}</span>
            </div>
          ))}
        </div>
        <div className="scroll">
          <table>
            <thead>
              <tr>
                <th>Rank</th>
                <th>Team ID</th>
                <th>Selection</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {ranked.map(({ rank, number: n }) => {
                const state = status(p, n);
                return (
                  <tr key={n}>
                    <td>{rank}</td>
                    <td>
                      {id(e, n)}
                      <div className="sub">{robot(e, n).name}</div>
                    </td>
                    <td>
                      {state || (
                        <>
                          <button
                            className="accept"
                            onClick={() => send("accept", { robot: n })}
                            disabled={!p.available.includes(n)}
                          >
                            Accept
                          </button>{" "}
                          <button
                            disabled={!p.available.includes(n)}
                            onClick={() => send("decline", { robot: n })}
                          >
                            Decline
                          </button>
                        </>
                      )}
                    </td>
                    <td>
                      {!p.full &&
                        !p.soloAvailable &&
                        ranked.length - p.dropped.length > 3 &&
                        (!state ||
                          state === "Captain" ||
                          state === "Declined") && (
                          <button
                            className="drop"
                            onClick={() =>
                              confirm(
                                "Drop " + id(e, n) + " from selection?",
                              ) && send("drop", { robot: n })
                            }
                          >
                            Drop
                          </button>
                        )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>
    </>
  );
}

function sideText(e: Tournament, m: ElimMatch, side: "red" | "blue") {
  const n = m[side];
  if (!n) return "TBD";
  return (
    <>
      A{n}
      <div>{e.playoff!.pairs[n - 1].map((i) => id(e, i)).join(" / ")}</div>
    </>
  );
}
export function BracketControl({ e, send }: Props) {
  const p = e.playoff!;
  const config = (change: Partial<Playoff>) =>
    send("configure", {
      kind: p.kind,
      extended: p.extended,
      bronze: p.bronze,
      ...change,
    });
  if (!p.started)
    return (
      <>
        <div className="sheet">
          <div className="robot-form">
            <label>
              Format
              <select
                value={p.kind}
                onChange={(ev) =>
                  config({ kind: ev.target.value as Playoff["kind"] })
                }
              >
                <option value="single">Single elimination</option>
                <option value="double">Double elimination</option>
              </select>
            </label>
            <label>
              Final
              <select
                value={Number(p.extended)}
                onChange={(ev) => config({ extended: ev.target.value === "1" })}
              >
                <option value="0">Best of 1</option>
                <option value="1">
                  {p.kind === "single" ? "Best of 3" : "Bracket reset"}
                </option>
              </select>
            </label>
            {p.kind === "single" && p.count >= 4 && (
              <label>
                Third place
                <select
                  value={Number(p.bronze)}
                  onChange={(ev) => config({ bronze: ev.target.value === "1" })}
                >
                  <option value="0">Shared</option>
                  <option value="1">Play tiebreaker</option>
                </select>
              </label>
            )}
            <button onClick={() => send("cancel_bracket")}>Cancel</button>
            <button className="go" onClick={() => send("start_bracket")}>
              Start bracket
            </button>
          </div>
          <p className="bracket-notes">
            <span>
              Live preview · {p.count} alliances.
              {p.extended &&
                p.kind === "double" &&
                " The lower bracket winner must win twice in the final."}
            </span>
            <span>
              Starting the bracket locks qualifications, alliances and bracket
              settings.
            </span>
          </p>
        </div>
        <Bracket e={e} />
      </>
    );
  return (
    <>
      <div className="strip">
        <b>
          {p.kind === "double" ? "Double" : "Single"} elimination ·{" "}
          {p.rows.filter((x) => x.history.length && !x.replay).length} decided
        </b>
        {p.podium && (
          <span>{p.locked ? "Event finalized" : "Placements ready"}</span>
        )}
        {e.test && p.rows.some((m) => m.ready && !m.key.startsWith("F")) && (
          <button
            onClick={() =>
              confirm("Simulate all remaining matches except the finals?") &&
              send("simulate_bracket", { stopBeforeFinals: true })
            }
          >
            Simulate non-finals
          </button>
        )}
        {e.test && !p.podium && (
          <button
            onClick={() =>
              confirm("Simulate all remaining elimination matches?") &&
              send("simulate_bracket")
            }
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
            {p.rows.map((m) => {
              if (m.skipped) return null;
              const last = m.history.at(-1);
              return (
                <tr
                  key={m.key}
                  className={
                    last
                      ? m.replay
                        ? "draw"
                        : last.red > last.blue
                          ? "redWin"
                          : "blueWin"
                      : isConditionalFinal(p, m)
                        ? "conditional-final"
                        : ""
                  }
                >
                  <td>
                    {m.label}
                    {m.replay && <div>Replay required</div>}
                  </td>
                  <td>{sideText(e, m, "red")}</td>
                  <td>{sideText(e, m, "blue")}</td>
                  <td>
                    {last ? last.red + "–" + last.blue : "—"}
                    {m.history.length > 1 && (
                      <details>
                        <summary>History</summary>
                        {m.history.map((h) => (
                          <div key={h.label}>
                            {h.label} · {h.red}–{h.blue}
                          </div>
                        ))}
                      </details>
                    )}
                  </td>
                  <td>
                    <button
                      disabled={!m.ready || p.locked}
                      onClick={() => send("run", { number: m.key })}
                    >
                      {m.replay ? "Run " + m.next : "Run"}
                    </button>
                  </td>
                  <td>
                    <button
                      disabled={!m.editable}
                      onClick={() => send("correct", { number: m.key })}
                    >
                      Edit
                    </button>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <details className="tree">
        <summary>View bracket</summary>
        <Bracket e={e} />
      </details>
    </>
  );
}

function place(e: Tournament, index: number) {
  const p = e.playoff!;
  return p.podium![index].map((seed) => (
    <div key={seed} className="placed">
      <b>Alliance {seed}</b>
      {p.pairs[seed - 1].map((n) => {
        const r = robot(e, n);
        return (
          <div key={n}>
            {r.id}
            <small>{r.team}</small>
            <small>{r.name}</small>
          </div>
        );
      })}
    </div>
  ));
}
const titles = ["1st place", "2nd place", "3rd place"];
export function Results({ e, send, venue }: Props & {venue:State["venue"]}) {
  const p = e.playoff!;
  const [show, setShow] = useState(false);
  return (
    <>
      <div className="strip">
        <b>{p.locked ? "Finalized" : "Review placements"}</b>
        {!hostedId && <button disabled={!p.locked || !venue} onClick={()=>setShow(!show)}
          title={!venue ? "Use localhost on the venue PC" : "Finalize results before publishing"}>
          Publish results
        </button>}
        <button
          onClick={() => saveReport(e)}
          title="Download a printable HTML tournament report"
        >
          Save results
        </button>
        <button
          className="go"
          onClick={() =>
            confirm(
              p.locked
                ? "Reopen for score corrections?"
                : "Finalize and lock event results?",
            ) && send(p.locked ? "reopen" : "lock")
          }
        >
          {p.locked ? "Reopen event" : "Finalize event"}
        </button>
      </div>
      {p.locked && show && <Venue key={venue?.link?.revision || 0} publish source={e.uid} venue={venue} send={send} />}
      <div className="placements">
        {titles.map(
          (title, i) =>
            p.podium![i].length > 0 && (
              <div key={title} className="sheet">
                <h2>{title}</h2>
                {place(e, i)}
              </div>
            ),
        )}
      </div>
    </>
  );
}
function SelectionBoard({ e }: { e: Tournament }) {
  const p = e.playoff!,
    ranked = pool(e);
  // Keep the original 20-row spacing unless three columns would overflow.
  const rows = Math.max(20, Math.ceil(ranked.length / 3));
  return (
    <div className={ranked.length > 40 ? "draft-board three-columns" : "draft-board"}>
      <div>
        <h2>ALLIANCES</h2>
        {seeds(p).map((pair, i) => (
          <div
            key={i}
            className={pair[0] && pair[0] === p.captain ? "picking" : ""}
          >
            ALLIANCE {i + 1}
            <svg viewBox="-3 -62 480 124" preserveAspectRatio="xMinYMid meet">
              <AlliancePair e={e} pair={pair} width={470} />
            </svg>
          </div>
        ))}
      </div>
      <div className="draft-teams">
        <h2>TEAMS</h2>
        <div
          className="draft-ranks"
          style={{
            gridTemplateRows: `repeat(${rows}, 1fr)`,
            fontSize: `min(2.7dvh, 1.55vw, ${68 / rows}dvh)`,
          }}
        >
          {ranked.map((r) => (
            <div key={r.number} className={status(p, r.number) ? "taken" : ""}>
              <span>{r.rank}</span> {id(e, r.number)}
            </div>
          ))}
        </div>
      </div>
      <img src={"/" + e.game.toLowerCase() + "_logo.png"} alt={e.game} />
    </div>
  );
}
export function PlayoffBoard({
  e,
  view,
  onField,
  onDeck,
}: {
  e: Tournament;
  view: string;
  onField: number | string | null;
  onDeck?: number | string;
}) {
  if (view === selectionPage) return <SelectionBoard e={e} />;
  if (view === bracketPage)
    return <Bracket e={e} onField={onField} onDeck={onDeck} />;
  return (
    <div className="podium">
      {[1, 0, 2].map((i) => (
        <div key={i}>
          {e.playoff!.podium![i].length > 0 && (
            <>
              <h2>{titles[i]}</h2>
              {place(e, i)}
              <div className="plinth">
                {i === 0 && (
                  <img
                    alt={e.game}
                    src={"/" + e.game.toLowerCase() + "_logo.png"}
                  />
                )}
              </div>
            </>
          )}
        </div>
      ))}
    </div>
  );
}
