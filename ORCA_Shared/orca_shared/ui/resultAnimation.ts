import { useEffect, useLayoutEffect, useRef, useState } from "react";
import type { State } from "./session";

export function outcome(s: State) {
  const { red, blue } = s.scores!;
  return red.total === blue.total
    ? "tie"
    : red.total > blue.total
      ? "red"
      : "blue";
}

type Clips = Record<ReturnType<typeof outcome>, { src: string; ms: number }>;
// The Overload GIFs each contain 240 frames at 30 ms per frame.
const overload: Clips = {
  red: { src: "/Overload_Red_Wins.gif", ms: 7200 },
  blue: { src: "/Overload_Blue_Wins.gif", ms: 7200 },
  tie: { src: "/Overload_Tie.gif", ms: 7200 },
};
const games: Record<string, Clips> = { OVERLOAD: overload, LIFTOFF: overload };

// Queue displays follow the same reveal time without loading the GIFs.
export function useResultRevealed(s: State) {
  const id = s.run + ":" + s.revision;
  const [finished, setFinished] = useState<string>();
  const remaining =
    s.posted && s.animationElapsed !== undefined
      ? (games[s.game]?.[outcome(s)].ms ?? 0) - s.animationElapsed
      : 0;
  useEffect(() => {
    if (remaining <= 0 || finished === id) return;
    const timer = window.setTimeout(() => setFinished(id), remaining);
    return () => clearTimeout(timer);
  }, [id, remaining, finished]);
  return remaining <= 0 || finished === id;
}

// Cache compressed bytes, not running images. A new URL starts each post at frame one.
const files = new Map<string, Promise<Blob>>();
function load(src: string) {
  const cached = files.get(src);
  if (cached) return cached;
  const request = fetch(src)
    .then((response) => {
      if (!response.ok) throw new Error(src);
      return response.blob();
    })
    .catch((error) => {
      files.delete(src);
      throw error;
    });
  files.set(src, request);
  return request;
}

export function useResultAnimation(s: State, stage: string) {
  const clips = s.resultAnimations ? games[s.game] : undefined;
  const previous = useRef(s.stage);
  const [animation, setAnimation] = useState<{ url?: string; src: string }>();
  const clip = stage === "results" ? clips?.[outcome(s)] : undefined;
  const active = stage !== "idle";
  useEffect(() => {
    if (active && clips)
      for (const { src } of Object.values(clips)) load(src).catch(() => {});
  }, [active, clips]);

  useLayoutEffect(() => {
    const posted = previous.current === "calculating" && s.stage === "results";
    previous.current = s.stage;
    if (!posted || !clip || s.held) return;
    let url: string | undefined;
    let cancelled = false;
    setAnimation({ src: clip.src });
    const finish = () => {
      cancelled = true;
      setAnimation(undefined);
    };
    let timer = window.setTimeout(finish, 3000);
    load(clip.src).then(
      (blob) => {
        if (cancelled) return;
        clearTimeout(timer);
        url = URL.createObjectURL(blob);
        setAnimation({ url, src: clip.src });
        timer = window.setTimeout(finish, clip.ms);
      },
      () => {
        if (!cancelled) finish();
      },
    );
    return () => {
      clearTimeout(timer);
      if (url) URL.revokeObjectURL(url);
      finish();
    };
  }, [s.stage, s.run, clip]);
  return { animation, skip: () => setAnimation(undefined) };
}
