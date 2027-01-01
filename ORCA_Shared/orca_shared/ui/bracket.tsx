import { useLayoutEffect, useRef } from "react";
import type { Tournament, ElimMatch, Playoff } from "./session";

function Name({
  text,
  width,
  x,
  y,
}: {
  text: string;
  width: number;
  x: number;
  y: number;
}) {
  const ref = useRef<SVGTextElement>(null);
  useLayoutEffect(() => {
    const label = ref.current!;
    function fit() {
      label.removeAttribute("textLength");
      if (label.getComputedTextLength() > width)
        label.setAttribute("textLength", String(width));
    }
    fit();
    document.fonts.ready.then(() => {
      if (ref.current === label) fit();
    });
  }, [text, width]);
  return (
    <text ref={ref} x={x} y={y} lengthAdjust="spacingAndGlyphs">
      {text}
    </text>
  );
}
export function AlliancePair({
  e,
  pair,
  width = 375,
}: {
  e: Tournament;
  pair: (number | null)[];
  width?: number;
}) {
  return (
    <>
      {pair.map((n, j) => {
        const robot = n ? e.robots[n - 1] : null;
        return (
          <g key={j} transform={"translate(0 " + (j * 59 - 34) + ")"}>
            {robot ? (
              <g className="bracket-robot">
                <text fontSize="24">{robot.id}</text>
                <g fontSize="19">
                  <Name text={robot.name} x={153} y={0} width={width - 153} />
                  <g fill="#c5cfde">
                    <Name text={robot.team} x={0} y={26} width={width} />
                  </g>
                </g>
              </g>
            ) : (
              <text fontSize="24" y="12">
                —
              </text>
            )}
          </g>
        );
      })}
      {pair.length === 1 && (
        <text fontSize="22" y="37" fill="#c5cfde">
          SOLO
        </text>
      )}
    </>
  );
}

type Point = [number, number];

// Column and row positions in the upper and lower brackets.
const double8: Point[] = [
  [0, 135],
  [0, 240],
  [0, 345],
  [0, 450],
  [0, 700],
  [0, 920],
  [1, 187],
  [1, 397],
  [1, 700],
  [1, 920],
  [2, 810],
  [2, 292],
  [3, 675],
];
const double4: Point[] = [
  [0, 200],
  [0, 440],
  [0, 800],
  [1, 320],
  [1, 670],
];
function layout(p: Playoff, m: ElimMatch): Point {
  const n = Number(m.key.slice(-1)),
    large = p.count > 4;
  if (m.key.startsWith("M"))
    return (large ? double8 : p.count > 2 ? double4 : [[0, 540] as Point])[
      Number(m.key.slice(1)) - 1
    ];
  if (m.key.startsWith("QF")) return [0, 210 + 225 * (n - 1)];
  if (m.key.startsWith("SF")) return [large ? 1 : 0, n === 1 ? 322 : 772];
  if (m.key === "P3") return [large ? 1 : 0, 970];
  return [
    p.kind === "double"
      ? large
        ? 4
        : p.count > 2
          ? 2
          : 1
      : large
        ? 2
        : p.count > 2
          ? 1
          : 0,
    540 + (n - 1) * (large && p.kind === "double" ? 115 : 158),
  ];
}
export function slot(n: number | null, ref: number | string) {
  if (n) return "ALLIANCE " + n;
  return (
    (String(ref)[0] === "W" ? "Winner of " : "Loser of ") + String(ref).slice(1)
  );
}
export function isConditionalFinal(p: Playoff, m: ElimMatch) {
  return (
    m.key === (p.kind === "double" ? "F2" : "F3") &&
    !m.ready &&
    !m.history.length &&
    !m.skipped
  );
}

