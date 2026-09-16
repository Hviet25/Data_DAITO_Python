/* =========================================================
   PORTS
========================================================= */

/*
 * Meet:
 * tabId -> Port
 */
const meetPorts = new Map();

/*
 * Preview:
 * meetTabId -> Port
 */
const previewPorts = new Map();

const activeTranslateJobs = new Map();

/*
 * Google Translate:
 * meetTabId -> translateTabId
 */
const translateTabs = new Map();

/*
 * Google Translate Port:
 * meetTabId -> Port
 */
const translatePorts = new Map();

/*
 * Google Translate request queue
 */
const translateQueue = [];

const translateRunningTabs = new Set();
/* =========================================================
   MEETING SESSION
========================================================= */

const meetSessions = new Map();

/* =========================================================
   UTILITY
========================================================= */
let translateRunning = false;

const translateTabPromises = new Map();

function log(...args) {
  console.log("[Background]", ...args);
}

/* =========================================================
   SEND TO PREVIEW
========================================================= */

function sendToPreview(tabId, message) {
  const port = previewPorts.get(tabId);

  if (!port) {
    console.warn("[Background] Preview not found:", tabId);

    return false;
  }

  try {
    port.postMessage(message);

    return true;
  } catch (e) {
    console.error("[Background] Preview send error:", e);

    return false;
  }
}

/* =========================================================
   MEET → PREVIEW / TRANSLATE
========================================================= */

function handleMeetMessage(tabId, msg) {
  if (!msg?.type) {
    return;
  }

  /* =======================================================
     MEET READY
  ======================================================= */

  if (msg.type === "MEET_READY") {
    const url = String(msg.url || "");

    if (!url.startsWith("https://meet.google.com/")) {
      console.warn("[Background] Invalid Meet URL:", url);

      return;
    }

    meetSessions.set(tabId, {
      meetingCode: msg.meetingCode || "",

      url,

      connectedAt: Date.now(),
    });

    log("Meet READY:", tabId);

    sendToPreview(tabId, {
      type: "MEET_CONNECTED",

      data: meetSessions.get(tabId),
    });

    /*
     * Chuẩn bị Google Translate.
     */

    ensureTranslateTab(tabId);

    return;
  }

  /* =======================================================
     CURRENT CAPTIONS
  ======================================================= */

  if (msg.type === "CURRENT_CAPTIONS") {
    sendToPreview(tabId, {
      type: "CURRENT_CAPTIONS",

      data: {
        arrItems: msg.arrItems || [],
      },
    });

    return;
  }

  /* =======================================================
     LIVE
  ======================================================= */

  if (msg.type === "CAPTION_LIVE") {
    sendToPreview(tabId, {
      type: "CAPTION_LIVE",

      data: msg.data,
    });

    return;
  }

  /* =======================================================
     FINAL
  ======================================================= */

  if (msg.type === "CAPTION_FINAL") {
    const data = msg.data;

    if (!data) {
      return;
    }

    /*
     * Hiển thị Japanese ngay.
     */

    sendToPreview(tabId, {
      type: "CAPTION_FINAL",

      data,
    });

    /*
     * Đưa vào Google Translate queue.
     */

    enqueueGoogleTranslate(tabId, data);

    return;
  }
}

/* =========================================================
   GOOGLE TRANSLATE TAB
========================================================= */

async function ensureTranslateTab(meetTabId) {
  // Nếu đang có một lần tạo tab chạy rồi
  const existingPromise = translateTabPromises.get(meetTabId);

  if (existingPromise) {
    log("Translate tab creation already in progress:", meetTabId);
    return existingPromise;
  }

  const promise = (async () => {
    const existingId = translateTabs.get(meetTabId);

    // 1. Đã có tab được mapping
    if (Number.isInteger(existingId)) {
      try {
        const tab = await chrome.tabs.get(existingId);

        if (tab?.id === existingId) {
          log("Translate tab already exists:", existingId);
          return existingId;
        }
      } catch (e) {
        log("Old Translate tab no longer exists:", existingId);

        translateTabs.delete(meetTabId);
        translatePorts.delete(meetTabId);
      }
    }

    // 2. Tìm Google Translate tab đã tồn tại
    try {
      const tabs = await chrome.tabs.query({
        url: "https://translate.google.com/*",
      });

      if (tabs.length > 0 && Number.isInteger(tabs[0].id)) {
        const tab = tabs[0];

        translateTabs.set(meetTabId, tab.id);

        log("Using existing Translate tab:", tab.id);

        return tab.id;
      }
    } catch (e) {
      console.error("[Background] Query Translate tab error:", e);
    }

    // 3. Không có thì tạo mới
    try {
      const tab = await chrome.tabs.create({
        url: "https://translate.google.com/?sl=ja&tl=vi&op=translate",
        active: false,
      });

      if (Number.isInteger(tab.id)) {
        translateTabs.set(meetTabId, tab.id);

        log("Created Translate tab:", tab.id);

        return tab.id;
      }
    } catch (e) {
      console.error("[Background] Cannot create Translate tab:", e);

      sendToPreview(meetTabId, {
        type: "TRANSLATION_ERROR",
        data: {
          error: "Không thể mở Google Translate.",
        },
      });
    }

    return null;
  })();

  translateTabPromises.set(meetTabId, promise);

  try {
    return await promise;
  } finally {
    translateTabPromises.delete(meetTabId);
  }
}

