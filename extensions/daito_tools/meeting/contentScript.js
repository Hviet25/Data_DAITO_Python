function normalizeText(str) {
  return (str || "").replace(/\s+/g, " ").trim();
}

let gContextInvalidated = false;

let gMeetPort = null;

let gPingInterval = null;

function connectToBackground() {
  try {
    if (gMeetPort) return;

    gMeetPort = chrome.runtime.connect({ name: "meet" });
    gMeetPort.postMessage({
      type: "MEET_READY",
      meetingCode: getMeetingCodeFromUrl(),
      url: location.href,
    });

    // Keep-Alive mechanism to prevent service worker timeout
    if (gPingInterval) clearInterval(gPingInterval);
    gPingInterval = setInterval(() => {
      if (gMeetPort && isExtensionContextAlive()) {
        try {
          gMeetPort.postMessage({ type: "PING" });
        } catch (e) {
          gMeetPort = null;
        }
      }
    }, 25000);

    gMeetPort.onMessage.addListener((msg) => {
      if (msg?.type === "PONG") return; // Ignore keep-alive

      if (msg?.type === "REQUEST_CURRENT_CAPTIONS") {
        try {
          gMeetPort?.postMessage({
            type: "CURRENT_CAPTIONS",
            arrItems: gRecorder.arrItems || [],
          });
        } catch (e) {}
        return;
      }

      if (msg?.type === "SET_TRANSLATION") {
        try {
          const index = Number(msg.data?.index);
          const translation = normalizeText(msg.data?.translation);
          if (!Number.isInteger(index) || !gRecorder.arrItems[index]) return;

          gRecorder.arrItems[index].translation = translation;
          gRecorder.arrItems[index].translationStatus = "done";
          scheduleFlush("translation");
        } catch (e) {}
      }
    });

    gMeetPort.onDisconnect.addListener(() => {
      gMeetPort = null;
      if (gPingInterval) clearInterval(gPingInterval);
      if (isExtensionContextAlive()) setTimeout(connectToBackground, 1000);
    });
  } catch (e) {
    gMeetPort = null;
    if (isExtensionContextAlive()) setTimeout(connectToBackground, 1000);
  }
}

function isExtensionContextAlive() {
  try {
    return !!chrome?.runtime?.id;
  } catch (e) {
    return false;
  }
}

const STORAGE_KEY_CAPTION_SELECTORS = "captionSelectors";

const DEFAULT_CAPTION_SELECTORS = Object.freeze({
  // Multi-selector: robust against Google Meet UI changes
  rootSelector:
    '[role="region"][aria-label="Captions"], [role="region"][aria-label="字幕"], [role="region"][aria-label="Phụ đề"], .vNKgIf.UDinHf',
  blockSelector: "div.nMcdL",
  speakerSelector: "span.NWpY1d",
  textSelector: "div.ygicle",
});

let gCaptionSelectors = {
  ...DEFAULT_CAPTION_SELECTORS,
};

const STORAGE_KEY_RECORDING_PREFIX = "meetRecording:";
const RECORDING_FLUSH_DEBOUNCE_MS = 2000;
const RECORDING_FLUSH_MAX_INTERVAL_MS = 10000;
const STABLE_CAPTION_MS = 900;
const gCaptionTimers = new Map();

function safeSendMessage(message) {
  if (!isExtensionContextAlive()) {
    return;
  }

  try {
    if (gMeetPort) {
      gMeetPort.postMessage(message);

      return;
    }
  } catch (e) {
    gMeetPort = null;
  }

  try {
    chrome.runtime.sendMessage(message).catch(() => {});
  } catch (e) {
    // ignore
  }
}

function getMeetingCodeFromUrl() {
  try {
    const path = String(location?.pathname || "").replace(/^\/+/, "");
    const firstSeg = path.split("/")[0];
    return normalizeText(firstSeg) || "unknown";
  } catch (e) {
    return "unknown";
  }
}

function buildSessionKey() {
  const meetingCode = getMeetingCodeFromUrl();
  return `${meetingCode}:${gRecorder.sessionStartTs}`;
}

function getRecordingStorageKey(sessionKey) {
  return `${STORAGE_KEY_RECORDING_PREFIX}${sessionKey}`;
}

function nowIso() {
  try {
    return new Date().toISOString();
  } catch (e) {
    return "";
  }
}

function safeSpeaker(speaker) {
  return normalizeText(speaker) || "Unknown";
}

