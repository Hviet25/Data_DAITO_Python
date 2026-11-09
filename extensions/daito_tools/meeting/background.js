// =========================================================
// Meeting Assistant — Background Service Worker
// =========================================================
// Translation strategy (JA -> VI via Google Translate):
//   1. Primary: call Google Translate's web endpoint directly. Fast, needs no
//      tab, and is not affected by Chrome's background-tab throttling (which
//      was the cause of the old "Timeout: Tab dịch không phản hồi" errors).
//   2. Fallback: automate a hidden Google Translate tab (translateContent.js)
//      when the endpoint is unreachable or rate limited.

const SOURCE_LANG = "ja";
const TARGET_LANG = "vi";
const GT_ENDPOINT = "https://translate.googleapis.com/translate_a/single";
const GT_TAB_URL = `https://translate.google.com/?sl=${SOURCE_LANG}&tl=${TARGET_LANG}&op=translate`;

const HTTP_TIMEOUT_MS = 8000;
const HTTP_COOLDOWN_MS = 60000; // skip the endpoint for a while after 429/403
const TAB_JOB_TIMEOUT_MS = 15000;
const TAB_READY_TIMEOUT_MS = 20000;
const LIVE_DEBOUNCE_MS = 1400;
const MAX_CONCURRENT_JOBS = 3;
const MAX_RETRIES = 2;
const MAX_CHUNK_CHARS = 800; // keep GET URLs well under Google's length limit
const CACHE_LIMIT = 500;
const RETRANSLATE_LIMIT = 50; // untranslated items to recover after a (re)connect

const meetPorts = new Map(); // meetTabId -> Port
const previewPorts = new Map(); // meetTabId -> Port
const meetSessions = new Map(); // meetTabId -> { meetingCode, url, connectedAt }
const liveDebounceTimers = new Map(); // jobKey -> timer

// Job queue
const pendingJobs = new Map(); // jobKey -> job
let jobOrder = []; // FIFO of jobKeys
const latestText = new Map(); // jobKey -> newest text requested for that caption
let activeJobs = 0;

const translationCache = new Map(); // ja text -> vi text (insertion-ordered LRU)
let httpBlockedUntil = 0;

// Fallback translate tab
let translateTabId = null;
let translateTabPromise = null;
let tabChain = Promise.resolve();

function log(...args) {
  console.log("[Background]", ...args);
}

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

function jobKey(meetTabId, index) {
  return `${meetTabId}:${index}`;
}

function sendToPreview(tabId, message) {
  const port = previewPorts.get(tabId);
  if (!port) return false;
  try {
    port.postMessage(message);
    return true;
  } catch (e) {
    previewPorts.delete(tabId);
    return false;
  }
}

function sendToMeet(tabId, message) {
  const port = meetPorts.get(tabId);
  if (!port) return false;
  try {
    port.postMessage(message);
    return true;
  } catch (e) {
    meetPorts.delete(tabId);
    return false;
  }
}

// =========================================================
// MEET MESSAGES
// =========================================================
function handleMeetMessage(tabId, msg) {
  if (!msg?.type) return;

  if (msg.type === "PING") {
    sendToMeet(tabId, { type: "PONG" });
    return;
  }

  if (msg.type === "MEET_READY") {
    const url = String(msg.url || "");
    if (!url.startsWith("https://meet.google.com/")) return;
    meetSessions.set(tabId, {
      meetingCode: msg.meetingCode || "",
      url,
      connectedAt: Date.now(),
    });

    sendToPreview(tabId, { type: "MEET_CONNECTED", data: meetSessions.get(tabId) });

    // Pull the current captions: refreshes an open preview and lets us
    // re-translate anything left untranslated by a worker restart.
    sendToMeet(tabId, { type: "REQUEST_CURRENT_CAPTIONS" });
    return;
  }

  if (msg.type === "CURRENT_CAPTIONS") {
    const arrItems = Array.isArray(msg.arrItems) ? msg.arrItems : [];
    sendToPreview(tabId, { type: "CURRENT_CAPTIONS", data: { arrItems } });
    retranslateMissing(tabId, arrItems);
    return;
  }

  if (msg.type === "CAPTION_LIVE") {
    // Forward live caption to preview immediately for real-time display
    sendToPreview(tabId, { type: "CAPTION_LIVE", data: msg.data });

    // Only translate live captions once the speaker has paused, to avoid
    // spamming Google Translate with incomplete fragments
    if (msg.data && Number.isInteger(Number(msg.data.index))) {
      debouncedEnqueueTranslate(tabId, msg.data, LIVE_DEBOUNCE_MS);
    }
    return;
  }

  if (msg.type === "CAPTION_FINAL") {
    const data = msg.data;
    if (!data) return;
    sendToPreview(tabId, { type: "CAPTION_FINAL", data });

    const key = jobKey(tabId, Number(data.index));
    if (liveDebounceTimers.has(key)) {
      clearTimeout(liveDebounceTimers.get(key));
      liveDebounceTimers.delete(key);
    }

    // Immediately translate the complete, stabilized sentence
    enqueueTranslate(tabId, data);
  }
}

