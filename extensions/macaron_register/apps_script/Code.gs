/**
 * Macaron Register – Google Apps Script (Approach 1).
 * Port of data_register.py: active sheet -> filter MEMO -> fill 5 Macaron templates (7 files).
 *
 * Templates: the .xlsx files from driver/macaron_template/, uploaded to a Drive folder named
 * MACARON_TEMPLATE (same folder the Colab script used) or the folder in TEMPLATE_FOLDER_ID.
 *
 * The .xlsx is edited at XML level (unzip -> patch sheet XML -> zip), so formatting, data
 * validation, the カテゴリ sheet etc. stay exactly as in the template.
 */

// ===================== Config =====================
const TEMPLATE_FOLDER_ID = '';                  // optional: Drive folder ID; empty = search by name
const TEMPLATE_FOLDER_NAME = 'MACARON_TEMPLATE';
const XLSX_MIME = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet';

const MAPPING_NEW = {
  '画像番号': '', '商品名': '商品名', '原価(税抜)': '原価(税抜)', 'メーカー名': 'メーカー名',
  '入数': '入数', '入数単位': '入数単位', '出荷予定日数': '出荷予定日数', '出荷数': '出荷数',
  '出荷単位': '出荷単位', '基本コメント': '基本コメント', '品番/型番': '品番/型番',
  'JANコード': 'JANコード', '定価(税込)': '定価(税込)', '第一カテゴリ': '第一カテゴリ',
  '第二カテゴリ': '第二カテゴリ', '第三カテゴリ': '第三カテゴリ', '第四カテゴリ': '第四カテゴリ',
  'サイズ': 'サイズ', '重量': '重量', '容量': '容量', 'カラー': 'カラー', 'ブランド名': 'ブランド名',
  '売価(税込)': '売価(税込)', '発売日': '発売日', '直送区分': '直送区分', '発注番号': '発注番号',
  '検索キー': '検索キー', '直送送料': '直送送料', '仕入送料': '仕入送料',
  '梱包サイズ(縦)': '梱包サイズ(縦)', '梱包サイズ(横)': '梱包サイズ(横)',
  '梱包サイズ(高さ)': '梱包サイズ(高さ)', '仕入先': '仕入先',
};
const MAPPING_PRICE = {
  '商品番号': '', 'JANコード': 'JANコード', '入数': '入数', '出荷数': 1,
  '原価(税抜)': '原価(税抜)', '出荷予定日数': '出荷予定日数', '定価(税込)': '', '仕入先コード': '仕入先',
};
const MAPPING_COMMENT = { '商品番号': '', 'JAN': 'JANコード', '基本コメント': '基本コメント' };
const MAPPING_INFO = {
  '画像番号': '', 'Janコード': 'JANコード', '商品名': '商品名', '品番/型番': '品番/型番',
  'サイズ': 'サイズ', '色': 'カラー', '容量': '容量', '重量': '重量', '付属品': '', '材質': '',
  'ブランド名': 'ブランド名', '原産国': '', '検索キー': '検索キー',
  '梱包サイズ(縦)': '梱包サイズ(縦)', '梱包サイズ(横)': '梱包サイズ(横)',
  '梱包サイズ(高さ)': '梱包サイズ(高さ)', '型番前': '', '画像注釈': '',
};
const MAPPING_IMAGE = { 'product_jan': 'JANコード', 'product_img_num': '画像番号' };
const COMMENT_COLUMN = '基本コメント'; // left/top aligned + wrap, like the Colab script

const JOBS = [
  { label: '商品登録', source: 'new', template: 'register_template_ue.xlsx', suffix: 'register_template', mapping: MAPPING_NEW },
  { label: '価格登録', source: 'price', template: 'update_price_invoice_ue.xlsx', suffix: 'update_price_template', mapping: MAPPING_PRICE },
  { label: '基本コメント (mới)', source: 'new', template: 'update_basic_comment.xlsx', suffix: 'update_new_comment_template', mapping: MAPPING_COMMENT, endMarker: true },
  { label: '基本コメント (giá)', source: 'price', template: 'update_basic_comment.xlsx', suffix: 'update_price_comment_template', mapping: MAPPING_COMMENT, endMarker: true },
  { label: '基本情報更新', source: 'price', template: 'update_product_name.xlsx', suffix: 'update_info_template', mapping: MAPPING_INFO },
  { label: '画像更新 (mới)', source: 'new', template: 'update_image.xlsx', suffix: 'update_image_new_template', mapping: MAPPING_IMAGE },
  { label: '画像更新 (giá)', source: 'price', template: 'update_image.xlsx', suffix: 'update_image_price_template', mapping: MAPPING_IMAGE },
];

