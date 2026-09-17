const meetPorts = new Map();
const previewPorts = new Map();
const translateTabs = new Map();
const translatePorts = new Map();
const meetSessions = new Map();

let translateQueue = [];
let isTranslating = false;
let currentJob = null;
let jobTimeoutTimer = null;
const translateTabPromises = new Map();
const liveDebounceTimers = new Map();

function log(...args) {
  console.log("[Background]", ...args);
}

function sendToPreview(tabId, message) {
  const port = previewPorts.get(tabId);
  if (!port) return false;
  try {
    port.postMessage(message);
    return true;
  } catch (e) {
    return false;
  }
}

function handleMeetMessage(tabId, msg) {
  if (!msg?.type) return;

  if (msg.type === "MEET_READY") {
    const url = String(msg.url || "");
    if (!url.startsWith("https://meet.google.com/")) return;
    meetSessions.set(tabId, {
      meetingCode: msg.meetingCode || "",
      url,
      connectedAt: Date.now(),
    });
    sendToPreview(tabId, {
      type: "MEET_CONNECTED",
      data: meetSessions.get(tabId),
    });
    ensureTranslateTab(tabId);
    return;
  }

  if (msg.type === "CURRENT_CAPTIONS") {
    sendToPreview(tabId, {
      type: "CURRENT_CAPTIONS",
      data: { arrItems: msg.arrItems || [] },
    });
    return;
  }

  if (msg.type === "CAPTION_LIVE") {
    sendToPreview(tabId, { type: "CAPTION_LIVE", data: msg.data });
    if (msg.data && Number.isInteger(Number(msg.data.index))) {
      debouncedEnqueueTranslate(tabId, msg.data, 400);
    }
    return;
  }

  if (msg.type === "CAPTION_FINAL") {
    const data = msg.data;
    if (!data) return;
    sendToPreview(tabId, { type: "CAPTION_FINAL", data });

    const key = `${tabId}_${data.index}`;
    if (liveDebounceTimers.has(key)) {
      clearTimeout(liveDebounceTimers.get(key));
      liveDebounceTimers.delete(key);
    }
    enqueueGoogleTranslate(tabId, data);
    return;
  }
}

function debouncedEnqueueTranslate(meetTabId, data, delayMs) {
  const index = Number(data.index);
  const key = `${meetTabId}_${index}`;

  if (liveDebounceTimers.has(key)) {
    clearTimeout(liveDebounceTimers.get(key));
  }

  const timer = setTimeout(() => {
    liveDebounceTimers.delete(key);
    enqueueGoogleTranslate(meetTabId, data);
  }, delayMs);

  liveDebounceTimers.set(key, timer);
}

function enqueueGoogleTranslate(meetTabId, data) {
  const index = Number(data.index);
  const text = String(data.text || "").trim();
  if (!Number.isInteger(index) || !text) return;

  translateQueue = translateQueue.filter(
    (job) => !(job.meetTabId === meetTabId && job.index === index),
  );

  translateQueue.push({
    meetTabId,
    index,
    speaker: data.speaker || "Unknown",
    text,
    retries: 0,
  });

  processNextJob();
}

async function processNextJob() {
  if (isTranslating || translateQueue.length === 0) return;

  const job = translateQueue[0];
  const translateTabId = translateTabs.get(job.meetTabId);

  if (!translateTabId) {
    await ensureTranslateTab(job.meetTabId);
    setTimeout(processNextJob, 500);
    return;
  }

  isTranslating = true;
  currentJob = translateQueue.shift();

  sendToPreview(currentJob.meetTabId, {
    type: "TRANSLATION_STATUS",
    data: { index: currentJob.index, status: "translating" },
  });

  if (jobTimeoutTimer) clearTimeout(jobTimeoutTimer);
  jobTimeoutTimer = setTimeout(() => {
    log("Job Timeout index:", currentJob?.index);
    handleJobError("Timeout: Tab dịch không phản hồi.");
  }, 3500);

  const payload = {
    type: "TRANSLATE_TEXT",
    data: { index: currentJob.index, text: currentJob.text },
  };

  // Thử gửi qua Port trước
  let sentSuccess = false;
  const port = translatePorts.get(job.meetTabId);
  if (port) {
    try {
      port.postMessage(payload);
      sentSuccess = true;
    } catch (e) {
      translatePorts.delete(job.meetTabId);
    }
  }

  if (!sentSuccess) {
    try {
      await chrome.tabs.sendMessage(translateTabId, payload);
    } catch (e) {
      log("Gửi tin nhắn thất bại, tiến hành làm tươi tab dịch...");
      ensureTranslateTab(job.meetTabId, true);
      handleJobError("Kết nối tab dịch bị đứt, đang tự khôi phục...");
    }
  }
}

function handleJobError(errorMsg) {
  if (jobTimeoutTimer) {
    clearTimeout(jobTimeoutTimer);
    jobTimeoutTimer = null;
  }

  if (currentJob) {
    if (currentJob.retries < 1) {
      currentJob.retries++;
      translateQueue.unshift(currentJob);
    } else {
      sendToPreview(currentJob.meetTabId, {
        type: "TRANSLATION_ERROR",
        data: { index: currentJob.index, error: errorMsg },
      });
    }
  }

  isTranslating = false;
  currentJob = null;
  setTimeout(processNextJob, 300);
}