const gRecorder = {
  sessionStartTs: Date.now(),
  sessionKey: null,
  meetingCode: null,
  isStarted: false,
  arrItems: [],
  wmBlockToIndex: new WeakMap(),
  elObservedRoot: null,
  moCaptions: null,
  flushTimer: null,
  lastFlushTs: 0,
  lastChangeTs: 0,
};

async function flushRecordingToStorage(reason) {
  if (!isExtensionContextAlive()) {
    return;
  }

  if (!gRecorder.sessionKey) {
    gRecorder.sessionKey = buildSessionKey();
  }

  const key = getRecordingStorageKey(gRecorder.sessionKey);
  const payload = {
    meta: {
      sessionKey: gRecorder.sessionKey,
      meetingCode: gRecorder.meetingCode || getMeetingCodeFromUrl(),
      url: String(location?.href || ""),
      startedAt: gRecorder.sessionStartTs,
      startedAtIso: new Date(gRecorder.sessionStartTs).toISOString(),
      reason: String(reason || ""),
    },
    arrItems: gRecorder.arrItems,
  };

  try {
    await chrome.storage.local.set({
      [key]: payload,
    });

    gRecorder.lastFlushTs = Date.now();
  } catch (e) {}
}

function scheduleFlush(reason) {
  gRecorder.lastChangeTs = Date.now();
  if (gRecorder.flushTimer) {
    clearTimeout(gRecorder.flushTimer);
  }
  const elapsedSinceLastFlush = Date.now() - (gRecorder.lastFlushTs || 0);
  const mustFlushSoon =
    elapsedSinceLastFlush >= RECORDING_FLUSH_MAX_INTERVAL_MS;
  const delay = mustFlushSoon ? 0 : RECORDING_FLUSH_DEBOUNCE_MS;
  gRecorder.flushTimer = setTimeout(() => {
    gRecorder.flushTimer = null;
    flushRecordingToStorage(reason);
  }, delay);
}

function emitCaptionLive(itemIndex) {
  const item = gRecorder.arrItems[itemIndex];
  if (!item) {
    return;
  }
  safeSendMessage({
    type: "CAPTION_LIVE",
    data: {
      index: itemIndex,
      ts: item.ts,
      speaker: item.speaker,
      text: item.text,
    },
  });
}

function scheduleCaptionFinal(itemIndex) {
  const oldTimer = gCaptionTimers.get(itemIndex);
  if (oldTimer) {
    clearTimeout(oldTimer);
  }
  const timer = setTimeout(() => {
    gCaptionTimers.delete(itemIndex);
    if (!isExtensionContextAlive()) {
      return;
    }
    const item = gRecorder.arrItems[itemIndex];
    if (!item || !item.text) {
      return;
    }
    if (item.lastFinalText === item.text) {
      return;
    }
    item.lastFinalText = item.text;
    safeSendMessage({
      type: "CAPTION_FINAL",
      data: {
        index: itemIndex,
        ts: item.ts,
        speaker: item.speaker,
        text: item.text,
      },
    });
  }, STABLE_CAPTION_MS);
  gCaptionTimers.set(itemIndex, timer);
}

function upsertFromBlock(elBlock) {
  if (!elBlock || !(elBlock instanceof Element)) {
    return;
  }
  const speaker = safeSpeaker(
    elBlock.querySelector(gCaptionSelectors.speakerSelector)?.textContent,
  );
  const text = normalizeText(
    elBlock.querySelector(gCaptionSelectors.textSelector)?.textContent,
  );
  if (!text) {
    return;
  }
  const existingIdx = gRecorder.wmBlockToIndex.get(elBlock);
  if (typeof existingIdx === "number" && gRecorder.arrItems[existingIdx]) {
    const item = gRecorder.arrItems[existingIdx];
    if (item.text === text) {
      return;
    }

    if (text.startsWith(item.text)) {
      item.text = text;
    } else if (item.text.startsWith(text)) {
      return;
    } else {
      item.text = text;
    }
    item.translation = "";
    item.translationStatus = "waiting";
    emitCaptionLive(existingIdx);
    scheduleCaptionFinal(existingIdx);
    scheduleFlush("update_block");
    return;
  }

  const last = gRecorder.arrItems[gRecorder.arrItems.length - 1];

  if (last && last.speaker === speaker) {
    if (last.text === text) {
      gRecorder.wmBlockToIndex.set(elBlock, gRecorder.arrItems.length - 1);
      return;
    }

    if (text.startsWith(last.text)) {
      last.text = text;
      last.translation = "";
      last.translationStatus = "waiting";
      const lastIndex = gRecorder.arrItems.length - 1;
      gRecorder.wmBlockToIndex.set(elBlock, lastIndex);
      emitCaptionLive(lastIndex);
      scheduleCaptionFinal(lastIndex);
      scheduleFlush("merge_with_last");
      return;
    }
  }

  const item = {
    ts: Date.now(),
    speaker,
    text,
    translation: "",
    translationStatus: "waiting",
    lastFinalText: "",
  };

  gRecorder.arrItems.push(item);
  const newIndex = gRecorder.arrItems.length - 1;
  gRecorder.wmBlockToIndex.set(elBlock, newIndex);
  emitCaptionLive(newIndex);
  scheduleCaptionFinal(newIndex);
  scheduleFlush("add_new");
}