// ===================== Menu / sidebar =====================
function onOpen() {
  SpreadsheetApp.getUi()
    .createMenu('Macaron')
    .addItem('Tạo file đăng ký (7 template)…', 'showSidebar')
    .addToUi();
}

function onInstall(e) {
  onOpen(e);
}

function showSidebar() {
  const html = HtmlService.createHtmlOutputFromFile('Sidebar').setTitle('Macaron Register');
  SpreadsheetApp.getUi().showSidebar(html);
}

// ===================== Called from the sidebar =====================
function getSummary() {
  const data = readActiveSheet_();
  return {
    spreadsheetName: data.baseName,
    sheetName: data.sheetName,
    isVn: data.isVn,
    headerRow: data.headerRow,
    totalRows: data.totalRows,
    newCount: data.newRows.length,
    priceCount: data.priceRows.length,
  };
}

function generateTemplates() {
  const started = Date.now();
  const data = readActiveSheet_();
  const folder = getTemplateFolder_();
  const templateCache = {};
  const missingAll = {};

  const files = JOBS.map(function (job) {
    const rows = job.source === 'new' ? data.newRows : data.priceRows;
    const fileName = data.baseName + '_' + job.suffix + '.xlsx';
    const item = { label: job.label, source: job.source, file: fileName, rows: rows.length };
    if (!rows.length) {
      item.status = 'skipped';
      return item;
    }
    try {
      if (!templateCache[job.template]) templateCache[job.template] = getTemplateBlob_(folder, job.template);
      const out = fillXlsxBlob_(templateCache[job.template], data.columns, rows, job.mapping, !!job.endMarker);
      out.missing.forEach(function (m) { missingAll[m] = true; });
      item.status = 'ok';
      item.base64 = Utilities.base64Encode(out.blob.getBytes());
    } catch (e) {
      item.status = 'error';
      item.message = e.message || String(e);
    }
    return item;
  });

  return {
    spreadsheetName: data.baseName,
    headerRow: data.headerRow,
    totalRows: data.totalRows,
    newCount: data.newRows.length,
    priceCount: data.priceRows.length,
    missingColumns: Object.keys(missingAll).sort(),
    seconds: Math.round((Date.now() - started) / 100) / 10,
    files: files,
  };
}

// ===================== Sheet reading / filtering =====================
function readActiveSheet_() {
  const ss = SpreadsheetApp.getActiveSpreadsheet();
  const sheet = pickSheet_(ss);
  // Display values = what gspread get_all_values() returned in the Colab script.
  const values = sheet.getDataRange().getDisplayValues();
  const parsed = parseTable_(values);
  parsed.baseName = baseName_(ss.getName());
  parsed.sheetName = sheet.getName();
  parsed.isVn = VN_PREFIX_RE.test(sheet.getName());
  return parsed;
}

const VN_PREFIX_RE = /^\s*VN_/i;

/** Open sheet if it is VN_*, else the first VN_* sheet, else the open sheet. */
function pickSheet_(ss) {
  const active = ss.getActiveSheet();
  if (VN_PREFIX_RE.test(active.getName())) return active;
  const vn = ss.getSheets().filter(function (s) { return VN_PREFIX_RE.test(s.getName()); });
  return vn[0] || active;
}

