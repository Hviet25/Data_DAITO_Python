import { PROHIBITED_NAMES, PROHIBITED_COMMENTS } from './lists.js';
import { getReplacements } from './replacements.js';

// DOM
const fileInput = document.getElementById('fileInput');
const dropZone = document.getElementById('dropZone');
const fileListEl = document.getElementById('fileList');
const btnScan = document.getElementById('btnScan');
const btnClear = document.getElementById('btnClear');
const btnReadGs = document.getElementById('btnReadGs');
const checkName = document.getElementById('checkName');
const checkComment = document.getElementById('checkComment');
const progress = document.getElementById('progress');
const progressFill = document.getElementById('progressFill');
const progressText = document.getElementById('progressText');
const results = document.getElementById('results');
const summary = document.getElementById('summary');
const resultTable = document.getElementById('resultTable');
const btnDownload = document.getElementById('btnDownload');
const gsStatus = document.getElementById('gsStatus');
const gsStatusText = document.getElementById('gsStatusText');
const gsInfo = document.getElementById('gsInfo');
const gsTitle = document.getElementById('gsTitle');
const gsSheetsList = document.getElementById('gsSheetsList');

let selectedFiles = [];
let allViolations = [];
let gsContext = null; // { tabId, spreadsheetId, activeGid, sheets, vnSheets }

// Sheet cần check: mọi sheet có tên bắt đầu bằng "VN_" (không phân biệt hoa thường)
const VN_PREFIX_RE = /^VN_/i;
function isVnSheetName(name) {
  return VN_PREFIX_RE.test(String(name || '').trim());
}

// ========== Init: detect Google Sheets tab ==========
async function detectGoogleSheet() {
  gsStatus.className = 'gs-status loading';
  gsStatusText.textContent = 'Đang kiểm tra tab hiện tại...';

  try {
    const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
    if (!tab || !tab.url || !tab.url.includes('docs.google.com/spreadsheets')) {
      gsStatus.className = 'gs-status ng';
      gsStatusText.textContent = 'Không phải Google Sheets. Hãy mở file Sheets rồi click lại icon.';
      btnReadGs.disabled = true;
      return;
    }

    // Ensure content script is ready
    let info;
    try {
      info = await chrome.tabs.sendMessage(tab.id, { action: 'getSheetInfo' });
    } catch (e) {
      // Content script may not be injected yet → inject manually
      await chrome.scripting.executeScript({
        target: { tabId: tab.id },
        files: ['prohibited/js/content.js']
      });
      await new Promise((r) => setTimeout(r, 300));
      info = await chrome.tabs.sendMessage(tab.id, { action: 'getSheetInfo' });
    }

    if (!info || !info.ok || !info.spreadsheetId) {
      gsStatus.className = 'gs-status ng';
      gsStatusText.textContent = 'Không lấy được thông tin spreadsheet.';
      btnReadGs.disabled = true;
      return;
    }

    gsContext = {
      tabId: tab.id,
      spreadsheetId: info.spreadsheetId,
      activeGid: info.activeGid,
      sheets: info.sheets || []
    };

    const vnSheets = gsContext.sheets.filter((s) => isVnSheetName(s.name));
    gsContext.vnSheets = vnSheets;
    gsContext.vnFound = vnSheets.length > 0;

    gsStatus.className = 'gs-status ok';
    gsStatusText.textContent = 'Đã kết nối Google Sheets';
    gsInfo.classList.remove('hidden');
    gsTitle.textContent = `ID: ${info.spreadsheetId.slice(0, 12)}…`;
    const sheetNames = gsContext.sheets.map((s) => s.name).filter(Boolean);
    let listText = sheetNames.length
      ? `Sheets: ${sheetNames.slice(0, 6).join(', ')}${sheetNames.length > 6 ? '…' : ''}`
      : 'Sheets: (đang mở)';
    if (vnSheets.length) {
      listText += ` | ✅ Sheet VN_: ${vnSheets.map((s) => s.name.trim()).join(', ')}`;
    } else {
      listText += ' | ⚠ Không thấy sheet bắt đầu bằng VN_ – sẽ check sheet đang mở';
    }
    gsSheetsList.textContent = listText;
    btnReadGs.disabled = false;
  } catch (err) {
    gsStatus.className = 'gs-status ng';
    gsStatusText.textContent = 'Lỗi: ' + (err.message || String(err));
    btnReadGs.disabled = true;
  }
}

