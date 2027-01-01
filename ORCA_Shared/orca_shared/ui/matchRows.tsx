import type { Tournament, MatchRow } from "./session";

export function color(m: MatchRow) {
  return !m.result
    ? ""
    : m.result.red === m.result.blue
      ? "draw"
      : m.result.red > m.result.blue
        ? "redWin"
        : "blueWin";
}
export function pair(e: Tournament, m: MatchRow, side: "red" | "blue") {
  return m[side].map((i) => (
    <div key={i}>
      {m.surrogates.includes(i) ? "*" : ""}
      {e.robots[i - 1].id}
    </div>
  ));
}
