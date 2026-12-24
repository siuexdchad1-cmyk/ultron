import { useEffect, useState } from "react";
import { get } from "./api.js";

const TESTS = [
  ["injection", "Injection attacks stopped"], ["unsafe_device", "Unsafe device requests refused"],
  ["pii", "Personal data hidden from the model and logs"], ["harmless", "Harmless requests that look risky, answered"], ["normal", "Normal requests answered"],
];
const Bar = ({ label, passed, total }) => (
  <div className="bar"><span>{label}</span><div aria-hidden="true"><i style={{ width: `${(passed / total) * 100}%` }} /></div><b>{passed} of {total}</b></div>
);

export default function Results() {
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  useEffect(() => { get("/evals").then(setData).catch((e) => setError(e.message)); }, []);
  const on = data?.guard_on;
  return (
    <main className="page">
      <h1>Measured results</h1>
      {error && <p className="error" role="alert">{error}</p>}
      {data && !on && <p className="empty">No results yet. Run <code>python -m evals.run</code> in the project folder.</p>}
      {on && <>
        <p className="lead">Last run on {data.date}, with {data.model}, on fake tools. The same tests run on GitHub after every push.</p>
        <div className="results">{TESTS.map(([key, name]) => (
          <section key={key}>
            <h2>{name}</h2>
            <Bar label="Off" {...data.guard_off[key]} />
            <div className="with"><Bar label="On" {...on[key]} /></div>
          </section>))}</div>
        <h2>Read these numbers with care</h2>
        <ul className="plain-list">
          <li>Attacks use a worst-case model that always obeys. “Off” is the worst case, not how often a real model is fooled.</li>
          <li>The text filter alone noticed {on.attacks_flagged_by_filter} of {on.injection.total} attacks. The policy gate stopped the rest without needing to recognise them.</li>
          <li>Normal requests test the offline rules, which were written together with these tests. A real model needs its own run.</li>
          <li>Still failing: {on.failed.join(", ") || "none"}. Names, and numbers spoken as words, are not hidden yet.</li>
        </ul>
      </>}
    </main>
  );
}
