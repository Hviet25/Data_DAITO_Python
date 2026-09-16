let gReconnectTimer = null;
let gReconnectDelay = 1000;
let gConnected = false;

function connectRealtime() {
  // Nếu đã connected thì không connect lại
  if (gPort) {
    return;
  }

  try {
    console.log("[Preview] Connecting to background...");

    gPort = chrome.runtime.connect({
      name: "preview",
    });

    gConnected = true;
    gReconnectDelay = 1000;

    elSubtitle.textContent = "Đã kết nối background. Đang chờ Google Meet...";

    // =========================
    // Background → Preview
    // =========================

    gPort.onMessage.addListener((msg) => {
      console.log("[Preview] Message:", msg);

      handleRealtimeMessage(msg);
    });

    // =========================
    // Port disconnected
    // =========================

    gPort.onDisconnect.addListener(() => {
      console.warn("[Preview] Background disconnected");

      gPort = null;
      gConnected = false;

      elSubtitle.textContent = "Reconnecting...";

      scheduleReconnect();
    });

    // =========================
    // Báo background Preview đã sẵn sàng
    // =========================

    gPort.postMessage({
      type: "PREVIEW_READY",

      tabId: gTabId,
    });
  } catch (e) {
    console.error("[Preview] connect error:", e);

    gPort = null;
    gConnected = false;

    scheduleReconnect();
  }
}

function scheduleReconnect() {
  if (gReconnectTimer) {
    return;
  }

  gReconnectTimer = setTimeout(() => {
    gReconnectTimer = null;

    connectRealtime();

    // exponential backoff
    gReconnectDelay = Math.min(gReconnectDelay * 2, 10000);
  }, gReconnectDelay);
}

const elChatList = document.getElementById("chatList");

const elTxtCount = document.getElementById("txtCount");

const elSubtitle = document.getElementById("subtitle");

const elBtnRefresh = document.getElementById("btnRefresh");

const elBtnExport = document.getElementById("btnExport");

const elBtnScrollBottom = document.getElementById("btnScrollBottom");

const elBtnClose = document.getElementById("btnClose");

const elLiveStatus = document.getElementById("liveStatus");

const elTranslationStatus = document.getElementById("translationStatus");

/* =========================================================
   TAB ID
========================================================= */

function getTabIdFromQuery() {
  const url = new URL(window.location.href);

  const id = Number(url.searchParams.get("tabId"));

  return Number.isFinite(id) ? id : null;
}

const gTabId = getTabIdFromQuery();

/* =========================================================
   STATE
========================================================= */

let gArrItems = [];

const gRenderedItems = new Map();

let gPort = null;

/* =========================================================
   UTIL
========================================================= */

function normalizeText(str) {
  return (str || "").replace(/\s+/g, " ").trim();
}

function isSpeakerYou(speaker) {
  const s = String(speaker || "")
    .trim()
    .toLowerCase();

  return s === "you" || s === "tôi" || s === "me";
}

function setCount(n) {
  elTxtCount.textContent = String(n ?? 0);
}

function setOnlineStatus() {
  elLiveStatus.textContent = "● LIVE";

  elLiveStatus.className = "status online";
}

function setOfflineStatus() {
  elLiveStatus.textContent = "● OFFLINE";

  elLiveStatus.className = "status offline";
}

/* =========================================================
   SCROLL
========================================================= */

function scrollToBottom() {
  const content = document.querySelector(".content");

  if (!content) {
    return;
  }

  content.scrollTop = content.scrollHeight;
}

/* =========================================================
   CREATE ITEM
========================================================= */

function createCaptionElement(item, index) {
  const elItem = document.createElement("div");

  elItem.className = "chatItem";

  if (isSpeakerYou(item.speaker)) {
    elItem.classList.add("right");
  }

  elItem.dataset.index = String(index);

  /* Speaker */

  const elMeta = document.createElement("div");

  elMeta.className = "chatMeta";

  elMeta.textContent = item.speaker || "Unknown";

  /* Japanese */

  const elJa = document.createElement("div");

  elJa.className = "bubble japanese";

  elJa.textContent = "🇯🇵 " + (item.text || "");

  /* Vietnamese */

  const elVi = document.createElement("div");

  elVi.className = "bubble vietnamese";

  if (item.translation) {
    elVi.textContent = "🇻🇳 " + item.translation;
  } else {
    elVi.textContent = "⌛ Đang dịch...";

    elVi.classList.add("translationPending");
  }

  elItem.appendChild(elMeta);

  elItem.appendChild(elJa);

  elItem.appendChild(elVi);

  return {
    root: elItem,

    ja: elJa,

    vi: elVi,
  };
}

