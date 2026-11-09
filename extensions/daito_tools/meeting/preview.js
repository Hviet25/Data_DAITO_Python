// =========================================================
// Meeting Assistant — Preview, Live Translation & AI Summary
// =========================================================

const elScrollContainer = document.getElementById("scrollContainer");
const elChatList = document.getElementById("chatList");
const elTxtCount = document.getElementById("txtCount");
const elSubtitle = document.getElementById("subtitle");
const elBtnRefresh = document.getElementById("btnRefresh");
const elBtnScrollBottom = document.getElementById("btnScrollBottom");
const elBtnClose = document.getElementById("btnClose");
const elLiveStatus = document.getElementById("liveStatus");
const elTranslationStatus = document.getElementById("translationStatus");
const elBtnAutoScrollToggle = document.getElementById("btnAutoScrollToggle");
const elFloatingJumpBottom = document.getElementById("floatingJumpBottom");
const elFloatingJumpText = document.getElementById("floatingJumpText");
const elFloatingUnreadBadge = document.getElementById("floatingUnreadBadge");
const elInpSearch = document.getElementById("inpSearch");
const elBtnClearSearch = document.getElementById("btnClearSearch");
const elToast = document.getElementById("toast");

// AI Summary Elements
const elBtnSummarizeHeader = document.getElementById("btnSummarizeHeader");
const elBtnSummarizeFooter = document.getElementById("btnSummarizeFooter");
const elSummaryModal = document.getElementById("summaryModal");
const elBtnCloseSummaryModal = document.getElementById("btnCloseSummaryModal");
const elBtnApiKeySettings = document.getElementById("btnApiKeySettings");
const elApiKeyConfigSection = document.getElementById("apiKeyConfigSection");
const elInpGeminiApiKey = document.getElementById("inpGeminiApiKey");
const elBtnSaveApiKey = document.getElementById("btnSaveApiKey");
const elSummaryLoading = document.getElementById("summaryLoading");
const elSummaryLoadingText = document.getElementById("summaryLoadingText");
const elSummaryResult = document.getElementById("summaryResult");
const elSummaryError = document.getElementById("summaryError");
const elSummaryErrorMsg = document.getElementById("summaryErrorMsg");
const elBtnRetrySummary = document.getElementById("btnRetrySummary");
const elBtnRegenerateSummary = document.getElementById("btnRegenerateSummary");
const elBtnCopySummary = document.getElementById("btnCopySummary");
const elBtnDownloadSummary = document.getElementById("btnDownloadSummary");
const elBtnExportJsonModal = document.getElementById("btnExportJsonModal");

let gArrItems = [];
const gRenderedItems = new Map(); // index -> { root, ja, vi, metaTime }
let gPort = null;
let gReconnectTimer = null;
let gReconnectDelay = 1000;
let gToastTimer = null;
let gCurrentSummaryMarkdown = "";

const GEMINI_TIMEOUT_MS = 90000;
let gAutoSummaryDone = false;

// =========================================================
// AUTO-SCROLL ENGINE
// =========================================================
let gAutoScroll = true;
let gUnreadCount = 0;
let gIsProgrammaticScrolling = false;
let gSearchQuery = "";

const SCROLL_BOTTOM_THRESHOLD_PX = 60; // Pixels from bottom considered "at bottom"

function updateAutoScrollUI() {
  if (!elBtnAutoScrollToggle) return;

  if (gAutoScroll) {
    elBtnAutoScrollToggle.className = "togglePill active";
    elBtnAutoScrollToggle.querySelector(".toggleLabel").textContent =
      "Auto-scroll ON";
    hideFloatingJumpBtn();
  } else {
    elBtnAutoScrollToggle.className = "togglePill paused";
    elBtnAutoScrollToggle.querySelector(".toggleLabel").textContent =
      "Auto-scroll PAUSED";
    showFloatingJumpBtn();
  }
}

function showFloatingJumpBtn() {
  if (!elFloatingJumpBottom) return;
  elFloatingJumpBottom.style.display = "inline-flex";

  if (gUnreadCount > 0) {
    elFloatingJumpText.textContent = "New captions below";
    elFloatingUnreadBadge.textContent = String(gUnreadCount);
    elFloatingUnreadBadge.style.display = "inline-flex";
  } else {
    elFloatingJumpText.textContent = "Jump to bottom";
    elFloatingUnreadBadge.style.display = "none";
  }
}

function hideFloatingJumpBtn() {
  if (!elFloatingJumpBottom) return;
  elFloatingJumpBottom.style.display = "none";
  gUnreadCount = 0;
  if (elFloatingUnreadBadge) {
    elFloatingUnreadBadge.style.display = "none";
  }
}

