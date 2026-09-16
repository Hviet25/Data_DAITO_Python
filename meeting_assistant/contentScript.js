function normalizeText(str) {
  return (str || "").replace(/\s+/g, " ").trim();
}

let gContextInvalidated = false;

/* =========================================================
   MEET <-> BACKGROUND PORT
========================================================= */

let gMeetPort = null;

function connectToBackground() {
  try {
    if (gMeetPort) {
      return;
    }

    console.log("[Meet] Connecting to background...");

    gMeetPort = chrome.runtime.connect({
      name: "meet",
    });

    /*
     * Gửi thông tin Meet ngay sau khi connect.
     */

    gMeetPort.postMessage({
      type: "MEET_READY",

      meetingCode: getMeetingCodeFromUrl(),

      url: location.href,
    });

    /*
     * Nhận message từ Background.
     */

    gMeetPort.onMessage.addListener((msg) => {
      console.log("[Meet] Message from background:", msg);

      /* =====================================
           REQUEST CURRENT CAPTIONS
        ===================================== */

      if (msg?.type === "REQUEST_CURRENT_CAPTIONS") {
        try {
          gMeetPort?.postMessage({
            type: "CURRENT_CAPTIONS",

            arrItems: gRecorder.arrItems || [],
          });

          console.log(
            "[Meet] Sent current captions:",
            gRecorder.arrItems.length,
          );
        } catch (e) {
          console.error("[Meet] Failed to send captions:", e);
        }

        return;
      }

      /* =====================================
           SET TRANSLATION
        ===================================== */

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

          console.log("[Meet] Translation saved:", index);
        } catch (e) {
          console.error("[Meet] SET_TRANSLATION error:", e);
        }

        return;
      }
    });

    /*
     * Background disconnected.
     */

    gMeetPort.onDisconnect.addListener(() => {
      console.warn("[Meet] Background disconnected");

      gMeetPort = null;

      /*
         Nếu extension vừa được
         reload/update thì context
         cũ sẽ invalidated.
        */

      if (!isExtensionContextAlive()) {
        return;
      }

      setTimeout(connectToBackground, 1000);
    });

    console.log("[Meet] Connected to background");
  } catch (e) {
    console.error("[Meet] Connection error:", e);

    gMeetPort = null;

    /*
     Context invalidated không retry
     vô hạn.
    */

    if (!isExtensionContextAlive()) {
      return;
    }

    setTimeout(connectToBackground, 1000);
  }
}

function isExtensionContextAlive() {
  try {
    return !!chrome?.runtime?.id;
  } catch (e) {
    return false;
  }
}

/* =========================================================
   SELECTORS
========================================================= */

const STORAGE_KEY_CAPTION_SELECTORS = "captionSelectors";

const DEFAULT_CAPTION_SELECTORS = Object.freeze({
  rootSelector: ".vNKgIf.UDinHf",
  blockSelector: "div.nMcdL",
  speakerSelector: "span.NWpY1d",
  textSelector: "div.ygicle",
});

let gCaptionSelectors = {
  ...DEFAULT_CAPTION_SELECTORS,
};

/* =========================================================
   RECORDING
========================================================= */

const STORAGE_KEY_RECORDING_PREFIX = "meetRecording:";

const RECORDING_FLUSH_DEBOUNCE_MS = 2000;

const RECORDING_FLUSH_MAX_INTERVAL_MS = 10000;

/* =========================================================
   REALTIME CAPTION
========================================================= */

const STABLE_CAPTION_MS = 900;

const gCaptionTimers = new Map();

function safeSendMessage(message) {
  if (!isExtensionContextAlive()) {
    return;
  }

  /*
   Ưu tiên Port.
  */

  try {
    if (gMeetPort) {
      gMeetPort.postMessage(message);

      return;
    }
  } catch (e) {
    gMeetPort = null;
  }

  /*
   Fallback:
   runtime.sendMessage
  */

  try {
    chrome.runtime.sendMessage(message).catch(() => {});
  } catch (e) {
    // ignore
  }
}

/* =========================================================
   MEETING INFO
========================================================= */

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

/* =========================================================
   RECORDER STATE
========================================================= */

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

/* =========================================================
   STORAGE
========================================================= */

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
  } catch (e) {
    // ignore
  }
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

/* =========================================================
   LIVE EVENT
========================================================= */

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

