import { isConditionalFinal, slot } from "./bracket";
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

function upcoming(s: State, e: Tournament) {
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
    .slice(0, 4)
    .map((m, i) => ({
      ...m,
      status:
        m.key === s.number
          ? "ACTIVE"
          : i === (current < 0 ? 0 : 1)
            ? "ON DECK"
            : "",
    }))
    .reverse();
}

export function Queue({ s, e }: { s: State; e: Tournament }) {
  const recent = s.recent ?? [];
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
                  {teams.map((n) => {
                    const r = e.robots[n - 1];
                    return (
                      <div className="queue-team" key={n}>
                        <b>{r.id}</b>
                        <div>
                          <span>{r.team}</span>
                          <span>{r.name}</span>
                        </div>
                      </div>
                    );
                  })}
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
              {sides.map((side) => (
                <div key={side} className={"recent-side " + side}>
                  <b>
                    {m[side].teams.map((n) => e.robots[n - 1].id).join(" / ")}
                  </b>
                  <strong>{m[side].total}</strong>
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
