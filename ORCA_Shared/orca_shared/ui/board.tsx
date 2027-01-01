import { useEffect, useState } from "react";
import { color, pair } from "./matchRows";
import type { Tournament } from "./session";

// Stripe by position in the full list so scrolling doesn't recolor visible rows.
function rowClass(index: number) {
  return index % 2 ? "board-row alternate" : "board-row";
}

function WindowRows({
  count,
  pinned = [],
  render,
}: {
  count: number;
  pinned?: number[];
  render: (i: number) => React.ReactNode;
}) {
  const fixed = count > 8 ? pinned : [];
  const first = fixed.at(-1) ?? -1;
  const scrolling = count - fixed.length;
  const order = fixed.length
    ? Array.from({ length: count }, (_, i) => (first + 1 + i) % count).filter(
        (i) => !fixed.includes(i),
      )
    : undefined;
  const [start, set] = useState(0);
  useEffect(() => {
    set(0);
    if (count <= 8) return;
    const id = setInterval(() => set((i) => (i + 1) % scrolling), 3000);
    return () => clearInterval(id);
  }, [count, first, scrolling]);
  return (
    <>
      {fixed.map(render)}
      <div
        className="viewport"
        style={{ height: (8 - fixed.length) * 10 + "dvh" }}
      >
        <div className={count > 8 ? "rolling" : ""} key={start}>
          {Array.from(
            { length: Math.min(scrolling, 9 - fixed.length) },
            (_, offset) => {
              const i = (start + offset) % scrolling;
              return render(order ? order[i] : i);
            },
          )}
        </div>
      </div>
    </>
  );
}

export function Board({
  e,
  view,
  onField,
  onDeck,
  assets = "/",
}: {
  e: Tournament;
  view: string;
  onField: number | string | null;
  onDeck?: number | string;
  assets?: string;
}) {
  const played = e.rankings.filter((r) => r.matches_played > 0);
  const mark = (
    <img alt={e.game} src={assets + e.game.toLowerCase() + "_logo.png"} />
  );
  if (view === "Team list" || !e.schedule.length)
    return (
      <div className="board team-board">
        {mark}
        <h1 style={{ fontSize: `min(8dvh, 5vw, ${145 / e.name.length}vw)` }}>
          {e.name}
        </h1>
        <div className="roster-board">
          <WindowRows
            count={Math.ceil(e.robots.length / 2)}
            render={(i) => (
              <div key={i}>
                {e.robots.slice(i * 2, i * 2 + 2).map((r) => (
                  <div key={r.id}>
                    <b>{r.id}</b>
                    <span
                      className={r.team.length > 20 ? "long-team" : undefined}
                    >
                      {r.team}
                    </span>
                    <span>{r.name}</span>
                    <div className="inspection">
                      <small>Inspection</small>
                      <div className={r.status}>{r.status}</div>
                    </div>
                  </div>
                ))}
              </div>
            )}
          />
        </div>
      </div>
    );
  return (
    <div className={"board " + (view === "Schedule & rankings" ? "split" : "")}>
      {view !== "Rankings" && (
        <article>
          {mark}
          <h2>MATCH SCHEDULE</h2>
          <div className="board-head">
            <span>Match</span>
            <span>Red alliance</span>
            <span>Blue alliance</span>
            <span>Score</span>
          </div>
          <WindowRows
            count={e.schedule.length}
            pinned={[onField, onDeck].flatMap((n) =>
              typeof n === "number" ? [n - 1] : [],
            )}
            render={(i) => {
              const m = e.schedule[i];
              const current = onField === i + 1;
              return (
                <div
                  className={rowClass(i) + " " + color(m)}
                  key={i}
                  aria-current={current || undefined}
                  data-on-deck={onDeck === i + 1 || undefined}
                >
                  <span>Q{i + 1}</span>
                  <span>{pair(e, m, "red")}</span>
                  <span>{pair(e, m, "blue")}</span>
                  <span>
                    {current
                      ? "ON FIELD"
                      : onDeck === i + 1
                        ? "ON DECK"
                        : m.result
                          ? m.result.red + "–" + m.result.blue
                          : "0-0"}
                  </span>
                </div>
              );
            }}
          />
        </article>
      )}
      {view !== "Schedule" && (
        <article className="standing">
          {mark}
          <h2>RANKINGS</h2>
          <div className="board-head">
            <span>Rank</span>
            <span>Team</span>
            {view === "Rankings" && <span>RP</span>}
            <span>W/L</span>
            {view === "Rankings" && (
              <>
                <span>Avg score</span>
                <span>OPR</span>
              </>
            )}
            {view !== "Rankings" && <span>RP</span>}
          </div>
          <WindowRows
            count={played.length}
            render={(i) => {
              const r = played[i];
              const robot = e.robots[r.number - 1];
              const rp = (
                <span className="ranking-rp">{r.normalized_rp.toFixed(2)}</span>
              );
              return (
                <div key={i} className={rowClass(i)}>
                  <span>{r.rank}</span>
                  <div className="ranking-team">
                    {robot.id}
                    <small
                      style={{
                        fontSize: `min(0.86em, ${98 / robot.team.length}cqi)`,
                      }}
                    >
                      {robot.team}
                    </small>
                    <small>{robot.name}</small>
                  </div>
                  {view === "Rankings" && rp}
                  <span className="ranking-record">
                    <span>{r.wins}</span>-
                    <span>
                      {r.losses}
                      {r.ties > 0 && `-${r.ties}`}
                    </span>
                  </span>
                  {view === "Rankings" && (
                    <>
                      <span>
                        {(r.total_score / r.matches_played).toFixed(2)}
                      </span>
                      <span>{r.opr.toFixed(2)}</span>
                    </>
                  )}
                  {view !== "Rankings" && rp}
                </div>
              );
            }}
          />
        </article>
      )}
    </div>
  );
}