/* =========================================================
   TRANSLATE PORT
========================================================= */

function connectTranslatePort(port) {
  /*
   port.sender.tab.id
   là Google Translate tab.
  */

  const translateTabId = port.sender?.tab?.id;

  if (!Number.isInteger(translateTabId)) {
    return;
  }

  let meetTabId = null;

  /*
   Tìm Meet tương ứng với Translate tab.
  */

  for (const [
    candidateMeetTabId,
    candidateTranslateTabId,
  ] of translateTabs.entries()) {
    if (candidateTranslateTabId === translateTabId) {
      meetTabId = candidateMeetTabId;

      break;
    }
  }

  if (!Number.isInteger(meetTabId)) {
    console.warn(
      "[Background] Translate tab has no Meet mapping:",
      translateTabId,
    );

    return;
  }

  translatePorts.set(meetTabId, port);

  log("Translate connected:", {
    meetTabId,
    translateTabId,
  });

  port.onMessage.addListener((msg) => {
    handleTranslateMessage(meetTabId, msg);
  });

  port.onDisconnect.addListener(() => {
    if (translatePorts.get(meetTabId) === port) {
      translatePorts.delete(meetTabId);
    }

    log("Translate disconnected:", meetTabId);
  });

  /*
   Xử lý queue đang chờ.
  */

  processTranslateQueue();
}

/* =========================================================
   TRANSLATE RESULT
========================================================= */

function handleTranslateMessage(meetTabId, msg) {
  if (msg?.type !== "TRANSLATION_RESULT") {
    return;
  }

  const data = msg.data;

  if (!data) {
    return;
  }

  const translation = String(data.translation || "").trim();

  if (data.error || !translation) {
    translateRunning = false;

    sendToPreview(meetTabId, {
      type: "TRANSLATION_ERROR",

      data: {
        index: findCurrentJobIndex(meetTabId),

        error: data.error || "Google Translate không trả về kết quả.",
      },
    });

    processTranslateQueue();

    return;
  }

  /*
   Lấy job hiện tại.
  */

  const currentJob = activeTranslateJobs.get(meetTabId);

  if (!currentJob) {
    translateRunning = false;

    processTranslateQueue();

    return;
  }

  /*
   Preview.
  */

  sendToPreview(meetTabId, {
    type: "TRANSLATION_RESULT",

    data: {
      index: currentJob.index,

      translation,
    },
  });

  /*
   Lưu về Meet recorder.
  */

  const meetPort = meetPorts.get(meetTabId);

  if (meetPort) {
    try {
      meetPort.postMessage({
        type: "SET_TRANSLATION",

        data: {
          index: currentJob.index,

          translation,
        },
      });
    } catch (e) {
      console.warn("[Background] Cannot save translation:", e);
    }
  }

  activeTranslateJobs.delete(meetTabId);

  translateRunning = false;

  processTranslateQueue();
}

/* =========================================================
   TRANSLATE QUEUE
========================================================= */

function enqueueGoogleTranslate(meetTabId, data) {
  const index = Number(data.index);

  const text = String(data.text || "").trim();

  if (!Number.isInteger(index) || !text) {
    return;
  }

  /*
   Không enqueue duplicate.
  */

  const duplicate = translateQueue.some(
    (job) =>
      job.meetTabId === meetTabId && job.index === index && job.text === text,
  );

  if (duplicate) {
    return;
  }

  translateQueue.push({
    meetTabId,

    index,

    speaker: data.speaker || "Unknown",

    text,
  });

  log("Translate queued:", {
    meetTabId,
    index,
    text,
  });

  processTranslateQueue();
}

/* =========================================================
   PROCESS TRANSLATE QUEUE
========================================================= */
function findCurrentJobIndex(meetTabId) {
  return activeTranslateJobs.get(meetTabId)?.index ?? -1;
}

