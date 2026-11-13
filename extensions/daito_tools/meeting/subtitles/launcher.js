// =========================================================
// VI -> JA Subtitles — Window manager (loaded by popup.html)
// =========================================================
// Self-contained: injects its own toggle button into the popup and opens /
// focuses / closes a single subtitle window. Removing this <script> tag from
// popup.html (or the subtitles/ folder) removes the whole feature.

const SUBTITLE_URL = chrome.runtime.getURL("meeting/subtitles/subtitles.html");
const WINDOW_WIDTH = 760;
const WINDOW_HEIGHT = 280;

async function findSubtitleWindow() {
  // tabs.query cannot match chrome-extension:// URLs, so filter manually
  const tabs = await chrome.tabs.query({ windowType: "popup" });
  return tabs.find((tab) => String(tab.url || "").startsWith(SUBTITLE_URL)) || null;
}

async function openSubtitleWindow() {
  const existing = await findSubtitleWindow();
  if (existing) {
    await chrome.windows.update(existing.windowId, { focused: true });
    return;
  }
  // Bottom-center of the screen, where subtitles are expected
  const left = Math.max(0, Math.round((screen.availWidth - WINDOW_WIDTH) / 2));
  const top = Math.max(0, screen.availHeight - WINDOW_HEIGHT - 40);
  await chrome.windows.create({
    url: SUBTITLE_URL,
    type: "popup",
    width: WINDOW_WIDTH,
    height: WINDOW_HEIGHT,
    left,
    top,
    focused: true,
  });
}

async function closeSubtitleWindow() {
  const existing = await findSubtitleWindow();
  if (existing) await chrome.windows.remove(existing.windowId);
}

function injectStyles() {
  const style = document.createElement("style");
  style.textContent = `
    .btn.subtitleBtn { background: var(--green-soft); color: var(--green-text); box-shadow: none; }
    .btn.subtitleBtn:hover:not(:disabled) { background: var(--green-soft); filter: brightness(0.97); }
    .btn.subtitleBtn.on { background: var(--red-soft); color: var(--red-text); }
  `;
  document.head.appendChild(style);
}

async function initLauncher() {
  const elGrid = document.querySelector(".actionGrid");
  if (!elGrid) return;
  injectStyles();

  const elBtn = document.createElement("button");
  elBtn.className = "btn large block subtitleBtn";
  elBtn.title = "Nói tiếng Việt, hiện phụ đề tiếng Nhật trong cửa sổ riêng";
  const elLabel = document.createElement("span");
  elBtn.append("🎙️", elLabel);
  elGrid.appendChild(elBtn);

  const render = (isOpen) => {
    elBtn.classList.toggle("on", isOpen);
    elLabel.textContent = isOpen ? "Stop VI → JA Subtitles" : "VI → JA Subtitles (Mic)";
  };
  render(!!(await findSubtitleWindow()));

  elBtn.addEventListener("click", async () => {
    try {
      if (await findSubtitleWindow()) {
        await closeSubtitleWindow();
        render(false);
      } else {
        await openSubtitleWindow();
        render(true);
      }
    } catch (e) {
      console.error("[Subtitles] Window error:", e);
    }
  });
}

initLauncher();
