import { isConditionalFinal, slot } from "./bracket";
import { useResultRevealed } from "./resultAnimation";
import type { State, Tournament } from "./session";
import "./queue.css";

const sides = ["red", "blue"] as const;
type Card = {
  key: string | number;
  label: string;
  sides: { label: string; teams: number[] }[];
};

export function inMatchPhase(s: State, e: Tournament) {
  if (e.playoff) return e.playoff.started && (!e.playoff.podium || !!s.number);
  return !!s.number || e.schedule.some((m) => !m.result);
}

export function upcoming(s: State, e: Tournament) {
  const p = e.playoff;
  const cards: Card[] = p
    ? p.rows
        .filter(
          (m) =>
            m.key === s.number ||
            (!m.skipped &&
              !isConditionalFinal(p, m) &&
              (!m.history.length || m.replay)),
        )
        .map((m) => ({
          key: m.key,
          label: m.key === s.number && s.elim ? s.elim.label : m.next,
          sides: sides.map((side, i) => ({
            label: slot(m[side], m.sources[i]),
            teams: m[side] ? p.pairs[m[side] - 1] : [],
          })),
        }))
    : e.schedule.flatMap((m, i) =>
        m.result && i + 1 !== s.number
          ? []
          : [
              {
                key: i + 1,
                label: "Q" + (i + 1),
                sides: sides.map((side) => ({
                  label: side + " alliance",
                  teams: m[side],
                })),
              },
            ],
      );
  const current = cards.findIndex((m) => m.key === s.number);
  if (current > 0) cards.unshift(...cards.splice(current, 1));
  return cards
    .slice(0, 6)
    .map((m, i) => ({
      ...m,
      status:
        m.key === s.number
          ? "ON FIELD"
          : i === (current < 0 ? 0 : 1)
            ? "ON DECK"
            : "",
    }))
    .reverse();
}

export function Queue({ s, e }: { s: State; e: Tournament }) {
  const revealed = useResultRevealed(s);
  const recent = [...(s.recent ?? [])];
  if (s.posted && revealed) {
    // A correction replaces the latest attempt. A replay is a separate result.
    const index = recent.findIndex((m) => m.number === s.number);
    if (s.editing && index >= 0) recent.splice(index, 1);
    recent.unshift(s.posted);
    recent.length = Math.min(recent.length, 4);
  }
  return (
    <div className="queue-board">
      <article>
        <header>
          <h1>Upcoming matches</h1>
          <span>{e.name}</span>
        </header>
        <div className="queue-cards">
          {upcoming(s, e).map((m) => (
            <div key={m.key} className="queue-card" data-status={m.status}>
              <div className="queue-title">
                {m.label}
                {m.status && <b>{m.status}</b>}
              </div>
              {m.sides.map(({ label, teams }, i) => (
                <div key={i} className={"queue-side " + sides[i]}>
                  <div>{label}</div>
                  {teams.map((n) => (
                    <div className="queue-team" key={n}>
                      {e.robots[n - 1].id}
                    </div>
                  ))}
                </div>
              ))}
            </div>
          ))}
        </div>
      </article>
      <article>
        <header>
          <h2>Recent results</h2>
          <span>{e.playoff ? "Eliminations" : "Qualifications"}</span>
        </header>
        <div className="recent-cards">
          {!recent.length && <div className="queue-empty">No results yet</div>}
          {recent.map((m) => (
            <div key={m.label} className="recent-card">
              <div className="recent-title">
                {m.label}
                <span>
                  {m.red.total === m.blue.total
                    ? "TIE"
                    : m.red.total > m.blue.total
                      ? "RED WINS"
                      : "BLUE WINS"}
                </span>
              </div>
              {sides.map((side, i) => (
                <div key={side} className={"recent-side " + side}>
                  <b>
                    {m[side].teams.map((n) => e.robots[n - 1].id).join(" / ")}
                  </b>
                  <strong>
                    {m[side].total > m[sides[1 - i]].total && (
                      <svg viewBox="0 0 24 24" aria-hidden="true">
                        <path d="M6 2h12v2h5v2c0 4-2.6 7-6.6 7.5A6 6 0 0 1 13 16v3h4v3H7v-3h4v-3a6 6 0 0 1-3.4-2.5C3.6 13 1 10 1 6V4h5zM6 6H3q0 3.5 3.4 5L6 9zm12 0v3l-.4 2Q21 9.5 21 6z" fillRule="evenodd" />
                      </svg>
                    )}
                    {m[side].total}
                  </strong>
                </div>
              ))}
              <div className="recent-points">
                {m.red.points.map(([label, points], i) => (
                  <div key={label}>
                    <span>{label}</span>
                    <b>{points}</b>
                    <b>{m.blue.points[i][1]}</b>
                  </div>
                ))}
              </div>
            </div>
          ))}
        </div>
      </article>
    </div>
  );
}