function retranslateMissing(meetTabId, arrItems) {
  let budget = RETRANSLATE_LIMIT;
  for (let index = arrItems.length - 1; index >= 0 && budget > 0; index--) {
    const item = arrItems[index];
    if (!item?.text || item.translation) continue;
    if (pendingJobs.has(jobKey(meetTabId, index))) continue;
    enqueueTranslate(meetTabId, { index, text: item.text, speaker: item.speaker });
    budget--;
  }
}

// =========================================================
// TRANSLATION QUEUE
// =========================================================
function debouncedEnqueueTranslate(meetTabId, data, delayMs) {
  const key = jobKey(meetTabId, Number(data.index));
  if (liveDebounceTimers.has(key)) clearTimeout(liveDebounceTimers.get(key));

  const timer = setTimeout(() => {
    liveDebounceTimers.delete(key);
    enqueueTranslate(meetTabId, data);
  }, delayMs);

  liveDebounceTimers.set(key, timer);
}

function enqueueTranslate(meetTabId, data, retries = 0) {
  const index = Number(data.index);
  const text = String(data.text || "").trim();
  if (!Number.isInteger(index) || !text) return;

  const key = jobKey(meetTabId, index);
  latestText.set(key, text);

  // Deduplicate: a pending job for the same caption just gets the newer text
  const existing = pendingJobs.get(key);
  if (existing) {
    existing.text = text;
    existing.retries = Math.min(existing.retries, retries);
  } else {
    pendingJobs.set(key, { key, meetTabId, index, text, retries });
    jobOrder.push(key);
  }

  pumpQueue();
}

function pumpQueue() {
  while (activeJobs < MAX_CONCURRENT_JOBS && jobOrder.length > 0) {
    const key = jobOrder.shift();
    const job = pendingJobs.get(key);
    pendingJobs.delete(key);
    if (job) runJob(job);
  }
}

async function runJob(job) {
  activeJobs++;
  sendToPreview(job.meetTabId, {
    type: "TRANSLATION_STATUS",
    data: { index: job.index, status: "translating" },
  });

  try {
    const translation = await translate(job.text);

    // A newer version of this caption arrived meanwhile; its own job delivers
    if (latestText.get(job.key) !== job.text) return;
    latestText.delete(job.key);

    const data = { index: job.index, translation };
    sendToPreview(job.meetTabId, { type: "TRANSLATION_RESULT", data });
    sendToMeet(job.meetTabId, { type: "SET_TRANSLATION", data });
  } catch (e) {
    const errorMsg = e?.message || String(e);
    log(`Translation failed for caption ${job.index}:`, errorMsg);

    if (latestText.get(job.key) !== job.text) return;
    if (!meetSessions.has(job.meetTabId) && !meetPorts.has(job.meetTabId)) return;

    if (job.retries < MAX_RETRIES) {
      const attempt = job.retries + 1;
      log(`Retrying caption ${job.index} (attempt ${attempt + 1}/${MAX_RETRIES + 1})...`);
      setTimeout(() => {
        // Skip if a newer job for this caption already took over
        if (latestText.get(job.key) !== job.text || pendingJobs.has(job.key)) return;
        enqueueTranslate(job.meetTabId, job, attempt);
      }, 1000 * attempt);
    } else {
      latestText.delete(job.key);
      sendToPreview(job.meetTabId, {
        type: "TRANSLATION_ERROR",
        data: { index: job.index, error: errorMsg },
      });
    }
  } finally {
    activeJobs--;
    pumpQueue();
  }
}

function dropJobsForMeetTab(meetTabId) {
  const prefix = `${meetTabId}:`;
  for (const key of Array.from(pendingJobs.keys())) {
    if (key.startsWith(prefix)) pendingJobs.delete(key);
  }
  jobOrder = jobOrder.filter((key) => !key.startsWith(prefix));
  for (const key of Array.from(latestText.keys())) {
    if (key.startsWith(prefix)) latestText.delete(key);
  }
  for (const [key, timer] of liveDebounceTimers.entries()) {
    if (key.startsWith(prefix)) {
      clearTimeout(timer);
      liveDebounceTimers.delete(key);
    }
  }
}

