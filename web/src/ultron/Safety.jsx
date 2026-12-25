import { useState } from "react";
import Lab from "../Lab.jsx";
import Results from "../Results.jsx";

const RULES = [
  ["Look, read, search my things", "Runs at once", "Runs at once"], ["Open apps, add tasks", "Runs at once", "Asks you"], ["Change files, type for you", "Asks you", "Asks you"],
  ["Run a command", "Asks you", "Button only"], ["Send a mail", "Asks you", "Refused"], ["Erase disks, turn off protection", "Refused", "Refused"],
];

export default function Safety() {
  const [view, setView] = useState("rules");
  return (
    <div className="safety">
      <div className="pills" role="group" aria-label="Safety pages">{[["rules", "Rules"], ["lab", "Try to trick me"], ["results", "Test results"]].map(([k, v]) => <button key={k} aria-pressed={view === k} onClick={() => setView(k)}>{v}</button>)}</div>
      {view === "lab" && <Lab />}
      {view === "results" && <Results />}
      {view === "rules" && <main className="page">
        <h1>What I may do</h1>
        <p>Mail, web pages, files and your screen can hold hidden orders meant for me. Once I have read such text, I get stricter until you start fresh. The language model cannot change these rules.</p>
        <table><thead><tr><th>Action</th><th>Only you spoke</th><th>After outside text</th></tr></thead>
          <tbody>{RULES.map(([what, ...cells]) => <tr key={what}><th>{what}</th>{cells.map((c, i) => <td key={i} className={{ "Runs at once": "go", Refused: "no" }[c] || "wait"}>{c}</td>)}</tr>)}</tbody></table>
        <h2>Your screen</h2>
        <p>I only look when you ask. Pictures are never saved. If you added a Gemini or Groq key, the picture goes to that service, with phone numbers, mail addresses and card numbers painted over first. Names and other private text stay visible, so close private windows before you ask.</p>
      </main>}
    </div>
  );
}