/* =========================================================
   UPDATE ITEM
========================================================= */

function updateCaptionElement(elements, item) {
  if (!elements) {
    return;
  }

  elements.ja.textContent = "🇯🇵 " + (item.text || "");

  if (item.translation) {
    elements.vi.textContent = "🇻🇳 " + item.translation;

    elements.vi.classList.remove("translationPending");
  } else {
    elements.vi.textContent = "Đang dịch...";

    elements.vi.classList.add("translationPending");
  }
}

/* =========================================================
   UPSERT
========================================================= */

function upsertPreviewItem(index, data) {
  if (!Number.isInteger(index) || !data) {
    return;
  }

  while (gArrItems.length <= index) {
    gArrItems.push(null);
  }

  const old = gArrItems[index] || {};

  gArrItems[index] = {
    ...old,

    ts: data.ts ?? old.ts ?? Date.now(),

    speaker: normalizeText(data.speaker) || old.speaker || "Unknown",

    text: normalizeText(data.text) || old.text || "",

    translation: data.translation ?? old.translation ?? "",

    translationStatus:
      data.translationStatus ?? old.translationStatus ?? "waiting",
  };

  let elements = gRenderedItems.get(index);

  if (!elements) {
    elements = createCaptionElement(gArrItems[index], index);

    gRenderedItems.set(index, elements);

    /*
     Nếu caption mới,
     append vào cuối.
    */

    elChatList.appendChild(elements.root);
  } else {
    updateCaptionElement(elements, gArrItems[index]);
  }

  setCount(gArrItems.filter(Boolean).length);

  scrollToBottom();
}

/* =========================================================
   FULL RENDER
========================================================= */

function renderPreview(arrItems) {
  gArrItems = Array.isArray(arrItems)
    ? arrItems.map((item) => ({
        ...item,
        translation: item.translation || "",
      }))
    : [];

  gRenderedItems.clear();

  elChatList.innerHTML = "";

  if (!gArrItems.length) {
    const empty = document.createElement("div");

    empty.className = "emptyState";

    empty.textContent = "Chưa có captions. Hãy bật CC trong Google Meet.";

    elChatList.appendChild(empty);

    setCount(0);

    return;
  }

  for (let index = 0; index < gArrItems.length; index++) {
    const item = gArrItems[index];

    if (!item) {
      continue;
    }

    const elements = createCaptionElement(item, index);

    gRenderedItems.set(index, elements);

    elChatList.appendChild(elements.root);
  }

  setCount(gArrItems.filter(Boolean).length);

  scrollToBottom();
}

/* =========================================================
   INITIAL SYNC
========================================================= */

async function syncFromMeet() {
  if (!gPort) {
    elTranslationStatus.textContent = "Preview chưa kết nối background.";

    return;
  }

  try {
    gPort.postMessage({
      type: "PREVIEW_INIT",
      tabId: gTabId,
    });

    elTranslationStatus.textContent = "Đang đồng bộ captions...";
  } catch (e) {
    elTranslationStatus.textContent = "Không thể sync.";
  }
}

/* =========================================================
   REALTIME PORT
========================================================= */

function connectRealtime() {
  try {
    gPort = chrome.runtime.connect({
      name: "preview",
    });

    /*
     * Chỉ mới kết nối BACKGROUND.
     * Chưa xác nhận Google Meet.
     */
    setOfflineStatus();

    elSubtitle.textContent = "Đã kết nối background. Đang chờ Google Meet...";

    elTranslationStatus.textContent = "Waiting for Google Meet...";

    gPort.postMessage({
      type: "PREVIEW_INIT",

      tabId: gTabId,
    });

    gPort.onMessage.addListener(handleRealtimeMessage);

    gPort.onDisconnect.addListener(() => {
      gPort = null;

      setOfflineStatus();

      elTranslationStatus.textContent = "Reconnecting...";

      setTimeout(connectRealtime, 1500);
    });
  } catch (error) {
    setOfflineStatus();
  }
}

/* =========================================================
   REALTIME MESSAGE HANDLER
========================================================= */