/** Header = first row (within 30) that has a MEMO column. */
function parseTable_(values) {
  let headerIdx = -1;
  for (let i = 0; i < Math.min(values.length, 30); i++) {
    if (values[i].some(function (c) { return normHeader_(c) === 'memo'; })) { headerIdx = i; break; }
  }
  if (headerIdx < 0) throw new Error('Không tìm thấy cột MEMO trong 30 dòng đầu của sheet đang mở.');

  const columns = {};
  values[headerIdx].forEach(function (name, idx) {
    const key = normHeader_(name);
    if (key && !(key in columns)) columns[key] = idx;
  });
  const memoIdx = columns.memo;

  const body = values.slice(headerIdx + 1).filter(function (row) {
    return row.some(function (c) { return String(c).trim() !== ''; });
  });
  const newRows = [];
  const priceRows = [];
  body.forEach(function (row) {
    const memo = foldVi_(row[memoIdx]);
    if (/dang\s*k[iy]\s*moi/.test(memo)) newRows.push(row);
    if (/dang\s*k[iy]\s*gia/.test(memo)) priceRows.push(row);
  });
  return { headerRow: headerIdx + 1, columns: columns, newRows: newRows, priceRows: priceRows, totalRows: body.length };
}

/** '原価（税抜） ' == '原価(税抜)', 'Memo' == 'MEMO'. */
function normHeader_(v) {
  return String(v == null ? '' : v).normalize('NFKC').replace(/\s+/g, ' ').trim().toLowerCase();
}

/** 'ĐĂNG KÝ Mới' -> 'dang ky moi'. */
function foldVi_(v) {
  return String(v == null ? '' : v).normalize('NFD').replace(/[̀-ͯ]/g, '')
    .replace(/[đĐ]/g, 'd').replace(/\s+/g, ' ').trim().toLowerCase();
}