detectGoogleSheet();

// ========== Google Sheets scan ==========
/**
 * Fetch CSV inside the page MAIN world (has Google cookies).
 * Prefer sheet NAME (no gid needed). Fall back to gid URLs.
 */
async function fetchCsvFromSheet(tabId, spreadsheetId, { gid, sheetName }) {
  const urls = [];

  // 1) Best: by sheet name via gviz (works even without gid)
  if (sheetName && !sheetName.startsWith('(')) {
    urls.push(
      `https://docs.google.com/spreadsheets/d/${spreadsheetId}/gviz/tq?tqx=out:csv&sheet=${encodeURIComponent(sheetName)}`
    );
  }

  // 2) By gid – export
  if (gid) {
    urls.push(
      `https://docs.google.com/spreadsheets/d/${spreadsheetId}/export?format=csv&gid=${gid}`
    );
    urls.push(
      `https://docs.google.com/spreadsheets/d/${spreadsheetId}/gviz/tq?tqx=out:csv&gid=${gid}`
    );
  }

  if (urls.length === 0) {
    throw new Error('Không có sheet name và cũng không có gid để tải.');
  }

  let lastError = 'Unknown';
  for (const url of urls) {
    try {
      const [{ result }] = await chrome.scripting.executeScript({
        target: { tabId },
        world: 'MAIN',
        func: async (fetchUrl) => {
          const controller = new AbortController();
          const timer = setTimeout(() => controller.abort(), 25000);
          try {
            const res = await fetch(fetchUrl, {
              credentials: 'include',
              redirect: 'follow',
              signal: controller.signal,
              headers: { Accept: 'text/csv,text/plain,*/*' }
            });
            clearTimeout(timer);
            if (!res.ok) throw new Error('HTTP ' + res.status);
            const text = await res.text();
            return { ok: true, text };
          } catch (e) {
            clearTimeout(timer);
            return {
              ok: false,
              error: e.name === 'AbortError' ? 'Timeout 25s' : (e.message || String(e))
            };
          }
        },
        args: [url]
      });

      if (!result) {
        lastError = 'executeScript returned empty';
        continue;
      }
      if (!result.ok) {
        lastError = result.error;
        continue;
      }
      const text = result.text || '';
      if (
        !text ||
        text.trimStart().startsWith('<!DOCTYPE') ||
        text.trimStart().startsWith('<html') ||
        text.includes('accounts.google.com') ||
        text.includes('Sign in')
      ) {
        lastError = 'Bị redirect login / không có quyền xem';
        continue;
      }
      // gviz error payload
      if (
        text.includes('google.visualization.Query.setResponse') &&
        (text.includes('"status":"error"') || text.includes("'status':'error'"))
      ) {
        lastError = 'gviz error (sheet name/gid không đúng?)';
        continue;
      }
      return text;
    } catch (e) {
      lastError = e.message || String(e);
    }
  }
  throw new Error(lastError);
}

