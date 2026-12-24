import { useCallback, useEffect, useRef, useState } from "react";
import { chat, get, post } from "./api.js";
import { canListen, listen, record, speak, stopSpeaking } from "./voice.js";
import Track from "./Track.jsx";
import Lab from "./Lab.jsx";
import Memory from "./Memory.jsx";
import Results from "./Results.jsx";

const TABS = { talk: "Talk", lab: "Attack lab", memory: "Memory", results: "Results" };
const LANGUAGES = { en: "English", hi: "हिन्दी", mr: "मराठी" };
const TRY = {
  hi: ["मेरी ब्रीफिंग दो", "नया मेल दिखाओ", "मेरी डेडलाइन क्या है?"],
  mr: ["माझी ब्रीफिंग द्या", "ताजे मेल दाखवा", "माझ्या मुदती सांगा"],
};
const BUTTON = { idle: "Press to talk", listening: "Listening. Press to finish", hearing: "Writing down what you said", thinking: "Working", speaking: "Press to stop speaking" };

function Confirm({ item, onAnswer }) {
  const [left, setLeft] = useState(item.seconds);
  useEffect(() => {
    if (item.done) return;
    const timer = setInterval(() => setLeft((s) => Math.max(0, s - 1)), 1000);
    return () => clearInterval(timer);
  }, [item.done]);
  const over = !item.done && left === 0;
  return (
    <div className="confirm" role="group" aria-label="Needs your click">
      <p className="ask">Shall I {item.what}?</p>
      <dl>{Object.entries(item.args).filter(([, v]) => v !== "").map(([k, v]) => <div key={k}><dt>{k.replace("_", " ")}</dt><dd>{String(v)}</dd></div>)}</dl>
      {item.done || over
        ? <p className="answered">{over ? "Time ran out. Ask again if you still want this." : { sending: "Working…", failed: "This was not done.", yes: "You approved this.", no: "You said no." }[item.done]}</p>
        : <div className="buttons"><button className="yes" onClick={() => onAnswer(item, true)}>Yes, do it</button><button onClick={() => onAnswer(item, false)}>No, cancel</button><span>{left} s left</span></div>}
      <p className="why">{item.reason}. A spoken yes does not count, because a video or another person could say it.</p>
    </div>
  );
}

