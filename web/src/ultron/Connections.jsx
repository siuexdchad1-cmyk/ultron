import { useState } from "react";
import { post, remove } from "../api.js";

const ACCOUNTS = [
  { title: "Gemini", why: "Conversation, and seeing your screen. The free plan is enough. Google may use free-plan requests to improve its products, so keep private things out.", get: "aistudio.google.com/apikey", fields: [["GOOGLE_API_KEY", "API key", true]] },
  { title: "Groq", why: "Fast conversation, and a backup when Gemini is busy. Free, no card needed.", get: "console.groq.com/keys", fields: [["GROQ_API_KEY", "API key", true]] },
  { title: "Gmail", why: "Read and search your mail, save drafts, and send after your yes. Needs an app password, not your normal one.", get: "myaccount.google.com/apppasswords", fields: [["GMAIL_ADDRESS", "Gmail address"], ["GMAIL_APP_PASSWORD", "App password (16 letters)", true]] },
  { title: "GitHub", why: "Issues and pull requests of one repository. A public one needs no token.", get: "github.com/settings/tokens", fields: [["GITHUB_REPO", "Repository, as owner/name"], ["GITHUB_TOKEN", "Token (only for private ones or to create issues)", true]] },
  { title: "Notion", why: "Your notes and deadlines. Share the pages with your integration first.", get: "notion.so/my-integrations", fields: [["NOTION_TOKEN", "Integration token", true]] },
  { title: "Ollama", why: "A model that runs on this PC. Always free and private, but slower.", get: "ollama.com", fields: [["OLLAMA_MODEL", "Model name, such as qwen3:8b"]] },
];

function Account({ item, saved, update }) {
  const on = item.fields.some(([k]) => saved[k]);
  const [open, setOpen] = useState(false);
  const [values, setValues] = useState({});
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function send(e, off) {
    e.preventDefault();
    setBusy(true); setError("");
    try {
      update(await post("/ultron/connect", off ? Object.fromEntries(item.fields.map(([k]) => [k, ""])) : Object.fromEntries(item.fields.map(([k]) => [k, values[k] ?? (typeof saved[k] === "string" ? saved[k] : "")]))));
      setValues({}); setOpen(false);
    } catch (problem) { setError(problem.message); }
    setBusy(false);
  }
  return (
    <li className={on ? "on" : ""}>
      <button className="head" aria-expanded={open} onClick={() => setOpen(!open)}><strong>{item.title}</strong><span>{on ? "Connected" : "Add"}</span></button>
      {open && <form onSubmit={send}>
        <p>{item.why} Get it at <b>{item.get}</b>.</p>
        {item.fields.map(([key, label, secret]) => <label key={key}>{label}<input type={secret ? "password" : "text"} autoComplete="off" spellCheck="false" placeholder={secret && saved[key] ? "Saved. Type to replace it" : ""} value={values[key] ?? (typeof saved[key] === "string" ? saved[key] : "")} onChange={(e) => setValues({ ...values, [key]: e.target.value })} /></label>)}
        {error && <p className="error" role="alert">{error}</p>}
        <div className="row"><button className="yes" disabled={busy}>{busy ? "Testing" : "Test and save"}</button>{on && <button type="button" disabled={busy} onClick={(e) => send(e, true)}>Disconnect</button>}</div>
      </form>}
    </li>
  );
}

function Server({ server, update, setError }) {
  const run = (work) => work.then((r) => (r.json ? r.json() : r)).then(update).catch((e) => setError(e.message));
  return (
    <li className={server.state === "connected" ? "on" : ""}>
      <details><summary className="head"><strong>{server.name}</strong><span>{{ connected: `${server.tools.length} tools`, connecting: "Connecting", failed: "Failed", off: "Off" }[server.state]}</span></summary>
        <p className="target">{server.target}</p>
        {server.problem && <p className="error">{server.problem}</p>}
        {server.tools.length > 0 && <><p>Every tool asks first. Tick the ones that may run without asking.</p>
          <ul className="tools">{server.tools.map((t) => <li key={t.name}>
            <label><input type="checkbox" checked={t.free} disabled={!!t.blocked} onChange={(e) => run(post("/ultron/trust", { server: server.id, tool: t.name, free: e.target.checked }))} /><b>{t.real}</b></label>
            <p>{t.blocked ? `Switched off: its description ${t.blocked}.` : t.about}</p></li>)}</ul></>}
        <button onClick={() => run(remove(`/ultron/servers/${server.id}`))}>Remove {server.name}</button>
      </details>
    </li>
  );
}

export default function Connections({ info, update }) {
  const blank = { name: "", target: "", secret: "", signin: false };
  const [form, setForm] = useState(blank);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const command = form.target && !/^https?:/i.test(form.target);
  const set = (key) => (e) => setForm({ ...form, [key]: e.target.type === "checkbox" ? e.target.checked : e.target.value });
  async function add(e) {
    e.preventDefault();
    setBusy(true); setError("");
    try { update(await post("/ultron/servers", form)); setForm(blank); } catch (problem) { setError(problem.message); }
    setBusy(false);
  }
  return (
    <main className="page">
      <h1>Connections</h1>
      <p>Keys are encrypted by Windows and stay on this PC. I never see them and never repeat them.</p>
      <ul className="accounts">{ACCOUNTS.map((item) => <Account key={item.title} item={item} saved={info.saved} update={update} />)}</ul>
      <h2>More tools with MCP</h2>
      <p>MCP servers add tools such as Slack, Calendar, Drive or a browser. Paste the address, or the command from the server's own instructions.</p>
      {info.servers.length > 0 && <ul className="accounts">{info.servers.map((s) => <Server key={s.id} server={s} update={update} setError={setError} />)}</ul>}
      <form className="card" onSubmit={add}>
        <label>Name<input required maxLength="40" value={form.name} onChange={set("name")} placeholder="Calendar" /></label>
        <label>Address or command<input required value={form.target} onChange={set("target")} spellCheck="false" placeholder="https://… or npx -y …" /></label>
        {command ? <label>Keys it needs, one per line<textarea rows="2" value={form.secret} onChange={set("secret")} spellCheck="false" placeholder="API_KEY=…" /></label>
          : <><label>Key, if it needs one<input type="password" autoComplete="off" value={form.secret} onChange={set("secret")} /></label>
            <label className="check"><input type="checkbox" checked={form.signin} onChange={set("signin")} />Sign in with the browser</label></>}
        {command && <p className="careful">This starts a program on your PC with your rights. Only add servers whose maker you trust.</p>}
        {error && <p className="error" role="alert">{error}</p>}
        <button className="yes" disabled={busy}>{busy ? "Connecting" : "Add server"}</button>
      </form>
    </main>
  );
}