function baseName_(name) {
  return String(name).trim().replace(/\.(xlsx|xlsm|xls|csv)$/i, '')
    .replace(/[<>:"\/\\|?*\x00-\x1f]/g, '_').replace(/[. ]+$/, '') || 'spreadsheet';
}

// ===================== Drive templates =====================
function getTemplateFolder_() {
  if (TEMPLATE_FOLDER_ID) return DriveApp.getFolderById(TEMPLATE_FOLDER_ID);
  const it = DriveApp.getFoldersByName(TEMPLATE_FOLDER_NAME);
  if (!it.hasNext()) throw new Error('Không thấy thư mục "' + TEMPLATE_FOLDER_NAME + '" trên Drive.');
  return it.next();
}

function getTemplateBlob_(folder, fileName) {
  const it = folder.getFilesByName(fileName);
  if (!it.hasNext()) throw new Error('Thiếu template "' + fileName + '" trong thư mục ' + folder.getName());
  return it.next().getBlob();
}

// ===================== XLSX (zip) wrapper =====================
function fillXlsxBlob_(templateBlob, columns, rows, mapping, endMarker) {
  const parts = Utilities.unzip(templateBlob.copyBlob().setContentType('application/zip'));
  const byName = {};
  parts.forEach(function (b) { byName[b.getName()] = b; });
  const text = function (name) { return byName[name] ? byName[name].getDataAsString('UTF-8') : null; };

  const result = xlsxFill_({
    workbook: text('xl/workbook.xml'),
    workbookRels: text('xl/_rels/workbook.xml.rels'),
    sharedStrings: text('xl/sharedStrings.xml'),
    styles: text('xl/styles.xml'),
    getPart: text,
  }, columns, rows, mapping, endMarker);

  Object.keys(result.changed).forEach(function (name) {
    byName[name] = Utilities.newBlob('', 'application/xml', name).setDataFromString(result.changed[name], 'UTF-8');
  });
  const outParts = parts.map(function (b) { return byName[b.getName()]; });
  return { blob: Utilities.zip(outParts, 'out.xlsx').setContentType(XLSX_MIME), missing: result.missing };
}

// ===================== XLSX XML engine (no Apps Script APIs below) =====================
/**
 * parts: { workbook, workbookRels, sharedStrings, styles, getPart(name) } – XML strings.
 * Fills the active sheet from row 2. Returns { changed: {partName: xml}, missing: [cols] }.
 */
function xlsxFill_(parts, columns, rows, mapping, endMarker) {
  const sheetPath = xlsxActiveSheetPath_(parts.workbook, parts.workbookRels);
  const sheet = xlsxParseSheet_(parts.getPart(sheetPath));
  const sst = parts.sharedStrings != null ? xlsxSharedStrings_(parts.sharedStrings) : null;
  let styles = parts.styles;

  // Template header (row 1) -> column number
  const templateCols = {};
  const headerRow = sheet.rows[1];
  if (headerRow) {
    Object.keys(headerRow.cells).forEach(function (col) {
      const v = xlsxCellText_(headerRow.cells[col], sst ? sst.list : []);
      const key = normHeader_(v);
      if (key !== '' && !(key in templateCols)) templateCols[key] = Number(col);
    });
  }
  const headerCols = Object.keys(templateCols).map(function (k) { return templateCols[k]; })
    .sort(function (a, b) { return a - b; });

  const planByCol = {};
  const missing = [];
  Object.keys(mapping).forEach(function (target) {
    const col = templateCols[normHeader_(target)];
    if (!col) return;
    const source = mapping[target];
    if (typeof source === 'string' && source !== '') {
      const srcIdx = columns[normHeader_(source)];
      if (srcIdx === undefined) missing.push(source); // Colab wrote the column NAME; we leave blank
      planByCol[col] = { src: srcIdx, isComment: normHeader_(target) === normHeader_(COMMENT_COLUMN) };
    } else {
      planByCol[col] = { constant: source === '' ? null : source };
    }
  });

  // One style per column for all data rows: most common style of that column in the template's
  // data rows, with the workbook default font (fonts[0]) – so no row ends up Arial / 9pt.
  const modelS = xlsxModelStyles_(sheet, headerCols);
  const xfCache = {};
  const styleFor = function (col) {
    const comment = !!(planByCol[col] && planByCol[col].isComment);
    const key = modelS[col] + '|' + comment;
    if (!(key in xfCache)) {
      const r = xlsxDeriveXf_(styles, Number(modelS[col]), comment);
      styles = r.styles;
      xfCache[key] = String(r.index);
    }
    return xfCache[key];
  };

  rows.forEach(function (row, i) {
    const r = 2 + i;
    headerCols.forEach(function (col) {
      const p = planByCol[col];
      if (!p) { xlsxStyleCell_(sheet, r, col, styleFor(col)); return; }
      const value = 'constant' in p ? p.constant : (p.src === undefined ? null : row[p.src]);
      xlsxSetCell_(sheet, sst, r, col, value, styleFor(col));
    });
    xlsxResetHeight_(sheet, r);
  });

  if (endMarker) {
    // = openpyxl ws.max_row + 1 (max row that has any <c>)
    const lastRow = Math.max(xlsxMaxCellRow_(sheet), 1 + rows.length) + 1;
    xlsxSetCell_(sheet, sst, lastRow, 1, -1, headerCols.indexOf(1) >= 0 ? styleFor(1) : null);
    xlsxResetHeight_(sheet, lastRow);
  }

  const changed = {};
  changed[sheetPath] = xlsxSerializeSheet_(sheet);
  if (sst && sst.added) changed['xl/sharedStrings.xml'] = xlsxSerializeSst_(sst);
  if (styles !== parts.styles) changed['xl/styles.xml'] = styles;
  return { changed: changed, missing: missing };
}

/** Drop characters XML/Excel cannot store (same idea as openpyxl ILLEGAL_CHARACTERS_RE). */
function xlsxClean_(s) {
  return String(s).replace(/[\x00-\x08\x0B\x0C\x0E-\x1F￾￿]/g, '');
}

function xlsxEsc_(s) {
  return xlsxClean_(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
}

function xlsxUnesc_(s) {
  return String(s).replace(/&(#x[0-9a-fA-F]+|#\d+|lt|gt|amp|quot|apos);/g, function (_, e) {
    if (e[0] === '#') return String.fromCodePoint(e[1] === 'x' ? parseInt(e.slice(2), 16) : parseInt(e.slice(1), 10));
    return { lt: '<', gt: '>', amp: '&', quot: '"', apos: "'" }[e];
  });
}

function xlsxAttr_(attrs, name) {
  const m = attrs.match(new RegExp('(?:^|\\s)' + name + '="([^"]*)"'));
  return m ? m[1] : null;
}

function xlsxColNum_(letters) {
  let n = 0;
  for (let i = 0; i < letters.length; i++) n = n * 26 + (letters.charCodeAt(i) - 64);
  return n;
}

function xlsxColLetters_(n) {
  let s = '';
  while (n > 0) { const m = (n - 1) % 26; s = String.fromCharCode(65 + m) + s; n = Math.floor((n - 1) / 26); }
  return s;
}

/** Path of the sheet Excel opens first (= openpyxl wb.active). */
function xlsxActiveSheetPath_(workbookXml, relsXml) {
  const view = workbookXml.match(/<workbookView\b[^>]*>/);
  const active = view ? Number(xlsxAttr_(view[0], 'activeTab') || 0) : 0;
  const sheets = workbookXml.match(/<sheet\b[^>]*>/g) || [];
  const sheetTag = sheets[active] || sheets[0];
  const rid = sheetTag.match(/\s(?:\w+:)?id="([^"]+)"/)[1];
  const rels = relsXml.match(/<Relationship\b[^>]*>/g) || [];
  for (let i = 0; i < rels.length; i++) {
    if (xlsxAttr_(rels[i], 'Id') === rid) {
      const target = xlsxAttr_(rels[i], 'Target');
      return target[0] === '/' ? target.slice(1) : 'xl/' + target;
    }
  }
  throw new Error('Không tìm thấy sheet ' + rid + ' trong workbook.xml.rels');
}

function xlsxSharedStrings_(xml) {
  const list = [];
  const re = /<si>([\s\S]*?)<\/si>|<si\/>/g;
  let m;
  while ((m = re.exec(xml))) {
    const inner = (m[1] || '').replace(/<rPh\b[\s\S]*?<\/rPh>/g, ''); // drop furigana runs
    let s = '';
    inner.replace(/<t(?:\s[^>]*)?>([\s\S]*?)<\/t>/g, function (_, t) { s += t; return ''; });
    list.push(xlsxUnesc_(s));
  }
  return { xml: xml, list: list, index: {}, added: [] };
}

function xlsxSharedIndex_(sst, text) {
  if (!(text in sst.index)) {
    sst.index[text] = sst.list.length;
    sst.list.push(text);
    sst.added.push(text);
  }
  return sst.index[text];
}

function xlsxSerializeSst_(sst) {
  const extra = sst.added.map(function (t) {
    return '<si><t xml:space="preserve">' + xlsxEsc_(t) + '</t></si>';
  }).join('');
  // count (total references) is optional, so drop it rather than recount every sheet.
  let selfClosing = false;
  const xml = sst.xml.replace(/<sst\b([^>]*?)\s*(\/?)>/, function (_, attrs, slash) {
    selfClosing = slash === '/';
    return '<sst' + attrs.replace(/\s(count|uniqueCount)="\d+"/g, '') + ' uniqueCount="' + sst.list.length + '">';
  });
  return selfClosing ? xml + extra + '</sst>' : xml.replace(/<\/sst>\s*$/, extra + '</sst>');
}

/** Split a worksheet into head / rows / tail; rows keep raw XML until changed. */
function xlsxParseSheet_(xml) {
  const sd = xml.match(/<sheetData\s*\/>|<sheetData\b[^>]*>([\s\S]*?)<\/sheetData>/);
  if (!sd) throw new Error('Sheet XML không có <sheetData>');
  const sheet = {
    head: xml.slice(0, sd.index),
    tail: xml.slice(sd.index + sd[0].length),
    rows: {},
    colStyles: [],
  };
  (sheet.head.match(/<col\b[^>]*>/g) || []).forEach(function (tag) {
    const st = xlsxAttr_(tag, 'style');
    if (st) sheet.colStyles.push({ min: Number(xlsxAttr_(tag, 'min')), max: Number(xlsxAttr_(tag, 'max')), s: st });
  });
  const rowRe = /<row\b([^>]*?)(?:\/>|>([\s\S]*?)<\/row>)/g;
  let m;
  let lastRow = 0;
  while ((m = rowRe.exec(sd[1] || ''))) {
    const num = Number(xlsxAttr_(m[1], 'r')) || lastRow + 1;
    lastRow = num;
    const cells = {};
    const cellRe = /<c\b([^>]*?)(?:\/>|>([\s\S]*?)<\/c>)/g;
    let c;
    let lastCol = 0;
    while ((c = cellRe.exec(m[2] || ''))) {
      const ref = xlsxAttr_(c[1], 'r');
      const col = ref ? xlsxColNum_(ref.replace(/\d+/g, '')) : lastCol + 1;
      lastCol = col;
      cells[col] = { attrs: c[1], body: c[2] || '', raw: c[0] };
    }
    sheet.rows[num] = { attrs: m[1], cells: cells, dirty: false };
  }
  return sheet;
}

function xlsxCellText_(cell, sharedList) {
  const t = xlsxAttr_(cell.attrs, 't');
  if (t === 'inlineStr') {
    let s = '';
    cell.body.replace(/<t(?:\s[^>]*)?>([\s\S]*?)<\/t>/g, function (_, x) { s += x; return ''; });
    return xlsxUnesc_(s);
  }
  const v = cell.body.match(/<v>([\s\S]*?)<\/v>/);
  if (!v) return '';
  return t === 's' ? (sharedList[Number(v[1])] || '') : xlsxUnesc_(v[1]);
}

/** Style a new cell would get: existing cell -> row style -> column style. */
function xlsxCellStyle_(sheet, r, col) {
  const row = sheet.rows[r];
  if (row && row.cells[col]) return xlsxAttr_(row.cells[col].attrs, 's');
  if (row && xlsxAttr_(row.attrs, 'customFormat') === '1') return xlsxAttr_(row.attrs, 's');
  for (let i = 0; i < sheet.colStyles.length; i++) {
    const c = sheet.colStyles[i];
    if (col >= c.min && col <= c.max) return c.s;
  }
  return null;
}

function xlsxSetCell_(sheet, sst, r, col, value, styleOverride) {
  let row = sheet.rows[r];
  if (!row) row = sheet.rows[r] = { attrs: ' r="' + r + '"', cells: {}, dirty: true };
  row.dirty = true;
  const s = styleOverride != null ? styleOverride : xlsxCellStyle_(sheet, r, col);
  const ref = xlsxColLetters_(col) + r;
  const sAttr = s != null && s !== '' ? ' s="' + s + '"' : '';
  const empty = value == null || value === '';
  if (empty) {
    if (row.cells[col] || sAttr) row.cells[col] = { attrs: ' r="' + ref + '"' + sAttr, body: '', raw: '<c r="' + ref + '"' + sAttr + '/>' };
    return;
  }
  let raw;
  if (typeof value === 'number') {
    raw = '<c r="' + ref + '"' + sAttr + '><v>' + value + '</v></c>';
  } else if (sst) {
    raw = '<c r="' + ref + '"' + sAttr + ' t="s"><v>' + xlsxSharedIndex_(sst, xlsxClean_(value)) + '</v></c>';
  } else {
    raw = '<c r="' + ref + '"' + sAttr + ' t="inlineStr"><is><t xml:space="preserve">' + xlsxEsc_(value) + '</t></is></c>';
  }
  row.cells[col] = { attrs: ' r="' + ref + '"' + sAttr, body: '', raw: raw };
}

function xlsxMaxCellRow_(sheet) {
  let max = 0;
  Object.keys(sheet.rows).forEach(function (r) {
    if (Object.keys(sheet.rows[r].cells).length) max = Math.max(max, Number(r));
  });
  return max;
}

function xlsxSerializeSheet_(sheet) {
  let maxRow = 1;
  let maxCol = 1;
  const nums = Object.keys(sheet.rows).map(Number).sort(function (a, b) { return a - b; });
  const body = nums.map(function (n) {
    const row = sheet.rows[n];
    const cols = Object.keys(row.cells).map(Number).sort(function (a, b) { return a - b; });
    if (cols.length) { maxRow = Math.max(maxRow, n); maxCol = Math.max(maxCol, cols[cols.length - 1]); }
    const attrs = row.dirty ? row.attrs.replace(/\sspans="[^"]*"/, '') : row.attrs;
    const cells = cols.map(function (c) { return row.cells[c].raw; }).join('');
    return cells ? '<row' + attrs + '>' + cells + '</row>' : '<row' + attrs.replace(/\s*\/$/, '') + '/>';
  }).join('');
  let head = sheet.head.replace(/<dimension\b[^>]*ref="([^"]*)"[^>]*\/>/, function (tag, ref) {
    const end = (ref.split(':')[1] || ref).match(/([A-Z]+)(\d+)/);
    const endCol = end ? Math.max(xlsxColNum_(end[1]), maxCol) : maxCol;
    const endRow = end ? Math.max(Number(end[2]), maxRow) : maxRow;
    return tag.replace(ref, 'A1:' + xlsxColLetters_(endCol) + endRow);
  });
  return head + '<sheetData>' + body + '</sheetData>' + sheet.tail;
}

