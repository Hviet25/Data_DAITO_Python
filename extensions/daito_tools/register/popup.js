// Macaron Register.
// 1. Finds the sheet whose name starts with VN_ (else the open sheet) and reads it as CSV
//    inside the Sheets page, with the user's Google login.
// 2. Sends it to the local Python host (extensions/macaron_register/host) through Chrome
//    native messaging: Chrome starts Python by itself, fills the templates in
//    driver/macaron_template/ and saves the files to a local folder. Nothing to start by hand;
//    install.bat is run once per computer.
const HOST = "com.daito.macaron_register";
const VN_PREFIX_RE = /^\s*VN_/i;

const $ = (id) => document.getElementById(id);
const nameEl = $("name");
const sheetSel = $("sheet");
const sheetNote = $("sheetNote");
const runBtn = $("run");
const openBtn = $("open");
const statusEl = $("status");

let ctx = null;        // { tabId, spreadsheetId, sheets: [{name, gid}] }
let lastOutputDir = "";

function setStatus(text, kind) {
  statusEl.textContent = text;
  statusEl.className = "status" + (kind ? " " + kind : "");
}

function showSetup() {
  $("extId").textContent = chrome.runtime.id;
  $("setup").classList.remove("hidden");
}

$("copyId").addEventListener("click", () => navigator.clipboard.writeText(chrome.runtime.id));

async function native(msg) {
  let res;
  try {
    res = await chrome.runtime.sendNativeMessage(HOST, msg);
  } catch (e) {
    const m = e.message || String(e);
    if (/not found|forbidden/i.test(m)) {
      showSetup();
      throw new Error("Chưa cài Macaron Register trên máy này – xem hướng dẫn bên dưới.");
    }
    if (/exited/i.test(m)) throw new Error("Python không chạy được – chạy setup.bat ở thư mục DATA DAITO.");
    throw e;
  }
  if (!res?.ok) throw new Error(res?.error || "Lỗi không rõ từ Python host.");
  return res;
}

// "竹村電機製作所.xlsx - Google Sheets" / "... - Google Trang tính" -> "竹村電機製作所"
function nameFromTitle(title) {
  return String(title || "")
    .replace(/\s+-\s+Google\s+[^-]+$/, "")
    .replace(/\.(xlsx|xlsm|xls|csv)$/i, "")
    .trim();
}

// Sheet names + gids from the Sheets page (content script shared with 禁止チェッカー).
async function getSheetInfo(tabId) {
  try {
    return await chrome.tabs.sendMessage(tabId, { action: "getSheetInfo" });
  } catch (_) {
    await chrome.scripting.executeScript({ target: { tabId }, files: ["prohibited/js/content.js"] });
    await new Promise((r) => setTimeout(r, 300));
    return chrome.tabs.sendMessage(tabId, { action: "getSheetInfo" });
  }
}

async function detectSheet() {
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  const m = tab?.url?.match(/^https:\/\/docs\.google\.com\/spreadsheets\/d\/([a-zA-Z0-9-_]+)/);
  if (!m) {
    sheetSel.innerHTML = "<option>—</option>";
    sheetNote.textContent = "⚠ Tab hiện tại không phải Google Sheets. Mở file sheet rồi bấm lại icon.";
    return;
  }
  nameEl.value = nameFromTitle(tab.title);

  const url = new URL(tab.url);
  const activeGid = (url.hash.match(/gid=(\d+)/) || [])[1] || url.searchParams.get("gid") || "0";
  let sheets = [];
  try {
    const info = await getSheetInfo(tab.id);
    sheets = (info?.sheets || []).filter((s) => s.name);
  } catch (_) {}
  const active = sheets.find((s) => String(s.gid) === activeGid);
  if (!active) sheets.unshift({ name: "(sheet đang mở)", gid: activeGid });
  ctx = { tabId: tab.id, spreadsheetId: m[1], sheets };

  // Default: open sheet if it is VN_*, else the first VN_* sheet, else the open sheet.
  const vn = sheets.filter((s) => VN_PREFIX_RE.test(s.name));
  const chosen = (active && VN_PREFIX_RE.test(active.name) ? active : vn[0]) || active || sheets[0];

  sheetSel.textContent = "";
  sheets.forEach((s, i) => {
    const opt = document.createElement("option");
    opt.value = String(i);
    opt.textContent = (VN_PREFIX_RE.test(s.name) ? "✅ " : "") + s.name;
    opt.selected = s === chosen;
    sheetSel.appendChild(opt);
  });
  sheetSel.disabled = false;
  sheetNote.textContent = vn.length
    ? `Tự chọn sheet VN_${vn.length > 1 ? ` (có ${vn.length} sheet VN_ – kiểm tra lại)` : ""} · header = dòng có cột MEMO`
    : "⚠ Không thấy sheet bắt đầu bằng VN_ – dùng sheet đang mở. Có thể chọn sheet khác.";
}