async function processTranslateQueue() {
  if (translateRunning) {
    return;
  }

  if (!translateQueue.length) {
    return;
  }

  /*
   Tìm job có Translate tab.
  */

  let jobIndex = translateQueue.findIndex((job) =>
    translatePorts.has(job.meetTabId),
  );

  /*
   Nếu chưa có Translate port,
   thử tạo Translate tab.
  */

  if (jobIndex < 0) {
    const job = translateQueue[0];

    await ensureTranslateTab(job.meetTabId);

    /*
     Translate tab có thể cần
     một chút thời gian để load.
    */

    return;
  }

  const job = translateQueue.splice(jobIndex, 1)[0];

  const port = translatePorts.get(job.meetTabId);

  if (!port) {
    /*
     Đưa job trở lại.
    */

    translateQueue.unshift(job);

    return;
  }

  translateRunning = true;

  sendToPreview(job.meetTabId, {
    type: "TRANSLATION_STATUS",

    data: {
      index: job.index,

      status: "translating",
    },
  });

  try {
    activeTranslateJobs.set(job.meetTabId, job);
    port.postMessage({
      type: "TRANSLATE_TEXT",

      data: {
        index: job.index,

        speaker: job.speaker,

        text: job.text,
      },
    });
  } catch (e) {
    translateRunning = false;

    sendToPreview(job.meetTabId, {
      type: "TRANSLATION_ERROR",

      data: {
        index: job.index,

        error: e?.message || "Không thể gửi text tới Google Translate.",
      },
    });

    /*
     Thử lại job sau.
    */

    translateQueue.unshift(job);

    setTimeout(processTranslateQueue, 1500);
  }
}

/* =========================================================
   PORT CONNECTION
========================================================= */

chrome.runtime.onConnect.addListener((port) => {
  log("Port connected:", port.name);

  /* ================================================
       MEET
    ================================================ */

  if (port.name === "meet") {
    const tabId = port.sender?.tab?.id;

    if (!Number.isInteger(tabId)) {
      return;
    }

    meetPorts.set(tabId, port);

    port.onMessage.addListener((msg) => {
      handleMeetMessage(tabId, msg);
    });

    port.onDisconnect.addListener(() => {
      if (meetPorts.get(tabId) === port) {
        meetPorts.delete(tabId);
      }

      sendToPreview(tabId, {
        type: "MEET_DISCONNECTED",
      });
    });

    return;
  }

  /* ================================================
       PREVIEW
    ================================================ */

  if (port.name === "preview") {
    let meetTabId = null;

    port.onMessage.addListener(async (msg) => {
      if (msg?.type === "PREVIEW_INIT") {
        meetTabId = Number(msg.tabId);

        if (!Number.isInteger(meetTabId)) {
          port.postMessage({
            type: "MEET_NOT_CONNECTED",
          });

          return;
        }

        /*
             Register Preview.
            */

        previewPorts.set(meetTabId, port);

        /*
             Kiểm tra Meet.
            */

        const meetPort = meetPorts.get(meetTabId);

        if (!meetPort) {
          port.postMessage({
            type: "MEET_NOT_CONNECTED",
          });

          return;
        }

        port.postMessage({
          type: "MEET_CONNECTED",
        });

        /*
             Yêu cầu captions hiện tại.
            */

        try {
          meetPort.postMessage({
            type: "REQUEST_CURRENT_CAPTIONS",
          });
        } catch (e) {
          console.error("[Background] Current caption request failed:", e);
        }

        /*
             Chuẩn bị Google Translate.
            */

        await ensureTranslateTab(meetTabId);

        return;
      }
    });

    port.onDisconnect.addListener(() => {
      if (meetTabId !== null && previewPorts.get(meetTabId) === port) {
        previewPorts.delete(meetTabId);
      }
    });

    return;
  }

  /* ================================================
       GOOGLE TRANSLATE
    ================================================ */

  if (port.name === "translator") {
    connectTranslatePort(port);
  }
});

/* =========================================================
   TAB CLOSED
========================================================= */

chrome.tabs.onRemoved.addListener((tabId) => {
  /*
     Nếu Translate tab bị đóng,
     tìm Meet đang sử dụng nó.
    */

  for (const [meetTabId, translateTabId] of translateTabs.entries()) {
    if (translateTabId === tabId) {
      translateTabs.delete(meetTabId);

      translatePorts.delete(meetTabId);

      /*
         Queue vẫn giữ job.
         Khi cần sẽ mở Translate lại.
        */
    }
  }

  /*
     Nếu Meet đóng.
    */

  if (meetPorts.has(tabId)) {
    meetPorts.delete(tabId);

    meetSessions.delete(tabId);

    previewPorts.delete(tabId);

    translateTabs.delete(tabId);

    translatePorts.delete(tabId);
  }
});