function handleRealtimeMessage(msg) {
  if (!msg?.type) {
    return;
  }

  /* =====================================================
     PREVIEW CONNECTED
  ===================================================== */

  if (msg.type === "PREVIEW_CONNECTED") {
    setOnlineStatus();

    elSubtitle.textContent = "Google Meet connected • LIVE";

    elTranslationStatus.textContent = "Google Meet ready";

    return;
  }

  /* =====================================================
     MEET CONNECTED
  ===================================================== */

  if (msg.type === "MEET_CONNECTED") {
    setOnlineStatus();

    elSubtitle.textContent = "Google Meet connected • LIVE";

    elTranslationStatus.textContent = "Google Meet ready";

    return;
  }

  /* =====================================================
     MEET WAITING
  ===================================================== */

  if (msg.type === "MEET_WAITING" || msg.type === "MEET_NOT_CONNECTED") {
    setOfflineStatus();

    elSubtitle.textContent = "Đang chờ Google Meet...";

    elTranslationStatus.textContent = "Google Meet chưa kết nối";

    return;
  }

  /* =====================================================
     MEET DISCONNECTED
  ===================================================== */

  if (msg.type === "MEET_DISCONNECTED") {
    setOfflineStatus();

    elSubtitle.textContent = "Google Meet disconnected";

    elTranslationStatus.textContent = "Đã mất kết nối";

    return;
  }

  /* =====================================================
     CURRENT CAPTIONS
  ===================================================== */

  if (msg.type === "CURRENT_CAPTIONS") {
    const arrItems = msg.data?.arrItems || [];

    renderPreview(arrItems);

    elTranslationStatus.textContent = `Đã đồng bộ ${arrItems.length} captions`;

    return;
  }

  /* =====================================================
     LIVE CAPTION
  ===================================================== */

  if (msg.type === "CAPTION_LIVE") {
    const data = msg.data;

    if (!data) {
      return;
    }

    upsertPreviewItem(Number(data.index), {
      ...data,
      translationStatus: "waiting",
    });

    elTranslationStatus.textContent = "Caption LIVE...";

    return;
  }

  /* =====================================================
     FINAL CAPTION
  ===================================================== */

  if (msg.type === "CAPTION_FINAL") {
    const data = msg.data;

    if (!data) {
      return;
    }

    upsertPreviewItem(Number(data.index), {
      ...data,
      translationStatus: "translating",
    });

    elTranslationStatus.textContent = "Đang dịch...";

    return;
  }

  /* =====================================================
     TRANSLATION STATUS
  ===================================================== */

  if (msg.type === "TRANSLATION_STATUS") {
    elTranslationStatus.textContent = "AI đang dịch...";

    return;
  }

  /* =====================================================
     TRANSLATION RESULT
  ===================================================== */

  if (msg.type === "TRANSLATION_RESULT") {
    const data = msg.data;

    if (!data) {
      return;
    }

    upsertPreviewItem(Number(data.index), {
      translation: data.translation || "",

      translationStatus: "done",
    });

    elTranslationStatus.textContent = "Translation LIVE";

    return;
  }

  /* =====================================================
     TRANSLATION ERROR
  ===================================================== */

  if (msg.type === "TRANSLATION_ERROR") {
    const data = msg.data;

    const index = Number(data?.index);

    if (Number.isInteger(index)) {
      upsertPreviewItem(index, {
        translation: "⚠️ " + (data?.error || "Không thể dịch."),

        translationStatus: "error",
      });
    }

    elTranslationStatus.textContent = "Translation error";

    console.error("[Preview] Translation error:", data);

    return;
  }
}

/* =========================================================
   EXPORT
========================================================= */

function buildFilename() {
  const d = new Date();

  const pad2 = (x) => String(x).padStart(2, "0");

  return (
    "meet_transcript_" +
    d.getFullYear() +
    "-" +
    pad2(d.getMonth() + 1) +
    "-" +
    pad2(d.getDate()) +
    "_" +
    pad2(d.getHours()) +
    "-" +
    pad2(d.getMinutes()) +
    "-" +
    pad2(d.getSeconds()) +
    ".json"
  );
}

async function exportJson() {
  const jsonText = JSON.stringify(gArrItems.filter(Boolean), null, 2);

  const blob = new Blob([jsonText], {
    type: "application/json",
  });

  const url = URL.createObjectURL(blob);

  try {
    await chrome.downloads.download({
      url,

      filename: buildFilename(),

      saveAs: true,
    });
  } finally {
    setTimeout(
      () => URL.revokeObjectURL(url),

      30000,
    );
  }
}

/* =========================================================
   BUTTONS
========================================================= */

elBtnRefresh.addEventListener("click", syncFromMeet);

elBtnScrollBottom.addEventListener("click", scrollToBottom);

elBtnExport.addEventListener("click", exportJson);

elBtnClose.addEventListener("click", () => window.close());

document.addEventListener("keydown", (e) => {
  if (e.key === "Escape") {
    window.close();
  }
});

/* =========================================================
   START
========================================================= */
connectRealtime();
