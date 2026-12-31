import { useEffect, useRef, useState } from "react";

export const displays = {
  info: "Info",
  field: "Field",
  pit: "Pit",
  queue: "Queueing",
};
const route = location.pathname.split("/")[1] as keyof typeof displays;
export const display = Object.hasOwn(displays, route) ? route : null;
type Score = {
  values: Record<string, number>;
  total: number;
  rp: number;
  indicators: [string, boolean][];
  breakdown: (string | number | boolean | null)[][];
};
export type Robot = { id: string; team: string; name: string; status: string };
export type Entry = Robot & {
  rank: number;
  newRank: number;
  surrogate: boolean;
};
export type MatchRow = {
  red: number[];
  blue: number[];
  surrogates: number[];
  result: null | { red: number; blue: number; editable: boolean };
};
export type Rank = {
  number: number;
  rank: number;
  wins: number;
  losses: number;
  ties: number;
  normalized_rp: number;
  matches_played: number;
  total_score: number;
  opr: number;
};
export type EventInfo = {
  uid: string;
  name: string;
  date: string;
  game: string;
  test: boolean;
};
export type ElimMatch = {
  key: string;
  base: string;
  label: string;
  next: string;
  sources: (string | number)[];
  red: number | null;
  blue: number | null;
  ready: boolean;
  editable: boolean;
  skipped: boolean;
  replay: boolean;
  history: { label: string; red: number; blue: number }[];
  series: number[] | null;
};
export type Playoff = {
  count: number;
  pairs: number[][];
  captain: number | null;
  soloAvailable: boolean;
  autoSeeds: number[];
  available: number[];
  declined: number[];
  dropped: number[];
  full: boolean;
  undo: boolean;
  finalized: boolean;
  started: boolean;
  locked: boolean;
  kind: "single" | "double";
  extended: boolean;
  bronze: boolean;
  rows: ElimMatch[];
  podium: number[][] | null;
};
export type Tournament = EventInfo & {
  location: string;
  description: string;
  eventId: string;
  robots: Robot[];
  playoff: Playoff | null;
  schedule: MatchRow[];
  rankings: Rank[];
  metrics: null | {
    mode: string;
    batches: number;
    iterations: number;
    total_matches: number;
    back_to_back_cases: number;
    repeat_partner_cases: number;
    repeat_opponent_cases: number;
    minimum: number;
    maximum: number;
  };
};
type ResultCard = Record<
  "red" | "blue",
  { teams: number[]; total: number; points: [string, number][] }
> & { number: number | string; label: string };
export type State = {
  held?: boolean;
  recent?: ResultCard[];
  posted?: ResultCard;
  animationElapsed?: number;
  resultAnimations: boolean;
  saved: (EventInfo & { archived: boolean })[];
  folder?: { path: string; fixed: boolean; default: boolean };
  event: Tournament | null;
  number: number | string | null;
  elim?: {
    label: string;
    red: number;
    blue: number;
    series: number[] | null;
    steps: Record<string, string> | null;
    progression: [string, string][];
  };
  editing: boolean;
  busy: boolean;
  generation?: { completed: number; total: number } | null;
  lineup: Record<string, Entry[]>;
  stage: string;
  game: string;
  run: string;
  revision: number;
  duration: number;
  untilStart: number | null;
  scores: Record<string, Score> | null;
  controls: number;
};
export type Send = (action: string, args?: Record<string, unknown>) => void;

