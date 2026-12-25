import { useEffect, useState } from "react";
import { get, post, remove } from "../api.js";

const GROUPS = [
  ["lessons", "What I learned about you", "Nothing yet. I notice things like “keep it short”, and once a day I look back at what you asked."],
  ["facts", "What you asked me to remember", "Say “Remember that my guide is Prof. Kulkarni”."],
  ["tasks", "Your tasks", "Say “Remind me to print the report by Friday”."],
  ["turns", "Recent conversation", "Your last messages will show here."],
];

export default function Memory({ name }) {
  const [data, setData] = useState(null);
  const [sure, setSure] = useState(false);
  const [error, setError] = useState("");
  const fail = (e) => setError(e.message);
  useEffect(() => { get("/ultron/memory").then(setData).catch(fail); }, []);
  return (
    <main className="page">
      <h1>Memory</h1>
      <p>All of this stays on your PC. I refuse to save phone numbers, addresses, passwords, and card or ID numbers.</p>
      {error && <p className="error" role="alert">{error}</p>}
      {data?.habits.length > 0 && <p className="habits">You ask me most about <b>{data.habits.join(", ")}</b>, so your morning greeting starts there.</p>}
      {data && GROUPS.map(([table, title, empty]) => (
        <section key={table}><h2>{title}</h2>
          {!data[table].length && <p className="hint">{empty}</p>}
          <ul className="rows">{data[table].map((row) => <li key={row.id}><span>{table === "turns" && <b>{row.role === "user" ? "You: " : `${name}: `}</b>}{row.text}{row.due && ` (due ${row.due})`}{row.done === "yes" && " (done)"}</span>
            <button className="link" aria-label={`Forget: ${row.text}`} onClick={() => remove(`/ultron/memory/${table}/${row.id}`).then((r) => r.json()).then(setData).catch(fail)}>Forget</button></li>)}</ul>
        </section>))}
      <div className="row">{sure
        ? <><button className="danger" onClick={() => post("/ultron/forget-everything", {}).then((d) => { setData(d); setSure(false); }).catch(fail)}>Yes, forget everything</button><button onClick={() => setSure(false)}>Keep it</button></>
        : <button onClick={() => setSure(true)}>Forget everything</button>}</div>
    </main>
  );
}