function findClosestBlock(el) {
  if (!el || !(el instanceof Element)) {
    return null;
  }
  if (el.matches?.(gCaptionSelectors.blockSelector)) {
    return el;
  }
  return el.closest?.(gCaptionSelectors.blockSelector) || null;
}

function attachCaptionsObserver(elRoot) {
  if (!elRoot || !(elRoot instanceof Element)) {
    return;
  }

  if (gRecorder.elObservedRoot === elRoot && gRecorder.moCaptions) {
    return;
  }

  try {
    gRecorder.moCaptions?.disconnect?.();
  } catch (e) {}

  gRecorder.elObservedRoot = elRoot;
  try {
    const arrBlocks = Array.from(
      elRoot.querySelectorAll(gCaptionSelectors.blockSelector),
    );
    for (const elBlock of arrBlocks) {
      upsertFromBlock(elBlock);
    }
  } catch (e) {}

  gRecorder.moCaptions = new MutationObserver((mutations) => {
    for (const m of mutations) {
      if (m.type === "childList") {
        for (const n of m.addedNodes || []) {
          if (!(n instanceof Element)) {
            continue;
          }

          const elBlockDirect = findClosestBlock(n);

          if (elBlockDirect) {
            upsertFromBlock(elBlockDirect);
          }

          try {
            const arrChildBlocks = Array.from(
              n.querySelectorAll?.(gCaptionSelectors.blockSelector) || [],
            );

            for (const elBlock of arrChildBlocks) {
              upsertFromBlock(elBlock);
            }
          } catch (e) {
            // ignore
          }
        }
      } else {
        const elTarget =
          m.target && m.target.nodeType === Node.TEXT_NODE
            ? m.target.parentElement
            : m.target;

        const elBlock = findClosestBlock(elTarget);

        if (elBlock) {
          upsertFromBlock(elBlock);
        }
      }
    }
  });

  gRecorder.moCaptions.observe(elRoot, {
    childList: true,

    subtree: true,

    characterData: true,
  });
}

function ensureRecorderRunning() {
  if (gRecorder.isStarted) {
    return;
  }
  gRecorder.isStarted = true;
  gRecorder.meetingCode = getMeetingCodeFromUrl();
  gRecorder.sessionKey = buildSessionKey();
  const tick = () => {
    if (!isExtensionContextAlive()) {
      return;
    }

    const elRoot = findCaptionsRoot();

    if (elRoot) {
      attachCaptionsObserver(elRoot);
    }
  };
  tick();
  setInterval(tick, 1000);
  window.addEventListener(
    "beforeunload",

    () => {
      flushRecordingToStorage("beforeunload");
    },

    {
      capture: true,
    },
  );

  document.addEventListener(
    "visibilitychange",

    () => {
      if (document.visibilityState === "hidden") {
        flushRecordingToStorage("visibility_hidden");
      }
    },

    {
      capture: true,
    },
  );
}

function sanitizeCaptionSelectors(obj) {
  const o = obj && typeof obj === "object" ? obj : {};
  const normalizeSel = (value, fallback) => {
    const s = String(value ?? "").trim();
    return s ? s : fallback;
  };

  return {
    rootSelector: normalizeSel(
      o.rootSelector,
      DEFAULT_CAPTION_SELECTORS.rootSelector,
    ),

    blockSelector: normalizeSel(
      o.blockSelector,
      DEFAULT_CAPTION_SELECTORS.blockSelector,
    ),

    speakerSelector: normalizeSel(
      o.speakerSelector,
      DEFAULT_CAPTION_SELECTORS.speakerSelector,
    ),

    textSelector: normalizeSel(
      o.textSelector,
      DEFAULT_CAPTION_SELECTORS.textSelector,
    ),
  };
}

