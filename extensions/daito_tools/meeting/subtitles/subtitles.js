// =========================================================
// VI -> JA Subtitles — Window controller & view
// =========================================================
// Flow (all inside this window, no background hop = lowest latency):
//   SpeechEngine --interim/final--> controller --translateViToJa--> view
// Interim text is translated at most every INTERIM_TRANSLATE_MS so Japanese
// appears while the user is still speaking; the final text always wins.

import { SpeechEngine } from "./speechEngine.js";
import { translateViToJa } from "./translator.js";

const INTERIM_TRANSLATE_MS = 600;
const MAX_LINES = 30;
const FONT_MIN = 16;
const FONT_MAX = 64;
const STORAGE_KEY_SETTINGS = "viJaSubtitles.settings";

const elToolbar = document.getElementById("toolbar");
const elBtnMic = document.getElementById("btnMic");
const elBtnMicLabel = document.getElementById("btnMicLabel");
const elStatus = document.getElementById("status");
const elBtnSource = document.getElementById("btnSource");
const elBtnFontDown = document.getElementById("btnFontDown");
const elBtnFontUp = document.getElementById("btnFontUp");
const elBtnClear = document.getElementById("btnClear");
const elBtnHideToolbar = document.getElementById("btnHideToolbar");
const elStage = document.getElementById("stage");
const elLines = document.getElementById("lines");
const elPlaceholder = document.getElementById("placeholder");

const gEngine = new SpeechEngine("vi-VN");
const gLines = new Map(); // utterance id -> line state
let gMicOn = false;
let gSettings = { fontSize: 30, showSource: true };

// =========================================================
// SETTINGS
// =========================================================
async function loadSettings() {
  try {
    const data = await chrome.storage.local.get(STORAGE_KEY_SETTINGS);
    gSettings = { ...gSettings, ...(data?.[STORAGE_KEY_SETTINGS] || {}) };
  } catch (e) {}
  applySettings();
}

function saveSettings() {
  try {
    chrome.storage.local.set({ [STORAGE_KEY_SETTINGS]: gSettings }).catch(() => {});
  } catch (e) {}
}

function applySettings() {
  document.documentElement.style.setProperty("--ja-size", `${gSettings.fontSize}px`);
  document.body.classList.toggle("hideSource", !gSettings.showSource);
  elBtnSource.classList.toggle("active", gSettings.showSource);
}

function changeFontSize(delta) {
  gSettings.fontSize = Math.min(FONT_MAX, Math.max(FONT_MIN, gSettings.fontSize + delta));
  applySettings();
  saveSettings();
}

function toggleSource() {
  gSettings.showSource = !gSettings.showSource;
  applySettings();
  saveSettings();
}

// =========================================================
// VIEW
// =========================================================
function setStatus(message, kind = "") {
  elStatus.textContent = message;
  elStatus.className = kind ? `status ${kind}` : "status";
}

function setMicUi(on) {
  gMicOn = on;
  elBtnMic.classList.toggle("on", on);
  elBtnMicLabel.textContent = on ? "Stop" : "Start";
}

function isNearBottom() {
  return elStage.scrollHeight - elStage.scrollTop - elStage.clientHeight < 80;
}

function getOrCreateLine(id) {
  let line = gLines.get(id);
  if (line) return line;

  elPlaceholder.style.display = "none";
  const root = document.createElement("div");
  root.className = "line interim";
  const elJa = document.createElement("div");
  elJa.className = "ja empty";
  const elVi = document.createElement("div");
  elVi.className = "vi";
  root.append(elJa, elVi);

  line = { id, root, elJa, elVi, elError: null, text: "", seq: 0, appliedSeq: 0, isFinal: false, lastTranslateTs: 0, timer: null };
  gLines.set(id, line);

  const stick = isNearBottom();
  for (const other of gLines.values()) other.root.classList.remove("latest");
  root.classList.add("latest");
  elLines.appendChild(root);
  trimLines();
  if (stick) elStage.scrollTop = elStage.scrollHeight;
  return line;
}

function trimLines() {
  while (gLines.size > MAX_LINES) {
    const [oldestId, oldest] = gLines.entries().next().value;
    clearTimeout(oldest.timer);
    oldest.root.remove();
    gLines.delete(oldestId);
  }
}

function removeLine(line) {
  clearTimeout(line.timer);
  line.root.remove();
  gLines.delete(line.id);
}

function renderJa(line, ja) {
  const stick = isNearBottom();
  line.elJa.textContent = ja;
  line.elJa.classList.toggle("empty", !ja);
  if (stick) elStage.scrollTop = elStage.scrollHeight;
}

