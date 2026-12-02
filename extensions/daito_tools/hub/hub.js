// Menu DAITO Tools.
// Thêm công cụ mới: thêm 1 mục vào TOOLS.
//   page:   popup của công cụ (popup sẽ chuyển sang trang này)
//   action: hàm chạy trên tab hiện tại (cho công cụ không có popup)
//   matches: regex URL – trang phù hợp được đưa lên nhóm "Trang này"
//   tint:   màu ô icon
const TOOLS = [
  {
    id: "prohibited",
    tint: "#ff6b6b",
    emoji: "🚫",
    name: "禁止チェッカー",
    desc: "Check từ cấm trong 商品名 / 基本コメント (sheet VN_*, Excel/CSV)",
    page: "prohibited/popup.html",
    matches: [/^https:\/\/docs\.google\.com\/spreadsheets\//],
  },
  {
    id: "meeting",
    tint: "#34c759",
    emoji: "📝",
    name: "Meeting Translator",
    desc: "MEETING",
    page: "meeting/popup.html",
    matches: [/^https:\/\/meet\.google\.com\//],
  },
  {
    id: "idaten",
    tint: "#0a84ff",
    emoji: "ℹ️",
    name: "IDATEN Helper",
    desc: "LẤY THÔNG TIN, HÌNH ẢNH & KIỂM TRA HẾT HÀNG IDATEN",
    action: toggleIdatenPanel,
    matches: [
      /^https:\/\/([a-z0-9-]+\.)*idaten\.ne\.jp\//,
      /^https:\/\/docs\.google\.com\/spreadsheets\//,
    ],
  },
  {
    id: "macaron",
    tint: "#ff7eb6",
    emoji: "Ⓜ️",
    name: "Macaron",
    desc: "MAP DATA MACARON",
    action: toggleMacaronPanel,
    matches: [],
  },
  {
    id: "register",
    tint: "#af52de",
    emoji: "Ⓜ️",
    name: "Macaron Register",
    desc: "SHEET VN_ → 7 FILE TEMPLATE ĐĂNG KÝ",
    page: "register/popup.html",
    matches: [/^https:\/\/docs\.google\.com\/spreadsheets\//],
  },
  {
    id: "namecut",
    tint: "#ff9f0a",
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

const CHEVRON =
  '<svg viewBox="0 0 16 16"><path d="M6 3.5 10.5 8 6 12.5" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>';
// Tools without a popup open a panel on the current page.
const ON_PAGE =
  '<svg viewBox="0 0 16 16"><rect x="2.5" y="3" width="11" height="10" rx="2" fill="none" stroke="currentColor" stroke-width="1.5"/><path d="M9.5 3v10" stroke="currentColor" stroke-width="1.5"/></svg>';

let tab = null;
let selected = 0;

function fold(s) {
  return s.normalize("NFD").replace(/[̀-ͯ]/g, "").replace(/đ/gi, "d").toLowerCase();
}

function toolButton(tool) {
  const btn = document.createElement("button");
  btn.className = "tool";
  btn.type = "button";
  btn.innerHTML = `
    <span class="tile"></span>
    <span class="text"><span class="name"></span><span class="desc"></span></span>
    <span class="trail"></span>`;
  const tile = btn.querySelector(".tile");
  tile.textContent = tool.emoji;
  tile.style.setProperty("--tint", tool.tint || "#8e8e93");
  btn.querySelector(".name").textContent = tool.name;
  btn.querySelector(".desc").textContent = tool.desc;
  btn.querySelector(".trail").innerHTML = tool.page ? CHEVRON : ON_PAGE;
  btn.title = tool.page ? tool.name : `${tool.name} – mở panel trên trang đang xem`;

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
  return btn;
}

function section(title, tools) {
  const wrap = document.createElement("section");
  wrap.className = "section";
  const h = document.createElement("div");
  h.className = "section-title";
  h.textContent = title;
  const group = document.createElement("div");
  group.className = "group";
  tools.forEach((t) => group.appendChild(toolButton(t)));
  wrap.append(h, group);
  return wrap;
}

function buttons() {
  return [...toolsEl.querySelectorAll(".tool")];
}

function select(i) {
  const list = buttons();
  if (!list.length) return;
  selected = (i + list.length) % list.length;
  list.forEach((b, k) => b.classList.toggle("selected", k === selected));
  list[selected].scrollIntoView({ block: "nearest" });
}

function render(query = "") {
  const url = tab?.url || "";
  const q = fold(query.trim());
  const visible = TOOLS.filter((t) => !q || fold(`${t.name} ${t.desc} ${t.id}`).includes(q));
  const here = visible.filter((t) => t.matches.some((re) => re.test(url)));
  const others = visible.filter((t) => !here.includes(t));

  toolsEl.textContent = "";
  if (here.length) toolsEl.appendChild(section("Trang này", here));
  if (others.length) toolsEl.appendChild(section(here.length ? "Công cụ khác" : "Tất cả công cụ", others));
  if (!visible.length) {
    const p = document.createElement("p");
    p.className = "empty";
    p.textContent = "Không có công cụ nào khớp.";
    toolsEl.appendChild(p);
  }
  select(0);
}

const searchEl = document.getElementById("search");
searchEl.addEventListener("input", () => render(searchEl.value));
document.addEventListener("keydown", (e) => {
  if (e.key === "ArrowDown" || e.key === "ArrowUp") {
    e.preventDefault();
    select(selected + (e.key === "ArrowDown" ? 1 : -1));
  } else if (e.key === "Enter" && document.activeElement === searchEl) {
    e.preventDefault();
    buttons()[selected]?.click();
  } else if (e.key === "Escape" && searchEl.value) {
    e.preventDefault();
    searchEl.value = "";
    render();
  }
});

(async () => {
  tab = await getActiveTab().catch(() => null);
  render();
  searchEl.focus();
})();
