// Calls to the Python server. The X-Assistant header proves the request came from this page.
const headers = { "Content-Type": "application/json", "X-Assistant": "1" };

async function check(reply) {
  if (reply.ok) return reply;
  const body = await reply.json().catch(() => ({}));
  const error = new Error(typeof body.detail === "string" ? body.detail : `The server answered with error ${reply.status}.`);
  error.status = reply.status;
  throw error;
}

const request = (path, options) =>
  fetch(`/api${path}`, options).catch(() => {
    throw new Error("The assistant's server is not running. Start it with run.bat, then try again.");
  }).then(check);

export const get = (path) => request(path).then((r) => r.json());
export const post = (path, body) => request(path, { method: "POST", headers, body: JSON.stringify(body) }).then((r) => r.json());
export const remove = (path) => request(path, { method: "DELETE", headers });
export const sendAudio = (blob, lang) =>
  request(`/speech?lang=${lang}`, { method: "POST", headers: { "X-Assistant": "1", "Content-Type": blob.type || "audio/webm" }, body: blob }).then((r) => r.json());

// Reads events one line at a time, so the trace grows while the agent works.
export async function chat(body, onEvent) {
  const reply = await request("/chat", { method: "POST", headers, body: JSON.stringify(body) });
  const reader = reply.body.pipeThrough(new TextDecoderStream()).getReader();
  let rest = "";
  for (;;) {
    const { value, done } = await reader.read();
    rest += value || "";
    const lines = rest.split("\n");
    rest = lines.pop();
    lines.filter(Boolean).forEach((line) => onEvent(JSON.parse(line)));
    if (done) return;
  }
}