/** Per column: most common cell style (s) in data rows 2..last (first seen wins a tie). */
function xlsxModelStyles_(sheet, cols) {
  const maxRow = xlsxMaxCellRow_(sheet);
  const out = {};
  cols.forEach(function (col) {
    const counts = {};
    const order = [];
    for (let r = 2; r <= maxRow; r++) {
      const row = sheet.rows[r];
      const cell = row && row.cells[col];
      const s = (cell && xlsxAttr_(cell.attrs, 's')) || '0';
      if (!(s in counts)) { counts[s] = 0; order.push(s); }
      counts[s]++;
    }
    let best = order[0] || '0';
    order.forEach(function (s) { if (counts[s] > counts[best]) best = s; });
    out[col] = best;
  });
  return out;
}

/** Set `s` on a cell, keeping its value (creates an empty styled cell if missing). */
function xlsxStyleCell_(sheet, r, col, s) {
  let row = sheet.rows[r];
  if (!row) row = sheet.rows[r] = { attrs: ' r="' + r + '"', cells: {}, dirty: true };
  row.dirty = true;
  const ref = xlsxColLetters_(col) + r;
  const cell = row.cells[col];
  if (!cell) {
    row.cells[col] = { attrs: ' r="' + ref + '" s="' + s + '"', body: '', raw: '<c r="' + ref + '" s="' + s + '"/>' };
    return;
  }
  const attrs = cell.attrs.replace(/\ss="[^"]*"/, '') + ' s="' + s + '"';
  cell.raw = cell.raw.replace(/^<c\b[^>]*?(?=\/?>)/, '<c' + attrs);
  cell.attrs = attrs;
}