function isScrolledNearBottom() {
  if (!elScrollContainer) return true;
  const distFromBottom =
    elScrollContainer.scrollHeight -
    elScrollContainer.scrollTop -
    elScrollContainer.clientHeight;
  return distFromBottom <= SCROLL_BOTTOM_THRESHOLD_PX;
}

function scrollToBottom(smooth = false) {
  if (!elScrollContainer) return;
  gIsProgrammaticScrolling = true;

  if (smooth) {
    elScrollContainer.scrollTo({
      top: elScrollContainer.scrollHeight,
      behavior: "smooth",
    });
  } else {
    elScrollContainer.scrollTop = elScrollContainer.scrollHeight;
  }

  setTimeout(() => {
    gIsProgrammaticScrolling = false;
  }, 300);
}

// User scroll handler
if (elScrollContainer) {
  elScrollContainer.addEventListener("scroll", () => {
    if (gIsProgrammaticScrolling) return;

    if (isScrolledNearBottom()) {
      if (!gAutoScroll) {
        gAutoScroll = true;
        gUnreadCount = 0;
        updateAutoScrollUI();
      }
    } else {
      if (gAutoScroll) {
        gAutoScroll = false;
        updateAutoScrollUI();
      }
    }
  });
}

// Auto-scroll toggle pill click
if (elBtnAutoScrollToggle) {
  elBtnAutoScrollToggle.addEventListener("click", () => {
    gAutoScroll = !gAutoScroll;
    if (gAutoScroll) {
      scrollToBottom(true);
      showToast("Auto-scroll enabled");
    } else {
      showToast("Auto-scroll paused");
    }
    updateAutoScrollUI();
  });
}

// Floating button click
if (elFloatingJumpBottom) {
  elFloatingJumpBottom.addEventListener("click", () => {
    gAutoScroll = true;
    updateAutoScrollUI();
    scrollToBottom(true);
  });
}

// Footer Jump button click
if (elBtnScrollBottom) {
  elBtnScrollBottom.addEventListener("click", () => {
    gAutoScroll = true;
    updateAutoScrollUI();
    scrollToBottom(true);
  });
}

// =========================================================
// UTILITIES & HELPERS
// =========================================================
function getTabIdFromQuery() {
  const url = new URL(window.location.href);
  const id = Number(url.searchParams.get("tabId"));
  return Number.isFinite(id) ? id : null;
}
const gTabId = getTabIdFromQuery();

function shouldAutoSummary() {
  const url = new URL(window.location.href);
  return url.searchParams.get("autoSummary") === "1";
}

function normalizeText(str) {
  return (str || "").replace(/\s+/g, " ").trim();
}

function isSpeakerYou(speaker) {
  const s = String(speaker || "")
    .trim()
    .toLowerCase();
  return s === "you" || s === "tôi" || s === "me";
}

function formatTime(ts) {
  const d = ts ? new Date(ts) : new Date();
  const pad = (n) => String(n).padStart(2, "0");
  return `${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`;
}

const AVATAR_PALETTES = [
  "linear-gradient(135deg, #3b82f6, #1d4ed8)",
  "linear-gradient(135deg, #10b981, #047857)",
  "linear-gradient(135deg, #8b5cf6, #6d28d9)",
  "linear-gradient(135deg, #f59e0b, #b45309)",
  "linear-gradient(135deg, #ec4899, #be185d)",
  "linear-gradient(135deg, #06b6d4, #0e7490)",
  "linear-gradient(135deg, #6366f1, #4338ca)",
];

function getAvatarStyle(speaker) {
  let hash = 0;
  const s = String(speaker || "U");
  for (let i = 0; i < s.length; i++) {
    hash = (hash << 5) - hash + s.charCodeAt(i);
    hash |= 0;
  }
  const idx = Math.abs(hash) % AVATAR_PALETTES.length;
  return AVATAR_PALETTES[idx];
}

function getInitials(speaker) {
  const s = String(speaker || "U").trim();
  if (isSpeakerYou(s)) return "YOU";
  const parts = s.split(" ").filter(Boolean);
  if (parts.length >= 2) {
    return (parts[0][0] + parts[parts.length - 1][0]).toUpperCase();
  }
  return s.slice(0, 2).toUpperCase();
}

function showToast(msg) {
  if (!elToast) return;
  elToast.textContent = msg;
  elToast.classList.add("show");
  if (gToastTimer) clearTimeout(gToastTimer);
  gToastTimer = setTimeout(() => {
    elToast.classList.remove("show");
  }, 2200);
}

