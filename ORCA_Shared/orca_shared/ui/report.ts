/// <reference types="vite/client" />
import type { Tournament } from "./session";
import styles from "./report.css?raw";

// Build a standalone document. Event and roster strings are always text nodes.
export function saveReport(e: Tournament) {
  const p = e.playoff;
  if (!p?.podium) return;
  const doc = document.implementation.createHTMLDocument(
    e.name + " — Tournament results",
  );
  doc.documentElement.lang = "en";
  doc.head.insertAdjacentHTML(
    "afterbegin",
    '<meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">',
  );
  doc.head.appendChild(doc.createElement("style")).textContent = styles;
  const add = (tag: string, text: string) => {
    const node = doc.createElement(tag);
    node.textContent = text;
    doc.body.append(node);
    return node;
  };
  function table(title: string, headers: string[], note = "") {
    add("h2", title);
    if (note) add("p", note);
    const wrap = add("div", "");
    const t = wrap.appendChild(doc.createElement("table"));
    const head = t.createTHead().insertRow();
    for (const text of headers) {
      const th = head.appendChild(doc.createElement("th"));
      th.scope = "col";
      th.textContent = text;
    }
    const body = t.createTBody();
    return (...values: (number | string)[]) => {
      const row = body.insertRow();
      for (const value of values) row.insertCell().textContent = String(value);
    };
  }
  const robot = (n: number) => e.robots[n - 1];
  const member = (n: number) => {
    const r = robot(n);
    return [r.id, r.team, r.name].filter(Boolean).join(" · ");
  };
  const status = p.locked ? "Finalized" : "Provisional";
  add(
    "header",
    ["ORCA", "Tournament results", e.test && "Test event", status]
      .filter(Boolean)
      .join("  /  "),
  );
  add("h1", e.name);
  add(
    "strong",
    [e.game, e.date, e.location, e.eventId].filter(Boolean).join("  ·  "),
  );
  if (e.description) add("p", e.description);
  const places = table("Placements", ["Place", "Alliance", "Robots"]);
  p.podium.forEach((seeds, i) => {
    for (const seed of seeds)
      places(
        ["1st", "2nd", "3rd"][i],
        "A" + seed,
        p.pairs[seed - 1].map(member).join("\n"),
      );
  });
  const rank = table(
    "Qualification rankings",
    ["Rank", "Team ID", "Team", "Robot", "RP", "W–L–T", "Avg score", "OPR"],
    "RP and average alliance score use counted matches. OPR estimates each robot’s scoring contribution across all appearances.",
  );
  for (const r of e.rankings) {
    const entry = robot(r.number);
    rank(
      r.rank,
      entry.id,
      entry.team,
      entry.name,
      r.normalized_rp.toFixed(2),
      [r.wins, r.losses, r.ties].join("–"),
      r.matches_played ? (r.total_score / r.matches_played).toFixed(2) : "—",
      r.opr.toFixed(2),
    );
  }
  const alliance = table("Alliance selection", ["Seed", "Captain", "Partner"]);
  p.pairs.forEach(([a, b], index) =>
    alliance("A" + (index + 1), member(a), b ? member(b) : "Solo"),
  );

  const columns = [
    "Match",
    "Red alliance",
    "Blue alliance",
    "Red",
    "Blue",
    "Winner",
  ];
  const winner = (red: number, blue: number) =>
    red === blue ? "Tie" : red > blue ? "Red" : "Blue";
  const qual = table(
    "Qualification results",
    columns,
    "* Surrogate appearance, excluded from the robot’s ranking.",
  );
  e.schedule.forEach((m, index) => {
    const ids = (side: number[]) =>
      side
        .map((n) => robot(n).id + (m.surrogates.includes(n) ? "*" : ""))
        .join(" / ");
    if (m.result)
      qual(
        "Q" + (index + 1),
        ids(m.red),
        ids(m.blue),
        m.result.red,
        m.result.blue,
        winner(m.result.red, m.result.blue),
      );
  });
  const format =
    p.kind === "single" ? "Single elimination" : "Double elimination";
  const final = !p.extended
    ? "Single final"
    : p.kind === "single"
      ? "Best of three"
      : "Bracket reset";
  const elim = table(
    "Elimination results",
    columns,
    format + " · " + final + " · Tied matches are listed with their replays.",
  );
  for (const m of p.rows) {
    const side = (seed: number) =>
      "A" +
      seed +
      " · " +
      p.pairs[seed - 1].map((n) => robot(n).id).join(" / ");
    for (const score of m.history)
      elim(
        score.label,
        side(m.red!),
        side(m.blue!),
        score.red,
        score.blue,
        winner(score.red, score.blue),
      );
  }
  add(
    "footer",
    "ORCA  /  " + status + "  ·  Exported " + new Date().toUTCString(),
  );
  const file = new Blob(["<!doctype html>\n", doc.documentElement.outerHTML], {
    type: "text/html;charset=utf-8",
  });
  const link = document.createElement("a");
  link.href = URL.createObjectURL(file);
  const name = e.name.replace(/[^\p{L}\p{N}_-]+/gu, "-").slice(0, 80);
  link.download = `ORCA-${e.date}-${name}-${status}.html`;
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 30000);
}