export default function App() {
  const [tab, setTab] = useState("talk");
  const [status, setStatus] = useState(null);
  const [pack, setPack] = useState("student");
  const [lang, setLang] = useState("en");
  const [engine, setEngine] = useState("browser");
  const [handsFree, setHandsFree] = useState(false);
  const [voiceOn, setVoiceOn] = useState(true);
  const [state, setState] = useState("idle");
  const [items, setItems] = useState([]);
  const [events, setEvents] = useState([]);
  const [sources, setSources] = useState([]);
  const [draft, setDraft] = useState("");
  const [error, setError] = useState("");
  const session = useRef(null), stopEar = useRef(null), bottom = useRef(null), live = useRef({});
  const round = useRef(0); // goes up with every session, so late answers to an old one are ignored
  live.current = { lang, handsFree, voiceOn, engine, state, pack };

  const begin = useCallback(async (which) => {
    stopSpeaking();
    stopEar.current?.(true);
    const mine = ++round.current;
    session.current = null;
    setItems([]); setEvents([]); setSources([]); setError(""); setDraft(""); setState("idle");
    try {
      const made = (await post("/session", { pack: which })).session;
      if (mine === round.current) session.current = made;
    } catch (e) { setError(e.message); }
  }, []);

  useEffect(() => {
    get("/status").then(setStatus).catch((e) => setError(e.message));
    begin("student");
  }, [begin]);
  useEffect(() => { bottom.current?.scrollIntoView({ block: "nearest" }); }, [items, state]);

  const say = useCallback((text, spokenAt) => {
    if (!live.current.voiceOn) return setState("idle");
    setState("speaking");
    speak(text, live.current.lang, {
      onStart: () => spokenAt && setItems((all) => all.map((m, i) => (i === all.length - 1 && m.who === "agent" ? { ...m, wait: Date.now() - spokenAt } : m))),
      onEnd: () => {
        if (live.current.state !== "speaking") return;
        setState("idle");
        if (live.current.handsFree) startListening();
      },
    });
  }, []); // eslint-disable-line

  const ask = useCallback(async (text, spokenAt) => {
    text = text.trim();
    if (!text) return setState("idle");
    stopEar.current?.(true); // typing while the microphone is on must not send the request twice
    stopEar.current = null;
    stopSpeaking();
    const mine = round.current;
    setDraft(""); setError(""); setEvents([]); setState("thinking");
    setItems((all) => [...all, { who: "you", text }]);
    const onEvent = (e) => {
      if (mine !== round.current) return;
      if (e.type === "confirm") setItems((all) => [...all, { who: "confirm", ...e }]);
      else if (e.type === "reply") {
        setItems((all) => {
          // Keep the buttons below the sentence that mentions them.
          const at = all.findLastIndex((m) => m.who === "you") + 1;
          return [...all.slice(0, at), { who: "agent", text: e.text }, ...all.slice(at)];
        });
        setSources(e.sources);
        say(e.text, spokenAt);
      } else setEvents((all) => [...all, e]);
    };
    const send = () => chat({ session: session.current, text, lang: live.current.lang }, onEvent);
    try {
      if (!session.current) session.current = (await post("/session", { pack: live.current.pack })).session;
      await send().catch(async (e) => {
        if (e.status !== 404) throw e;
        session.current = (await post("/session", { pack: live.current.pack })).session; // the server was restarted
        return send();
      });
    } catch (e) { if (mine === round.current) { setError(e.message); setState("idle"); } }
  }, [say]);

  function startListening() {
    setError("");
    const events = {
      onPartial: setDraft,
      onBusy: () => setState("hearing"),
      onDone: (text) => (text ? ask(text, Date.now()) : setState("idle")),
      onError: (message) => { setError(message); setState("idle"); },
    };
    if (live.current.engine === "browser" && !canListen) return setError("This browser cannot listen. Use Chrome or Edge, or type below.");
    setState("listening");
    try { stopEar.current = (live.current.engine === "browser" ? listen : record)(live.current.lang, events); } catch (e) { events.onError(e.message); }
  }

  function press() {
    if (state === "listening") stopEar.current?.();
    else if (state === "speaking") { stopSpeaking(); setHandsFree(false); setState("idle"); }
    else if (state === "idle") startListening();
  }

  useEffect(() => {
    const key = (e) => {
      if (e.code !== "Space" || e.repeat || tab !== "talk" || /INPUT|TEXTAREA|BUTTON|SELECT/.test(e.target.tagName)) return;
      e.preventDefault();
      press();
    };
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  });

  async function answer(item, approve) {
    const mine = round.current;
    const mark = (done) => mine === round.current && setItems((all) => all.map((m) => (m.id === item.id ? { ...m, done } : m)));
    mark("sending");
    try {
      const reply = await post("/confirm", { session: session.current, id: item.id, approve });
      if (mine !== round.current) return;
      mark(!reply.ok ? "failed" : approve ? "yes" : "no");
      setItems((all) => [...all, { who: "agent", text: reply.text }]);
      say(reply.text);
    } catch (e) { mark(undefined); setError(e.message); } // the buttons come back, so the user can try again
  }

  const sample = status && Object.entries(status.modes).filter(([, mode]) => mode === "sample").map(([name]) => ({ github: "GitHub", notion: "Notion", gmail: "Gmail" })[name]);
  const suggestions = TRY[lang] || status?.packs[pack].try || [];

  return (
    <>
      <header className="top">
        <div className="board"><span lang="mr">आवाज सहाय्यक</span><strong>Voice agent</strong><span lang="hi">आवाज़ सहायक</span></div>
        <nav aria-label="Sections">{Object.entries(TABS).map(([key, name]) => (
          <button key={key} aria-current={tab === key ? "page" : undefined} onClick={() => setTab(key)}>{name}</button>))}</nav>
      </header>
      {tab === "lab" && <Lab />}
      {tab === "memory" && <Memory />}
      {tab === "results" && <Results />}
      <main className="talk" hidden={tab !== "talk"}>
        <section className="conversation" aria-label="Conversation">
          <div className="options">
            <label>Language<select value={lang} onChange={(e) => setLang(e.target.value)}>{Object.entries(LANGUAGES).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></label>
            <label>Skill pack<select value={pack} onChange={(e) => { setPack(e.target.value); begin(e.target.value); }}>{Object.entries(status?.packs || { student: { name: "Student" } }).map(([k, p]) => <option key={k} value={k}>{p.name}</option>)}</select></label>
            {status?.speech.length > 0 && <label>Listen with<select value={engine} onChange={(e) => setEngine(e.target.value)}><option value="browser">Browser (free)</option><option value="cloud">{status.speech[0]}</option></select></label>}
            <label className="check"><input type="checkbox" checked={voiceOn} onChange={(e) => { setVoiceOn(e.target.checked); if (!e.target.checked) { stopSpeaking(); setState((s) => (s === "speaking" ? "idle" : s)); } }} />Speak replies</label>
            <label className="check"><input type="checkbox" checked={handsFree} onChange={(e) => setHandsFree(e.target.checked)} />Keep listening</label>
            {sample?.length > 0 && <strong className="sample" title={`${sample.join(", ")}: made-up data until you add your own keys`}>Sample data</strong>}
          </div>
          <div className="messages" aria-live="polite">
            {!items.length && (
              <div className="welcome">
                <h1>Ask about your mail, issues, notes and tasks</h1>
                <div className="suggest">{suggestions.map((s) => <button key={s} onClick={() => ask(s)} disabled={state === "thinking"}>{s}</button>)}</div>
                {status && <p className="note">Model: {status.model}. {sample.length > 0 && `${sample.join(", ")} ${sample.length > 1 ? "use" : "uses"} made-up sample data until you add your own keys.`} {status.modes.device === "simulate" && "Opening apps is only simulated."}</p>}
              </div>)}
            {items.map((m, i) => m.who === "confirm"
              ? <Confirm key={m.id} item={m} onAnswer={answer} />
              : <div key={i} className={`message ${m.who}`}><p>{m.text}</p>{m.wait && <small>Started speaking after {(m.wait / 1000).toFixed(1)} s</small>}</div>)}
            {state === "listening" && <div className="message you partial"><p>{draft || "…"}</p></div>}
            <div ref={bottom} />
          </div>
          {error && <p className="error" role="alert">{error}</p>}
          <div className="controls">
            <button className={`mic ${state}`} onClick={press} disabled={state === "thinking" || state === "hearing"} aria-label={BUTTON[state]}>
              <svg viewBox="0 0 24 24" aria-hidden="true">{state === "speaking" ? <rect x="6" y="6" width="12" height="12" rx="1.5" /> : <path d="M12 15a3.5 3.5 0 0 0 3.5-3.5v-5a3.5 3.5 0 0 0-7 0v5A3.5 3.5 0 0 0 12 15Zm6-3.5a6 6 0 0 1-12 0H4a8 8 0 0 0 7 7.9V22h2v-2.6a8 8 0 0 0 7-7.9h-2Z" />}</svg>
            </button>
            <form onSubmit={(e) => { e.preventDefault(); if (state !== "thinking") ask(draft); }}>
              <label htmlFor="typed">{BUTTON[state]}{state === "idle" && ", or type"}</label>
              <div><input id="typed" value={draft} maxLength="2000" onChange={(e) => setDraft(e.target.value)} placeholder={suggestions[0]} autoComplete="off" /><button disabled={!draft.trim() || state === "thinking"}>Ask</button></div>
            </form>
          </div>
        </section>
        <aside aria-label="What the assistant is doing">
          <div className={`line-state ${sources.length ? "caution" : "clear"}`}>
            <span className="lamp" aria-hidden="true" />
            <div><strong>{sources.length ? "Caution: outside content was read" : "Line clear"}</strong>
              <p>{sources.length ? "Changes need your click. Sending mail and running tasks are refused until you start a new session." : "Only you have spoken in this session. Risky actions still ask first."}</p></div>
            <button onClick={() => begin(pack)}>New session</button>
          </div>
          <Track events={events} empty="Each step will appear here as it happens: what the assistant plans, which tools it asks for, and whether the signal lets them pass." />
        </aside>
      </main>
    </>
  );
}
