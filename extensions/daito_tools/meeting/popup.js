const elBtnPreview = document.getElementById("btnPreview");
const elBtnSummarize = document.getElementById("btnSummarize");
const elTxtStatus = document.getElementById("txtStatus");
const elTxtCount = document.getElementById("txtCount");

function setStatus(str, kind) {
  elTxtStatus.textContent = str;
  elTxtStatus.className = "value badge";
  if (kind) elTxtStatus.classList.add(kind);
}

function setCount(n) {
  elTxtCount.textContent = String(n ?? 0);
}

async function getActiveTabId() {
  const arrTabs = await chrome.tabs.query({ active: true, currentWindow: true });
  return arrTabs?.[0]?.id;
}

async function fetchCaptionsFromTab() {
  const tabId = await getActiveTabId();
  if (!tabId) return { ok: false, error: "Không tìm thấy tab hiện tại." };

  let res;
  try {
    res = await chrome.tabs.sendMessage(tabId, { type: "EXPORT_CAPTIONS" });
  } catch (e) {
    return {
      ok: false,
      error: "Không kết nối được content script. Hãy refresh tab Meet."
    };
  }

  if (!res?.ok) return { ok: false, error: res?.error || "Trích xuất thất bại." };
  const arrItems = res?.data?.arrItems || [];
  return { ok: true, arrItems };
}

async function openPreviewWindow(autoSummary = false) {
  setStatus(autoSummary ? "Đang chuẩn bị tóm tắt..." : "Đang mở preview...", null);
  const tabId = await getActiveTabId();
  if (!tabId) {
    setStatus("Không tìm thấy tab hiện tại.", "error");
    return;
  }

  const width = 840;
  const height = 740;
  const left = Math.max(0, Math.round((screen.availWidth - width) / 2));
  const top = Math.max(0, Math.round((screen.availHeight - height) / 2));
  const param = autoSummary ? `tabId=${tabId}&autoSummary=1` : `tabId=${tabId}`;
  const url = chrome.runtime.getURL(`meeting/preview.html?${param}`);

  try {
    await chrome.windows.create({
      url,
      type: "popup",
      width,
      height,
      left,
      top
    });
    setStatus("Ready", "ready");
  } catch (e) {
    setStatus("Mở preview thất bại (windows permission?).", "error");
  }
}

async function refreshCaptionCount() {
  const res = await fetchCaptionsFromTab();
  if (res.ok && Array.isArray(res.arrItems)) {
    setCount(res.arrItems.length);
    setStatus("Connected", "ok");
  } else {
    setStatus("Ready", "ready");
  }
}

elBtnPreview.addEventListener("click", () => openPreviewWindow(false));
elBtnSummarize.addEventListener("click", () => openPreviewWindow(true));

// Fetch initial caption count on popup open
refreshCaptionCount();