function setCount(n) {
  if (elTxtCount) elTxtCount.textContent = String(n ?? 0);
}

function setOnlineStatus(text = "LIVE") {
  if (!elLiveStatus) return;
  elLiveStatus.className = "statusBadge online";
  elLiveStatus.querySelector(".statusText").textContent = text;
}

function setOfflineStatus(text = "OFFLINE") {
  if (!elLiveStatus) return;
  elLiveStatus.className = "statusBadge offline";
  elLiveStatus.querySelector(".statusText").textContent = text;
}

function setWaitingStatus(text = "WAITING") {
  if (!elLiveStatus) return;
  elLiveStatus.className = "statusBadge waiting";
  elLiveStatus.querySelector(".statusText").textContent = text;
}

function setTranslationMsg(msg, isBusy = false) {
  if (!elTranslationStatus) return;
  const txt = elTranslationStatus.querySelector(".statusMsg");
  if (txt) txt.textContent = msg;
  if (isBusy) {
    elTranslationStatus.classList.add("busy");
  } else {
    elTranslationStatus.classList.remove("busy");
  }
}

async function copyToClipboard(text) {
  try {
    await navigator.clipboard.writeText(text);
    showToast("Copied to clipboard!");
  } catch (e) {
    showToast("Copy failed");
  }
}

// =========================================================
// CHAT RENDERING
// =========================================================
function createCaptionElement(item, index) {
  const elItem = document.createElement("div");
  elItem.className = "chatItem";
  const isYou = isSpeakerYou(item.speaker);
  if (isYou) elItem.classList.add("right");
  elItem.dataset.index = String(index);

  // META ROW
  const elMeta = document.createElement("div");
  elMeta.className = "chatMeta";

  const elMetaLeft = document.createElement("div");
  elMetaLeft.className = "metaLeft";

  const elAvatar = document.createElement("span");
  elAvatar.className = "avatar";
  elAvatar.style.background = isYou
    ? "linear-gradient(135deg, #2563eb, #38bdf8)"
    : getAvatarStyle(item.speaker);
  elAvatar.textContent = getInitials(item.speaker);

  const elName = document.createElement("span");
  elName.className = isYou ? "speakerName isYou" : "speakerName";
  elName.textContent = item.speaker || "Unknown";
  if (isYou) {
    const badge = document.createElement("span");
    badge.className = "youBadge";
    badge.textContent = "YOU";
    elName.appendChild(badge);
  }

  const elTime = document.createElement("span");
  elTime.className = "itemTime";
  elTime.textContent = formatTime(item.ts);

  elMetaLeft.appendChild(elAvatar);
  elMetaLeft.appendChild(elName);
  elMetaLeft.appendChild(elTime);

  // ACTION BUTTONS (Copy)
  const elActions = document.createElement("div");
  elActions.className = "itemActions";

  const btnCopy = document.createElement("button");
  btnCopy.className = "miniBtn";
  btnCopy.title = "Copy translation & Japanese";
  btnCopy.innerHTML = `
    <svg width="11" height="11" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
      <rect x="9" y="9" width="13" height="13" rx="2" ry="2"></rect>
      <path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"></path>
    </svg>
    Copy
  `;
  btnCopy.addEventListener("click", () => {
    const cur = gArrItems[index];
    const textToCopy = cur?.translation
      ? `${cur.speaker}: ${cur.text}\n🇻🇳 ${cur.translation}`
      : `${cur.speaker}: ${cur.text}`;
    copyToClipboard(textToCopy);
  });

  elActions.appendChild(btnCopy);
  elMeta.appendChild(elMetaLeft);
  elMeta.appendChild(elActions);

  // BUBBLES
  const elBubblesWrapper = document.createElement("div");
  elBubblesWrapper.className = "bubblesWrapper";

  const elJa = document.createElement("div");
  elJa.className = "bubble japanese";
  renderJapaneseBubble(elJa, item.text);

  const elVi = document.createElement("div");
  elVi.className = "bubble vietnamese";
  renderVietnameseBubble(elVi, item);

  elBubblesWrapper.appendChild(elJa);
  elBubblesWrapper.appendChild(elVi);

  elItem.appendChild(elMeta);
  elItem.appendChild(elBubblesWrapper);

  return { root: elItem, ja: elJa, vi: elVi, metaTime: elTime };
}

function renderJapaneseBubble(elJa, text) {
  elJa.innerHTML = `<span class="prefix">🇯🇵</span>${escapeHtml(text || "")}`;
}

