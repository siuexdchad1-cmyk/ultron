import { useState } from "react";
import { post } from "../api.js";
import { Voice } from "./Talk.jsx";

const Check = ({ on, set, children, help }) => <label className="check"><input type="checkbox" checked={on} onChange={(e) => set(e.target.checked)} /><span>{children}{help && <small>{help}</small>}</span></label>;

export function Folders({ info, update, setError }) {
  const save = (folders) => post("/ultron/prefs", { folders }).then(update).catch((e) => setError(e.message));
  return (
    <><ul className="rows">{info.prefs.folders.map((f) => <li key={f}><span className="target">{f}</span><button className="link" onClick={() => save(info.prefs.folders.filter((x) => x !== f))} aria-label={`Remove ${f}`}>Remove</button></li>)}</ul>
      <button onClick={() => post("/ultron/folder", {}).then(update).catch((e) => setError(e.message))}>Add a folder</button></>
  );
}

function Password({ info, update, setError }) {
  const [old, setOld] = useState("");
  const [fresh, setFresh] = useState("");
  const send = (value) => post("/ultron/password", { new: value, old }).then((d) => { update(d); setOld(""); setFresh(""); setError(""); }).catch((e) => setError(e.message));
  return (
    <form onSubmit={(e) => { e.preventDefault(); send(fresh); }}>
      <p>{info.password ? "This window asks for your password after a restart, or when you lock it." : "Without a password, anyone at this PC can open this window."} The voice keeps working while it is locked.</p>
      {info.password && <label>Present password<input type="password" autoComplete="current-password" value={old} onChange={(e) => setOld(e.target.value)} /></label>}
      <label>{info.password ? "New password" : "Password"}<input type="password" autoComplete="new-password" value={fresh} onChange={(e) => setFresh(e.target.value)} /></label>
      <div className="row"><button disabled={!fresh}>{info.password ? "Change password" : "Set password"}</button>{info.password && <button type="button" disabled={!old} onClick={() => send("")}>Remove it</button>}</div>
    </form>
  );
}

export default function Settings({ info, update }) {
  const p = info.prefs;
  const [name, setName] = useState(p.name);
  const [user, setUser] = useState(p.user);
  const [error, setError] = useState("");
  const save = (changes) => { setError(""); post("/ultron/prefs", changes).then(update).catch((e) => setError(e.message)); };
  return (
    <main className="page settings">
      <h1>Settings</h1>
      {error && <p className="error" role="alert">{error}</p>}
      {info.mic_problem && <p className="error">{info.mic_problem}</p>}
      <section>
        <h2>Names</h2>
        <label>Your name<input value={user} maxLength="40" onChange={(e) => setUser(e.target.value)} onBlur={() => user !== p.user && save({ user })} /></label>
        <label>Name I listen for<input value={name} maxLength="20" onChange={(e) => setName(e.target.value)} onBlur={() => name !== p.name && save({ name })} /></label>
      </section>
      <section>
        <h2>Voice</h2>
        {!info.models.ready && <Voice models={info.models} onStart={() => post("/ultron/do", { action: "models" })} />}
        <label>Language<select value={p.lang} onChange={(e) => save({ lang: e.target.value })}>{Object.entries(info.languages).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></label>
        <label>English voice<select value={p.voice} onChange={(e) => save({ voice: e.target.value })}>{Object.entries(info.voices).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></label>
        <label>Microphone<select value={p.mic} onChange={(e) => save({ mic: e.target.value })}><option value="">The Windows default</option>{info.mics.map((m) => <option key={m}>{m}</option>)}</select></label>
        <Check on={p.wake} set={(wake) => save({ wake })} help="The microphone stays on, but sound never leaves this PC and is never saved.">Listen for “Hey {p.name}”</Check>
        <Check on={p.ring} set={(ring) => save({ ring })} help="It appears at the right edge while I listen, think or speak. Click it to open this window.">Show the glowing ring</Check>
        <Check on={p.speak} set={(speak) => save({ speak })}>Speak answers</Check>
        <Check on={p.follow_up} set={(follow_up) => save({ follow_up })} help="For seven seconds you can go on without saying the name.">Keep listening after an answer</Check>
      </section>
      <section>
        <h2>Folders I may use</h2>
        <p>I read and change files only here, always show you a change first, and keep a copy of the old version.</p>
        <Folders info={info} update={update} setError={setError} />
      </section>
      <section>
        <h2>Password</h2>
        <Password info={info} update={update} setError={setError} />
      </section>
      <section>
        <h2>Every day</h2>
        <Check on={p.morning} set={(morning) => save({ morning })} help="The first time you are at the PC after 5 am.">Greet me and tell me what is due</Check>
        <Check on={p.autostart} set={(autostart) => save({ autostart })}>Start with Windows, in the tray</Check>
        <p>Press <kbd>Ctrl</kbd> <kbd>Alt</kbd> <kbd>U</kbd> anywhere to talk.</p>
      </section>
    </main>
  );
}
