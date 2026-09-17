const elChatList = document.getElementById("chatList");
const elTxtCount = document.getElementById("txtCount");
const elSubtitle = document.getElementById("subtitle");
const elBtnRefresh = document.getElementById("btnRefresh");
const elBtnExport = document.getElementById("btnExport");
const elBtnScrollBottom = document.getElementById("btnScrollBottom");
const elBtnClose = document.getElementById("btnClose");
const elLiveStatus = document.getElementById("liveStatus");
const elTranslationStatus = document.getElementById("translationStatus");

let gArrItems = [];
const gRenderedItems = new Map(); // index -> { root, ja, vi }
let gPort = null;
let gReconnectTimer = null;
let gReconnectDelay = 1000;

function getTabIdFromQuery() {
  const url = new URL(window.location.href);
  const id = Number(url.searchParams.get("tabId"));
  return Number.isFinite(id) ? id : null;
}
const gTabId = getTabIdFromQuery();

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
  if (elTxtCount) elTxtCount.textContent = String(n ?? 0);
}

function setOnlineStatus() {
  if (!elLiveStatus) return;
  elLiveStatus.textContent = "● LIVE";
  elLiveStatus.className = "status online";
}

function setOfflineStatus() {
  if (!elLiveStatus) return;
  elLiveStatus.textContent = "● OFFLINE";
  elLiveStatus.className = "status offline";
}

function scrollToBottom() {
  const content = document.querySelector(".content") || elChatList;
  if (content) {
    content.scrollTop = content.scrollHeight;
  }
}

function createCaptionElement(item, index) {
  const elItem = document.createElement("div");
  elItem.className = "chatItem";
  if (isSpeakerYou(item.speaker)) {
    elItem.classList.add("right");
  }
  elItem.dataset.index = String(index);

  const elMeta = document.createElement("div");
  elMeta.className = "chatMeta";
  elMeta.textContent = item.speaker || "Unknown";

  const elJa = document.createElement("div");
  elJa.className = "bubble japanese";
  elJa.textContent = "🇯🇵 " + (item.text || "");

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

  return { root: elItem, ja: elJa, vi: elVi };
}

function updateCaptionElement(elements, item) {
  if (!elements) return;

  elements.ja.textContent = "🇯🇵 " + (item.text || "");

  if (item.translation) {
    elements.vi.textContent = "🇻🇳 " + item.translation;
    elements.vi.classList.remove("translationPending");
  } else if (item.translationStatus === "translating") {
    elements.vi.textContent = "⌛ Đang dịch...";
    elements.vi.classList.add("translationPending");
  } else {
    elements.vi.textContent = "💬 Đang nhập...";
    elements.vi.classList.add("translationPending");
  }
}

function upsertPreviewItem(index, data) {
  if (!Number.isInteger(index) || !data) return;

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

  // Loại bỏ empty state nếu có
  const emptyEl = elChatList.querySelector(".emptyState");
  if (emptyEl) emptyEl.remove();

  let elements = gRenderedItems.get(index);
  if (!elements) {
    elements = createCaptionElement(gArrItems[index], index);
    gRenderedItems.set(index, elements);
    elChatList.appendChild(elements.root);
  } else {
    updateCaptionElement(elements, gArrItems[index]);
  }

  setCount(gArrItems.filter(Boolean).length);
  scrollToBottom();
}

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
    if (!item) continue;

    const elements = createCaptionElement(item, index);
    gRenderedItems.set(index, elements);
    elChatList.appendChild(elements.root);
  }

  setCount(gArrItems.filter(Boolean).length);
  scrollToBottom();
}

function connectRealtime() {
  if (gPort) return;

  try {
    console.log("[Preview] Connecting to background...");
    gPort = chrome.runtime.connect({ name: "preview" });

    setOfflineStatus();
    if (elSubtitle)
      elSubtitle.textContent = "Đã kết nối background. Đang chờ Google Meet...";
    if (elTranslationStatus)
      elTranslationStatus.textContent = "Waiting for Google Meet...";

    gPort.postMessage({ type: "PREVIEW_INIT", tabId: gTabId });

    gPort.onMessage.addListener(handleRealtimeMessage);

    gPort.onDisconnect.addListener(() => {
      console.warn("[Preview] Background disconnected");
      gPort = null;
      setOfflineStatus();
      if (elTranslationStatus)
        elTranslationStatus.textContent = "Reconnecting...";
      scheduleReconnect();
    });
  } catch (e) {
    console.error("[Preview] Connect error:", e);
    gPort = null;
    setOfflineStatus();
    scheduleReconnect();
  }
}