function renderVietnameseBubble(elVi, item) {
  if (item.translation) {
    elVi.className = "bubble vietnamese";
    elVi.innerHTML = `<span class="prefix">🇻🇳</span>${escapeHtml(item.translation)}`;
  } else if (item.translationStatus === "error") {
    elVi.className = "bubble vietnamese";
    elVi.innerHTML = `<span class="translationPending" style="color: var(--danger)">⚠️ ${escapeHtml(
      item.error || "Translation failed.",
    )}</span>`;
  } else if (item.translationStatus === "translating") {
    elVi.className = "bubble vietnamese";
    elVi.innerHTML = `
      <span class="translationPending">
        <span class="typingWave"><span></span><span></span><span></span></span>
        Đang dịch sang tiếng Việt...
      </span>`;
  } else {
    elVi.className = "bubble vietnamese";
    elVi.innerHTML = `
      <span class="translationPending">
        <span class="typingWave"><span></span><span></span><span></span></span>
        Đang nhận diện giọng nói...
      </span>`;
  }
}

function updateCaptionElement(elements, item) {
  if (!elements) return;

  renderJapaneseBubble(elements.ja, item.text);
  renderVietnameseBubble(elements.vi, item);

  if (item.ts && elements.metaTime) {
    elements.metaTime.textContent = formatTime(item.ts);
  }
}

function escapeHtml(str) {
  return String(str || "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#039;");
}

function upsertPreviewItem(index, data) {
  if (!Number.isInteger(index) || !data) return;

  while (gArrItems.length <= index) {
    gArrItems.push(null);
  }

  const isNewItem = !gArrItems[index];
  const old = gArrItems[index] || {};
  const text = normalizeText(data.text) || old.text || "";

  gArrItems[index] = {
    ...old,
    ts: data.ts ?? old.ts ?? Date.now(),
    speaker: normalizeText(data.speaker) || old.speaker || "Unknown",
    text,
    translation: data.translation ?? old.translation ?? "",
    translationStatus:
      data.translationStatus ?? old.translationStatus ?? "waiting",
    // An error only applies to the text it was raised for
    error: data.error ?? (text === old.text ? old.error : "") ?? "",
  };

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

  applyFilterToElement(elements.root, gArrItems[index]);
  setCount(gArrItems.filter(Boolean).length);

  if (gAutoScroll) {
    scrollToBottom(false);
  } else {
    if (isNewItem) {
      gUnreadCount++;
      showFloatingJumpBtn();
    }
  }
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
    empty.innerHTML = `
      <div class="emptyIcon">
        <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
          <path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"></path>
        </svg>
      </div>
      <div class="emptyTitle">Waiting for Captions</div>
      <div class="emptySubtitle">Please enable Closed Captions (CC) in Google Meet. Live Japanese captions and Vietnamese translations will appear here automatically.</div>
    `;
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
    applyFilterToElement(elements.root, item);
  }

  setCount(gArrItems.filter(Boolean).length);

  if (gAutoScroll) {
    scrollToBottom(false);
  }

  // Handle auto-summary trigger if requested via URL
  // (only once, so later re-syncs don't keep reopening the modal)
  if (!gAutoSummaryDone && shouldAutoSummary() && gArrItems.length > 0) {
    gAutoSummaryDone = true;
    openSummaryModal();
  }
}

// =========================================================
// SEARCH & FILTER
// =========================================================
function applyFilterToElement(elItem, item) {
  if (!gSearchQuery) {
    elItem.style.display = "";
    return;
  }
  const q = gSearchQuery.toLowerCase();
  const speaker = (item?.speaker || "").toLowerCase();
  const text = (item?.text || "").toLowerCase();
  const translation = (item?.translation || "").toLowerCase();

  if (speaker.includes(q) || text.includes(q) || translation.includes(q)) {
    elItem.style.display = "";
  } else {
    elItem.style.display = "none";
  }
}

if (elInpSearch) {
  elInpSearch.addEventListener("input", (e) => {
    gSearchQuery = (e.target.value || "").trim();
    if (elBtnClearSearch) {
      elBtnClearSearch.style.display = gSearchQuery ? "inline-block" : "none";
    }

    for (const [index, elements] of gRenderedItems.entries()) {
      applyFilterToElement(elements.root, gArrItems[index]);
    }
  });
}

if (elBtnClearSearch) {
  elBtnClearSearch.addEventListener("click", () => {
    if (elInpSearch) elInpSearch.value = "";
    gSearchQuery = "";
    elBtnClearSearch.style.display = "none";
    for (const [index, elements] of gRenderedItems.entries()) {
      elements.root.style.display = "";
    }
  });
}