// =========================================================
// TRANSLATION ENGINES
// =========================================================
async function translate(text) {
  const cached = translationCache.get(text);
  if (cached) return cached;

  let translation = "";
  if (Date.now() >= httpBlockedUntil) {
    try {
      translation = await translateViaHttp(text);
    } catch (e) {
      log("Google Translate endpoint failed, falling back to translate tab:", e.message);
      if (e.status === 429 || e.status === 403) {
        httpBlockedUntil = Date.now() + HTTP_COOLDOWN_MS;
      }
    }
  }

  if (!translation) translation = await translateViaTab(text);

  translationCache.set(text, translation);
  if (translationCache.size > CACHE_LIMIT) {
    translationCache.delete(translationCache.keys().next().value);
  }
  return translation;
}

function splitIntoChunks(text) {
  if (text.length <= MAX_CHUNK_CHARS) return [text];

  // Split after sentence punctuation, then pack sentences into chunks
  const sentences = text.match(/[^。！？!?．.]+[。！？!?．.]*/g) || [text];
  const chunks = [];
  let current = "";
  for (const sentence of sentences) {
    for (let i = 0; i < sentence.length; i += MAX_CHUNK_CHARS) {
      const piece = sentence.slice(i, i + MAX_CHUNK_CHARS);
      if (current.length + piece.length > MAX_CHUNK_CHARS) {
        if (current) chunks.push(current);
        current = piece;
      } else {
        current += piece;
      }
    }
  }
  if (current) chunks.push(current);
  return chunks;
}

async function fetchWithTimeout(url, options, timeoutMs) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    return await fetch(url, { ...options, signal: controller.signal });
  } catch (e) {
    if (e.name === "AbortError") throw new Error(`Timeout sau ${timeoutMs / 1000}s`);
    throw e;
  } finally {
    clearTimeout(timer);
  }
}

async function translateViaHttp(text) {
  const parts = [];
  for (const chunk of splitIntoChunks(text)) {
    const params = new URLSearchParams({
      client: "gtx",
      sl: SOURCE_LANG,
      tl: TARGET_LANG,
      dt: "t",
      q: chunk,
    });
    const response = await fetchWithTimeout(
      `${GT_ENDPOINT}?${params}`,
      { method: "GET", credentials: "omit" },
      HTTP_TIMEOUT_MS,
    );
    if (!response.ok) {
      const err = new Error(`HTTP ${response.status}`);
      err.status = response.status;
      throw err;
    }

    // Response shape: [[["translated", "source", ...], ...], ...]
    const data = await response.json();
    const segments = Array.isArray(data?.[0]) ? data[0] : [];
    const translated = segments.map((seg) => (Array.isArray(seg) ? seg[0] || "" : "")).join("");
    if (!translated.trim()) throw new Error("Google Translate trả về kết quả rỗng.");
    parts.push(translated.trim());
  }
  return parts.join(" ");
}

function withTimeout(promise, timeoutMs, message) {
  let timer;
  const timeout = new Promise((_, reject) => {
    timer = setTimeout(() => reject(new Error(message)), timeoutMs);
  });
  return Promise.race([promise, timeout]).finally(() => clearTimeout(timer));
}

// The tab has a single textarea, so tab translations run one at a time
function translateViaTab(text) {
  const run = tabChain.then(() => translateInTab(text));
  tabChain = run.catch(() => {});
  return run;
}

async function translateInTab(text) {
  const tabId = await ensureTranslateTab();
  const response = await withTimeout(
    chrome.tabs.sendMessage(tabId, { type: "TRANSLATE_TEXT", data: { text } }),
    TAB_JOB_TIMEOUT_MS,
    "Timeout: Tab dịch không phản hồi.",
  );
  const translation = String(response?.translation || "").trim();
  if (response?.error || !translation) {
    throw new Error(response?.error || "Không có kết quả dịch.");
  }
  return translation;
}

// =========================================================
// FALLBACK TRANSLATE TAB
// =========================================================
async function pingTranslator(tabId) {
  try {
    return await withTimeout(
      chrome.tabs.sendMessage(tabId, { type: "PING_TRANSLATOR" }),
      2000,
      "ping timeout",
    );
  } catch (e) {
    return null; // content script missing (tab loading or orphaned)
  }
}

async function waitForTranslatorReady(tabId, timeoutMs) {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    const res = await pingTranslator(tabId);
    if (res?.ok && res.ready) return true;
    await sleep(500);
  }
  return false;
}

