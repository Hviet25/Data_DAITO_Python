const elBtnExport = document.getElementById("btnExport");
const elBtnPreview = document.getElementById("btnPreview");
const elTxtStatus = document.getElementById("txtStatus");
const elTxtCount = document.getElementById("txtCount");

const STORAGE_KEY_CAPTION_SELECTORS = "captionSelectors";
const DEFAULT_CAPTION_SELECTORS = Object.freeze({
  rootSelector: '[role="region"][aria-label="Captions"]',
  blockSelector: "div.nMcdL",
  speakerSelector: "span.NWpY1d",
  textSelector: "div.ygicle"
});

const elInpRootSelector = document.getElementById("inpRootSelector");
const elInpBlockSelector = document.getElementById("inpBlockSelector");
const elInpSpeakerSelector = document.getElementById("inpSpeakerSelector");
const elInpTextSelector = document.getElementById("inpTextSelector");
const elBtnSaveSelectors = document.getElementById("btnSaveSelectors");
const elBtnResetSelectors = document.getElementById("btnResetSelectors");
const elTxtSelStatus = document.getElementById("txtSelStatus");

function setStatus(str, kind) {
  elTxtStatus.textContent = str;
  elTxtStatus.classList.remove("error", "ok");
  if (kind) elTxtStatus.classList.add(kind);
}

function setCount(n) {
  elTxtCount.textContent = String(n ?? 0);
}

function setSelStatus(str, kind) {
  if (!elTxtSelStatus) return;
  elTxtSelStatus.textContent = str || "";
  elTxtSelStatus.classList.remove("error", "ok");
  if (kind) elTxtSelStatus.classList.add(kind);
}

function buildFilename() {
  const d = new Date();
  const pad2 = (x) => String(x).padStart(2, "0");
  const str =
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
    pad2(d.getSeconds());
  return `meet_captions_${str}.json`;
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

async function exportJson() {
  setStatus("Đang trích xuất...", null);
  setCount(0);

  const res = await fetchCaptionsFromTab();
  if (!res.ok) {
    setStatus(res.error, "error");
    return;
  }

  const arrItems = res.arrItems || [];
  setCount(arrItems.length);

  const jsonText = JSON.stringify(arrItems, null, 2);
  const blob = new Blob([jsonText], { type: "application/json" });
  const url = URL.createObjectURL(blob);

  try {
    await chrome.downloads.download({
      url,
      filename: buildFilename(),
      saveAs: true
    });
    setStatus("OK — đã tạo file JSON.", "ok");
  } catch (e) {
    setStatus("Tải xuống thất bại (downloads permission?).", "error");
  } finally {
    // release url later to avoid cancelling download
    setTimeout(() => URL.revokeObjectURL(url), 30_000);
  }
}

async function preview() {
  setStatus("Đang mở preview...", null);
  const tabId = await getActiveTabId();
  if (!tabId) {
    setStatus("Không tìm thấy tab hiện tại.", "error");
    return;
  }

  // Center window ~768px
  const width = 768;
  const height = 720;
  const left = Math.max(0, Math.round((screen.availWidth - width) / 2));
  const top = Math.max(0, Math.round((screen.availHeight - height) / 2));
  const url = chrome.runtime.getURL(`preview.html?tabId=${tabId}`);

  try {
    await chrome.windows.create({
      url,
      type: "popup",
      width,
      height,
      left,
      top
    });
    setStatus("OK — đã mở preview window.", "ok");
  } catch (e) {
    setStatus("Mở preview thất bại (windows permission?).", "error");
  }
}

function trimOrEmpty(val) {
  return String(val ?? "").trim();
}

function buildSelectorsFromInputs() {
  return {
    rootSelector: trimOrEmpty(elInpRootSelector?.value),
    blockSelector: trimOrEmpty(elInpBlockSelector?.value),
    speakerSelector: trimOrEmpty(elInpSpeakerSelector?.value),
    textSelector: trimOrEmpty(elInpTextSelector?.value)
  };
}

function minimizeSelectorsForSave(selectors) {
  const out = {};
  if (selectors.rootSelector) out.rootSelector = selectors.rootSelector;
  if (selectors.blockSelector) out.blockSelector = selectors.blockSelector;
  if (selectors.speakerSelector) out.speakerSelector = selectors.speakerSelector;
  if (selectors.textSelector) out.textSelector = selectors.textSelector;
  return out;
}

async function loadSelectorSettings() {
  try {
    const res = await chrome.storage.sync.get(STORAGE_KEY_CAPTION_SELECTORS);
    const saved = res?.[STORAGE_KEY_CAPTION_SELECTORS];

    if (elInpRootSelector) elInpRootSelector.value = trimOrEmpty(saved?.rootSelector);
    if (elInpBlockSelector) elInpBlockSelector.value = trimOrEmpty(saved?.blockSelector);
    if (elInpSpeakerSelector) elInpSpeakerSelector.value = trimOrEmpty(saved?.speakerSelector);
    if (elInpTextSelector) elInpTextSelector.value = trimOrEmpty(saved?.textSelector);

    setSelStatus("", null);
  } catch (e) {
    setSelStatus("Không đọc được settings (storage permission?).", "error");
  }
}

async function saveSelectorSettings() {
  setSelStatus("Đang lưu...", null);
  try {
    const selectors = minimizeSelectorsForSave(buildSelectorsFromInputs());
    if (!Object.keys(selectors).length) {
      await chrome.storage.sync.remove(STORAGE_KEY_CAPTION_SELECTORS);
      setSelStatus("Đã reset về mặc định (do để trống toàn bộ).", "ok");
      return;
    }
    await chrome.storage.sync.set({ [STORAGE_KEY_CAPTION_SELECTORS]: selectors });
    setSelStatus("Đã lưu. Lần sau Export/Preview sẽ dùng selector này.", "ok");
  } catch (e) {
    setSelStatus("Lưu thất bại.", "error");
  }
}

async function resetSelectorSettings() {
  setSelStatus("Đang reset...", null);
  try {
    await chrome.storage.sync.remove(STORAGE_KEY_CAPTION_SELECTORS);
    if (elInpRootSelector) elInpRootSelector.value = "";
    if (elInpBlockSelector) elInpBlockSelector.value = "";
    if (elInpSpeakerSelector) elInpSpeakerSelector.value = "";
    if (elInpTextSelector) elInpTextSelector.value = "";
    setSelStatus("Đã reset về mặc định.", "ok");
  } catch (e) {
    setSelStatus("Reset thất bại.", "error");
  }
}

elBtnExport.addEventListener("click", exportJson);
elBtnPreview.addEventListener("click", preview);

if (elBtnSaveSelectors) elBtnSaveSelectors.addEventListener("click", saveSelectorSettings);
if (elBtnResetSelectors) elBtnResetSelectors.addEventListener("click", resetSelectorSettings);

// Load settings lúc mở popup
loadSelectorSettings();

