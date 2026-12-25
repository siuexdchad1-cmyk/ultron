import { useEffect, useState } from "react";
import { get, post } from "../api.js";
import { Icon } from "./parts.jsx";
import Bar from "./Bar.jsx";

const greeting = () => { const h = new Date().getHours(); return h < 5 ? "Hello" : h < 12 ? "Good morning" : h < 17 ? "Good afternoon" : "Good evening"; };

function Activity({ days }) {
  const top = Math.max(1, ...days.map((d) => d.count));
  const total = days.reduce((sum, d) => sum + d.count, 0);
  return (
    <section className="tile activity">
      <h2>Requests, last 14 days</h2>
      <p className="big">{total}</p>
      <div className="days" role="img" aria-label={days.filter((d) => d.count).map((d) => `${d.day}: ${d.count}`).join(", ") || "No requests yet"}>
        {days.map((d, i) => <span key={d.day} className={i === days.length - 1 ? "today" : ""} title={`${d.day}: ${d.count}`}><i style={{ height: `${Math.max(3, (d.count / top) * 100)}%` }} /></span>)}
      </div>
      <p className="ends"><span>{days[0].day}</span><span>Today, {days.at(-1).count}</span></p>
    </section>
  );
}

function Tasks({ tasks, update, setError }) {
  const [text, setText] = useState("");
  const run = (work) => work.then(update).catch((e) => setError(e.message));
  return (
    <section className="tile tasks">
      <h2>To do</h2>
      {tasks.length ? <ul>{tasks.slice(0, 7).map((t) => <li key={t.id}><button className="tick" aria-label={`Finish: ${t.text}`} onClick={() => run(post(`/ultron/tasks/${t.id}/done`, {}))}><Icon name="check" /></button><span>{t.text}</span>{t.due && <em>{t.due}</em>}</li>)}</ul>
        : <p className="hint">Nothing waiting. Add something here, or say “Remind me to…”.</p>}
      {tasks.length > 7 && <p className="hint">and {tasks.length - 7} more</p>}
      <form className="add" onSubmit={(e) => { e.preventDefault(); if (text.trim()) run(post("/ultron/tasks", { text })); setText(""); }}><Icon name="plus" /><input aria-label="New task" placeholder="Add a task" maxLength="300" value={text} onChange={(e) => setText(e.target.value)} /></form>
    </section>
  );
}

function Inbox({ inbox, go }) {
  if (!inbox) return <section className="tile inbox"><h2>Mail</h2><p className="hint">Checking your mail</p></section>;
  const { mail, issues } = inbox;
  return (
    <section className="tile inbox">
      <h2>Mail</h2>
      {mail === null && <p className="hint">Gmail is not connected. <button className="link" onClick={() => go("connect")}>Connect it</button></p>}
      {mail?.problem && <p className="hint">{mail.problem}</p>}
      {Array.isArray(mail) && (mail.length ? <ul>{mail.map((m) => <li key={m.id}><b>{m.from.split("<")[0].replaceAll('"', "").trim() || m.from}</b><span>{m.subject}</span></li>)}</ul> : <p className="hint">No mail.</p>)}
      {Array.isArray(issues) && issues.length > 0 && <><h2>GitHub issues</h2><ul>{issues.map((i) => <li key={i.number}><b>#{i.number}</b><span>{i.title}</span></li>)}</ul></>}
    </section>
  );
}

export default function Home({ info, state, asking, setError, go }) {
  const [data, setData] = useState(null);
  const [inbox, setInbox] = useState(null);
  const fail = (e) => setError(e.message);
  useEffect(() => { get("/ultron/home").then(setData).catch(fail); }, [state === "idle"]); // eslint-disable-line
  useEffect(() => { get("/ultron/inbox").then(setInbox).catch(fail); }, []); // eslint-disable-line
  const links = data ? [{ name: info.smart ? info.model.split(" ")[0] : "AI model", on: info.smart }, ...data.links, ...info.servers.map((s) => ({ name: s.name, on: s.state === "connected" }))] : [];
  return (
    <main className="home">
      <div className="hello">
        <h1>{greeting()}{info.prefs.user && `, ${info.prefs.user}`}</h1>
        {data && <p>{data.tasks.length ? `${data.tasks.length} ${data.tasks.length === 1 ? "thing" : "things"} to do.` : "Nothing on your list."}{data.topics.length > 0 && ` You usually start with ${data.topics[0]}.`}</p>}
      </div>
      <Bar {...{ info, state, asking, setError }} onSent={() => go("talk")} />
      {!info.smart && <p className="nudge">I only understand simple requests until you add a free AI key. <button className="link" onClick={() => go("connect")}>Add a key</button></p>}
      {data && <div className="tiles">
        <Tasks tasks={data.tasks} update={setData} setError={setError} />
        <Activity days={data.days} />
        <Inbox inbox={inbox} go={go} />
        <section className="tile links"><h2>Connections</h2><ul>{links.map((l) => <li key={l.name} className={l.on ? "on" : ""}><span>{l.name}</span><em>{l.on ? "On" : "Off"}</em></li>)}</ul><button className="link" onClick={() => go("connect")}>Manage</button></section>
        <section className="tile learned"><h2>What I learned about you</h2>{data.lessons.length ? <ul>{data.lessons.map((l) => <li key={l.id}><span>{l.text.replace(/^The user said: (.)/, (_, c) => c.toUpperCase())}</span></li>)}</ul> : <p className="hint">I notice habits as we go. Tell me things like “keep it short”.</p>}</section>
      </div>}
    </main>
  );
}
