import { useEffect, useRef, useState } from "react";
import { post } from "../api.js";
import { toolName } from "../Track.jsx";
import Bar from "./Bar.jsx";

const NAMES = {
  look_at_screen: "Looked at your screen", point_at: "Pointed at a line", find_files: "Looked for files", read_file: "Read a file", edit_file: "Change a file",
  write_file: "Make a file", undo_change: "Undo a change", open_file: "Open a file", open_app: "Open an app", open_url: "Open a page", search_web: "Search the web", type_text: "Type into your window", run_command: "Run a command",
};
const called = (tool) => NAMES[tool] || toolName(tool.replace(/^mcp_/, ""));

// Turn the stream of events into what the chat shows. Steps are kept with the answer they led to.
export function build(feed) {
  const items = [];
  let steps = [], turn = 0; // turn = where the newest answer's items begin
  for (const e of feed) {
    if (e.type === "you") { items.push({ who: "you", text: e.text }); steps = []; turn = items.length; }
    else if (e.type === "gate") steps.push({ kind: e.decision, title: called(e.tool), text: Object.values(e.args || {}).filter((v) => typeof v === "string" && v).join(", ").slice(0, 160), why: e.reason });
    else if (e.type === "result" && !e.ok) steps.push({ kind: "failed", title: `${called(e.tool)}: failed`, why: e.summary });
    else if (e.type === "warning") steps.push({ kind: "refuse", title: "Suspicious text", why: `It ${e.flags.join("; ")}` });
    else if (e.type === "taint") steps.push({ kind: "confirm", title: "Outside text was read", why: "From here on, changes wait for your yes" });
    else if (e.type === "confirm") items.push({ who: "ask", ...e });
    else if (e.type === "reply") {
      const card = items.findIndex((i, n) => n >= turn && i.who === "ask"); // the words go above their yes-or-no card
      items.splice(card < 0 ? items.length : card, 0, { who: "ultron", text: e.text, steps, model: e.model, ms: e.total_ms });
      steps = []; turn = items.length;
    } else if (e.type === "learned") items.push({ who: "learned", text: e.text });
    else if (e.type === "problem") items.push({ who: "problem", text: e.text });
  }
  return { items, steps };
}

function Preview({ tool, args }) {
  if (tool === "edit_file") return (
    <div className="diff"><p>{args.file}</p><pre>{args.find.split("\n").map((l, i) => <del key={i}>{l || " "}</del>)}{args.replace.split("\n").map((l, i) => <ins key={i}>{l || " "}</ins>)}</pre></div>);
  if (tool === "run_command") return <pre className="command">{args.command}</pre>;
  if (tool === "type_text") return <pre>{args.text}</pre>;
  const rows = Object.entries(args).filter(([, v]) => v !== "" && v !== false);
  return rows.length > 0 && <dl>{rows.map(([k, v]) => <div key={k}><dt>{k.replaceAll("_", " ")}</dt><dd>{typeof v === "string" ? v : JSON.stringify(v)}</dd></div>)}</dl>;
}

function Ask({ item }) {
  const remaining = () => Math.max(0, Math.round(item.until - Date.now() / 1000));
  const [left, setLeft] = useState(remaining);
  const [sent, setSent] = useState(false);
  useEffect(() => {
    if (item.done) return;
    const timer = setInterval(() => setLeft(remaining()), 1000);
    return () => clearInterval(timer);
  }, [item.done]); // eslint-disable-line
  const reply = (approve) => { setSent(true); post("/ultron/answer", { id: item.id, approve }).catch(() => setSent(false)); };
  const said = { sending: "Working on it", yes: "You said yes", no: "You said no", failed: "This was not done" }[item.done] || (left === 0 && "Time ran out. Ask again if you still want this.");
  return (
    <section className={`ask ${item.done || ""}`} aria-label="Needs your yes">
      <h2>{item.tool === "edit_file" || item.tool === "run_command" || item.tool === "type_text" ? { edit_file: "Shall I make this change?", run_command: "Shall I run this command?", type_text: item.args.replace_all ? "Shall I replace everything in your window with this?" : "Shall I type this into your window?" }[item.tool] : `Shall I ${item.what}?`}</h2>
      <Preview {...item} />
      {said ? <p className="said">{said}</p> : <>
        <div className="row"><button className="yes" disabled={sent} onClick={() => reply(true)}>Yes, do it</button><button disabled={sent} onClick={() => reply(false)}>No</button><span>{left} s</span></div>
        <p className="why">{item.voice ? "You can also say yes or no." : "A spoken yes is not enough here, because I have read text that someone else may have written. Please check it first."}</p></>}
    </section>
  );
}

const Steps = ({ steps }) => <ol className="steps">{steps.map((s, i) => <li key={i} className={s.kind}><b>{s.title}</b>{s.text && <q>{s.text}</q>}<span>{s.why}</span></li>)}</ol>;

export const isAsking = (feed) => feed.some((e) => e.type === "confirm" && !e.done && e.until > Date.now() / 1000);

export default function Talk({ info, feed, state, asking, setError, go }) {
  const end = useRef(null);
  const { items, steps } = build(feed);
  useEffect(() => { end.current?.scrollIntoView({ block: "end" }); }, [feed.length, state]);
  const act = (action) => post("/ultron/do", { action }).catch((e) => setError(e.message));
  const say = (text) => post("/ultron/say", { text }).catch((e) => setError(e.message));

  return (
    <main className="talk">
      <div className="chat" aria-live="polite">
        {!items.length && <div className="start">
          <h1>What do you need?</h1>
          <div className="try">{["What is wrong on my screen?", "Open Chrome", "Good morning", "Remind me to print the report by Friday"].map((t) => <button key={t} onClick={() => say(t)}>{t}</button>)}</div>
          {info.smart && !info.sees && <p className="hint">I can read the words on your screen, but not see pictures. A free Gemini key adds that. <button className="link" onClick={() => go("connect")}>Add it</button></p>}
          {!info.models.ready && <Voice models={info.models} onStart={() => act("models")} />}
        </div>}
        {items.map((item, i) => item.who === "ask" ? <Ask key={item.id} item={item} /> : (
          <div key={i} className={`line ${item.who}`}>
            {item.who === "learned" && <b>Learned: </b>}<p>{item.text}</p>
            {item.steps?.length > 0 && <details><summary>{item.steps.length === 1 ? "1 step" : `${item.steps.length} steps`}, checked before running</summary><Steps steps={item.steps} /></details>}
          </div>))}
        {state === "thinking" && steps.length > 0 && <Steps steps={steps.slice(-3)} />}
        <div ref={end} />
      </div>
      <div className="foot">
        {info.sources.length > 0 && <p className="careful">I have read {info.sources.join(" and ")}, so I ask before changing anything. <button className="link" onClick={() => act("new")}>Start fresh</button></p>}
        <Bar {...{ info, state, asking, setError }} />
      </div>
    </main>
  );
}

export function Voice({ models, onStart }) {
  return (
    <div className="voice-load">
      {models.busy ? <><progress max="100" value={models.percent} aria-label="Voice download" /><p>Getting the voice files, {models.percent}% of {models.total_mb} MB</p></>
        : <><p>{models.problem || `Listening and speaking need a one-time download of ${models.total_mb} MB. After that they work without internet.`}</p><button className="yes" onClick={onStart}>{models.problem ? "Try again" : "Download voice files"}</button></>}
    </div>
  );
}
