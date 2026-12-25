import { useState } from "react";
import { post } from "../api.js";
import { Icon, Ring } from "./parts.jsx";
import { Voice } from "./Talk.jsx";
import { Folders } from "./Settings.jsx";

export function Login({ door, onOpen }) {
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [forgot, setForgot] = useState(false);
  async function go(e) {
    e.preventDefault();
    setBusy(true); setError("");
    try { await post("/ultron/login", { password }); onOpen(); } catch (x) { setError(x.message); setPassword(""); }
    setBusy(false);
  }
  return (
    <main className="door">
      <form className="glass" onSubmit={go}>
        <Ring />
        <h1>Welcome back{door.user && `, ${door.user}`}</h1>
        {forgot ? <>
          <p>There is no way to look a password up. You can start over, which erases {door.name}'s memory, connections and keys on this PC. Your own files are not touched.</p>
          <button type="button" className="danger" onClick={() => post("/ultron/reset", {}).then(onOpen).catch((x) => setError(x.message))}>Erase and start over</button>
          <button type="button" onClick={() => setForgot(false)}>Go back</button>
        </> : <>
          <label className="field"><span className="hidden">Password</span><input autoFocus type="password" autoComplete="current-password" placeholder="Password" value={password} onChange={(e) => setPassword(e.target.value)} /><Icon name="lock" /></label>
          {error && <p className="error" role="alert">{error}</p>}
          <button className="yes" disabled={busy || !password}>{busy ? "Checking" : "Log in"}</button>
          <button type="button" className="link" onClick={() => setForgot(true)}>Forgot your password?</button>
        </>}
      </form>
    </main>
  );
}

export function Welcome({ info, update }) {
  const [user, setUser] = useState(info.prefs.user);
  const [password, setPassword] = useState("");
  const [step, setStep] = useState(0);
  const [error, setError] = useState("");
  const fail = (e) => setError(e.message);
  async function first(e) {
    e.preventDefault();
    setError("");
    try {
      if (password) await post("/ultron/password", { new: password });
      update(await post("/ultron/prefs", { user }));
      setStep(1);
    } catch (x) { fail(x); }
  }
  return (
    <main className="door">
      <div className="glass">
        <Ring state={step ? "listening" : "idle"} />
        {step === 0 ? <form onSubmit={first}>
          <h1>Meet {info.prefs.name}</h1>
          <p>Your assistant for this PC. It opens apps, looks at your screen, fixes code and handles mail, and asks before anything risky.</p>
          <label className="field"><span className="hidden">Your name</span><input autoFocus required maxLength="40" placeholder="Your name" value={user} onChange={(e) => setUser(e.target.value)} /><Icon name="user" /></label>
          <label className="field"><span className="hidden">Password</span><input type="password" autoComplete="new-password" placeholder="Choose a password (optional)" value={password} onChange={(e) => setPassword(e.target.value)} /><Icon name="lock" /></label>
          <p className="hint">The password locks this window. It is kept on this PC only.</p>
          {error && <p className="error" role="alert">{error}</p>}
          <button className="yes">Continue</button>
        </form> : <>
          <h1>Two quick things</h1>
          <section><h2>Voice</h2>{info.models.ready ? <p>The voice files are ready.</p> : <Voice models={info.models} onStart={() => post("/ultron/do", { action: "models" }).then(update.reload).catch(fail)} />}</section>
          <section><h2>Folders I may read and change</h2><Folders info={info} update={update} setError={setError} /></section>
          {error && <p className="error" role="alert">{error}</p>}
          <button className="yes" onClick={() => post("/ultron/prefs", { welcomed: true }).then(update).catch(fail)}>Open {info.prefs.name}</button>
          <p className="hint">From now on I listen for “Hey {info.prefs.name}” and start with Windows. Both can be switched off in Settings.</p>
        </>}
      </div>
    </main>
  );
}