// Fetch CSV inside the Sheets page (MAIN world) so Google cookies apply.
// export?format=csv keeps cell text as displayed; gviz is a fallback (it may blank
// cells whose type differs from the rest of the column).
async function fetchCsv({ tabId, spreadsheetId }, sheet) {
  const base = `https://docs.google.com/spreadsheets/d/${spreadsheetId}`;
  const urls = sheet.gid
    ? [[`${base}/export?format=csv&gid=${sheet.gid}`, false], [`${base}/gviz/tq?tqx=out:csv&gid=${sheet.gid}`, true]]
    : [[`${base}/gviz/tq?tqx=out:csv&sheet=${encodeURIComponent(sheet.name)}`, true]];
  let lastError = "";
  for (const [url, isFallback] of urls) {
    const [{ result } = {}] = await chrome.scripting.executeScript({
      target: { tabId },
      world: "MAIN",
      func: async (u) => {
        try {
          const res = await fetch(u, { credentials: "include", redirect: "follow" });
          if (!res.ok) return { ok: false, error: "HTTP " + res.status };
          return { ok: true, text: await res.text() };
        } catch (e) {
          return { ok: false, error: e.message || String(e) };
        }
      },
      args: [url],
    });
    if (!result?.ok) { lastError = result?.error || "không đọc được"; continue; }
    const head = result.text.trimStart().slice(0, 200);
    if (head.startsWith("<") || head.includes("accounts.google.com")) {
      lastError = "bị chuyển sang trang đăng nhập / không có quyền xem";
      continue;
    }
    return { text: result.text, isFallback };
  }
  throw new Error("Không tải được dữ liệu sheet: " + lastError);
}

function renderResult(r) {
  const tbody = $("tbody");
  tbody.textContent = "";
  for (const f of r.files) {
    const tr = document.createElement("tr");
    tr.className = f.status;
    const cells = [
      f.label,
      f.source === "new" ? "mới" : "giá",
      String(f.rows),
      f.status === "ok" ? f.file : f.status === "skipped" ? "bỏ qua (0 dòng)" : "Lỗi: " + f.message,
    ];
    cells.forEach((text, i) => {
      const td = document.createElement("td");
      td.textContent = text;
      if (i === 2) td.className = "num";
      if (i === 3) td.className = "file";
      tr.appendChild(td);
    });
    tbody.appendChild(tr);
  }
  const missing = $("missing");
  missing.textContent = r.missing_columns.length
    ? "Cột không có trong sheet (để trống): " + r.missing_columns.join(", ")
    : "";
  missing.classList.toggle("hidden", !r.missing_columns.length);
  $("result").classList.remove("hidden");
}

runBtn.addEventListener("click", async () => {
  const name = nameEl.value.trim();
  if (!ctx || !name) return;
  const sheet = ctx.sheets[Number(sheetSel.value)] || ctx.sheets[0];
  runBtn.disabled = true;
  $("result").classList.add("hidden");
  setStatus(`Đang đọc sheet "${sheet.name}"…`);
  try {
    const { text, isFallback } = await fetchCsv(ctx, sheet);
    setStatus("Đang tạo file…");
    const r = await native({ action: "generate", spreadsheet_name: name, csv: text });
    lastOutputDir = r.output_dir;
    const ok = r.files.filter((f) => f.status === "ok").length;
    const errors = r.files.filter((f) => f.status === "error").length;
    let msg =
      `Sheet "${sheet.name}" · header dòng ${r.header_row} · ${r.total_rows} dòng · ` +
      `đăng ký mới: ${r.new_count} · đăng ký giá: ${r.price_count}\n` +
      `Đã tạo ${ok} file trong ${r.seconds}s → ${r.output_dir}`;
    if (isFallback) msg += "\n⚠ Đọc qua gviz (export bị chặn) – kiểm tra lại cột JAN/số.";
    setStatus(msg, errors ? "error" : "good");
    renderResult(r);
    openBtn.classList.toggle("hidden", !ok);
  } catch (e) {
    setStatus(e.message || String(e), "error");
  } finally {
    runBtn.disabled = !ctx;
  }
});

openBtn.addEventListener("click", () => {
  native({ action: "open_folder", path: lastOutputDir }).catch((e) => setStatus(e.message, "error"));
});

(async () => {
  await detectSheet();
  runBtn.disabled = !ctx;
  // Show setup / template problems before the first click.
  try {
    const p = await native({ action: "ping" });
    if (p.missing_templates?.length) {
      setStatus(`Thiếu template: ${p.missing_templates.join(", ")}\n(${p.template_dir})`, "error");
    }
  } catch (e) {
    if (statusEl.classList.contains("hidden")) setStatus(e.message, "error");
  }
})();