export function Bracket({
  e,
  onField,
  onDeck,
  assets = "/",
}: {
  e: Tournament;
  onField?: string | number | null;
  onDeck?: string | number;
  assets?: string;
}) {
  const p = e.playoff!,
    compact = p.kind === "double" && p.count > 4;
  const rows = p.rows.filter((m) => !m.skipped);
  const positions = rows.map((m) => layout(p, m));
  const cols = 1 + Math.max(...positions.map(([x]) => x));
  const step = 1400 / cols,
    w = Math.min(480, step - 34),
    h = compact ? 84 : 134;
  const coords = positions.map(([x, y]) => [step * (x + 0.5) + 10, y]);
  const size = compact ? 16 : 25;
  return (
    <svg
      className="bracket"
      viewBox="0 0 1920 1080"
      role="img"
      aria-label="Elimination bracket"
    >
      <text x="30" y="57" fontSize="53">
        {p.started
          ? "ELIMINATION BRACKET"
          : `BRACKET PREVIEW - ${p.rows.length} ${p.rows.length === 1 ? "MATCH" : "MATCHES"}`}
      </text>
      <text x="1660" y="52" fontSize="36" fill="#ffcc00" textAnchor="middle">
        ALLIANCES
      </text>
      <image
        x={coords.at(-1)![0] - 180}
        y="82"
        width="360"
        height="365"
        href={assets + e.game.toLowerCase() + "_logo.png"}
      />
      {p.pairs.map((pair, i) => (
        <g
          key={i}
          transform={"translate(1460 " + (134 + i * 123) + ")"}
          fontSize="26"
        >
          {i > 0 && <path d="M0 -62H435" stroke="#414854" strokeWidth="2" />}
          <text fill="#ffcc00" y="9">
            A{i + 1}
          </text>
          <g transform="translate(52 0)">
            <AlliancePair e={e} pair={pair} />
          </g>
        </g>
      ))}
      {rows.map((m, i) => {
        const [x, y] = coords[i];
        if (m.key === "P3") return null;
        if (m.key === "F2" || m.key === "F3")
          return (
            <path
              key={i}
              stroke="#68717a"
              strokeWidth="5"
              d={`M${x} ${coords[i - 1][1] + h / 2}V${y - h / 2}`}
            />
          );
        return m.sources.map((ref, j) => {
          if (typeof ref !== "string" || ref.startsWith("L")) return null;
          const [a, b] =
            coords[rows.findIndex((r) => (r.base ?? r.key) === ref.slice(1))];
          return (
            <line
              key={j}
              x1={a + w / 2 - 2}
              y1={b}
              x2={x - w / 2 + 2}
              y2={y}
              stroke="#68717a"
              strokeWidth="5"
            />
          );
        });
      })}
      {rows.map((m, i) => {
        const [x, y] = coords[i],
          current = m.key === onField,
          queued = current || m.key === onDeck,
          matchLabel = queued ? m.next : m.label,
          last = queued ? undefined : m.history.at(-1);
        const background = last
          ? m.replay
            ? "#66532b"
            : last.red > last.blue
              ? "#5b2324"
              : "#1d2959"
          : "#464a50";
        const score = last ? last.red + "–" + last.blue : "–";
        return (
          <g
            key={m.key}
            aria-current={current || undefined}
            data-on-deck={m.key === onDeck || undefined}
            transform={"translate(" + x + " " + y + ")"}
            textAnchor="middle"
            className={
              isConditionalFinal(p, m) ? "conditional-final" : undefined
            }
          >
            <rect
              x={-w / 2}
              y={-h / 2}
              width={w}
              height={h}
              rx={h * 0.15}
              fill={background}
            />
            <text
              x={-w * 0.39}
              y={size * 0.34}
              fontSize={Math.min(size * 1.18, (w * 0.31) / matchLabel.length)}
            >
              {matchLabel}
            </text>
            {[m.red, m.blue].map((n, j) => {
              const label = slot(n, m.sources[j]);
              return (
                <g key={j}>
                  {!last && (
                    <rect
                      x={-w * 0.28}
                      y={j ? 0 : -h / 2}
                      width={w * 0.55}
                      height={h / 2}
                      fill={j ? "#1c20a4" : "#a51b1b"}
                    />
                  )}
                  <text
                    x={last ? -w * 0.035 : 0}
                    y={(j ? 1 : -1) * h * (last ? 0.145 : 0.25) + size * 0.3}
                    fontSize={Math.min(size, (w * 0.87) / label.length)}
                  >
                    {label}
                  </text>
                </g>
              );
            })}
            <text
              x={last ? w * 0.355 : w * 0.385}
              y={size * 0.34}
              fontSize={Math.min(size * 1.14, (w * 0.37) / score.length)}
            >
              {score}
            </text>
          </g>
        );
      })}
    </svg>
  );
}