/** Auto row height (row 2 of some templates is fixed at 15pt and cuts wrapped comments). */
function xlsxResetHeight_(sheet, r) {
  const row = sheet.rows[r];
  if (!row) return;
  row.attrs = row.attrs.replace(/\s(ht|customHeight)="[^"]*"/g, '');
  row.dirty = true;
}

function xlsxSetAttr_(tag, name, value) {
  const re = new RegExp('(\\s' + name + '=)"[^"]*"');
  return re.test(tag) ? tag.replace(re, '$1"' + value + '"') : tag + ' ' + name + '="' + value + '"';
}

/**
 * Clone cellXfs[base] with the default font (fontId 0) and, for 基本コメント, alignment
 * left/top/wrap. Returns the new styles XML + the new xf index.
 */
function xlsxDeriveXf_(stylesXml, base, commentAlign) {
  const block = stylesXml.match(/<cellXfs\b[^>]*>([\s\S]*?)<\/cellXfs>/);
  if (!block) return { styles: stylesXml, index: base };
  const xfs = block[1].match(/<xf\b[^>]*?(?:\/>|>[\s\S]*?<\/xf>)/g) || [];
  const src = xfs[base] || xfs[0] || '<xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>';
  let open = src.match(/<xf\b[^>]*?(?=\/?>)/)[0];
  open = xlsxSetAttr_(xlsxSetAttr_(open, 'fontId', '0'), 'applyFont', '1');
  let inner = src.endsWith('/>') ? '' : src.replace(/^<xf\b[^>]*>/, '').replace(/<\/xf>$/, '');
  if (commentAlign) {
    open = xlsxSetAttr_(open, 'applyAlignment', '1');
    inner = '<alignment horizontal="left" vertical="top" wrapText="1"/>' +
      inner.replace(/<alignment\b[^>]*?(?:\/>|>[\s\S]*?<\/alignment>)/, '');
  }
  const xf = inner ? open + '>' + inner + '</xf>' : open + '/>';
  const index = xfs.length;
  const newBlock = block[0]
    .replace(/<\/cellXfs>$/, xf + '</cellXfs>')
    .replace(/^<cellXfs\b[^>]*>/, function (tag) {
      return /count="/.test(tag) ? tag.replace(/count="\d+"/, 'count="' + (index + 1) + '"') : tag;
    });
  return { styles: stylesXml.replace(block[0], function () { return newBlock; }), index: index };
}