async function storeTranslateTabId(tabId) {
  translateTabId = tabId;
  try {
    if (tabId === null) await chrome.storage.session.remove("translateTabId");
    else await chrome.storage.session.set({ translateTabId: tabId });
  } catch (e) {}
}

async function loadTranslateTabId() {
  if (translateTabId !== null) return translateTabId;
  try {
    const data = await chrome.storage.session.get("translateTabId");
    if (Number.isInteger(data?.translateTabId)) translateTabId = data.translateTabId;
  } catch (e) {}
  return translateTabId;
}

function ensureTranslateTab() {
  if (!translateTabPromise) {
    translateTabPromise = openTranslateTab().finally(() => {
      translateTabPromise = null;
    });
  }
  return translateTabPromise;
}

async function openTranslateTab() {
  // 1. Reuse our own tab (survives service worker restarts via storage.session)
  const existingId = await loadTranslateTabId();
  if (existingId !== null) {
    const tab = await chrome.tabs.get(existingId).catch(() => null);
    if (tab?.url?.startsWith("https://translate.google.com/")) {
      chrome.tabs.update(existingId, { autoDiscardable: false }).catch(() => {});
      const ping = await pingTranslator(existingId);
      if (ping?.ok && ping.ready) return existingId;

      if (!ping) {
        // Content script orphaned (e.g. extension was reloaded) — reload the tab
        log("Translate tab content script unresponsive, reloading tab...");
        await chrome.tabs.reload(existingId).catch(() => {});
      }
      if (await waitForTranslatorReady(existingId, TAB_READY_TIMEOUT_MS)) return existingId;
      log("Translate tab never became ready, opening a new one...");
      chrome.tabs.remove(existingId).catch(() => {});
    }
    await storeTranslateTabId(null);
  }

  // 2. Create a dedicated Google Translate tab in the background
  log("Creating Google Translate fallback tab...");
  const tab = await chrome.tabs.create({ url: GT_TAB_URL, active: false });
  if (!Number.isInteger(tab?.id)) throw new Error("Không mở được tab Google Translate.");
  await storeTranslateTabId(tab.id);
  chrome.tabs.update(tab.id, { autoDiscardable: false }).catch(() => {});

  if (!(await waitForTranslatorReady(tab.id, TAB_READY_TIMEOUT_MS))) {
    throw new Error("Tab Google Translate chưa sẵn sàng.");
  }
  return tab.id;
}

// =========================================================
// CONNECTIONS
// =========================================================
chrome.runtime.onConnect.addListener((port) => {
  if (port.name === "meet") {
    const tabId = port.sender?.tab?.id;
    if (!Number.isInteger(tabId)) return;
    meetPorts.set(tabId, port);
    port.onMessage.addListener((msg) => handleMeetMessage(tabId, msg));
    port.onDisconnect.addListener(() => {
      if (meetPorts.get(tabId) === port) meetPorts.delete(tabId);
      sendToPreview(tabId, { type: "MEET_DISCONNECTED" });
    });
    return;
  }

  if (port.name === "preview") {
    let meetTabId = null;
    port.onMessage.addListener((msg) => {
      if (msg?.type !== "PREVIEW_INIT") return;
      meetTabId = Number(msg.tabId);
      if (!Number.isInteger(meetTabId)) return;
      previewPorts.set(meetTabId, port);

      if (meetPorts.has(meetTabId)) {
        port.postMessage({ type: "MEET_CONNECTED", data: meetSessions.get(meetTabId) });
        sendToMeet(meetTabId, { type: "REQUEST_CURRENT_CAPTIONS" });
      } else {
        port.postMessage({ type: "MEET_WAITING" });
      }
    });
    port.onDisconnect.addListener(() => {
      if (meetTabId !== null && previewPorts.get(meetTabId) === port) {
        previewPorts.delete(meetTabId);
      }
    });
  }
});

// One-off messages (Meet content script falls back to these when its port is down)
chrome.runtime.onMessage.addListener((msg, sender) => {
  const tabId = sender?.tab?.id;
  if (!Number.isInteger(tabId)) return;
  if (String(sender.url || "").startsWith("https://meet.google.com/")) {
    handleMeetMessage(tabId, msg);
  }
});

chrome.tabs.onRemoved.addListener((tabId) => {
  if (tabId === translateTabId) {
    storeTranslateTabId(null);
  }

  if (meetPorts.has(tabId) || meetSessions.has(tabId)) {
    meetPorts.delete(tabId);
    meetSessions.delete(tabId);
    previewPorts.delete(tabId);
    dropJobsForMeetTab(tabId);
  }
});