// =========================================================
// AI MEETING SUMMARIZER
// =========================================================
async function getStoredApiKey() {
  try {
    const data = await chrome.storage.local.get("geminiApiKey");
    return (data?.geminiApiKey || "").trim();
  } catch (e) {
    return "";
  }
}

async function saveApiKey(key) {
  try {
    await chrome.storage.local.set({ geminiApiKey: (key || "").trim() });
    showToast("API Key saved!");
    return true;
  } catch (e) {
    showToast("Failed to save key");
    return false;
  }
}

function openSummaryModal() {
  const items = gArrItems.filter(Boolean);
  if (!items.length) {
    showToast("Chưa có nội dung cuộc họp để tóm tắt. Hãy bật CC trong Meet.");
    return;
  }

  elSummaryModal.style.display = "flex";
  checkKeyAndStartSummary();
}

function closeSummaryModal() {
  elSummaryModal.style.display = "none";
}

async function checkKeyAndStartSummary() {
  const key = await getStoredApiKey();
  if (key) {
    if (elInpGeminiApiKey) elInpGeminiApiKey.value = key;
    elApiKeyConfigSection.style.display = "none";
    generateAiSummary(key);
  } else {
    // Show API Key Setup View
    elApiKeyConfigSection.style.display = "flex";
    elSummaryLoading.style.display = "none";
    elSummaryResult.style.display = "none";
    elSummaryError.style.display = "none";
    if (elInpGeminiApiKey) elInpGeminiApiKey.focus();
  }
}

async function generateAiSummary(apiKey) {
  elApiKeyConfigSection.style.display = "none";
  elSummaryError.style.display = "none";
  elSummaryResult.style.display = "none";
  elSummaryLoading.style.display = "flex";
  elSummaryLoadingText.textContent =
    "Analyzing meeting transcript with Gemini...";

  const validItems = gArrItems.filter(Boolean);
  const transcriptLines = validItems.map((item) => {
    const timeStr = item.ts ? `[${formatTime(item.ts)}] ` : "";
    const vi = item.translation ? `\n   → Dịch: ${item.translation}` : "";
    return `${timeStr}${item.speaker}: ${item.text}${vi}`;
  });

  const transcriptText = transcriptLines.join("\n");

  const prompt = `Bạn là thư ký và trợ lý dịch thuật cấp cao cho các cuộc họp kinh doanh Nhật Bản - Việt Nam.
Dưới đây là biên bản ghi lại toàn bộ lời nói bằng tiếng Nhật và bản dịch tiếng Việt của cuộc họp:

=== BẮT ĐẦU TRANSCRIPT ===
${transcriptText}
=== KẾT THÚC TRANSCRIPT ===

Nhiệm vụ: Hãy phân tích kỹ lưỡng transcript trên và tạo một bản "TÓM TẮT NỘI DUNG CUỘC HỌP" (Executive Meeting Minutes) bằng tiếng Việt thật chuyên nghiệp, rõ ràng, mạch lạc theo đúng cấu trúc chuẩn sau:

## 🎯 1. TỔNG QUAN CUỘC HỌP (Executive Summary)
- Tóm tắt 2-3 câu ngắn gọn về mục đích chính, bối cảnh và kết quả trọng tâm của cuộc họp.

## 💡 2. CÁC NỘI DUNG THẢO LUẬN TRỌNG TÂM (Key Discussion Topics)
- Trình bày thành các gạch đầu dòng rõ ràng về từng chủ đề/vấn đề đã được hai bên trao đổi.
- Với các thuật ngữ chuyên môn hoặc tên sản phẩm/hệ thống quan trọng của Nhật, giữ nguyên trong ngoặc vuông (ví dụ: Đăng ký sản phẩm [商品登録], Giá nhập [仕切価格],...).

## ✅ 3. CÁC QUYẾT ĐỊNH ĐÃ THỐNG NHẤT (Decisions Made)
- Danh sách những điểm mấu chốt mà các bên đã chốt hoặc đồng thuận trong cuộc họp.

## 📋 4. HÀNH ĐỘNG TIẾP THEO & PHÂN CÔNG (Action Items & Next Steps)
- Liệt kê việc cần làm tiếp theo, nêu rõ người phụ trách (nếu có đề cập trong cuộc họp) hoặc nhóm chịu trách nhiệm.

Yêu cầu định dạng: Viết bằng Markdown rõ ràng, dễ đọc, ưu tiên tiếng Việt tự nhiên và chuẩn mực.`;

  try {
    const models = ["gemini-3.6-flash", "gemini-flash-latest"];
    let resultText = "";
    let lastError = null;

    for (const model of models) {
      // Abort hung requests instead of leaving the spinner up forever
      const controller = new AbortController();
      const timer = setTimeout(() => controller.abort(), GEMINI_TIMEOUT_MS);
      try {
        const url = `https://generativelanguage.googleapis.com/v1beta/models/${model}:generateContent`;
        const response = await fetch(url, {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            "x-goog-api-key": apiKey,
          },
          body: JSON.stringify({
            contents: [{ role: "user", parts: [{ text: prompt }] }],
            generationConfig: {
              temperature: 0.3,
              // 2.5+ models spend "thinking" tokens from this budget too;
              // a small limit returns an empty or cut-off summary
              maxOutputTokens: 8192,
            },
          }),
          signal: controller.signal,
        });

        if (!response.ok) {
          const errData = await response.json().catch(() => ({}));
          const err = new Error(
            errData?.error?.message || `HTTP ${response.status}`,
          );
          err.status = response.status;
          throw err;
        }

        const data = await response.json();
        const parts = data?.candidates?.[0]?.content?.parts || [];
        resultText = parts
          .filter((p) => !p.thought)
          .map((p) => p.text || "")
          .join("")
          .trim();

        if (resultText) break; // Success
        lastError = new Error(
          `Model ${model} trả về rỗng (${data?.candidates?.[0]?.finishReason || "no candidates"}).`,
        );
      } catch (err) {
        lastError =
          err.name === "AbortError"
            ? new Error(
                `Timeout: Gemini không phản hồi sau ${GEMINI_TIMEOUT_MS / 1000}s.`,
              )
            : err;
        console.warn(
          `[AI Summary] Model ${model} failed, trying next fallback:`,
          err,
        );
        // Bad/unauthorized key fails the same way on every model
        if (err.status === 400 && /api key/i.test(err.message)) break;
        if (err.status === 401 || err.status === 403) break;
      } finally {
        clearTimeout(timer);
      }
    }

    if (!resultText) {
      throw (
        lastError ||
        new Error("Không nhận được nội dung phản hồi từ mô hình AI.")
      );
    }

    gCurrentSummaryMarkdown = resultText;
    renderSummaryMarkdown(resultText);
    elSummaryLoading.style.display = "none";
    elSummaryResult.style.display = "block";
    showToast("Summary generated successfully!");
  } catch (e) {
    console.error("[AI Summary] Error:", e);
    elSummaryLoading.style.display = "none";
    elSummaryError.style.display = "flex";
    elSummaryErrorMsg.textContent =
      e.message || "Không thể tạo tóm tắt. Vui lòng kiểm tra API Key.";
  }
}

