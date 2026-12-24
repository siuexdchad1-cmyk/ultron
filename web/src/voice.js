// Ears and mouth. The browser's own speech tools are free and need no key.
import { sendAudio } from "./api.js";

const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
export const canListen = Boolean(Recognition);

const PROBLEMS = {
  "not-allowed": "The microphone is blocked. Allow it from the icon beside the address bar.",
  "service-not-allowed": "This browser does not allow speech recognition. Use Chrome or Edge.",
  "no-speech": "I did not hear anything. Press the button and try again.",
  "audio-capture": "No microphone was found. Plug one in, or type instead.",
  network: "Speech recognition needs the internet. You can still type.",
  "language-not-supported": "This browser cannot understand that language. Try Chrome.",
};

// Both kinds of listener return a stop function. stop() uses what was heard; stop(true) throws it away.
export function listen(lang, { onPartial, onDone, onError }) {
  const ear = new Recognition();
  ear.lang = `${lang}-IN`;
  ear.interimResults = true;
  let text = "", failed = false; // failed also means "thrown away"
  ear.onresult = (e) => {
    text = [...e.results].map((r) => r[0].transcript).join("");
    onPartial(text);
  };
  ear.onerror = (e) => {
    if (e.error === "aborted") return;
    failed = true;
    onError(PROBLEMS[e.error] || `Speech recognition stopped (${e.error}).`);
  };
  ear.onend = () => { if (!failed) onDone(text.trim()); };
  ear.start();
  return (discard) => { if (discard) { failed = true; ear.abort(); } else ear.stop(); };
}

export function record(lang, { onDone, onError, onBusy }) {
  let recorder, stopped = false, discarded = false;
  navigator.mediaDevices.getUserMedia({ audio: true }).then((stream) => {
    const parts = [];
    recorder = new MediaRecorder(stream);
    recorder.ondataavailable = (e) => parts.push(e.data);
    recorder.onstop = async () => {
      stream.getTracks().forEach((t) => t.stop());
      if (discarded) return;
      onBusy();
      try { onDone((await sendAudio(new Blob(parts, { type: recorder.mimeType }), lang)).text); } catch (e) { onError(e.message); }
    };
    recorder.start();
    if (stopped) recorder.stop();
  }).catch(() => onError(PROBLEMS["not-allowed"]));
  return (discard) => { stopped = true; discarded = Boolean(discard); if (recorder?.state === "recording") recorder.stop(); };
}

const voices = () => window.speechSynthesis?.getVoices() ?? [];
window.speechSynthesis?.addEventListener?.("voiceschanged", voices);

export function speak(text, lang, { onStart, onEnd }) {
  if (!window.speechSynthesis) return onEnd();
  stopSpeaking();
  const all = voices();
  const pick = (code) => all.find((v) => v.lang.replace("_", "-").startsWith(code) && /natural|google/i.test(v.name)) || all.find((v) => v.lang.replace("_", "-").startsWith(code));
  // Few laptops have a Marathi voice. A Hindi voice can read the same script.
  const voice = pick(`${lang}-IN`) || pick(lang) || (lang === "mr" && pick("hi"));
  // Short pieces, because Chrome goes silent in the middle of long ones.
  const pieces = text.replace(/\((?:sample )?(?:Gmail|GitHub|Notion)\)/g, "").replace(/_{3,}/g, " blank ").match(/[^.!?।]+[.!?।]*/g) || [text];
  let started = false;
  pieces.forEach((piece, i) => {
    const line = new SpeechSynthesisUtterance(piece.trim());
    line.lang = voice?.lang || `${lang}-IN`;
    if (voice) line.voice = voice;
    line.onstart = () => { if (!started) { started = true; onStart(); } };
    if (i === pieces.length - 1) line.onend = onEnd;
    line.onerror = (e) => { if (e.error !== "interrupted" && e.error !== "canceled") onEnd(); };
    window.speechSynthesis.speak(line);
  });
}
export const stopSpeaking = () => window.speechSynthesis?.cancel();
