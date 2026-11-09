// Menu DAITO Tools.
// Thêm công cụ mới: thêm 1 mục vào TOOLS.
//   page:   popup của công cụ (popup sẽ chuyển sang trang này)
//   action: hàm chạy trên tab hiện tại (cho công cụ không có popup)
//   matches: regex URL – trang phù hợp sẽ được đánh dấu "Trang này"
const TOOLS = [
  {
    id: "prohibited",
    emoji: "🚫",
    name: "禁止チェッカー",
    desc: "Check từ cấm trong 商品名 / 基本コメント (sheet VN_*, Excel/CSV)",
    page: "prohibited/popup.html",
    matches: [/^https:\/\/docs\.google\.com\/spreadsheets\//],
  },
  {
    id: "meeting",
    emoji: "📝",
    name: "Meeting Translator",
    desc: "MEETING",
    page: "meeting/popup.html",
    matches: [/^https:\/\/meet\.google\.com\//],
  },
  {
    id: "idaten",
    emoji: "ℹ️",
    name: "IDATEN Helper",
    desc: "LẤY THÔNG TIN & HÌNH ẢNH IDATEN",
    action: toggleIdatenPanel,
    matches: [
      /^https:\/\/([a-z0-9-]+\.)*idaten\.ne\.jp\//,
      /^https:\/\/docs\.google\.com\/spreadsheets\//,
    ],
  },
  {
    id: "macaron",
    emoji: "Ⓜ️",
    name: "Macaron",
    desc: "MAP DATA MACARON",
    action: toggleMacaronPanel,
    matches: [],
  },
  {
    id: "namecut",
    emoji: "✂️",
    name: "Name Cutter",
    desc: "CẮT TÊN -> 50 KÝ TỰ + MÀU",
    page: "namecut/popup.html",
    matches: [],
  },
];

const toolsEl = document.getElementById("tools");
const statusEl = document.getElementById("status");
document.getElementById("version").textContent =
  "v" + chrome.runtime.getManifest().version;

function showStatus(text, isError) {
  statusEl.textContent = text;
  statusEl.className = "status" + (isError ? " error" : "");
}

async function getActiveTab() {
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  return tab;
}

async function toggleIdatenPanel(tab) {
  if (!tab?.id) throw new Error("Không tìm thấy tab hiện tại.");
  try {
    const res = await chrome.tabs.sendMessage(tab.id, { type: "TOGGLE_PANEL" });
    if (res?.ok) return;
  } catch (_) {}
  // Content script chưa có trên trang (vd: trang mở trước khi cài extension) → inject
  await chrome.scripting.executeScript({
    target: { tabId: tab.id },
    files: ["idaten/content.js"],
  });
  const res = await chrome.tabs.sendMessage(tab.id, { type: "TOGGLE_PANEL" });
  if (!res?.ok) throw new Error("Không mở được panel IDATEN trên trang này.");
}

// Macaron has no content script: it is injected on demand into the current tab
// (activeTab permission), so it works on any internal system URL.
async function toggleMacaronPanel(tab) {
  if (!tab?.id) throw new Error("Không tìm thấy tab hiện tại.");
  await chrome.scripting.executeScript({
    target: { tabId: tab.id },
    files: ["macaron/macaron.js"],
  });
}

async function render() {
  const tab = await getActiveTab().catch(() => null);
  const url = tab?.url || "";

  for (const tool of TOOLS) {
    const isMatch = tool.matches.some((re) => re.test(url));
    const btn = document.createElement("button");
    btn.className = "tool" + (isMatch ? " match" : "");
    btn.innerHTML = `
      <span class="emoji"></span>
      <span class="text">
        <span class="name"></span>
        <span class="desc"></span>
      </span>`;
    btn.querySelector(".emoji").textContent = tool.emoji;
    btn.querySelector(".name").textContent = tool.name;
    btn.querySelector(".desc").textContent = tool.desc;
    if (isMatch) {
      const tag = document.createElement("span");
      tag.className = "tag";
      tag.textContent = "Trang này";
      btn.querySelector(".name").appendChild(tag);
    }

    btn.addEventListener("click", async () => {
      if (tool.page) {
        location.href = chrome.runtime.getURL(tool.page);
        return;
      }
      try {
        await tool.action(tab);
        window.close();
      } catch (e) {
        showStatus(`${tool.name}: ${e.message || e}`, true);
      }
    });
    toolsEl.appendChild(btn);
  }
}

render();