/* =========================================================
   FINAL EVENT
========================================================= */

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

    /*
       Không gửi lại cùng một text
       nếu timer final trước đó
       đã xử lý rồi.
      */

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

/* =========================================================
   UPSERT BLOCK
========================================================= */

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

  /* =======================================================
     EXISTING BLOCK
  ======================================================= */

  if (typeof existingIdx === "number" && gRecorder.arrItems[existingIdx]) {
    const item = gRecorder.arrItems[existingIdx];

    if (item.text === text) {
      return;
    }

    /*
     Meet đang grow caption.
    */

    if (text.startsWith(item.text)) {
      item.text = text;
    } else if (item.text.startsWith(text)) {
      /*
     Meet rerender thành
     đoạn ngắn hơn.
    */
      return;
    } else {
      /*
     Text thay đổi hoàn toàn.
    */
      item.text = text;
    }

    /*
     Text đã thay đổi →
     translation cũ không còn
     đáng tin cậy.
    */

    item.translation = "";

    item.translationStatus = "waiting";

    emitCaptionLive(existingIdx);

    scheduleCaptionFinal(existingIdx);

    scheduleFlush("update_block");

    return;
  }

  /* =======================================================
     NEW BLOCK
  ======================================================= */

  const last = gRecorder.arrItems[gRecorder.arrItems.length - 1];

  if (last && last.speaker === speaker) {
    /*
     Meet tạo block mới nhưng
     vẫn là cùng một câu.
    */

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

  /* =======================================================
     CREATE NEW ITEM
  ======================================================= */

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

/* =========================================================
   FIND BLOCK
========================================================= */

function findClosestBlock(el) {
  if (!el || !(el instanceof Element)) {
    return null;
  }

  if (el.matches?.(gCaptionSelectors.blockSelector)) {
    return el;
  }

  return el.closest?.(gCaptionSelectors.blockSelector) || null;
}

/* =========================================================
   CAPTION OBSERVER
========================================================= */

function attachCaptionsObserver(elRoot) {
  if (!elRoot || !(elRoot instanceof Element)) {
    return;
  }

  if (gRecorder.elObservedRoot === elRoot && gRecorder.moCaptions) {
    return;
  }

  try {
    gRecorder.moCaptions?.disconnect?.();
  } catch (e) {
    // ignore
  }

  gRecorder.elObservedRoot = elRoot;

  /*
   Scan captions hiện tại.
  */

  try {
    const arrBlocks = Array.from(
      elRoot.querySelectorAll(gCaptionSelectors.blockSelector),
    );

    for (const elBlock of arrBlocks) {
      upsertFromBlock(elBlock);
    }
  } catch (e) {
    // ignore
  }

  /*
   MutationObserver
  */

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

/* =========================================================
   START RECORDER
========================================================= */

function ensureRecorderRunning() {
  if (gRecorder.isStarted) {
    return;
  }

  gRecorder.isStarted = true;

  gRecorder.meetingCode = getMeetingCodeFromUrl();

  gRecorder.sessionKey = buildSessionKey();

  /*
   Poll tìm caption root.
   Vì Meet chỉ tạo root khi
   người dùng bật CC.
  */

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

  /*
   Flush khi rời tab.
  */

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

/* =========================================================
   SELECTOR SETTINGS
========================================================= */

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
  return document.querySelector(gCaptionSelectors.rootSelector);
}

/* =========================================================
   MANUAL EXPORT
========================================================= */

function extractCaptions() {
  const elRoot = findCaptionsRoot();

  if (!elRoot) {
    return {
      ok: false,

      error: "Không tìm thấy khối Captions. Bạn đã bật CC chưa?",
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

/* =========================================================
   MESSAGE HANDLER
========================================================= */

chrome.runtime.onMessage.addListener((msg, _sender, sendResponse) => {
  /* ============================================
       EXPORT
    ============================================ */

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

        error: "Có lỗi khi bóc tách captions.",
      });
    }

    return;
  }

  /* ============================================
       RECEIVE TRANSLATION
    ============================================ */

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

  /* ============================================
       CLEAR TRANSLATIONS
    ============================================ */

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

/* =========================================================
   LOAD SETTINGS
========================================================= */

loadCaptionSelectorsOnce();
ensureRecorderRunning();
connectToBackground();

/* =========================================================
   SELECTOR CHANGE
========================================================= */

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