async function loadCaptionSelectorsOnce() {
  try {
    const res = await chrome.storage.sync.get(STORAGE_KEY_CAPTION_SELECTORS);

    gCaptionSelectors = sanitizeCaptionSelectors(
      res?.[STORAGE_KEY_CAPTION_SELECTORS],
    );
  } catch (e) {
    gCaptionSelectors = {
      ...DEFAULT_CAPTION_SELECTORS,
    };
  }
}

function findCaptionsRoot() {
  // Try each selector in the comma-separated list individually,
  // because querySelector does not support comma-fallback on all platforms.
  const selectors = gCaptionSelectors.rootSelector.split(",").map(s => s.trim());
  for (const sel of selectors) {
    const el = document.querySelector(sel);
    if (el) return el;
  }
  return null;
}

function extractCaptions() {
  const elRoot = findCaptionsRoot();

  if (!elRoot) {
    return {
      ok: false,

      error: "Khong tim thay khoi Captions. Ban da bat CC chua?",
    };
  }

  const arrBlocks = Array.from(
    elRoot.querySelectorAll(gCaptionSelectors.blockSelector),
  );

  const arrItems = [];

  for (const elBlock of arrBlocks) {
    const speaker = normalizeText(
      elBlock.querySelector(gCaptionSelectors.speakerSelector)?.textContent,
    );

    const text = normalizeText(
      elBlock.querySelector(gCaptionSelectors.textSelector)?.textContent,
    );

    if (!speaker && !text) {
      continue;
    }

    if (!text) {
      continue;
    }

    arrItems.push({
      speaker: speaker || "Unknown",

      text,
    });
  }

  return {
    ok: true,

    arrItems,
  };
}

chrome.runtime.onMessage.addListener((msg, _sender, sendResponse) => {
  if (msg?.type === "EXPORT_CAPTIONS") {
    try {
      ensureRecorderRunning();

      if (gRecorder.arrItems?.length) {
        sendResponse({
          ok: true,

          data: {
            arrItems: gRecorder.arrItems,
          },
        });

        return;
      }

      const res = extractCaptions();

      if (!res.ok) {
        sendResponse({
          ok: false,

          error: res.error,
        });

        return;
      }

      sendResponse({
        ok: true,

        data: {
          arrItems: res.arrItems,
        },
      });
    } catch (e) {
      sendResponse({
        ok: false,

        error: "Co loi khi boc tach captions.",
      });
    }

    return;
  }

  if (msg?.type === "SET_TRANSLATION") {
    try {
      const index = Number(msg.data?.index);

      const translation = normalizeText(msg.data?.translation);

      if (!Number.isInteger(index)) {
        return;
      }

      const item = gRecorder.arrItems[index];

      if (!item) {
        return;
      }

      item.translation = translation;

      item.translationStatus = "done";

      scheduleFlush("translation");
    } catch (e) {
      console.error("[Meet] SET_TRANSLATION error:", e);
    }

    return;
  }

  if (msg?.type === "RESET_TRANSLATIONS") {
    try {
      for (const item of gRecorder.arrItems) {
        if (!item) {
          continue;
        }

        item.translation = "";

        item.translationStatus = "waiting";
        item.lastFinalText = "";
      }

      scheduleFlush("reset_translation");

      sendResponse({
        ok: true,
      });
    } catch (e) {
      sendResponse({
        ok: false,
      });
    }

    return;
  }
});

loadCaptionSelectorsOnce();
ensureRecorderRunning();
connectToBackground();

try {
  chrome.storage.onChanged.addListener((changes, areaName) => {
    if (gContextInvalidated) {
      return;
    }

    if (areaName !== "sync") {
      return;
    }

    if (!changes?.[STORAGE_KEY_CAPTION_SELECTORS]) {
      return;
    }

    gCaptionSelectors = sanitizeCaptionSelectors(
      changes[STORAGE_KEY_CAPTION_SELECTORS].newValue,
    );

    const elRoot = findCaptionsRoot();

    if (elRoot) {
      attachCaptionsObserver(elRoot);
    }
  });
} catch (e) {
  // ignore
}