function handleTranslateMessage(meetTabId, msg) {
  if (msg?.type !== "TRANSLATION_RESULT") return;

  if (jobTimeoutTimer) {
    clearTimeout(jobTimeoutTimer);
    jobTimeoutTimer = null;
  }

  const data = msg.data;
  const translation = String(data?.translation || "").trim();

  if (data?.error || !translation) {
    handleJobError(data?.error || "Không có kết quả dịch.");
    return;
  }

  if (currentJob && currentJob.index === data.index) {
    sendToPreview(meetTabId, {
      type: "TRANSLATION_RESULT",
      data: { index: currentJob.index, translation },
    });

    const meetPort = meetPorts.get(meetTabId);
    if (meetPort) {
      try {
        meetPort.postMessage({
          type: "SET_TRANSLATION",
          data: { index: currentJob.index, translation },
        });
      } catch (e) {}
    }
  }

  isTranslating = false;
  currentJob = null;
  setTimeout(processNextJob, 100);
}
async function ensureTranslateTab(meetTabId, forceReload = false) {
  const existingPromise = translateTabPromises.get(meetTabId);
  if (existingPromise && !forceReload) return existingPromise;

  const promise = (async () => {
    const existingId = translateTabs.get(meetTabId);
    if (Number.isInteger(existingId) && !forceReload) {
      try {
        const tab = await chrome.tabs.get(existingId);
        if (tab?.id === existingId) {
          chrome.tabs
            .update(existingId, { autoDiscardable: false })
            .catch(() => {});
          return existingId;
        }
      } catch (e) {
        translateTabs.delete(meetTabId);
        translatePorts.delete(meetTabId);
      }
    }

    if (forceReload && Number.isInteger(existingId)) {
      try {
        await chrome.tabs.reload(existingId);
        return existingId;
      } catch (e) {}
    }

    try {
      const tabs = await chrome.tabs.query({
        url: "https://translate.google.com/*",
      });
      if (tabs.length > 0 && Number.isInteger(tabs[0].id)) {
        translateTabs.set(meetTabId, tabs[0].id);
        chrome.tabs
          .update(tabs[0].id, { autoDiscardable: false })
          .catch(() => {});
        return tabs[0].id;
      }
    } catch (e) {}

    try {
      const tab = await chrome.tabs.create({
        url: "https://translate.google.com/?sl=ja&tl=vi&op=translate",
        active: false,
      });
      if (Number.isInteger(tab.id)) {
        translateTabs.set(meetTabId, tab.id);
        chrome.tabs.update(tab.id, { autoDiscardable: false }).catch(() => {});
        return tab.id;
      }
    } catch (e) {}
    return null;
  })();

  translateTabPromises.set(meetTabId, promise);
  try {
    return await promise;
  } finally {
    translateTabPromises.delete(meetTabId);
  }
}

function connectTranslatePort(port) {
  const translateTabId = port.sender?.tab?.id;
  if (!Number.isInteger(translateTabId)) return;

  let meetTabId = null;
  for (const [mId, tId] of translateTabs.entries()) {
    if (tId === translateTabId) {
      meetTabId = mId;
      break;
    }
  }
  if (!Number.isInteger(meetTabId)) return;

  translatePorts.set(meetTabId, port);
  port.onMessage.addListener((msg) => handleTranslateMessage(meetTabId, msg));
  port.onDisconnect.addListener(() => {
    if (translatePorts.get(meetTabId) === port)
      translatePorts.delete(meetTabId);
  });

  processNextJob();
}

chrome.runtime.onMessage.addListener((msg, sender) => {
  const tabId = sender?.tab?.id;
  if (!tabId) return;

  let meetTabId = null;
  for (const [mId, tId] of translateTabs.entries()) {
    if (tId === tabId) {
      meetTabId = mId;
      break;
    }
  }

  if (meetTabId) {
    handleTranslateMessage(meetTabId, msg);
  }
});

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
    port.onMessage.addListener(async (msg) => {
      if (msg?.type === "PREVIEW_INIT") {
        meetTabId = Number(msg.tabId);
        if (!Number.isInteger(meetTabId)) return;
        previewPorts.set(meetTabId, port);
        const meetPort = meetPorts.get(meetTabId);
        if (meetPort) {
          port.postMessage({ type: "MEET_CONNECTED" });
          try {
            meetPort.postMessage({ type: "REQUEST_CURRENT_CAPTIONS" });
          } catch (e) {}
        }
        await ensureTranslateTab(meetTabId);
      }
    });
    port.onDisconnect.addListener(() => {
      if (meetTabId !== null && previewPorts.get(meetTabId) === port)
        previewPorts.delete(meetTabId);
    });
    return;
  }

  if (port.name === "translator") connectTranslatePort(port);
});

chrome.tabs.onRemoved.addListener((tabId) => {
  if (meetPorts.has(tabId)) {
    meetPorts.delete(tabId);
    meetSessions.delete(tabId);
    previewPorts.delete(tabId);
    translateTabs.delete(tabId);
    translatePorts.delete(tabId);
  }
});
