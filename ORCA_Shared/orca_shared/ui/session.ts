import { useEffect, useRef, useState } from "react";

export const displays = {
  info: "Automatic",
  field: "Field",
  pit: "Pit",
  queue: "Queue",
};
export type Display = keyof typeof displays;
const path = location.pathname.split("/").filter(Boolean);
export const hostedId = path[0]?.startsWith("ORC-") ? path[0] : "";
const role = path[hostedId ? 1 : 0] || "control";
export const isInfo = role === "info";
export const isInspection = role === "inspection";
export const displayKey = hostedId ? "display-" + hostedId : "display";
const pairingKey = isInspection ? "inspection-pair" : "pair";
if (!hostedId && isInspection && location.hash) {
  sessionStorage.setItem(pairingKey, location.hash.slice(1));
  history.replaceState(null, "", "/inspection");
}
if (isInfo && Object.hasOwn(displays, location.hash.slice(1))) {
  sessionStorage.setItem(displayKey, location.hash.slice(1));
  history.replaceState(null, "", location.pathname);
}
if (hostedId && location.hash) history.replaceState(null, '', location.pathname);
type Score = {
  values: Record<string, number>;
  total: number;
  rp: number;
  indicators: [string, boolean][];
  breakdown: (string | number | boolean | null)[][];
};
export type Robot = {
  id: string;
  team: string;
  name: string;
  status: string;
  checks?: number[];
};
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
  hosted?: {
    invites: {role:string; code:string; qr:string; url:string}[];
    recovery:boolean;
    correction:boolean;
  };
  live?: {last:string|null; pending:boolean; busy:boolean; error:string|null} | null;
  venue?: {
    origin: string;
    platforms?: string[];
    savedCode?: string | null;
    live: boolean;
    busy: boolean;
    catalog: null | {dev:boolean; reason?:string; events: {id:string; public_id?:string; name:string; game:string; date:string; test:boolean}[]};
    link: null | {origin:string; target:string; revision?:number; status?:string; note?:string};
  };
  invitation?: { code: string; qr: string; url: string };
  inspecting?: string;
  inProgress?: string[];
  display?: Display;
  projected?: boolean;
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
      const endpoint = hostedId ? "/ws/" + hostedId + "/" + role + "/" : "/ws/" + role;
      const ws = new WebSocket((location.protocol === "https:" ? "wss://" : "ws://") +
        location.host + endpoint);
      socket.current = ws;
      let restoring: string | null = null;
      let attemptedPairing = false;
      ws.onopen = () => {
        const view = sessionStorage.getItem(displayKey);
        if (
          isInfo &&
          view &&
          view !== "info" &&
          Object.hasOwn(displays, view)
        ) {
          restoring = view;
          ws.send(JSON.stringify({ action: "sync", view }));
        }
      };
      ws.onmessage = (e) => {
        if (ws !== socket.current) return;
        const data = JSON.parse(e.data);
        // Avoid flashing Automatic match coverage before the saved view arrives.
        if (restoring && data.display && data.display !== restoring) return;
        restoring = null;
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
          if (data.error.includes("pairing code"))
            sessionStorage.removeItem(pairingKey);
          setError(data.error);
          return;
        }
        if (data.pair) {
          setState(undefined);
          setPair(true);
          const code = sessionStorage.getItem(pairingKey);
          if (code && !attemptedPairing) ws.send(JSON.stringify({ code }));
          attemptedPairing = true;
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
      ws.onclose = (e) => {
        if (closed || ws !== socket.current) return;
        setOnline(false);
        if (hostedId && e.code === 4001) {
          location.replace("/events/" + hostedId + "/");
          return;
        }
        if (hostedId && e.code === 4003) {
          location.reload();
          return;
        }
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
    sessionStorage.setItem(pairingKey, code);
    setError("");
    if (socket.current?.readyState === WebSocket.OPEN)
      socket.current.send(JSON.stringify({ code }));
  }
  // A disconnected countdown still crosses the start boundary locally.
  const projected = state?.stage === "countdown" && now >= start
    ? {...state, stage:"running" as const} : state;
  const remaining =
    projected?.stage === "running"
      ? Math.max(0, Math.ceil(projected.duration + (start - now) / 1000))
      : state?.stage === "preview"
        ? state.duration
        : 0;
  const timer =
    projected?.stage === "countdown"
      ? String(Math.max(1, Math.min(3, Math.ceil((start - now) / 500))))
      : Math.floor(remaining / 60) +
        ":" +
        String(remaining % 60).padStart(2, "0");
  return { state:projected, online, pair, error, login, send, timer, remaining };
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
