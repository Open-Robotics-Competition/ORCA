import { createRoot } from "react-dom/client";
import { Bracket } from "../ORCA_Shared/orca_shared/ui/bracket";
import "./display.css";

const board = document.getElementById("event-board")!;
const tabs = Array.from(board.querySelectorAll<HTMLButtonElement>('[role="tab"]:not([hidden]):enabled'));
const updates = document.getElementById("live-updates");
if (updates) {
  const refresh = updates.querySelector("button")!;
  const offline = document.getElementById("site-delay")!;
  const delayed = document.getElementById("venue-delay")!;
  async function check() {
    if (refresh.disabled) return;
    refresh.disabled = true;
    try {
      const response = await fetch("?check=1", {cache:"no-store", signal:AbortSignal.timeout(10000)});
      if (!response.ok) throw new Error();
      if (response.redirected) {
        location.replace(response.url);
        return;
      }
      const status = await response.json();
      offline.hidden = true;
      delayed.hidden = !status.delayed;
      if (status.sequence !== updates!.dataset.sequence) location.reload();
    } catch {
      offline.hidden = false;
    } finally {
      refresh.disabled = false;
    }
  }
  refresh.onclick = check;
  window.setInterval(check, 30000);
}
const assets = new URL(".", (document.currentScript as HTMLScriptElement).src).href;
let drawn = false;

function select(active: HTMLButtonElement) {
  if (!board.hidden) history.replaceState(null, "", "#" + active.getAttribute("aria-controls"));
  for (const tab of tabs) {
    const panel = document.getElementById(tab.getAttribute("aria-controls")!)!;
    const selected = tab === active;
    panel.hidden = !selected;
    tab.id = "tab-" + panel.id;
    panel.setAttribute("aria-labelledby", tab.id);
    tab.setAttribute("aria-selected", String(selected));
    tab.tabIndex = selected ? 0 : -1;
    // SVG label fitting needs a visible diagram.
    if (selected && panel.id === "bracket" && !drawn) {
      const data = JSON.parse(document.getElementById("info-data")!.textContent!);
      createRoot(document.getElementById("diagram")!).render(<Bracket e={data} assets={assets} />);
      drawn = true;
    }
  }
}

tabs.forEach((tab, i) => {
  tab.onclick = () => select(tab);
  tab.onkeydown = (event) => {
    const next = { ArrowLeft: i - 1, ArrowRight: i + 1, Home: 0, End: tabs.length - 1 }[event.key];
    if (next === undefined) return;
    event.preventDefault();
    const target = tabs[(next + tabs.length) % tabs.length];
    select(target);
    target.focus();
  };
});
select(tabs.find(t => t.getAttribute("aria-controls") === location.hash.slice(1)) || tabs[0]);

const expand = document.getElementById("expand-board")!;
if (document.fullscreenEnabled) {
  expand.hidden = false;
  expand.onclick = () => document.fullscreenElement ? document.exitFullscreen() : board.requestFullscreen();
  document.onfullscreenchange = () => {
    expand.textContent = document.fullscreenElement ? "Exit fullscreen" : "Fullscreen";
  };
}