function renderError(line, message) {
  if (!line.elError) {
    line.elError = document.createElement("div");
    line.elError.className = "lineError";
    line.root.appendChild(line.elError);
  }
  line.elError.textContent = `⚠️ ${message}`;
}

function clearLines() {
  for (const line of gLines.values()) clearTimeout(line.timer);
  gLines.clear();
  elLines.querySelectorAll(".line").forEach((el) => el.remove());
  elPlaceholder.style.display = "";
}

// =========================================================
// TRANSLATION SCHEDULING
// =========================================================
async function translateLine(line, text, isFinal) {
  const seq = ++line.seq;
  line.lastTranslateTs = Date.now();
  try {
    const ja = await translateViToJa(text);
    // Drop out-of-order responses: an older request must not overwrite a newer one
    if (seq < line.appliedSeq || !gLines.has(line.id)) return;
    line.appliedSeq = seq;
    renderJa(line, ja);
    line.elError?.remove();
    line.elError = null;
  } catch (e) {
    console.warn("[Subtitles] Translate failed:", e);
    // Interim failures are harmless (the final retries); only show final errors
    if (isFinal && seq === line.seq && gLines.has(line.id)) renderError(line, e.message || "Translation failed");
  }
}

function scheduleInterimTranslate(line) {
  if (line.timer) return; // a trailing translate is already queued
  const wait = Math.max(0, INTERIM_TRANSLATE_MS - (Date.now() - line.lastTranslateTs));
  line.timer = setTimeout(() => {
    line.timer = null;
    if (!line.isFinal && line.text) translateLine(line, line.text, false);
  }, wait);
}

// =========================================================
// ENGINE EVENTS
// =========================================================
gEngine.addEventListener("interim", (e) => {
  const { id, text } = e.detail;
  const line = getOrCreateLine(id);
  if (line.isFinal) return;
  line.text = text;
  line.elVi.textContent = text;
  scheduleInterimTranslate(line);
});

gEngine.addEventListener("final", (e) => {
  const { id, text } = e.detail;
  if (!text) {
    const line = gLines.get(id);
    if (line && !line.text) removeLine(line);
    return;
  }
  const line = getOrCreateLine(id);
  clearTimeout(line.timer);
  line.timer = null;
  line.isFinal = true;
  line.text = text;
  line.elVi.textContent = text;
  line.root.classList.remove("interim");
  translateLine(line, text, true);
});

gEngine.addEventListener("status", (e) => {
  const { state, message } = e.detail;
  if (state === "listening") {
    setMicUi(true);
    setStatus(message);
  } else if (state === "restarting") {
    setStatus(message, "warn");
  } else if (state === "stopped") {
    setMicUi(false);
    setStatus(message);
  } else if (state === "error") {
    setMicUi(false);
    setStatus(message, "error");
  }
});

// =========================================================
// CONTROLS
// =========================================================
function toggleMic() {
  if (gMicOn) {
    gEngine.stop();
  } else {
    setStatus("Đang bật micro...");
    gEngine.start();
  }
}

function toggleToolbar() {
  elToolbar.classList.toggle("hidden");
}

elBtnMic.addEventListener("click", toggleMic);
elBtnSource.addEventListener("click", toggleSource);
elBtnFontDown.addEventListener("click", () => changeFontSize(-2));
elBtnFontUp.addEventListener("click", () => changeFontSize(2));
elBtnClear.addEventListener("click", clearLines);
elBtnHideToolbar.addEventListener("click", toggleToolbar);

// Don't leave focus on a clicked button, or Space would press it instead of toggling the mic
document.addEventListener("click", (e) => e.target.closest?.("button")?.blur());

document.addEventListener("keydown", (e) => {
  if (e.ctrlKey || e.metaKey || e.altKey) return;
  if (e.key === " ") {
    e.preventDefault();
    toggleMic();
  } else if (e.key === "h" || e.key === "H") toggleToolbar();
  else if (e.key === "v" || e.key === "V") toggleSource();
  else if (e.key === "c" || e.key === "C") clearLines();
  else if (e.key === "+" || e.key === "=") changeFontSize(2);
  else if (e.key === "-") changeFontSize(-2);
});

window.addEventListener("beforeunload", () => gEngine.stop());

// Opening the window = feature on: start listening right away
loadSettings();
if (SpeechEngine.isSupported) {
  setStatus("Đang bật micro...");
  gEngine.start();
} else {
  setStatus("Trình duyệt không hỗ trợ Web Speech API (hãy dùng Google Chrome).", "error");
  elBtnMic.disabled = true;
}