function scheduleReconnect() {
  if (gReconnectTimer) return;
  gReconnectTimer = setTimeout(() => {
    gReconnectTimer = null;
    connectRealtime();
    gReconnectDelay = Math.min(gReconnectDelay * 2, 10000);
  }, gReconnectDelay);
}

async function syncFromMeet() {
  if (!gPort) {
    connectRealtime();
    return;
  }
  try {
    gPort.postMessage({ type: "PREVIEW_INIT", tabId: gTabId });
    if (elTranslationStatus)
      elTranslationStatus.textContent = "Đang đồng bộ captions...";
  } catch (e) {
    if (elTranslationStatus)
      elTranslationStatus.textContent = "Không thể sync.";
  }
}

function handleRealtimeMessage(msg) {
  if (!msg?.type) return;

  if (msg.type === "PREVIEW_CONNECTED" || msg.type === "MEET_CONNECTED") {
    setOnlineStatus();
    if (elSubtitle) elSubtitle.textContent = "Google Meet connected • LIVE";
    if (elTranslationStatus)
      elTranslationStatus.textContent = "Google Meet ready";
    return;
  }

  if (msg.type === "MEET_WAITING" || msg.type === "MEET_NOT_CONNECTED") {
    setOfflineStatus();
    if (elSubtitle) elSubtitle.textContent = "Đang chờ Google Meet...";
    if (elTranslationStatus)
      elTranslationStatus.textContent = "Google Meet chưa kết nối";
    return;
  }

  if (msg.type === "MEET_DISCONNECTED") {
    setOfflineStatus();
    if (elSubtitle) elSubtitle.textContent = "Google Meet disconnected";
    if (elTranslationStatus) elTranslationStatus.textContent = "Đã mất kết nối";
    return;
  }

  if (msg.type === "CURRENT_CAPTIONS") {
    const arrItems = msg.data?.arrItems || [];
    renderPreview(arrItems);
    if (elTranslationStatus)
      elTranslationStatus.textContent = `Đã đồng bộ ${arrItems.length} captions`;
    return;
  }

  if (msg.type === "CAPTION_LIVE") {
    const data = msg.data;
    if (!data) return;
    upsertPreviewItem(Number(data.index), {
      ...data,
      translationStatus: "live",
    });
    if (elTranslationStatus)
      elTranslationStatus.textContent = "Caption LIVE...";
    return;
  }

  if (msg.type === "CAPTION_FINAL") {
    const data = msg.data;
    if (!data) return;
    upsertPreviewItem(Number(data.index), {
      ...data,
      translationStatus: "translating",
    });
    if (elTranslationStatus)
      elTranslationStatus.textContent = "Chờ kết quả dịch...";
    return;
  }

  if (msg.type === "TRANSLATION_STATUS") {
    if (elTranslationStatus)
      elTranslationStatus.textContent = "Đang dịch qua Google Translate...";
    return;
  }

  if (msg.type === "TRANSLATION_RESULT") {
    const data = msg.data;
    if (!data) return;
    upsertPreviewItem(Number(data.index), {
      translation: data.translation || "",
      translationStatus: "done",
    });
    if (elTranslationStatus)
      elTranslationStatus.textContent = "Translation LIVE";
    return;
  }

  if (msg.type === "TRANSLATION_ERROR") {
    const data = msg.data;
    const index = Number(data?.index);
    if (Number.isInteger(index)) {
      upsertPreviewItem(index, {
        translation: "⚠️ " + (data?.error || "Không thể dịch."),
        translationStatus: "error",
      });
    }
    if (elTranslationStatus)
      elTranslationStatus.textContent = "Translation error";
    return;
  }
}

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
  const blob = new Blob([jsonText], { type: "application/json" });
  const url = URL.createObjectURL(blob);

  try {
    await chrome.downloads.download({
      url,
      filename: buildFilename(),
      saveAs: true,
    });
  } finally {
    setTimeout(() => URL.revokeObjectURL(url), 30000);
  }
}

if (elBtnRefresh) elBtnRefresh.addEventListener("click", syncFromMeet);
if (elBtnScrollBottom)
  elBtnScrollBottom.addEventListener("click", scrollToBottom);
if (elBtnExport) elBtnExport.addEventListener("click", exportJson);
if (elBtnClose) elBtnClose.addEventListener("click", () => window.close());

document.addEventListener("keydown", (e) => {
  if (e.key === "Escape") window.close();
});

connectRealtime();