btnReadGs.addEventListener('click', async () => {
  if (!gsContext) return;
  if (!checkName.checked && !checkComment.checked) {
    alert('Vui lòng chọn ít nhất một cột để kiểm tra');
    return;
  }

  btnReadGs.disabled = true;
  progress.classList.remove('hidden');
  results.classList.add('hidden');
  allViolations = [];
  progressFill.style.width = '10%';
  progressText.textContent = 'Đang tìm sheet bắt đầu bằng VN_...';

  try {
    const vnFound = gsContext.vnSheets.length > 0;
    let targets = gsContext.vnSheets;
    if (!vnFound) {
      // Không có sheet VN_ → check sheet đang mở
      const active = gsContext.sheets.find(
        (s) => String(s.gid) === String(gsContext.activeGid)
      );
      targets = [{ name: active ? active.name : null, gid: gsContext.activeGid }];
    }

    const fileResults = [];
    let totalViolations = 0;

    for (let i = 0; i < targets.length; i++) {
      const target = targets[i];
      const displayName = (target.name || '').trim() || 'sheet đang mở';
      const label = vnFound
        ? `GoogleSheets / ${displayName}`
        : `GoogleSheets / ${displayName} (⚠ không thấy sheet VN_)`;

      progressFill.style.width = Math.round(10 + (i / targets.length) * 85) + '%';
      progressText.textContent = `Đang tải CSV: ${displayName}${target.gid ? ' (gid=' + target.gid + ')' : ''} (${i + 1}/${targets.length})...`;

      try {
        const csv = await fetchCsvFromSheet(gsContext.tabId, gsContext.spreadsheetId, {
          gid: target.gid,
          sheetName: (target.name || '').trim()
        });
        const violations = checkCsvText(csv);
        totalViolations += violations.length;
        fileResults.push({ file: label, violations, vnFound });
        allViolations.push(...violations.map((v) => ({ ...v, file: label })));
      } catch (e) {
        fileResults.push({ file: label, error: e.message || String(e), violations: [], vnFound });
      }
    }

    if (fileResults.every((f) => f.error)) {
      throw new Error(fileResults.map((f) => `${f.file}: ${f.error}`).join('\n'));
    }

    progressFill.style.width = '100%';
    progressText.textContent = 'Hoàn thành!';
    setTimeout(() => progress.classList.add('hidden'), 600);
    renderResults(fileResults, totalViolations, { vnFound });
  } catch (err) {
    progress.classList.add('hidden');
    alert(
      'Lỗi khi đọc sheet:\n' +
        (err.message || String(err)) +
        '\n\nGợi ý:\n- Đảm bảo tên tab bắt đầu bằng VN_\n- Reload trang Sheets (F5)\n- Hoặc File → Download → CSV rồi upload file'
    );
  } finally {
    btnReadGs.disabled = false;
  }
});

/**
 * Parse CSV text → check 商品名 / 基本コメント
 */
function checkCsvText(csvText) {
  const workbook = XLSX.read(csvText, { type: 'string', FS: ',' });
  return checkSheet(workbook.Sheets[workbook.SheetNames[0]]);
}

/**
 * Check one SheetJS worksheet → list of violations
 */
function checkSheet(sheet) {
  const data = XLSX.utils.sheet_to_json(sheet, { header: 1, defval: '' });
  if (data.length < 2) return [];

  const headers = data[0].map((h) => String(h).trim());
  const nameColIdx = headers.indexOf('商品名');
  const commentColIdx = headers.indexOf('基本コメント');

  const violations = [];

  for (let r = 1; r < data.length; r++) {
    const row = data[r];
    const rowNum = r + 1;

    if (checkName.checked && nameColIdx !== -1) {
      const val = String(row[nameColIdx] || '');
      if (val) {
        const matched = findMatches(val, PROHIBITED_NAMES);
        if (matched.length) {
          violations.push({
            row: rowNum,
            column: '商品名',
            value: val,
            matched: matched.join(' | '),
            type: '禁止商品名'
          });
        }
      }
    }

    if (checkComment.checked && commentColIdx !== -1) {
      const val = String(row[commentColIdx] || '');
      if (val) {
        const matched = findMatches(val, PROHIBITED_COMMENTS);
        if (matched.length) {
          violations.push({
            row: rowNum,
            column: '基本コメント',
            value: val,
            matched: matched.join(' | '),
            type: '禁止基本コメント'
          });
        }
      }
    }
  }
  return violations;
}

// ========== File upload mode ==========
dropZone.addEventListener('dragover', (e) => {
  e.preventDefault();
  dropZone.classList.add('dragover');
});
dropZone.addEventListener('dragleave', () => dropZone.classList.remove('dragover'));
dropZone.addEventListener('drop', (e) => {
  e.preventDefault();
  dropZone.classList.remove('dragover');
  handleFiles(e.dataTransfer.files);
});