// Simple, safe Markdown renderer
function renderSummaryMarkdown(md) {
  if (!elSummaryResult) return;

  let html = escapeHtml(md);

  // Headers
  html = html.replace(/^### (.*$)/gim, "<h3>$1</h3>");
  html = html.replace(/^## (.*$)/gim, "<h2>$1</h2>");
  html = html.replace(/^# (.*$)/gim, "<h1>$1</h1>");

  // Bold
  html = html.replace(/\*\*(.*?)\*\*/gim, "<strong>$1</strong>");

  // Unordered list items
  html = html.replace(/^\- (.*$)/gim, "<li>$1</li>");
  html = html.replace(/^\* (.*$)/gim, "<li>$1</li>");

  // Wrap contiguous <li> with <ul>
  html = html.replace(/(<li>.*<\/li>)/gims, "<ul>$1</ul>");

  // Fix multiple adjacent <ul> tags
  html = html.replace(/<\/ul>\s*<ul>/gim, "");

  // Line breaks & paragraphs
  html = html.replace(/\n\n+/g, "</p><p>");
  html = `<p>${html}</p>`;
  html = html.replace(/<p><\/p>/g, "");
  html = html.replace(/<p><h([1-3])>/g, "<h$1>");
  html = html.replace(/<\/h([1-3])><\/p>/g, "</h$1>");
  html = html.replace(/<p><ul/g, "<ul");
  html = html.replace(/<\/ul><\/p>/g, "</ul>");

  elSummaryResult.innerHTML = html;
}

// Summary Action Listeners
if (elBtnSummarizeHeader)
  elBtnSummarizeHeader.addEventListener("click", openSummaryModal);
if (elBtnSummarizeFooter)
  elBtnSummarizeFooter.addEventListener("click", openSummaryModal);
if (elBtnCloseSummaryModal)
  elBtnCloseSummaryModal.addEventListener("click", closeSummaryModal);

if (elBtnApiKeySettings) {
  elBtnApiKeySettings.addEventListener("click", () => {
    if (elApiKeyConfigSection.style.display === "none") {
      elApiKeyConfigSection.style.display = "flex";
      if (elInpGeminiApiKey) elInpGeminiApiKey.focus();
    } else {
      elApiKeyConfigSection.style.display = "none";
    }
  });
}

if (elBtnSaveApiKey) {
  elBtnSaveApiKey.addEventListener("click", async () => {
    const val = elInpGeminiApiKey?.value?.trim();
    if (!val) {
      showToast("Vui lòng nhập API Key");
      return;
    }
    const ok = await saveApiKey(val);
    if (ok) {
      elApiKeyConfigSection.style.display = "none";
      generateAiSummary(val);
    }
  });
}

if (elBtnRetrySummary) {
  elBtnRetrySummary.addEventListener("click", async () => {
    const key = await getStoredApiKey();
    if (key) {
      generateAiSummary(key);
    } else {
      checkKeyAndStartSummary();
    }
  });
}

if (elBtnRegenerateSummary) {
  elBtnRegenerateSummary.addEventListener("click", async () => {
    const key = await getStoredApiKey();
    if (key) {
      generateAiSummary(key);
    } else {
      checkKeyAndStartSummary();
    }
  });
}

if (elBtnCopySummary) {
  elBtnCopySummary.addEventListener("click", () => {
    if (!gCurrentSummaryMarkdown) {
      showToast("No summary to copy");
      return;
    }
    copyToClipboard(gCurrentSummaryMarkdown);
  });
}

if (elBtnDownloadSummary) {
  elBtnDownloadSummary.addEventListener("click", async () => {
    if (!gCurrentSummaryMarkdown) {
      showToast("No summary to download");
      return;
    }
    const d = new Date();
    const pad = (n) => String(n).padStart(2, "0");
    const filename = `meeting_summary_${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}_${pad(d.getHours())}-${pad(d.getMinutes())}.md`;

    const blob = new Blob([gCurrentSummaryMarkdown], {
      type: "text/markdown;charset=utf-8",
    });
    const url = URL.createObjectURL(blob);

    try {
      await chrome.downloads.download({
        url,
        filename,
        saveAs: true,
      });
      showToast("Summary download started!");
    } catch (e) {
      showToast("Download failed");
    } finally {
      setTimeout(() => URL.revokeObjectURL(url), 30000);
    }
  });
}

if (elBtnExportJsonModal) {
  elBtnExportJsonModal.addEventListener("click", exportJson);
}

// =========================================================
// REALTIME CONNECTION & MESSAGING
// =========================================================
function connectRealtime() {
  if (gPort) return;

  try {
    console.log("[Preview] Connecting to background service worker...");
    gPort = chrome.runtime.connect({ name: "preview" });

    setWaitingStatus("CONNECTING");
    if (elSubtitle) elSubtitle.textContent = "Connecting to Google Meet...";
    setTranslationMsg("Waiting for Google Meet session...", true);

    gPort.postMessage({ type: "PREVIEW_INIT", tabId: gTabId });

    gPort.onMessage.addListener(handleRealtimeMessage);

    gPort.onDisconnect.addListener(() => {
      console.warn("[Preview] Background disconnected");
      gPort = null;
      setOfflineStatus("DISCONNECTED");
      setTranslationMsg("Connection lost. Reconnecting...", true);
      scheduleReconnect();
    });
  } catch (e) {
    console.error("[Preview] Connect error:", e);
    gPort = null;
    setOfflineStatus("OFFLINE");
    scheduleReconnect();
  }
}

function scheduleReconnect() {
  if (gReconnectTimer) return;
  gReconnectTimer = setTimeout(() => {
    gReconnectTimer = null;
    connectRealtime();
    gReconnectDelay = Math.min(gReconnectDelay * 2, 8000);
  }, gReconnectDelay);
}

async function syncFromMeet() {
  if (!gPort) {
    connectRealtime();
    return;
  }
  try {
    gPort.postMessage({ type: "PREVIEW_INIT", tabId: gTabId });
    setTranslationMsg("Syncing captions with Google Meet...", true);
    showToast("Sync requested");
  } catch (e) {
    setTranslationMsg("Sync failed");
  }
}

function handleRealtimeMessage(msg) {
  if (!msg?.type) return;
  gReconnectDelay = 1000; // connection is healthy again

  if (msg.type === "PREVIEW_CONNECTED" || msg.type === "MEET_CONNECTED") {
    setOnlineStatus("LIVE");
    const code = msg.data?.meetingCode ? ` (${msg.data.meetingCode})` : "";
    if (elSubtitle) elSubtitle.textContent = `Google Meet connected${code}`;
    setTranslationMsg("Ready • Live translation active", false);
    return;
  }

  if (msg.type === "MEET_WAITING" || msg.type === "MEET_NOT_CONNECTED") {
    setWaitingStatus("WAITING");
    if (elSubtitle) elSubtitle.textContent = "Waiting for Google Meet tab...";
    setTranslationMsg("Google Meet tab not active", false);
    return;
  }

  if (msg.type === "MEET_DISCONNECTED") {
    setOfflineStatus("OFFLINE");
    if (elSubtitle) elSubtitle.textContent = "Google Meet disconnected";
    setTranslationMsg("Meeting closed or disconnected", false);
    return;
  }

  if (msg.type === "CURRENT_CAPTIONS") {
    const arrItems = msg.data?.arrItems || [];
    renderPreview(arrItems);
    setTranslationMsg(`Synchronized ${arrItems.length} captions`, false);
    return;
  }

  if (msg.type === "CAPTION_LIVE") {
    const data = msg.data;
    if (!data) return;
    upsertPreviewItem(Number(data.index), {
      ...data,
      translationStatus: "live",
    });
    setTranslationMsg("Caption streaming...", true);
    return;
  }

  if (msg.type === "CAPTION_FINAL") {
    const data = msg.data;
    if (!data) return;
    upsertPreviewItem(Number(data.index), {
      ...data,
      translationStatus: "translating",
    });
    setTranslationMsg("Translating via Google Translate...", true);
    return;
  }

  if (msg.type === "TRANSLATION_STATUS") {
    const index = Number(msg.data?.index);
    if (
      Number.isInteger(index) &&
      gArrItems[index] &&
      !gArrItems[index].translation
    ) {
      upsertPreviewItem(index, { translationStatus: "translating", error: "" });
    }
    setTranslationMsg("Translating via Google Translate...", true);
    return;
  }

  if (msg.type === "TRANSLATION_RESULT") {
    const data = msg.data;
    if (!data) return;
    upsertPreviewItem(Number(data.index), {
      translation: data.translation || "",
      translationStatus: "done",
    });
    setTranslationMsg("Live translation active", false);
    return;
  }

  if (msg.type === "TRANSLATION_ERROR") {
    const data = msg.data;
    const index = Number(data?.index);
    // Keep the error out of `translation` so it never ends up in exports/summaries
    if (
      Number.isInteger(index) &&
      gArrItems[index] &&
      !gArrItems[index].translation
    ) {
      upsertPreviewItem(index, {
        translationStatus: "error",
        error: data?.error || "Translation timeout.",
      });
    }
    setTranslationMsg("Translation notice", false);
    return;
  }
}

// =========================================================
// EXPORT & CLOSE
// =========================================================
function buildFilename() {
  const d = new Date();
  const pad = (x) => String(x).padStart(2, "0");
  return `meet_transcript_${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}_${pad(d.getHours())}-${pad(d.getMinutes())}-${pad(d.getSeconds())}.json`;
}

async function exportJson() {
  const items = gArrItems.filter(Boolean);
  if (!items.length) {
    showToast("No captions to export yet");
    return;
  }
  const jsonText = JSON.stringify(items, null, 2);
  const blob = new Blob([jsonText], { type: "application/json" });
  const url = URL.createObjectURL(blob);

  try {
    await chrome.downloads.download({
      url,
      filename: buildFilename(),
      saveAs: true,
    });
    showToast("Export download started!");
  } catch (e) {
    showToast("Export failed");
  } finally {
    setTimeout(() => URL.revokeObjectURL(url), 30000);
  }
}

if (elBtnRefresh) elBtnRefresh.addEventListener("click", syncFromMeet);
if (elBtnClose) elBtnClose.addEventListener("click", () => window.close());

// Keyboard shortcuts: Esc = Close modal or window, A = Toggle Auto-scroll
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape") {
    if (elSummaryModal && elSummaryModal.style.display !== "none") {
      closeSummaryModal();
    } else {
      window.close();
    }
  } else if (
    (e.key === "a" || e.key === "A") &&
    !["INPUT", "TEXTAREA"].includes(document.activeElement?.tagName)
  ) {
    gAutoScroll = !gAutoScroll;
    if (gAutoScroll) {
      scrollToBottom(true);
      showToast("Auto-scroll enabled");
    } else {
      showToast("Auto-scroll paused");
    }
    updateAutoScrollUI();
  }
});

// Initialize
updateAutoScrollUI();
connectRealtime();
