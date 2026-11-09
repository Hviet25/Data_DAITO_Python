// =========================================================
// Google Translate Content Script — fallback translator
// =========================================================
// Used by background.js only when the Google Translate endpoint fails.
// Each TRANSLATE_TEXT request is answered through sendResponse, so results
// can never get lost on a stale or unregistered port.
//
// This tab normally runs hidden, where Chrome throttles timers (down to once
// a minute after a few minutes). Waiting is therefore driven by a
// MutationObserver plus one-shot timers instead of a polling loop.

const SETTLE_MS = 300; // output must stay unchanged this long
const CLEAR_TIMEOUT_MS = 1500;
const OUTPUT_TIMEOUT_MS = 12000;

let gBusy = Promise.resolve();

function log(...args) {
  console.log("[TranslateContent]", ...args);
}

// Auto-dismiss Google privacy/cookie consent dialogs if present
function dismissConsentBanners() {
  try {
    const labels = [
      "accept all",
      "i agree",
      "chấp nhận tất cả",
      "đồng ý",
      "すべて同意",
      "同意する",
      "tout accepter",
      "alle akzeptieren",
    ];
    const btn = Array.from(document.querySelectorAll("button")).find((b) =>
      labels.includes((b.textContent || "").toLowerCase().trim()),
    );
    if (btn) {
      log("Auto-dismissing Google consent banner...");
      btn.click();
    }
  } catch (e) {}
}

function findSourceTextarea() {
  const selectors = [
    'textarea[aria-label*="Source text"]',
    'textarea[aria-label*="Văn bản nguồn"]',
    'textarea[aria-label*="原文"]',
    'textarea[aria-label*="Original text"]',
    "textarea.er8xn",
    "textarea",
  ];
  for (const selector of selectors) {
    const el = document.querySelector(selector);
    // Do NOT require offsetHeight > 0: hidden tabs may report 0
    if (el && !el.disabled) return el;
  }
  return null;
}

function setTextareaValue(textarea, value) {
  try {
    textarea.focus();
  } catch (e) {}

  const descriptor = Object.getOwnPropertyDescriptor(Object.getPrototypeOf(textarea), "value");
  if (descriptor?.set) descriptor.set.call(textarea, value);
  else textarea.value = value;

  // Dispatch rich events so Google Translate's controllers react
  textarea.dispatchEvent(new Event("focus", { bubbles: true }));
  textarea.dispatchEvent(new KeyboardEvent("keydown", { bubbles: true, key: "a" }));
  textarea.dispatchEvent(
    new InputEvent("input", {
      bubbles: true,
      cancelable: true,
      inputType: value ? "insertText" : "deleteContentBackward",
      data: value || null,
    }),
  );
  textarea.dispatchEvent(new KeyboardEvent("keyup", { bubbles: true, key: "a" }));
  textarea.dispatchEvent(new Event("change", { bubbles: true }));
}

function getTranslationText() {
  // 1. Primary translation spans
  const spans = document.querySelectorAll(".ryNqvb");
  if (spans.length > 0) {
    const text = Array.from(spans)
      .map((el) => el.textContent || "")
      .join(" ")
      .replace(/\s+/g, " ")
      .trim();
    if (text) return text;
  }

  // 2. Alternative containers in Google Translate DOM
  const altSelectors = ['[jsname="W297wb"]', ".HwtZe", "span.Q4iAWc", "[data-result-index]"];
  for (const sel of altSelectors) {
    const container = document.querySelector(sel);
    const text = (container?.textContent || "").replace(/\s+/g, " ").trim();
    if (text) return text;
  }

  return "";
}

/**
 * Resolve once `predicate(getTranslationText())` holds and the output has not
 * changed for SETTLE_MS. On timeout resolves with the last seen output.
 */
function waitForOutput(predicate, timeoutMs) {
  return new Promise((resolve) => {
    let settleTimer = null;
    let lastSeen = getTranslationText();
    let done = false;

    const finish = (value) => {
      if (done) return;
      done = true;
      observer.disconnect();
      clearTimeout(settleTimer);
      clearTimeout(timeoutTimer);
      resolve(value);
    };

    const evaluate = () => {
      const current = getTranslationText();
      lastSeen = current;
      clearTimeout(settleTimer);
      if (predicate(current)) {
        settleTimer = setTimeout(() => {
          if (getTranslationText() === current) finish(current);
          else evaluate();
        }, SETTLE_MS);
      }
    };

    const observer = new MutationObserver(evaluate);
    observer.observe(document.body, { childList: true, subtree: true, characterData: true });
    const timeoutTimer = setTimeout(() => finish(lastSeen), timeoutMs);
    evaluate();
  });
}

async function waitForTextarea(timeoutMs) {
  const deadline = Date.now() + timeoutMs;
  let textarea = findSourceTextarea();
  while (!textarea && Date.now() < deadline) {
    await new Promise((r) => setTimeout(r, 300));
    textarea = findSourceTextarea();
  }
  return textarea;
}

async function translateText(rawText) {
  const text = String(rawText || "").trim();
  if (!text) return { translation: "", error: "Văn bản trống." };

  const textarea = await waitForTextarea(3000);
  if (!textarea) {
    return { translation: "", error: "Không tìm thấy ô nhập liệu Google Translate." };
  }

  // Clear the previous sentence first so its translation is not picked up
  if (textarea.value) {
    setTextareaValue(textarea, "");
    await waitForOutput((out) => !out, CLEAR_TIMEOUT_MS);
  }
  const stale = getTranslationText(); // anything still shown is leftover

  setTextareaValue(textarea, text);
  const translation = await waitForOutput((out) => !!out && out !== stale, OUTPUT_TIMEOUT_MS);

  if (!translation || translation === stale) {
    log("Google Translate timed out without new output.");
    return { translation: "", error: "Timeout: Google Translate không trả về kết quả." };
  }
  return { translation, error: "" };
}

chrome.runtime.onMessage.addListener((msg, _sender, sendResponse) => {
  if (msg?.type === "PING_TRANSLATOR") {
    dismissConsentBanners();
    sendResponse({ ok: true, ready: !!findSourceTextarea() });
    return;
  }

  if (msg?.type === "TRANSLATE_TEXT") {
    // Serialize: the page has a single source textarea
    const run = gBusy.then(() => translateText(msg.data?.text));
    gBusy = run.catch(() => {});
    run
      .then(sendResponse)
      .catch((e) => sendResponse({ translation: "", error: e?.message || String(e) }));
    return true; // keep the channel open for the async response
  }
});

dismissConsentBanners();