fileInput.addEventListener('change', (e) => handleFiles(e.target.files));

function handleFiles(fileList) {
  const files = Array.from(fileList).filter((f) => {
    const name = f.name.toLowerCase();
    return name.endsWith('.xlsx') || name.endsWith('.xls') || name.endsWith('.csv');
  });
  if (files.length === 0) {
    alert('Vui lòng chọn file .xlsx, .xls hoặc .csv');
    return;
  }
  selectedFiles = [...selectedFiles, ...files];
  renderFileList();
  btnScan.disabled = false;
  btnClear.disabled = false;
  results.classList.add('hidden');
}

function renderFileList() {
  if (selectedFiles.length === 0) {
    fileListEl.classList.add('hidden');
    return;
  }
  fileListEl.classList.remove('hidden');
  fileListEl.innerHTML = selectedFiles
    .map(
      (f) => `
    <div class="file-item">
      <span class="name" title="${escapeHtml(f.name)}">${escapeHtml(f.name)}</span>
      <span class="size">${formatSize(f.size)}</span>
    </div>`
    )
    .join('');
}

btnClear.addEventListener('click', () => {
  selectedFiles = [];
  allViolations = [];
  fileInput.value = '';
  fileListEl.classList.add('hidden');
  results.classList.add('hidden');
  progress.classList.add('hidden');
  btnScan.disabled = true;
  btnClear.disabled = true;
  btnDownload.classList.add('hidden');
});

btnScan.addEventListener('click', async () => {
  if (selectedFiles.length === 0) return;
  if (!checkName.checked && !checkComment.checked) {
    alert('Vui lòng chọn ít nhất một cột để kiểm tra');
    return;
  }

  btnScan.disabled = true;
  progress.classList.remove('hidden');
  results.classList.add('hidden');
  allViolations = [];
  let totalViolations = 0;
  const fileResults = [];

  for (let i = 0; i < selectedFiles.length; i++) {
    const file = selectedFiles[i];
    const pct = Math.round((i / selectedFiles.length) * 100);
    progressFill.style.width = pct + '%';
    progressText.textContent = `Đang xử lý: ${file.name} (${i + 1}/${selectedFiles.length})`;

    try {
      for (const { sheetName, vnFound, violations } of await processFile(file)) {
        const label = vnFound ? `${file.name} / ${sheetName}` : file.name;
        totalViolations += violations.length;
        fileResults.push({ file: label, violations });
        allViolations.push(...violations.map((v) => ({ ...v, file: label })));
      }
    } catch (err) {
      fileResults.push({ file: file.name, error: err.message, violations: [] });
    }
  }

  progressFill.style.width = '100%';
  progressText.textContent = 'Hoàn thành!';
  setTimeout(() => progress.classList.add('hidden'), 800);
  renderResults(fileResults, totalViolations);
  btnScan.disabled = false;
});

async function processFile(file) {
  const buffer = await file.arrayBuffer();
  let workbook;
  if (file.name.toLowerCase().endsWith('.csv')) {
    const text = new TextDecoder('utf-8').decode(buffer);
    workbook = XLSX.read(text, { type: 'string', FS: ',' });
  } else {
    workbook = XLSX.read(buffer, { type: 'array' });
  }

  // Check every sheet whose name starts with VN_; fallback to first sheet
  const vnNames = workbook.SheetNames.filter(isVnSheetName);
  const vnFound = vnNames.length > 0;
  const sheetNames = vnFound ? vnNames : [workbook.SheetNames[0]];

  return sheetNames.map((sheetName) => ({
    sheetName,
    vnFound,
    violations: checkSheet(workbook.Sheets[sheetName])
  }));
}

function findMatches(text, list) {
  const hits = [];
  for (const word of list) {
    if (word && text.includes(word)) hits.push(word);
  }
  hits.sort((a, b) => b.length - a.length);
  return hits;
}

