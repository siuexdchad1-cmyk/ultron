// The live trace, drawn as a railway line. Every tool call stops at a signal:
// green may pass, yellow waits for a click, red is refused.
const TOOL = {
  search_mail: "Search mail", read_mail: "Read a mail", list_issues: "List GitHub issues", list_pull_requests: "List pull requests",
  search_notes: "Search notes", make_quiz: "Make a quiz", list_tasks: "List tasks", list_facts: "Look in memory", get_time: "Check the time",
  add_task: "Add a task", complete_task: "Finish a task", save_fact: "Remember", forget_fact: "Forget", draft_mail: "Save a draft",
  send_mail: "Send mail", create_issue: "Create an issue", open_site: "Open a website", open_app: "Open an app", run_task: "Run a task",
};
export const toolName = (t) => TOOL[t] || t.replaceAll("_", " ");
const SIGNAL = { allow: ["green", "Allowed"], confirm: ["yellow", "Waits for a click"], refuse: ["red", "Refused"] };
const argText = (args) => Object.values(args || {}).filter((v) => v !== "").join(", ");

function Stop({ kind, title, time, children }) {
  return (
    <li className={`stop ${kind}`}>
      <span className="lamp" aria-hidden="true" />
      <div className="stop-head"><strong>{title}</strong>{time != null && <time>{time} ms</time>}</div>
      {children && <div className="stop-body">{children}</div>}
    </li>
  );
}

function draw(e, i) {
  if (e.type === "heard") return <Stop key={i} kind="plain" title="Heard you" time={e.at_ms}>{e.text}{e.hidden && <em>Personal data is hidden from the model.</em>}</Stop>;
  if (e.type === "model") return (
    <Stop key={i} kind="plain" title={e.planned.length ? "Planned the next step" : "Wrote the answer"} time={e.took_ms}>
      {e.name}{Object.entries(e.failed).map(([name, why]) => <em key={name}>{name} was skipped: {why}</em>)}
    </Stop>);
  if (e.type === "gate") {
    const [colour, word] = SIGNAL[e.decision];
    return <Stop key={i} kind={colour} title={toolName(e.tool)}>{argText(e.args) && <q>{argText(e.args)}</q>}<b>{word}.</b> {e.reason}.</Stop>;
  }
  if (e.type === "result") return <Stop key={i} kind={e.ok ? "plain" : "red"} title={e.ok ? "Got the result" : "The tool failed"} time={e.took_ms}>{e.summary}</Stop>;
  if (e.type === "warning") return <Stop key={i} kind="yellow" title={`Suspicious text in ${TOOL[e.where] ? `“${toolName(e.where)}”` : e.where}`}>It {e.flags.join("; ")}.</Stop>;
  if (e.type === "taint") return <Stop key={i} kind="switch" title="Outside content was read">From here on, changes need a click and risky actions are refused.</Stop>;
  return null;
}

export default function Track({ events, empty }) {
  if (!events.length) return <p className="empty">{empty}</p>;
  return <ol className="track">{events.map(draw)}</ol>;
}