export function useSession() {
  const socket = useRef<WebSocket | null>(null);
  const seq = useRef(0);
  const [state, setState] = useState<State>();
  const [online, setOnline] = useState(false);
  const [pair, setPair] = useState(false);
  const [error, setError] = useState("");
  const [start, setStart] = useState(0);
  const [now, setNow] = useState(performance.now());
  useEffect(() => {
    let closed = false,
      timing = false,
      retry = 0,
      received = 0;
    function connect() {
      const ws = new WebSocket(
        "ws://" + location.host + "/ws/" + (display ?? "control"),
      );
      socket.current = ws;
      ws.onmessage = (e) => {
        if (ws !== socket.current) return;
        const data = JSON.parse(e.data);
        if (data.backup || data.desktop) {
          const link = document.createElement("a");
          const file = data.desktop
            ? new Blob(
                [Uint8Array.from(atob(data.desktop), (ch) => ch.charCodeAt(0))],
                { type: "application/zip" },
              )
            : new Blob([JSON.stringify(data.backup, null, 2)], {
                type: "application/json",
              });
          link.href = URL.createObjectURL(file);
          link.download = data.desktop
            ? "desktop-qualifications.zip"
            : "orca-" + data.backup.event.uid + ".json";
          link.click();
          setTimeout(() => URL.revokeObjectURL(link.href), 1000);
          return;
        }
        if (data.error) {
          sessionStorage.removeItem("pair");
          setError(data.error);
          return;
        }
        if (data.pair) {
          setPair(true);
          const code = sessionStorage.getItem("pair");
          if (code) ws.send(JSON.stringify({ code }));
          return;
        }
        received = performance.now();
        setPair(false);
        setOnline(true);
        timing = data.stage === "running" || data.stage === "countdown";
        setStart(received + 1000 * data.untilStart);
        setNow(received);
        setState(data);
      };
      ws.onclose = () => {
        if (closed || ws !== socket.current) return;
        setOnline(false);
        retry = window.setTimeout(connect, 1000);
      };
    }
    function sync() {
      const ws = socket.current;
      if (ws?.readyState === WebSocket.OPEN && received) {
        setOnline(false);
        ws.send(JSON.stringify({ action: "sync" }));
      }
    }
    connect();
    const tick = setInterval(() => {
      if (timing) setNow(performance.now());
      if (received && performance.now() - received > 10000) {
        received = 0;
        setOnline(false);
        socket.current?.close();
      }
    }, 100);
    document.addEventListener("visibilitychange", sync);
    return () => {
      closed = true;
      clearTimeout(retry);
      clearInterval(tick);
      socket.current?.close();
      document.removeEventListener("visibilitychange", sync);
    };
  }, []);
  const send: Send = (action, args = {}) => {
    if (!online || !state || socket.current?.readyState !== WebSocket.OPEN)
      return;
    const { revision, stage, run } = state;
    setError("");
    socket.current.send(
      JSON.stringify({
        action,
        revision,
        stage,
        run,
        seq: ++seq.current,
        ...args,
      }),
    );
  };
  function login(code: string) {
    sessionStorage.setItem("pair", code);
    setError("");
    if (socket.current?.readyState === WebSocket.OPEN)
      socket.current.send(JSON.stringify({ code }));
  }
  const remaining =
    state?.stage === "running"
      ? Math.max(0, Math.ceil(state.duration + (start - now) / 1000))
      : state?.stage === "preview"
        ? state.duration
        : 0;
  const timer =
    state?.stage === "countdown"
      ? String(Math.max(1, Math.min(3, Math.ceil((start - now) / 500))))
      : Math.floor(remaining / 60) +
        ":" +
        String(remaining % 60).padStart(2, "0");
  return { state, online, pair, error, login, send, timer, remaining };
}

export function useCues(
  state: State | undefined,
  remaining: number,
  online: boolean,
) {
  const audio = useRef<HTMLAudioElement[]>([]);
  const [enabled, enable] = useState(false);
  const previous = useRef("");
  const [failed, fail] = useState(false);
  function toggle() {
    if (enabled) {
      audio.current.forEach((cue) => cue.pause());
      enable(false);
      return;
    }
    fail(false);
    audio.current = ["Match_Start", "Warning", "Match_End"].map(
      (name) => new Audio("/" + name + ".mp3"),
    );
    Promise.all(
      audio.current.map(async (a) => {
        a.volume = 0;
        await a.play();
        a.pause();
        a.currentTime = 0;
        a.volume = 1;
      }),
    )
      .then(() => enable(true))
      .catch(() => fail(true));
  }
  useEffect(() => {
    const key = state?.run + "-" + state?.stage + "-" + remaining;
    const old = previous.current;
    previous.current = online ? key : "";
    if (!enabled || !old || key === old || !online || !state) return;
    let index = -1;
    if (state.stage === "running") {
      if (old.includes("countdown")) index = 0;
      if ([10, 5].includes(remaining)) index = 1;
    }
    if (state.stage === "calculating" && old.includes("running")) index = 2;
    if (index >= 0)
      audio.current[index].play().catch(() => {
        fail(true);
        enable(false);
      });
  }, [state, remaining, online, enabled]);
  return {
    toggle,
    label: failed ? "Retry sound" : enabled ? "Sound on" : "Sound off",
  };
}
