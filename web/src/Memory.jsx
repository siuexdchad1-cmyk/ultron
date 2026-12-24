import { useCallback, useEffect, useState } from "react";
import { get, remove } from "./api.js";

const GROUPS = [
  ["facts", "Things you asked me to remember", "Nothing yet. Say “Remember that my guide is Prof. Kulkarni”."],
  ["tasks", "Tasks", "No tasks. Say “Remind me to print the report by Friday”."],
  ["turns", "Recent conversation", "Your last few messages will appear here."],
];

export default function Memory() {
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const load = useCallback(() => get("/memory").then(setData).catch((e) => setError(e.message)), []);
  useEffect(() => { load(); }, [load]);
  const forget = (table, id) => remove(`/memory/${table}/${id}`).catch((e) => setError(e.message)).then(load);

  return (
    <main className="page">
      <h1>What the assistant remembers</h1>
      <p className="lead">This stays after a restart. Text from mail, issues or notes is never saved here unless you click to approve it. Personal data in conversations is stored as placeholders.</p>
      {error && <p className="error" role="alert">{error}</p>}
      {data && GROUPS.map(([table, title, empty]) => (
        <section key={table} className="memory">
          <h2>{title}</h2>
          {!data[table].length && <p className="empty">{empty}</p>}
          <ul>{data[table].map((row) => (
            <li key={row.id}>
              <span>{table === "turns" && <b>{row.role === "user" ? "You: " : "Assistant: "}</b>}{row.text}{row.due && ` (due ${row.due})`}{row.done === "yes" && " (done)"}</span>
              <button onClick={() => forget(table, row.id)} aria-label={`Delete: ${row.text}`}>Delete</button>
            </li>))}</ul>
        </section>))}
    </main>
  );
}