function renderResults(fileResults, totalViolations, opts = {}) {
  results.classList.remove('hidden');

  const okFiles = fileResults.filter((f) => !f.error && f.violations.length === 0).length;
  const ngFiles = fileResults.filter((f) => f.violations.length > 0).length;
  const errFiles = fileResults.filter((f) => f.error).length;

  let html = `<div>Tổng nguồn: <strong>${fileResults.length}</strong></div>`;
  html += `<div>Không vi phạm: <span class="ok">${okFiles}</span></div>`;
  html += `<div>Có vi phạm: <span class="ng">${ngFiles}</span> (${totalViolations} chỗ)</div>`;
  if (errFiles) html += `<div>Lỗi: ${errFiles}</div>`;
  summary.innerHTML = html;

  if (totalViolations === 0 && errFiles === 0) {
    const vnMissing = opts.vnFound === false || fileResults.some((f) => f.vnFound === false);
    if (vnMissing) {
      resultTable.innerHTML =
        '<p style="color:#e67700;text-align:center;padding:12px;line-height:1.5;">'
        + '⚠️ Không tìm thấy tab nào bắt đầu bằng <strong>VN_</strong> trong spreadsheet.<br/>'
        + 'Đã check sheet đang mở thay thế.<br/>'
        + '<span style="font-size:11px;color:#868e96;">Hãy kiểm tra tên tab (bắt đầu bằng VN_) rồi F5 và thử lại.</span>'
        + '</p>';
    } else {
      resultTable.innerHTML =
        '<p style="color:#198754;text-align:center;padding:12px;">✅ Không phát hiện vi phạm nào!</p>';
    }
    btnDownload.classList.add('hidden');
    return;
  }

  let table = `<table>
    <thead>
      <tr>
        <th>Nguồn</th>
        <th>Dòng</th>
        <th>Cột</th>
        <th>Từ khóa match</th>
        <th>Từ thay thế</th>
      </tr>
    </thead>
    <tbody>`;

  for (const fr of fileResults) {
    if (fr.error) {
      table += `<tr>
        <td class="file-name" title="${escapeHtml(fr.file)}">${escapeHtml(fr.file)}</td>
        <td colspan="4" style="color:#dc3545">Lỗi: ${escapeHtml(fr.error)}</td>
      </tr>`;
      continue;
    }
    for (const v of fr.violations) {
      const alt = getReplacements(v.matched);
      table += `<tr>
        <td class="file-name" title="${escapeHtml(fr.file)}">${escapeHtml(fr.file)}</td>
        <td>${v.row}</td>
        <td>${v.column}</td>
        <td class="matched" title="${escapeHtml(v.value)}">${escapeHtml(v.matched)}</td>
        <td class="alt">${escapeHtml(alt || '—')}</td>
      </tr>`;
    }
  }
  table += '</tbody></table>';
  resultTable.innerHTML = table;

  btnDownload.classList.toggle('hidden', allViolations.length === 0);
}

btnDownload.addEventListener('click', () => {
  if (allViolations.length === 0) return;
  const header = ['Nguồn', '行番号', '列', 'マッチした禁止ワード', 'Từ thay thế / 代替ワード'];
  const rows = allViolations.map((v) => {
    const alt = getReplacements(v.matched);
    return [
      v.file,
      v.row,
      v.column,
      `"${(v.matched || '').replace(/"/g, '""')}"`,
      `"${(alt || '').replace(/"/g, '""')}"`
    ];
  });
  const csvContent =
    '\uFEFF' + [header.join(','), ...rows.map((r) => r.join(','))].join('\n');
  const blob = new Blob([csvContent], { type: 'text/csv;charset=utf-8;' });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = `禁止違反レポート_${new Date().toISOString().slice(0, 10)}.csv`;
  a.click();
  URL.revokeObjectURL(url);
});

function formatSize(bytes) {
  if (bytes < 1024) return bytes + ' B';
  if (bytes < 1024 * 1024) return (bytes / 1024).toFixed(1) + ' KB';
  return (bytes / (1024 * 1024)).toFixed(1) + ' MB';
}

function escapeHtml(str) {
  return String(str)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}
