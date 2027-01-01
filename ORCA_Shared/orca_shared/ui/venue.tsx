import { useRef, useState } from "react";
import type { State, Send } from "./session";

export function Venue({venue, send, publish=false, source}: {
  venue: State["venue"]; send: Send; publish?: boolean; source?: string;
}) {
  const [code, setCode] = useState(publish ? venue?.savedCode || "" : "");
  const [selected, setSelected] = useState("");
  const [searched, setSearched] = useState(false);
  if (!venue) return <p>Use Control on the venue PC at localhost to transfer events.</p>;
  if (publish && venue.live) return <p>Live sync publishes finalized results automatically.
    Check the sync indicator above for progress or disconnect to publish manually.</p>;
  const {link, catalog, busy, platforms} = venue;
  const origin = (publish && link?.origin) || selected || venue.origin;
  const codePath = !publish ? "/my-teams-events/" : link
    ? "/events/" + link.target + "/venue/"
    : "/venue/offline/" + source + "/";
  const ready = /^(?:[a-z0-9]{4}-){2}[a-z0-9]{4}$|^[a-z0-9]{12}$/i.test(code.trim()) && !busy;
  const transfer = (operation:string, target?:string) => {
    if (operation === "list") setSearched(true);
    send("venue",{operation, code, target, platform:origin});
  };
  return <div className="sheet">
    {link?.revision && <p>
      Last submission · Revision {link.revision} · {link.status} {link.note}
      {" "}<a href={origin + "/events/" + link.target + "/"} target="_blank" rel="noreferrer">View on platform ↗</a>
    </p>}
    {publish && <p>{link ? "Submit to the linked event. Changes require administrator review." :
      "Create an offline event for administrator review."} The platform receives event details, robot and team names, eligibility, schedule and results.</p>}
    {!publish && <p>On the event page, choose Start event, then Connect local server. Downloading starts live sync, closes registration and enables automatic publication when you finalize.</p>}
    {platforms && platforms.length > 1 && !(publish && link) ?
      <label>Platform
        <select value={origin} disabled={busy} onChange={e=>{
          setSelected(e.target.value);
          setCode("");
          setSearched(false);
        }}>
          {platforms.map(url=><option key={url} value={url}>
            {url.endsWith(":8101") ? "Dev" : "Standard"} · {url}
          </option>)}
        </select>
      </label> : <p>Platform · {origin}</p>}
    <div className="strip">
      <a target="_blank" rel="noreferrer" href={origin+codePath}>Get venue code ↗</a>
      <input aria-label="Venue code" autoComplete="off" type="text" spellCheck={false} value={code}
        disabled={busy} placeholder="XXXX-XXXX-XXXX" onChange={e=>{setCode(e.target.value); setSearched(false);}} />
      {publish ? <>
        <button disabled={!ready} className="go" onClick={()=>{
          if(confirm("Send finalized results to "+origin+"?")) transfer("publish");
        }}>Submit results</button>
        {link?.revision && <button disabled={!ready} onClick={()=>transfer("status")}>Check status</button>}
      </> : <button disabled={!ready} onClick={()=>transfer("list")}>FIND EVENT</button>}
      {busy && <b>Transferring…</b>}
    </div>
    {!publish && searched && catalog && <>
      {catalog.dev && <b>Development platform</b>}
      {!catalog.events.length && <p>{catalog.reason || "This event is unavailable for download."}</p>}
      {catalog.events.map(item=><div className="saved" key={item.id}>
        <b>{item.name}</b><span>{item.public_id || item.game + " · " + item.date} {item.test && "· TEST"}</span>
        <button disabled={!ready} onClick={()=>transfer("download",item.id)}>Download</button>
      </div>)}
    </>}
  </div>;
}


export function LiveControl({state,send,online}:{state:State;send:Send;online:boolean}) {
  const panel = useRef<HTMLDialogElement>(null);
  const [code,setCode] = useState("");
  const {venue, live, event} = state;
  const link = venue?.link;
  if (!event || (!link && !live)) return null;
  if (link?.revision) return <a href={link.origin+"/events/"+link.target+"/"} target="_blank"
    rel="noreferrer">Results · {link.status}</a>;
  const label = !live ? "Live sync" : live.error ? "⚠ Sync behind" :
    live.pending ? "Sync pending" : "Live · Synced";
  if (!link) return <b>{label}</b>;
  const command = (operation:string) => {
    send("live", {operation, code});
    setCode("");
    panel.current?.close();
  };
  return <>
    <button disabled={!online} className={live?.error ? "sync-warning" : ""}
      onClick={()=>{setCode(venue?.savedCode || "");panel.current?.showModal();}}>{label}</button>
    <dialog ref={panel} className="sync-panel">
      <h2>Live synchronization</h2>
      <p>{event.name} · {event.eventId}</p>
      <p>{link.origin}</p>
      {live && <>
        <p>Last successful update · {live.last ? new Date(live.last).toLocaleString() : "Waiting for first update"}</p>
        {live.error && <p className="sync-error">{live.error} Retrying automatically. Local play can continue.</p>}
        <a href={link.origin+"/events/"+link.target+"/"} target="_blank" rel="noreferrer">View event ↗</a>
        <div className="sync-actions">
          <button disabled={!online || live.busy} onClick={()=>command("retry")}>Sync now</button>
          <button disabled={!online} onClick={()=>command("disconnect")}>Disconnect</button>
        </div>
        <p>Disconnecting stops future updates. The last snapshot stays public.</p>
      </>}
      {(!live || live.error) && <>
        <p>Connecting closes registration for this event and shares saved scores publicly.
          Finalizing publishes results automatically. Keep the event open until publication completes.</p>
        <a href={link.origin+"/events/"+link.target+"/venue/"} target="_blank" rel="noreferrer">Get venue code ↗</a>
        <input aria-label="Live venue code" autoComplete="off" spellCheck={false}
          placeholder="XXXX-XXXX-XXXX" value={code} onChange={e=>setCode(e.target.value)} />
        <button disabled={!online || !/^(?:[a-z0-9]{4}-){2}[a-z0-9]{4}$|^[a-z0-9]{12}$/i.test(code.trim())}
          onClick={()=>command("connect")}>{live ? "Reconnect" : "Connect live"}</button>
      </>}
      <button onClick={()=>{setCode("");panel.current?.close()}}>Close</button>
    </dialog>
  </>;
}
