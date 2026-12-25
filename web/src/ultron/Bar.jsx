import { useState } from "react";
import { post } from "../api.js";
import { Icon, Ring } from "./parts.jsx";

const NOW = { listening: "Listening", hearing: "Got it", thinking: "Working on it", speaking: "Speaking", asking: "Waiting for your yes or no" };

// One bar to talk or type, the same on every page that has it.
export default function Bar({ info, state, asking, setError, onSent }) {
  const [draft, setDraft] = useState("");
  const look = asking && (state === "idle" || state === "listening") ? "asking" : state;
  const act = (action) => post("/ultron/do", { action }).catch((e) => setError(e.message));
  function send(e) {
    e.preventDefault();
    if (!draft.trim()) return;
    post("/ultron/say", { text: draft }).then(() => { setDraft(""); onSent?.(); }).catch((x) => setError(x.message));
  }
  const rest = info.models.ready && info.prefs.wake ? `Say “Hey ${info.prefs.name}”, or type here` : "Type here, or press the ring to talk";
  return (
    <form className={`bar ${look}`} onSubmit={send}>
      <button type="button" className="ring-button" onClick={() => act(state === "speaking" || state === "listening" ? "hush" : "listen")} aria-label={state === "speaking" ? "Stop speaking" : state === "listening" ? "Stop listening" : "Talk now"}><Ring state={look} /></button>
      <input aria-label="Type a request" value={draft} maxLength="2000" autoComplete="off" placeholder={NOW[look] || rest} onChange={(e) => setDraft(e.target.value)} />
      <button className="send" aria-label="Send" disabled={!draft.trim() || state === "thinking"}><Icon name="send" /></button>
      <span className="hidden" role="status">{NOW[look]}</span>
    </form>
  );
}
