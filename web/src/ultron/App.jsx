import { useCallback, useEffect, useMemo, useState } from "react";
import { get, post } from "../api.js";
import { Icon, Ring } from "./parts.jsx";
import { Login, Welcome } from "./Door.jsx";
import Home from "./Home.jsx";
import Talk, { isAsking } from "./Talk.jsx";
import Connections from "./Connections.jsx";
import Memory from "./Memory.jsx";
import Safety from "./Safety.jsx";
import Settings from "./Settings.jsx";

const PAGES = { home: "Home", talk: "Talk", connect: "Connections", memory: "Memory", safety: "Safety", settings: "Settings" };

export default function App() {
  const [door, setDoor] = useState(null);
  const [info, setInfo] = useState(null);
  const [page, setPage] = useState("home");
  const [feed, setFeed] = useState([]);
  const [state, setState] = useState("idle");
  const [error, setError] = useState("");
  const load = useCallback(() => get("/ultron").then((data) => { setInfo(data); setFeed(data.feed); setState(data.state); }).catch((e) => { if (e.status === 401) knock(); else setError(e.message); }), []); // eslint-disable-line
  const knock = useCallback(() => get("/ultron/door").then(setDoor).catch((e) => setError(e.message)), []);
  const update = useMemo(() => Object.assign((data) => setInfo(data), { reload: () => load() }), [load]);
  useEffect(() => { knock(); }, [knock]);

  const open = door && !door.closed;
  useEffect(() => {
    if (!open) return;
    const stream = new EventSource("/api/ultron/events");
    stream.onopen = load; // also after a lost connection
    stream.onmessage = ({ data }) => {
      const e = JSON.parse(data);
      if (e.type === "state") setState(e.state);
      else if (e.type === "status") load();
      else if (e.type === "new_chat") { setFeed([]); setInfo((i) => i && { ...i, sources: [] }); }
      else if (e.type === "answered") setFeed((all) => all.map((x) => (x.id === e.id ? { ...x, done: e.done } : x)));
      else {
        setFeed((all) => [...all, e]);
        if (e.type === "reply") setInfo((i) => i && { ...i, sources: e.sources });
        if (e.type === "you" || e.type === "confirm") setPage("talk");
      }
    };
    return () => stream.close();
  }, [open, load]);
  useEffect(() => { // connections and downloads change by themselves
    if (!info || !(info.models.busy || info.servers.some((s) => s.state === "connecting"))) return;
    const timer = setTimeout(load, 1500);
    return () => clearTimeout(timer);
  }, [info, load]);

  const lock = () => post("/ultron/lock", {}).then(() => { setInfo(null); setFeed([]); setPage("home"); knock(); }).catch((e) => setError(e.message));
  const asking = isAsking(feed);
  const inside = open && info?.prefs.welcomed;
  const shared = { info, feed, state, asking, setError, go: setPage };

  return (
    <div className={`window ${inside ? "" : "outside"}`}>
      <div className="grip pywebview-drag-region" />
      <button className="close" aria-label="Hide to the tray" onClick={() => post("/ultron/hide", {})}><Icon name="close" /></button>
      {door?.closed && <Login door={door} onOpen={knock} />}
      {open && info && !info.prefs.welcomed && <Welcome info={info} update={update} />}
      {!door && <p className="wait">{error || "Starting"}</p>}
      {inside && <>
        <aside>
          <div className="brand"><Ring state={state} /><strong>{info.prefs.name}</strong></div>
          <nav aria-label="Pages">{Object.entries(PAGES).map(([key, name]) => <button key={key} aria-current={page === key ? "page" : undefined} onClick={() => setPage(key)}><Icon name={key} /><span>{name}</span>{key === "talk" && asking && page !== "talk" && <i title="Waiting for your yes or no" />}</button>)}</nav>
          <div className="below">
            {feed.length > 0 && <button onClick={() => post("/ultron/do", { action: "new" }).then(() => setPage("talk"))}><Icon name="plus" /><span>New chat</span></button>}
            {info.password && <button onClick={lock}><Icon name="lock" /><span>Lock</span></button>}
          </div>
        </aside>
        <div className="stage">
          {error && <p className="error" role="alert">{error}<button className="link" onClick={() => setError("")}>Close</button></p>}
          {page === "home" && <Home {...shared} />}
          {page === "talk" && <Talk {...shared} />}
          {page === "connect" && <Connections info={info} update={update} />}
          {page === "memory" && <Memory name={info.prefs.name} />}
          {page === "safety" && <Safety />}
          {page === "settings" && <Settings info={info} update={update} />}
        </div>
      </>}
    </div>
  );
}
