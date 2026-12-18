/**
 * DATA DAITO - Mail Threads (Google web app version)
 * Same idea as tabs/mail_threads.py, running inside Google: a Google Sheet in your Drive is the database, this
 * script reads YOUR Gmail every few minutes (only the threads of the watched addresses: sc@, shiire@, ...) and the
 * team opens a web page that looks like the desktop tool.
 *
 * Files of this Apps Script project (paste each into a file with the same name):
 *   Code.gs     - this file: database (Sheet tabs), Gmail sync, access control, the functions the page calls
 *   Index.html  - the page (list + detail)        Style.html - its look (light / dark)
 *   App.html    - what the page does + its texts in 日本語 / English / Tiếng Việt
 *   Denied.html - the page for people who are not allowed in (also 3 languages)
 *
 * Who installs it: THE MAIL ACCOUNT - the one account allowed to read sc@ / shiire@ ... mail. The script runs as
 * that account (Gmail + timer + web app), so it must be the one that pastes the code, runs setup and deploys.
 *
 * Security:
 *  - Only threads that match the watch list (Settings tab) are ever read / shown. A thread that is not in the
 *    Threads tab can never be opened through the page.
 *  - Mailboxes per person: a member sees ONLY the conversations of the labels ("Hộp thư" tab: SC, CS, Shiire...)
 *    ticked for them in the members screen (Users tab, last column). Nothing ticked = nothing. A new label is seen
 *    by admins only until it is ticked for someone. Checked on the server on every call (list, live updates,
 *    search, detail, mail, files, status changes) - the page never receives a conversation it may not show.
 *  - Mail CONTENT (body, files) is only for people with "Xem nội dung mail" = TRUE in the Users tab (the mail
 *    account always). Everyone else sees the tracking table only (what exactly: Settings -> limitedView).
 *    Every time someone opens mail content it is written to the "Truy cập" tab.
 *  - Only Google accounts of ALLOWED_DOMAINS (@monotos.biz) that are active in the Users tab get in; everything
 *    else gets a refusal page, and the attempt is written to the "Bảo mật" tab. Checked again on EVERY call.
 *  - Per-person rate limits (general calls, mail content views, bulk changes, sync) stop mass downloading.
 *  - Inputs are checked (thread ids, statuses, note length); text written to the Sheet can never become a formula;
 *    the page escapes everything it shows and cannot be embedded in another site.
 *  - NEVER share this spreadsheet / script as Editor: an editor can change the code that runs as the mail account.
 *    People use the web page; they never need the spreadsheet.
 *
 * The Events / Users tabs use exactly the format of the desktop tool's "Google Sheet" sharing mode, so the
 * desktop tool and the web page can share statuses and notes (Phase 5).
 *
 * UPDATING THE CODE WITHOUT LOSING STATUSES / NOTES (read before every update):
 *  - Statuses and notes live ONLY in the "Events" tab of this spreadsheet (one row per change, never edited or
 *    deleted by the code). New code reads the same rows, so nothing is reset as long as you:
 *      1. paste the new files into THIS Apps Script project (Extensions -> Apps Script of THIS spreadsheet) - never a
 *         new project / a copy of the spreadsheet;
 *      2. Deploy -> Manage deployments -> ✎ Edit -> Version: "New version" -> Deploy (same link for everybody);
 *      3. never delete / rename / reorder the tabs or their columns (Events, Threads, Users, Hộp thư ...).
 *  - Menu Mail Threads -> "Sao lưu dữ liệu" makes a full copy of the spreadsheet first (recommended).
 *  - Rules for whoever changes this code: only ADD columns at the end of a tab, never rename a status key
 *    (add the old one to LEGACY_STATUS instead), and put APP_VERSION / a new name in a cache key whose value
 *    changes shape.
 */

const APP_VERSION = '3.4';
const TAB = {SETTINGS: 'Settings', USERS: 'Users', THREADS: 'Threads', EVENTS: 'Events', CURRENT: 'Hiện trạng', LOG: 'Log',
             ACCESS: 'Truy cập', SECURITY: 'Bảo mật', ADMIN: 'Quản trị', BOXES: 'Hộp thư'};

// Only Google accounts of these domains may open the page (exact match, checked on every call). The mail account
// that runs the script is always allowed. To add a domain: add it here and deploy a new version.
const ALLOWED_DOMAINS = ['monotos.biz'];

// order tracking (labels below are only for the Sheet; the page translates them)
const STATUS = {new: '● Mới', wait: '◷ Chờ phản hồi', done: '✔ Đã xong'};
const LEGACY_STATUS = {doing: 'new'};   // "Đang xử lý" was removed: old changes with it count as "Mới"
const MAX_NOTE = 5000;

/** Exact status names only ("__proto__", "toString"... are not statuses even though every object has them). */
function isStatus_(s) {
  return typeof s === 'string' && Object.prototype.hasOwnProperty.call(STATUS, s);
}

/** Status of a saved change: old "doing" -> "new"; anything unknown -> null. */
function storedStatus_(s) {
  s = String(s);
  if (Object.prototype.hasOwnProperty.call(LEGACY_STATUS, s)) return LEGACY_STATUS[s];
  return isStatus_(s) ? s : null;
}
const MAX_BULK = 300;
const MAX_POLL_EVENTS = 300;   // more new changes than this at once: the page simply reloads the list
const MAX_FILE_BYTES = 20 * 1024 * 1024;   // largest attachment the page downloads (bigger: ask the mail account)
const INLINE_IMAGES_MAX = 11000000;        // base64 characters of inline pictures per mail (~8 MB)
// files that run code when opened: the page never sends them
const BLOCKED_EXT = ['exe', 'com', 'bat', 'cmd', 'scr', 'pif', 'msi', 'msp', 'mst', 'js', 'jse', 'vbs', 'vbe', 'wsf', 'wsh',
  'ps1', 'psm1', 'psd1', 'hta', 'cpl', 'lnk', 'reg', 'jar', 'dll', 'sys', 'application', 'gadget', 'msc', 'scf', 'url',
  'iso', 'img', 'vhd', 'vhdx', 'appx', 'appxbundle', 'msix', 'chm', 'xll', 'inf', 'library-ms', 'settingcontent-ms',
  'appref-ms', 'py', 'pyw', 'sh', 'command', 'apk', 'xlam', 'ppam'];   // .xlsm / .docm stay allowed: Office opens
  // downloaded files in Protected View (macros off), and order forms are often .xlsm

// Events / Hiện trạng / Users: identical to the desktop tool's APPS_SCRIPT (do not reorder)
const EVENT_HEAD = ['id', 'Thời gian (server)', 'Email', 'Trạng thái', 'Ghi chú', 'Tiêu đề', 'thread_key', 'ids',
                    'status_at', 'client_at', 'PC'];
const CURRENT_HEAD = ['Cập nhật', 'Trạng thái', 'Tiêu đề', 'Ghi chú', 'Người sửa', 'thread_key', 'ids', 'at'];
const USER_HEAD = ['Email', 'Khóa cá nhân (tool máy tính)', 'Đang dùng (TRUE/FALSE)', 'Vai trò (admin / member)', 'Tên hiển thị',
                   'Xem nội dung mail (TRUE/FALSE)', 'Đổi trạng thái / ghi chú (TRUE/FALSE)',
                   'Hộp thư được xem (nhãn, cách nhau bởi dấu phẩy; admin xem tất cả)'];   // 3.4: at the END
const CACHE_CHUNK = 30000;   // characters per CacheService value (a value may be 100 KB; Japanese = 3 bytes a character)

// Threads: one row per Gmail conversation (written by the sync, read by the page)
const THREAD_COLS = [
  ['threadId', 'threadId'], ['subject', 'Tiêu đề'], ['firstAt', 'Mail đầu'], ['lastAt', 'Mail cuối'],
  ['count', 'Số mail'], ['lastFrom', 'Người gửi (mail cuối)'], ['lastTo', 'Người nhận (mail cuối)'],
  ['lastCc', 'Cc (mail cuối)'], ['oursLast', 'Mail cuối là bên mình'], ['att', 'Tệp'], ['third', 'Bên thứ 3'],
  ['newPeople', 'Người mới tham gia'], ['root', 'Message-ID đầu'], ['ids', 'ids'], ['meta', 'meta'],
  ['syncedAt', 'Đồng bộ lúc'],
  ['hits', 'Địa chỉ theo dõi trong hội thoại'],   // added in 3.3 - new columns only ever go at the END
];
const THREAD_KEYS = THREAD_COLS.map(c => c[0]);

const SETTINGS_DEFAULT = [
  ['watch', 'sc@daitotools.com\nshiire@daitotools.com\nreturn@daitotools.com','Địa chỉ theo dõi: mỗi dòng 1 địa chỉ hoặc @tênmiền. Lấy TOÀN BỘ hội thoại có địa chỉ này ở From / To / Cc / Delivered-To.'],
  ['ourDomains', '', 'Tên miền bên mình (vd daitotools.com): người thuộc tên miền này không bị tính là "bên thứ 3". Để trống = giống tool máy tính.'],
  ['lookbackDays', 90, 'Lần đồng bộ đầu tiên / đồng bộ lại: lấy mail trong bao nhiêu ngày gần nhất.'],
  ['syncMinutes', 10, 'Tự đồng bộ mỗi x phút (1, 5, 10, 15 hoặc 30). Đổi xong: menu Mail Threads → Cài đặt lại.'],
  ['maxThreads', 5000, 'Giữ tối đa bao nhiêu hội thoại (mới nhất) trong tab Threads.'],
  ['limitedView', 'subject', 'Người KHÔNG có quyền xem nội dung thấy gì trong bảng: subject = tiêu đề + người gửi / nhận + cây trả lời (không mở được nội dung mail, tệp); status = chỉ trạng thái, ghi chú, thời gian và tên miền đối tác.'],
];

const EMAIL_RE = /[\w.!#$%&'*+\/=?^`{|}~-]+@[\w-]+(?:\.[\w-]+)+/g;
const FREE_MAIL = ['gmail.com', 'googlemail.com', 'outlook.com', 'hotmail.com', 'live.com', 'yahoo.com', 'yahoo.co.jp',
                   'icloud.com', 'me.com'];
const SYNC_BUDGET_MS = 4.5 * 60 * 1000;   // Apps Script stops a run after 6 minutes
const PAGE = 100;                          // threads per Gmail search page
const BATCH = 20;                          // threads whose messages are fetched in one Gmail call
const MAX_META_CHARS = 45000;              // a Sheet cell holds 50,000 characters
const MAX_IDS = 300;
const SEARCH_MAX_CHARS = 200;              // search box: longest query sent to Gmail
const SEARCH_MAX_HITS = 300;               // search box: most conversations found in the mail content

// "Hộp thư" tab: one watched address per row with its label (the page shows one filter per label)
const BOX_HEAD = ['Nhãn', 'Địa chỉ (email hoặc @tênmiền)'];
const MAX_BOXES = 40;
const SEED_LABELS = {sc: 'SC', return: 'CS', shiire: 'Shiire'};   // first run: labels for the old watch list


// ================================================================ menu / setup
function onOpen() {
  SpreadsheetApp.getUi().createMenu('Mail Threads')
    .addItem('Cài đặt (tạo tab, quyền, tự đồng bộ)', 'setup')
    .addItem('Đồng bộ ngay', 'syncNow')
    .addItem('Đồng bộ lại từ đầu (theo lookbackDays)', 'resyncAll')
    .addItem('Tạo khóa cho tool máy tính', 'makeKeys')
    .addSeparator()
    .addItem('Sao lưu dữ liệu (tạo bản sao Sheet)', 'backupNow')
    .addToUi();
}

/** Run once (and again after changing syncMinutes): creates the tabs, asks for permissions, installs the timer. */
function setup() {
  const ss = SpreadsheetApp.getActive();
  const settings = tab_(ss, TAB.SETTINGS, ['Khóa', 'Giá trị', 'Giải thích']);
  const have = settings.getLastRow() > 1 ? settings.getRange(2, 1, settings.getLastRow() - 1, 1).getValues().map(r => r[0]) : [];
  const missing = SETTINGS_DEFAULT.filter(d => have.indexOf(d[0]) < 0);
  if (missing.length) settings.getRange(settings.getLastRow() + 1, 1, missing.length, 3).setValues(missing);
  const users = tab_(ss, TAB.USERS, USER_HEAD);
  users.getRange(1, 1, 1, USER_HEAD.length).setValues([USER_HEAD]);  // older installs: adds the new columns
  if (users.getLastRow() < 2) {
    users.getRange(2, 1, 1, USER_HEAD.length).setValues([[owner_(), '', true, 'admin', '', true, true, '']]);
  }
  tab_(ss, TAB.ADMIN, ['Thời gian', 'Quản trị viên', 'Tài khoản', 'Thay đổi']);
  tab_(ss, TAB.ACCESS, ['Thời gian', 'Người xem', 'threadId', 'Tiêu đề', 'Tệp']);
  threadsSheet_(ss);
  boxes_();                                   // the first time: makes the "Hộp thư" tab from the old watch list
  tab_(ss, TAB.EVENTS, EVENT_HEAD);
  tab_(ss, TAB.CURRENT, CURRENT_HEAD);
  tab_(ss, TAB.LOG, ['Thời gian', 'Việc', 'Hội thoại thay đổi', 'Tổng hội thoại', 'Giây', 'Ghi chú']);
  const minutes = installTimer_(settings_().syncMinutes);
  GmailApp.getAliases();  // makes Google ask for Gmail permission now, not at the first timer run
  log_('setup', '', '', 0, 'Tự đồng bộ mỗi ' + minutes + ' phút');
  return minutes;
}

/** A full copy of the spreadsheet (all tabs: statuses, notes, threads, people) - do this before updating the code. */
function backupNow() {
  const ss = SpreadsheetApp.getActive();
  const name = ss.getName() + ' - sao lưu ' + Utilities.formatDate(new Date(), Session.getScriptTimeZone(), 'yyyy-MM-dd HH:mm');
  const copy = ss.copy(name);
  log_('sao lưu', '', '', 0, copy.getUrl());
  try { SpreadsheetApp.getUi().alert('Đã tạo bản sao:\n' + name + '\n' + copy.getUrl()); } catch (e) { /* run from the editor */ }
  return copy.getUrl();
}

function installTimer_(minutes) {
  const allowed = [1, 5, 10, 15, 30];
  minutes = allowed.indexOf(Number(minutes)) >= 0 ? Number(minutes) : 10;
  ScriptApp.getProjectTriggers().filter(t => t.getHandlerFunction() === 'syncNow').forEach(t => ScriptApp.deleteTrigger(t));
  ScriptApp.newTrigger('syncNow').timeBased().everyMinutes(minutes).create();
  return minutes;
}

/** Personal keys for people who use the desktop tool (column B of Users). */
function makeKeys() {
  const sh = SpreadsheetApp.getActive().getSheetByName(TAB.USERS);
  const rows = sh.getDataRange().getValues();
  for (let r = 1; r < rows.length; r++) {
    if (!String(rows[r][0]).trim()) continue;
    if (!rows[r][1]) sh.getRange(r + 1, 2).setValue((Utilities.getUuid() + Utilities.getUuid()).replace(/-/g, ''));
    if (rows[r][2] === '') sh.getRange(r + 1, 3).setValue(true);
  }
}

function tab_(ss, name, head) {
  let sh = ss.getSheetByName(name);
  if (!sh) {
    sh = ss.insertSheet(name);
    sh.getRange(1, 1, 1, head.length).setValues([head]);
    sh.setFrozenRows(1);
  }
  return sh;
}


// ================================================================ settings / people
/** Settings tab as {key: value} (kept in the script cache for 60 s: a change there is used within a minute). */
function rawSettings_() {
  const cache = CacheService.getScriptCache();
  let raw = null;
  try { raw = JSON.parse(cache.get('settings:v1') || 'null'); } catch (e) { raw = null; }
  if (!raw) {
    raw = {};
    const sh = SpreadsheetApp.getActive().getSheetByName(TAB.SETTINGS);
    if (sh && sh.getLastRow() > 1) {
      sh.getRange(2, 1, sh.getLastRow() - 1, 2).getValues().forEach(r => { if (String(r[0]).trim()) raw[String(r[0]).trim()] = r[1]; });
    }
    try { cache.put('settings:v1', JSON.stringify(raw), 60); } catch (e) { /* not cached */ }
  }
  SETTINGS_DEFAULT.forEach(d => { if (!(d[0] in raw)) raw[d[0]] = d[1]; });
  return raw;
}

/** Settings + the "Hộp thư" tab: watch = Settings -> watch together with every labelled address. */
function settings_() {
  const raw = rawSettings_();
  const num = (v, d, lo, hi) => { const n = Number(v); return isFinite(n) && n >= lo && n <= hi ? Math.round(n) : d; };
  return {
    watch: unique_(parseWatch_(raw.watch).map(normAddr_).concat(boxes_().map(b => b.addr))),
    ourDomains: parseWatch_(raw.ourDomains).map(d => d.replace(/^@/, '')).filter(d => d.indexOf('@') < 0),
    lookbackDays: num(raw.lookbackDays, 90, 1, 3650),
    syncMinutes: num(raw.syncMinutes, 10, 1, 30),
    maxThreads: num(raw.maxThreads, 5000, 100, 20000),
    limitedView: String(raw.limitedView).trim().toLowerCase() === 'status' ? 'status' : 'subject',
  };
}

/** 'sc@daitotools.com, shiire@...\n@vendor.co.jp' -> clean list of addresses and @domains (lower case, in order). */
function parseWatch_(text) {
  const out = [];
  String(text || '').toLowerCase().split(/[\s,;]+/).forEach(item => {
    item = item.trim().replace(/^<|>$/g, '');
    const ok = /^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(item) || /^@[^@\s]+\.[^@\s]+$/.test(item) || /^[^@\s]+\.[^@\s]+$/.test(item);
    if (ok && out.indexOf(item) < 0) out.push(item);
  });
  return out;
}

/** One watch entry: 'sc@x.com' or '@x.com' (a bare 'x.com' becomes '@x.com'); '' when it is not exactly one entry. */
function normAddr_(v) {
  const list = parseWatch_(v);
  if (list.length !== 1) return '';
  return list[0].indexOf('@') < 0 ? '@' + list[0] : list[0];
}

function unique_(list) {
  return list.filter((v, i) => v && list.indexOf(v) === i);
}

function cleanLabel_(v) {
  return String(v == null ? '' : v).replace(/[\u0000-\u001F\u007F<>]/g, '').replace(/\s+/g, ' ').trim().slice(0, 30);
}

/**
 * "Hộp thư" tab -> [{label, addr}] (kept in the script cache for 60 s; the settings screen clears it at once).
 * The first time (no tab yet) it is made from the old Settings -> watch list, so an update needs no setup.
 */
function boxes_() {
  const cache = CacheService.getScriptCache();
  const hit = cache.get('boxes:v1');
  if (hit) {
    try { return JSON.parse(hit); } catch (e) { /* read again */ }
  }
  const ss = SpreadsheetApp.getActive();
  const sh = ss.getSheetByName(TAB.BOXES) || seedBoxes_(ss);
  const seen = Object.create(null);
  const list = !sh || sh.getLastRow() < 2 ? [] : sh.getRange(2, 1, sh.getLastRow() - 1, 2).getValues()
    .map(r => ({label: cleanLabel_(r[0]), addr: normAddr_(r[1])}))
    .filter(b => b.label && b.addr && !seen[b.addr] && (seen[b.addr] = true))
    .slice(0, MAX_BOXES);
  try { cache.put('boxes:v1', JSON.stringify(list), 60); } catch (e) { /* read every time */ }
  return list;
}

function boxesChanged_() {
  CacheService.getScriptCache().remove('boxes:v1');
  PropertiesService.getScriptProperties().setProperty('lastSave', String(Date.now()));  // every open page reloads
}

/** Creates the "Hộp thư" tab from Settings -> watch (sc@ -> SC, return@ -> CS, shiire@ -> Shiire). Settings stays. */
function seedBoxes_(ss) {
  const lock = LockService.getDocumentLock();
  if (!lock.tryLock(20000)) return null;
  try {
    let sh = ss.getSheetByName(TAB.BOXES);
    if (sh) return sh;
    sh = tab_(ss, TAB.BOXES, BOX_HEAD);
    const rows = parseWatch_(rawSettings_().watch).map(normAddr_).filter(Boolean).map(a => {
      const local = a.charAt(0) === '@' ? a.slice(1) : a.split('@')[0];
      return [safe_(SEED_LABELS[local] || cleanLabel_(local.charAt(0).toUpperCase() + local.slice(1))), safe_(a)];
    });
    if (rows.length) sh.getRange(2, 1, rows.length, 2).setValues(rows);
    return sh;
  } finally {
    lock.releaseLock();
  }
}

let OWNER_ = null;
function owner_() {
  if (OWNER_ === null) OWNER_ = String(Session.getEffectiveUser().getEmail() || '').toLowerCase();
  return OWNER_;
}

/**
 * Users tab -> [{email, key, active, role, name, content, edit}]. Kept in the script cache for 60 s (every call
 * checks the person); the members screen clears it at once after a change.
 */
function users_() {
  const cache = CacheService.getScriptCache();
  const hit = cache.get('users:v3');
  if (hit) {
    try { return JSON.parse(hit); } catch (e) { /* read again */ }
  }
  const sh = SpreadsheetApp.getActive().getSheetByName(TAB.USERS);
  const yes = v => v === true || String(v).trim().toUpperCase() === 'TRUE';
  const width = sh ? Math.min(USER_HEAD.length, sh.getMaxColumns()) : 0;
  const list = !sh || sh.getLastRow() < 2 ? [] : sh.getRange(2, 1, sh.getLastRow() - 1, width).getValues()
    .filter(r => String(r[0]).trim())
    .map(r => ({email: String(r[0]).trim().toLowerCase(), key: String(r[1] || ''),
                active: String(r[2]).toUpperCase() !== 'FALSE', role: String(r[3]).trim().toLowerCase() === 'admin' ? 'admin' : 'member',
                name: String(r[4] || '').trim(),
                content: yes(r[5]),                                                        // only an explicit TRUE
                edit: String(r[6]).trim() === '' ? true : yes(r[6]),                     // empty = may change status
                boxes: grantList_(r[7])}));                                                // empty = no mailbox
  try { cache.put('users:v3', JSON.stringify(list), 60); } catch (e) { /* too big: read every time */ }
  return list;
}

function usersChanged_() {
  CacheService.getScriptCache().remove('users:v3');
}

/** 'SC, CS' -> ['SC', 'CS'] (labels a member may see; duplicates ignored whatever the case). */
function grantList_(v) {
  const list = String(v == null ? '' : v).split(/[,;\n]+/).map(cleanLabel_).filter(Boolean);
  return list.filter((l, i) => list.findIndex(x => x.toLowerCase() === l.toLowerCase()) === i);
}

/** Users tab wide enough for the 3.4 column, with its header (older installs). */
function usersSheet_(ss) {
  const sh = ss.getSheetByName(TAB.USERS) || tab_(ss, TAB.USERS, USER_HEAD);
  if (sh.getMaxColumns() < USER_HEAD.length) sh.insertColumnsAfter(sh.getMaxColumns(), USER_HEAD.length - sh.getMaxColumns());
  const head = sh.getRange(1, USER_HEAD.length);
  if (!String(head.getValue()).trim()) head.setValue(USER_HEAD[USER_HEAD.length - 1]);
  return sh;
}

/**
 * The person using the page. Throws when they are not allowed (only active people in Users, plus the owner).
 * content = may open mail bodies / files; edit = may change status / notes (the owner = the mail account: all).
 */
function me_() {
  const email = String(Session.getActiveUser().getEmail() || '').trim().toLowerCase();
  if (!email) {
    security_('', 'không rõ tài khoản');
    throw err_('E_NO_ACCOUNT');
  }
  const owner = owner_();
  if (email === owner) {
    const o = users_().filter(x => x.email === email)[0];
    return {email: email, admin: true, content: true, edit: true, owner: true, name: o && o.name || '', boxes: []};
  }
  if (!domainAllowed_(email)) {
    security_(email, 'sai tên miền');
    throw err_('E_DOMAIN', email);
  }
  const u = users_().filter(x => x.email === email)[0];
  if (!u || !u.active) {
    security_(email, u ? 'đã bị tắt' : 'không có trong Users');
    throw err_('E_NOT_ALLOWED', email);
  }
  const me = {email: email, admin: u.role === 'admin', content: u.content, edit: u.edit, owner: false, name: u.name,
              boxes: u.boxes || []};
  rate_(me, 'api', 240, 60);
  return me;
}

function needEdit_(me) {
  if (!me.edit) {
    security_(me.email, 'đổi trạng thái khi không có quyền');
    throw err_('E_NO_EDIT');
  }
}

/** Mail content (bodies, files): only "Xem nội dung mail" = TRUE, and at most `max` calls of `kind` per 10 minutes. */
function needContent_(me, kind, max) {
  if (!me.content) {
    security_(me.email, 'xem nội dung khi không có quyền');
    throw err_('E_NO_CONTENT');
  }
  rate_(me, kind || 'content', max || 60, 600);
}

function domainOf_(addr) {
  const d = String(addr || '').split('@')[1];
  return d ? '@' + d : '';
}


// ================================================================ addresses
function addrs_(text) {
  return (String(text || '').match(EMAIL_RE) || []).map(a => a.toLowerCase());
}

function matcher_(entries) {
  const exact = Object.create(null), domains = [];
  entries.forEach(e => {
    e = String(e || '').toLowerCase();
    if (!e) return;
    if (e.charAt(0) === '@') domains.push(e);
    else if (e.indexOf('@') < 0) domains.push('@' + e);
    else exact[e] = true;
  });
  return a => {
    a = String(a || '').toLowerCase();
    return !!a && (exact[a] === true || domains.some(d => a.slice(-d.length) === d));
  };
}

/** Our side: the owner, the watched addresses, the owner's company domain (not gmail.com) and ourDomains. */
function oursMatcher_(cfg) {
  const own = owner_();
  const domain = own.split('@')[1] || '';
  const entries = [own].concat(cfg.watch, cfg.ourDomains.map(d => '@' + d));
  if (domain && FREE_MAIL.indexOf(domain) < 0) entries.push('@' + domain);
  return matcher_(entries);
}

/** Gmail search for every thread with a watched address in From / To / Cc / Bcc / Delivered-To. */
function watchQuery_(watch) {
  const parts = [];
  watch.forEach(w => {
    const v = w.charAt(0) === '@' ? w.slice(1) : w;
    ['from', 'to', 'cc', 'bcc', 'deliveredto'].forEach(f => parts.push(f + ':' + v));
  });
  return '{' + parts.join(' ') + '} -in:drafts -in:chats';
}


// ================================================================ Gmail sync
function syncNow() { return sync_(false); }

function resyncAll() { return sync_(true); }

/**
 * Reads changed threads from Gmail into the Threads tab. Long runs stop after ~4.5 minutes and continue at the
 * next run (the place is kept in script properties), so a first sync of a big mailbox is never lost.
 */
function sync_(full) {
  const lock = LockService.getScriptLock();
  if (!lock.tryLock(2000)) return {busy: true};
  const t0 = Date.now();
  const props = PropertiesService.getScriptProperties();
  try {
    const cfg = settings_();
    if (!cfg.watch.length) throw new Error('Tab Settings: chưa có địa chỉ theo dõi (watch).');
    let job = null;
    try { job = JSON.parse(props.getProperty('syncJob') || 'null'); } catch (e) { job = null; }
    const watchKey = cfg.watch.join(' ');
    if (full || !job || job.watch !== watchKey) {
      const last = full ? 0 : Number(props.getProperty('lastSync') || 0);
      const lookback = t0 - cfg.lookbackDays * 864e5;
      // a longer lookback / a new watch list -> go back the whole lookback again
      const since = !last || props.getProperty('lastWatch') !== watchKey || Number(props.getProperty('lastLookback') || 0) > lookback
        ? lookback : last - 3 * 3600e3;  // 3 hours overlap: mail that arrived during the last run
      job = {since: since, start: 0, began: t0, watch: watchKey, lookback: lookback};
    }
    const query = watchQuery_(cfg.watch) + ' after:' + Math.floor(job.since / 1000);
    const ss = SpreadsheetApp.getActive();
    const store = loadThreads_(ss);
    const ours = oursMatcher_(cfg), watched = matcher_(cfg.watch);
    let changed = 0, done = false;
    let timeUp = false;
    while (!timeUp) {
      const page = GmailApp.search(query, job.start, PAGE);
      // a few threads at a time: their messages come from Gmail in ONE call (much faster than thread by thread)
      for (let i = 0; i < page.length; i += BATCH) {
        if (Date.now() - t0 >= SYNC_BUDGET_MS) { timeUp = true; break; }
        const part = page.slice(i, i + BATCH);
        const todo = part.filter(th => {
          const old = store.map[th.getId()];
          return !(old && old.lastAt >= th.getLastMessageDate().getTime() && old.count === th.getMessageCount());
        });
        const lists = todo.length ? GmailApp.getMessagesForThreads(todo) : [];
        todo.forEach((th, k) => {
          const id = th.getId(), old = store.map[id];
          const row = buildThread_(th, old, ours, watched, lists[k]);
          if (row) {
            if (!old) store.order.push(id);
            store.map[id] = row;
            changed++;
          }
        });
        job.start += part.length;
      }
      if (timeUp) break;
      if (page.length < PAGE) { done = true; break; }
      if (Date.now() - t0 >= SYNC_BUDGET_MS) break;
    }
    // the watched addresses of every conversation (for the label filters): from the saved headers, so older rows
    // get them too and a changed "Hộp thư" list is followed without reading Gmail again
    let relabeled = 0;
    store.order.forEach(id => {
      const t = store.map[id], h = hitsOf_(t, watched);
      if (JSON.stringify(h) !== JSON.stringify(t.hits || [])) { t.hits = h; relabeled++; }
    });
    saveThreads_(ss, store, cfg.maxThreads);
    if (changed || relabeled) props.setProperty('lastSave', String(Date.now()));  // the page reloads its table
    if (done) {
      props.setProperty('lastSync', String(job.began));
      props.setProperty('lastWatch', job.watch);
      props.setProperty('lastLookback', String(Math.min(job.lookback, Number(props.getProperty('lastLookback') || job.lookback))));
      props.deleteProperty('syncJob');
    } else {
      props.setProperty('syncJob', JSON.stringify(job));
    }
    const result = {changed: changed, total: store.order.length, done: done, seconds: Math.round((Date.now() - t0) / 1000)};
    log_(full ? 'đồng bộ lại' : 'đồng bộ', changed, store.order.length, result.seconds, done ? '' : 'chưa xong - lần sau làm tiếp');
    return result;
  } catch (err) {
    log_('LỖI đồng bộ', '', '', Math.round((Date.now() - t0) / 1000), String(err && err.message || err));
    throw err;
  } finally {
    lock.releaseLock();
  }
}

/** Addresses of a conversation that match the watch list (the whole thread when its headers are saved). */
function hitsOf_(t, watched) {
  const out = [];
  const add = a => { if (a && watched(a) && out.indexOf(a) < 0) out.push(a); };
  if (t.meta) {
    t.meta.forEach(x => [x.from].concat(x.to || [], x.cc || [], x.dt || []).forEach(add));
  } else {   // very long thread without saved headers: keep what was found before + the last mail
    (t.hits || []).forEach(add);
    addrs_([t.lastFrom, t.lastTo, t.lastCc].join(' ')).forEach(add);
  }
  return out.slice(0, 50);
}

function cleanId_(v) {
  return String(v || '').trim().replace(/^<|>$/g, '');
}

/** One message -> small summary kept in the thread's meta (so a later sync only reads the NEW messages). */
function readMessage_(m) {
  const refs = String(m.getHeader('References') || '').match(/<[^>]+>/g) || [];
  return {
    g: m.getId(),
    mid: cleanId_(m.getHeader('Message-ID')) || m.getId(),
    irt: cleanId_(m.getHeader('In-Reply-To')),
    refs: refs.map(cleanId_).slice(-20),
    from: addrs_(m.getFrom())[0] || '',
    fromName: String(m.getFrom() || '').replace(/<[^>]*>/, '').replace(/"/g, '').trim().slice(0, 80),
    to: addrs_(m.getTo()),
    cc: addrs_(m.getCc()),
    dt: addrs_(m.getHeader('Delivered-To') + ' ' + m.getHeader('X-Original-To')),
    at: m.getDate().getTime(),
    files: m.getAttachments({includeInlineImages: false}).map(a => [String(a.getName() || '').slice(0, 200), a.getSize()]),
    sub: String(m.getSubject() || '').slice(0, 300),
  };
}

/** Gmail thread -> Threads row (object). Third party = someone not in the first mail joins later (like analyze()). */
function buildThread_(th, old, ours, watched, messages) {
  const oldMeta = Object.create(null);
  if (old && old.meta) old.meta.forEach(x => { oldMeta[x.g] = x; });
  const msgs = (messages || th.getMessages()).filter(m => !m.isDraft() && !m.isInTrash());
  if (!msgs.length) return null;
  const meta = msgs.map(m => oldMeta[m.getId()] || readMessage_(m)).sort((a, b) => a.at - b.at);
  meta.forEach(x => { if (x.att === undefined) x.att = (x.files || []).length; });
  const people = x => [x.from].concat(x.to, x.cc).filter(Boolean);
  // only threads with a watched address somewhere (Gmail search can be broader, e.g. a name in the text)
  if (!meta.some(x => people(x).concat(x.dt).some(watched))) return null;
  const known = Object.create(null);
  people(meta[0]).forEach(p => { known[p] = true; });
  known[owner_()] = true;
  const newPeople = [];
  meta.forEach(x => { delete x.third; });  // summaries kept from the last sync: decide again
  meta.slice(1).forEach(x => {
    people(x).forEach(p => {
      if (!known[p] && !ours(p)) { known[p] = true; newPeople.push(p); x.third = 1; }
    });
  });
  const first = meta[0], last = meta[meta.length - 1];
  const ids = [];
  meta.forEach(x => [x.mid, x.irt].concat(x.refs).forEach(id => { if (id && ids.indexOf(id) < 0) ids.push(id); }));
  return {
    threadId: th.getId(),
    subject: first.sub || last.sub || '(không có tiêu đề)',
    firstAt: first.at, lastAt: last.at, count: meta.length,
    lastFrom: last.from, lastTo: last.to.join(', '), lastCc: last.cc.join(', '),
    oursLast: ours(last.from), att: meta.reduce((n, x) => n + x.att, 0),
    third: newPeople.length > 0, newPeople: newPeople,
    root: first.mid, ids: ids.slice(0, MAX_IDS), meta: meta, syncedAt: Date.now(),
  };
}


// ================================================================ Threads tab <-> objects
/** The Threads tab, wide enough for every column (a column added by a newer version is added at the end). */
function threadsSheet_(ss) {
  const sh = tab_(ss, TAB.THREADS, THREAD_COLS.map(c => c[1]));
  if (sh.getMaxColumns() < THREAD_KEYS.length) sh.insertColumnsAfter(sh.getMaxColumns(), THREAD_KEYS.length - sh.getMaxColumns());
  if (sh.getRange(1, THREAD_KEYS.length).getValue() === '') sh.getRange(1, 1, 1, THREAD_KEYS.length).setValues([THREAD_COLS.map(c => c[1])]);
  return sh;
}

/** light = without the big "meta" column (the list does not need it) - never saved back. */
function loadThreads_(ss, light) {
  const sh = ss.getSheetByName(TAB.THREADS);
  const store = {map: Object.create(null), order: [], light: !!light};  // no prototype: "__proto__" finds nothing
  if (!sh || sh.getLastRow() < 2) return store;
  if (sh.getMaxColumns() < THREAD_KEYS.length) threadsSheet_(ss);
  const n = sh.getLastRow() - 1, metaAt = THREAD_KEYS.indexOf('meta');
  let rows;
  if (light) {   // every column except meta: two reads
    const after = sh.getRange(2, metaAt + 2, n, THREAD_KEYS.length - metaAt - 1).getValues();
    rows = sh.getRange(2, 1, n, metaAt).getValues().map((r, i) => r.concat([''], after[i]));
  } else {
    rows = sh.getRange(2, 1, n, THREAD_KEYS.length).getValues();
  }
  rows.forEach(r => {
    const t = rowToThread_(r);
    if (t && !store.map[t.threadId]) { store.map[t.threadId] = t; store.order.push(t.threadId); }
  });
  return store;
}

/** One thread by its id (a text search in column A) - no need to read the whole tab. */
function threadRow_(ss, id) {
  const sh = ss.getSheetByName(TAB.THREADS);
  if (!sh || sh.getLastRow() < 2) return null;
  const hit = sh.getRange(2, 1, sh.getLastRow() - 1, 1).createTextFinder(id).matchCase(true).matchEntireCell(true).findNext();
  if (!hit) return null;
  if (sh.getMaxColumns() < THREAD_KEYS.length) threadsSheet_(ss);
  const t = rowToThread_(sh.getRange(hit.getRow(), 1, 1, THREAD_KEYS.length).getValues()[0]);
  return t && t.threadId === id ? t : null;
}

function rowToThread_(r) {
  const o = {};
  THREAD_KEYS.forEach((k, i) => { o[k] = r[i]; });
  if (!o.threadId) return null;
  o.threadId = String(o.threadId);
  ['firstAt', 'lastAt', 'syncedAt'].forEach(k => { o[k] = o[k] instanceof Date ? o[k].getTime() : Number(o[k]) || 0; });
  o.count = Number(o.count) || 0;
  o.att = Number(o.att) || 0;
  o.oursLast = o.oursLast === true || String(o.oursLast).toUpperCase() === 'TRUE';
  o.third = o.third === true || String(o.third).toUpperCase() === 'TRUE';
  o.newPeople = jsonList_(o.newPeople);
  o.ids = jsonList_(o.ids);
  o.hits = jsonList_(o.hits).map(String);
  o.root = String(o.root || '');
  try { o.meta = o.meta ? JSON.parse(o.meta) : null; } catch (e) { o.meta = null; }  // null -> read again next time
  return o;
}

function threadToRow_(t) {
  let meta = JSON.stringify(t.meta || []);
  if (meta.length > MAX_META_CHARS) meta = '';  // very long thread: re-read from Gmail when it changes
  return THREAD_KEYS.map(k => {
    const v = t[k];
    if (k === 'firstAt' || k === 'lastAt' || k === 'syncedAt') return v ? new Date(v) : '';
    if (k === 'threadId') return "'" + v;   // always text (an id of only digits would become a number)
    if (k === 'meta') return meta;
    if (k === 'newPeople' || k === 'ids' || k === 'hits') return JSON.stringify(v || []).slice(0, 45000);
    if (k === 'subject' || k === 'root' || k === 'lastFrom' || k === 'lastTo' || k === 'lastCc') return safe_(v);
    return v === undefined || v === null ? '' : v;
  });
}

function saveThreads_(ss, store, max) {
  if (store.light) throw new Error('light store cannot be saved');
  const sh = threadsSheet_(ss);
  const list = store.order.map(id => store.map[id]).sort((a, b) => b.lastAt - a.lastAt).slice(0, max);
  store.order = list.map(t => t.threadId);
  const oldRows = Math.max(0, sh.getLastRow() - 1);
  if (list.length) sh.getRange(2, 1, list.length, THREAD_KEYS.length).setValues(list.map(threadToRow_));
  if (oldRows > list.length) sh.getRange(list.length + 2, 1, oldRows - list.length, THREAD_KEYS.length).clearContent();
}

function jsonList_(v) {
  if (Array.isArray(v)) return v;
  try { const x = JSON.parse(v || '[]'); return Array.isArray(x) ? x : []; } catch (e) { return []; }
}

function safe_(value) {  // text stays text: a value starting with = + - @ would become a formula
  const s = String(value == null ? '' : value);
  return /^[=+\-@]/.test(s) ? "'" + s : s;
}


// ================================================================ statuses (Events, shared with the desktop tool)
/**
 * Every change in the Events tab as small arrays [by, status, note, key, ids, status_at, at, pc], kept in the
 * script cache. Rows are only ever appended, so only the new rows are read from the Sheet.
 */
function events_(ss) {
  const sh = ss.getSheetByName(TAB.EVENTS);
  const last = sh ? sh.getLastRow() : 0;
  if (last < 2) return [];
  const cached = cacheGetBig_('ev:v1');
  let rows = [], from = 2;
  if (cached && cached.last <= last && Array.isArray(cached.rows)) {
    rows = cached.rows;
    from = cached.last + 1;
  }
  if (from <= last) {
    sh.getRange(from, 1, last - from + 1, EVENT_HEAD.length).getValues().forEach(r => {
      rows.push([String(r[2] || ''), String(r[3]), String(r[4] || ''), String(r[6]), jsonList_(r[7]).map(String),
                 Number(r[8]) || 0, Number(r[9]) || (r[1] instanceof Date ? r[1].getTime() / 1000 : 0), String(r[10] || '')]);
    });
    cachePutBig_('ev:v1', {last: last, rows: rows}, 3600);
  }
  return rows;
}

/**
 * The Gmail thread id an Events row is pinned to, or null. A change made by the web page lists its thread id
 * first: it belongs to THAT conversation only. (Before 3.3 it was matched through Message-IDs first, so a newer
 * Gmail thread quoting the same mails could take over the status / note of an older one - which then looked reset.)
 */
function pinnedThread_(e, isThread) {
  for (let i = 0; i < e[4].length; i++) if (isThread(e[4][i])) return e[4][i];
  return isThread(e[3]) ? e[3] : null;
}

/** Thread ids of the Threads tab as a set (column A only; cached until a sync changes something). */
function threadIdSet_(ss) {
  const key = 'tids:' + (PropertiesService.getScriptProperties().getProperty('lastSave') || '0');
  let list = cacheGetBig_(key);
  if (!Array.isArray(list)) {
    const sh = ss.getSheetByName(TAB.THREADS);
    list = !sh || sh.getLastRow() < 2 ? [] : sh.getRange(2, 1, sh.getLastRow() - 1, 1).getValues().map(r => String(r[0])).filter(Boolean);
    cachePutBig_(key, list, 3600);
  }
  const set = Object.create(null);
  list.forEach(id => { set[id] = true; });
  return set;
}

/** Events -> latest change per thread: {threadId: {status, note, status_at, at, by}} */
function marks_(ss, store) {
  const out = Object.create(null);
  const byId = Object.create(null);
  store.order.forEach(tid => {
    byId[tid] = tid;
    store.map[tid].ids.forEach(id => { if (!byId[id]) byId[id] = tid; });
  });
  const isThread = id => !!store.map[id];
  events_(ss).forEach(e => {
    const status = storedStatus_(e[1]);
    if (!status) return;
    let tid = pinnedThread_(e, isThread);
    if (!tid) {   // e.g. a change from the desktop tool: only Message-IDs
      tid = byId[e[3]] || null;
      for (let i = 0; i < e[4].length && !tid; i++) tid = byId[e[4][i]] || null;
    }
    if (!tid) return;
    if (out[tid] && out[tid].at > e[6]) return;  // the latest change wins
    out[tid] = {status: status, note: e[2], status_at: e[5] || e[6], at: e[6], by: e[0]};
  });
  return out;
}

function threadIds_(t) {
  const ids = Object.create(null);
  [t.threadId].concat(t.ids).forEach(id => { ids[id] = true; });
  return ids;
}

/** [[event, index]] of ONE thread - the same rule as marks_ (pinned to its thread id, else through Message-IDs). */
function eventsOf_(ss, t) {
  const ids = threadIds_(t), known = threadIdSet_(ss);
  known[t.threadId] = true;
  const isThread = id => known[id] === true;
  return events_(ss).map((e, i) => [e, i]).filter(x => {
    const e = x[0];
    if (!storedStatus_(e[1])) return false;
    const pinned = pinnedThread_(e, isThread);
    return pinned ? pinned === t.threadId : !!ids[e[3]] || e[4].some(id => ids[id]);
  });
}

/** The latest change of ONE thread. */
function markFor_(ss, t) {
  let best = null;
  eventsOf_(ss, t).forEach(x => {
    const e = x[0];
    if (best && best.at > e[6]) return;
    best = {status: storedStatus_(e[1]), note: e[2], status_at: e[5] || e[6], at: e[6], by: e[0]};
  });
  return best || {};
}

function history_(ss, t) {
  return eventsOf_(ss, t)
    .sort((a, b) => (b[0][6] - a[0][6]) || (b[1] - a[1]))   // newest first; same second: the later saved first
    .map(x => ({at: x[0][6], by: x[0][0], status: x[0][1], note: x[0][2], pc: x[0][7]}));
}

/** Append one change to Events (+ Hiện trạng). Same row format as the desktop tool's push. */
function addEvent_(ss, ev, email) {
  const lock = LockService.getDocumentLock();  // not the sync lock: saving never waits for a running sync
  lock.waitLock(20000);
  try {
    const sh = ss.getSheetByName(TAB.EVENTS);
    const ids = ev.ids.slice(0, 400).map(String);
    const note = cleanNote_(ev.note), subject = String(ev.subject || '').slice(0, 500);
    sh.getRange(sh.getLastRow() + 1, 1, 1, EVENT_HEAD.length).setValues([[
      ev.id, new Date(), email, ev.status, safe_(note), safe_(subject), safe_(String(ev.key || '').slice(0, 1000)),
      JSON.stringify(ids), ev.status_at, ev.at, safe_(String(ev.pc || '').slice(0, 100))]]);
    current_(ss.getSheetByName(TAB.CURRENT), ev, ids, email, note, subject);
  } finally {
    lock.releaseLock();
  }
}

function current_(cur, ev, ids, email, note, subject) {  // one row per conversation: its latest status
  const last = cur.getLastRow();
  let row = 0;
  if (last > 1) {
    const column = cur.getRange(2, 7, last - 1, 1);
    for (const id of ids.slice(0, 30)) {
      const hit = column.createTextFinder('"' + id + '"').matchCase(true).findNext();
      if (hit) { row = hit.getRow(); break; }
    }
  }
  const at = Number(ev.at) || 0;
  if (row && Number(cur.getRange(row, 8).getValue()) > at) return;  // an older change sent late
  const values = [[new Date(), STATUS[ev.status], safe_(subject), safe_(note), email, safe_(String(ev.key || '')),
                   JSON.stringify(ids).slice(0, 45000), at]];
  cur.getRange(row || last + 1, 1, 1, 8).setValues(values);
}


// ================================================================ the web page
function doGet() {
  let me;
  try {
    me = me_();
  } catch (err) {
    // the refusal page is translated in the browser; it only gets the reason code and the person's own email
    const m = /^(E_[A-Z_]+)(?:\|(.*))?$/.exec(String(err && err.message || err)) || [];
    const page = HtmlService.createTemplateFromFile('Denied');
    page.code = m[1] || 'E_UNKNOWN';
    page.email = m[2] || '';
    page.domain = ALLOWED_DOMAINS.map(d => '@' + d).join(', ');
    return page.evaluate().setTitle('Mail Threads')
      .addMetaTag('viewport', 'width=device-width, initial-scale=1')
      .setXFrameOptionsMode(HtmlService.XFrameOptionsMode.DEFAULT);   // never shown inside another site
  }
  return HtmlService.createTemplateFromFile('Index').evaluate().setTitle('Mail Threads')
    .addMetaTag('viewport', 'width=device-width, initial-scale=1')
    .setXFrameOptionsMode(HtmlService.XFrameOptionsMode.DEFAULT);
}

/** <?!= include_('Style') ?> in Index.html */
function include_(name) {
  return HtmlService.createHtmlOutputFromFile(name).getContent();
}


// ================================================================ functions the page calls (google.script.run)
/** Everything the page needs to draw the list (what a person may see depends on their permission). */
function apiBootstrap() {
  const me = me_();
  const ss = SpreadsheetApp.getActive();
  const cfg = settings_();
  const props = PropertiesService.getScriptProperties();
  const pulse = pulse_(ss, props);
  const view = me.content ? 'full' : cfg.limitedView;
  const limited = !me.content && cfg.limitedView === 'status';
  const labels = labelsOf_(boxes_());
  const sig = md5_(JSON.stringify(labels));
  // unchanged since the last load -> from the cache (APP_VERSION in the key: new code never reads an old shape)
  const key = 'boot:' + APP_VERSION + ':' + (limited ? 'masked' : 'all') + ':' + pulse + ':' + sig;
  let threads = cacheGetBig_(key);
  if (!threads) {
    threads = threadList_(ss, cfg, limited, labels);
    cachePutBig_(key, threads, 600);
  }
  // members: only the conversations of the labels ticked for them (label indexes renumbered for their own list)
  const allow = allowedIdx_(me, labels);
  let shown = labels, watch = cfg.watch;
  if (allow) {
    threads = threads.filter(r => r.bx.some(i => allow.indexOf(i) >= 0))
      .map(r => Object.assign({}, r, {bx: r.bx.map(i => allow.indexOf(i)).filter(i => i >= 0)}));
    shown = allow.map(i => labels[i]);
    watch = unique_([].concat.apply([], shown.map(l => l.addrs)));
  }
  return {
    me: {email: me.email, admin: me.admin, content: me.content, edit: me.edit, owner: me.owner, name: me.name},
    version: APP_VERSION, sheetUrl: me.owner ? ss.getUrl() : '',
    view: view, statuses: Object.keys(STATUS), labels: shown.map(l => l.label), noBoxes: !!allow && !allow.length,
    settings: {watch: me.content || cfg.limitedView !== 'status' ? watch : [], syncMinutes: cfg.syncMinutes},
    lastSync: Number(props.getProperty('lastSync') || 0), syncing: !!props.getProperty('syncJob'),
    pulse: pulse, threads: threads,
  };
}

/** Labels in the order of the "Hộp thư" tab; one label may have several addresses. -> [{label, addrs}] */
function labelsOf_(boxes) {
  const out = [];
  boxes.forEach(b => {
    let l = out.filter(x => x.label.toLowerCase() === b.label.toLowerCase())[0];
    if (!l) { l = {label: b.label, addrs: []}; out.push(l); }
    l.addrs.push(b.addr);
  });
  return out;
}

/** The watched addresses of a conversation (rows synced before 3.3: the last mail's people until the next sync). */
function peopleOf_(t) {
  return t.hits && t.hits.length ? t.hits : addrs_([t.lastFrom, t.lastTo, t.lastCc].join(' '));
}

/** Indexes (in labels) of the labels a person may see; null = everything (admins and the mail account). */
function allowedIdx_(me, labels) {
  if (me.admin) return null;
  const want = (me.boxes || []).map(l => String(l).toLowerCase());
  return labels.map((l, i) => want.indexOf(l.label.toLowerCase()) >= 0 ? i : -1).filter(i => i >= 0);
}

function canSee_(me, t) {
  if (me.admin) return true;
  const labels = labelsOf_(boxes_());
  const people = peopleOf_(t);
  return allowedIdx_(me, labels).some(i => people.some(matcher_(labels[i].addrs)));
}

/** A conversation outside the person's mailboxes answers exactly like one that does not exist. */
function needSee_(me, t) {
  if (!canSee_(me, t)) {
    security_(me.email, 'mở hội thoại ngoài hộp thư được cấp');
    throw err_('E_NOT_FOUND');
  }
}

/** {threadId: true} of the conversations a member may see; null = all. Cached until a sync / label change. */
function visibleIds_(ss, me) {
  if (me.admin) return null;
  const labels = labelsOf_(boxes_());
  const allow = allowedIdx_(me, labels);
  const set = Object.create(null);
  if (!allow.length) return set;
  const mine = allow.map(i => labels[i]);
  const key = 'vis:' + APP_VERSION + ':' + (PropertiesService.getScriptProperties().getProperty('lastSave') || '0') + ':' +
    md5_(JSON.stringify(mine));
  let list = cacheGetBig_(key);
  if (!Array.isArray(list)) {
    const tests = mine.map(l => matcher_(l.addrs));
    const store = loadThreads_(ss, true);
    list = store.order.filter(id => { const p = peopleOf_(store.map[id]); return tests.some(test => p.some(test)); });
    cachePutBig_(key, list, 3600);
  }
  list.forEach(id => { set[id] = true; });
  return set;
}

function md5_(text) {
  return Utilities.base64EncodeWebSafe(Utilities.computeDigest(Utilities.DigestAlgorithm.MD5, text, Utilities.Charset.UTF_8));
}

function threadList_(ss, cfg, limited, labels) {
  const store = loadThreads_(ss, true);
  const marks = marks_(ss, store);
  const tests = labels.map(l => matcher_(l.addrs));
  return store.order.map(id => {
    const t = store.map[id], m = marks[id] || {};
    const people = peopleOf_(t);
    const status = isStatus_(m.status) ? m.status : 'new';
    const reopened = (status === 'done' || status === 'wait') && !t.oursLast && t.lastAt / 1000 > (m.status_at || 0);
    const row = {
      id: t.threadId, subject: t.subject, hidden: false, lastAt: t.lastAt, firstAt: t.firstAt, count: t.count,
      lastFrom: t.lastFrom, lastTo: t.lastTo, lastCc: t.lastCc, oursLast: t.oursLast, att: t.att,
      third: t.third, newPeople: t.newPeople, status: status, reopened: reopened,
      note: m.note || '', by: m.by || '', statusAt: m.status_at || 0, changedAt: m.at || 0,
      bx: tests.map((test, i) => people.some(test) ? i : -1).filter(i => i >= 0),   // label indexes
    };
    if (limited) {  // only status, notes, times and the partner's domain
      row.subject = '';
      row.hidden = true;
      row.lastFrom = domainOf_(t.lastFrom);
      row.lastTo = t.lastTo.split(', ').map(domainOf_).filter((d, i, a) => d && a.indexOf(d) === i).join(', ');
      row.lastCc = '';
      row.newPeople = t.newPeople.map(domainOf_);
    }
    return row;
  });
}

/** Cheap "did anything change?" check for the page (polled every 30 s). */
function apiPulse() {
  me_();
  return pulse_(SpreadsheetApp.getActive(), PropertiesService.getScriptProperties());
}

function pulse_(ss, props) {
  const ev = ss.getSheetByName(TAB.EVENTS);
  return (props.getProperty('lastSave') || '0') + ':' + (ev ? ev.getLastRow() : 0);
}

/**
 * Live updates in ONE small call (the page asks every few seconds): the changes made by anyone since the page's
 * last known state. save = last sync that changed threads, ev = rows in Events the page already has.
 * -> {save, ev, lastSync, syncing, events: [{tid, status, note, status_at, at, by, pc}] | reload: true}
 * reload = new mail / too much changed: the page loads the list again (from the server cache, fast).
 */
function apiPoll(save, ev) {
  const me = me_();
  const ss = SpreadsheetApp.getActive(), props = PropertiesService.getScriptProperties();
  const sh = ss.getSheetByName(TAB.EVENTS);
  const curSave = props.getProperty('lastSave') || '0', curEv = sh ? sh.getLastRow() : 0;
  const out = {save: curSave, ev: curEv, lastSync: Number(props.getProperty('lastSync') || 0), syncing: !!props.getProperty('syncJob'),
               events: []};
  ev = Number(ev);
  if (String(save) !== curSave || !(ev >= 1) || ev > curEv || curEv - ev > MAX_POLL_EVENTS) {
    out.reload = true;
    return out;
  }
  if (curEv > ev) {
    out.events = sh.getRange(ev + 1, 1, curEv - ev, EVENT_HEAD.length).getValues().map(r => {
      const ids = jsonList_(r[7]).map(String);
      return {tid: ids[0] || '', key: String(r[6]), status: storedStatus_(r[3]), note: String(r[4] || ''),
              status_at: Number(r[8]) || 0, at: Number(r[9]) || (r[1] instanceof Date ? r[1].getTime() / 1000 : 0),
              by: String(r[2] || ''), pc: String(r[10] || '')};
    }).filter(e => e.status);
    const vis = out.events.length ? visibleIds_(ss, me) : null;
    if (vis) {
      const known = threadIdSet_(ss);
      // a desktop-tool change carries Message-IDs only: the (filtered) list is loaded again instead
      if (out.events.some(e => !known[e.tid])) { out.events = []; out.reload = true; return out; }
      out.events = out.events.filter(e => vis[e.tid]);
    }
  }
  return out;
}

/** "Sync" button: anyone allowed may start it (the timer does the same every few minutes). */
function apiSync() {
  const me = me_();
  rate_(me, 'sync', 6, 600);
  try {
    return sync_(false);
  } catch (err) {
    throw err_('E_SYNC', String(err && err.message || err).slice(0, 200));
  }
}

/**
 * Search box, like Gmail's: Gmail searches the mail CONTENT (body, subject, people, file names) of the watched
 * conversations, so a code written in a mail is found. Gmail operators work too: from: to: subject: has:attachment
 * filename: "exact phrase" -word OR before: after: ...  -> {ids: [threadId], more}
 * Content people only (a hit tells what the mails say). Only conversations of the Threads tab are returned,
 * whatever the query. Same query: from the cache for 5 minutes (until a sync changes something).
 */
function apiSearch(q) {
  const me = me_();
  q = String(q == null ? '' : q).replace(/[\u0000-\u001f\u007f]+/g, ' ').replace(/\s+/g, ' ').trim();
  if (q.length < 2 || q.length > SEARCH_MAX_CHARS) throw err_('E_BAD_INPUT');
  needContent_(me, 'search', 60);
  const cfg = settings_();
  if (!cfg.watch.length) return {ids: [], more: false};
  const ss = SpreadsheetApp.getActive();
  const props = PropertiesService.getScriptProperties();
  const cache = CacheService.getScriptCache();
  const key = 'search:' + (props.getProperty('lastSave') || '0') + ':' +
    Utilities.base64EncodeWebSafe(Utilities.computeDigest(Utilities.DigestAlgorithm.MD5, q.toLowerCase(), Utilities.Charset.UTF_8));
  const cached = cache.get(key);
  if (cached) return visibleOnly_(ss, me, JSON.parse(cached));
  const known = threadIdSet_(ss);
  const query = '(' + q + ') ' + watchQuery_(cfg.watch);
  const ids = [], seen = Object.create(null);
  let more = false;
  try {
    for (let start = 0; ; start += PAGE) {
      const page = GmailApp.search(query, start, PAGE);
      page.forEach(th => {
        const id = th.getId();
        if (known[id] && !seen[id]) { seen[id] = true; ids.push(id); }
      });
      if (page.length < PAGE) break;
      if (start + PAGE >= SEARCH_MAX_HITS) { more = true; break; }
    }
  } catch (err) {
    throw err_('E_SEARCH', String(err && err.message || err).slice(0, 200));
  }
  const out = {ids: ids, more: more};
  try { cache.put(key, JSON.stringify(out), 300); } catch (e) { /* too big for the cache: just not cached */ }
  return visibleOnly_(ss, me, out);
}

function visibleOnly_(ss, me, res) {
  const vis = visibleIds_(ss, me);
  return vis ? {ids: res.ids.filter(id => vis[id]), more: res.more} : res;
}

/**
 * Status button: status + note, status time = now (also for the same status: "Đã xong" again on a "↻ Có mail mới"
 * thread means the new mail was handled). noteOnly = "Lưu ghi chú": the status and its time are kept.
 */
function apiSetStatus(threadId, status, note, noteOnly) {
  const me = me_();
  threadId = validId_(threadId);
  if (!noteOnly && !isStatus_(status)) throw err_('E_BAD_STATUS');
  needEdit_(me);
  const ss = SpreadsheetApp.getActive();
  const t = threadRow_(ss, threadId);
  if (!t) throw err_('E_NOT_FOUND');
  needSee_(me, t);
  const prev = markFor_(ss, t);
  const now = Date.now() / 1000;
  if (noteOnly) status = isStatus_(prev.status) ? prev.status : 'new';
  const ev = event_(t, status, note == null ? (prev.note || '') : cleanNote_(note), noteOnly && prev.status_at ? prev.status_at : now, now);
  addEvent_(ss, ev, me.email);
  return {status: ev.status, note: ev.note, statusAt: ev.status_at, changedAt: ev.at, by: me.email};
}

/** Several conversations to one status at once (their notes are kept). -> {threadId: {status, note, ...}} */
function apiSetStatusMany(threadIds, status) {
  const me = me_();
  if (!isStatus_(status)) throw err_('E_BAD_STATUS');
  if (!Array.isArray(threadIds) || !threadIds.length || threadIds.length > MAX_BULK) throw err_('E_BAD_INPUT');
  const ids = threadIds.map(validId_);
  needEdit_(me);
  rate_(me, 'bulk', 20, 600);
  const ss = SpreadsheetApp.getActive();
  const store = loadThreads_(ss, true), marks = marks_(ss, store);
  const vis = visibleIds_(ss, me);
  const now = Date.now() / 1000, out = {}, seen = Object.create(null);
  ids.forEach(id => {
    const t = store.map[id];
    if (!t || seen[id] || (vis && !vis[id])) return;   // outside the person's mailboxes: skipped
    seen[id] = true;
    const prev = marks[id] || {};
    const ev = event_(t, status, prev.note || '', now, now);
    addEvent_(ss, ev, me.email);
    out[id] = {status: ev.status, note: ev.note, statusAt: ev.status_at, changedAt: ev.at, by: me.email};
  });
  return out;
}

function event_(t, status, note, statusAt, now) {
  return {
    id: Utilities.getUuid().replace(/-/g, ''), status: status, note: note, status_at: statusAt, at: now,
    key: t.root || t.threadId, ids: [t.threadId].concat(t.ids), subject: t.subject, pc: 'web',
  };
}

function apiHistory(threadId) {
  const me = me_();
  const ss = SpreadsheetApp.getActive();
  const t = threadRow_(ss, validId_(threadId));
  if (!t) throw err_('E_NOT_FOUND');
  needSee_(me, t);
  return history_(ss, t);
}

/**
 * Everything the detail panel needs, in one call: history + the mails (content people: text, files and the newest
 * mail's original HTML; others: headers only, or nothing in limitedView = status).
 */
function apiDetail(threadId) {
  const me = me_();
  const ss = SpreadsheetApp.getActive();
  const t = threadRow_(ss, validId_(threadId));
  if (!t) throw err_('E_NOT_FOUND');
  needSee_(me, t);
  const cfg = settings_();
  const out = {history: history_(ss, t), msgs: null, mail: null, view: me.content ? 'full' : cfg.limitedView};
  if (me.content) {
    needContent_(me, 'content', 120);
    out.msgs = threadMessages_(t, cfg);
    if (!out.msgs) throw err_('E_GONE');
    access_(ss, me.email, t, '');
    const newest = out.msgs.slice().sort((a, b) => b.at - a.at)[0];
    if (newest && newest.html) out.mail = Object.assign({id: newest.id}, mailHtml_(newest.id, null));
  } else if (cfg.limitedView !== 'status') {
    out.msgs = treeOf_(t, cfg);
  }
  return out;
}

/** The mails of a thread from the headers saved by the sync (no mail content, Gmail is not opened). */
function apiTree(threadId) {
  const me = me_();
  const cfg = settings_();
  if (!me.content && cfg.limitedView === 'status') throw err_('E_STATUS_ONLY');
  const t = threadRow_(SpreadsheetApp.getActive(), validId_(threadId));
  if (!t) throw err_('E_NOT_FOUND');
  needSee_(me, t);
  return treeOf_(t, cfg);
}

function treeOf_(t, cfg) {
  if (!t.meta) return null;  // very long thread: no saved headers
  const ours = oursMatcher_(cfg);
  return t.meta.map(x => ({id: x.g, mid: x.mid, irt: x.irt, refs: x.refs || [], from: x.from, fromName: x.fromName || '',
                           to: x.to, cc: x.cc, at: x.at, subject: x.sub, att: x.att, third: !!x.third, ours: ours(x.from)}));
}

/** The mails of one watched thread - ONLY for people allowed to see mail content; every call is logged. */
function apiThread(threadId) {
  const me = me_();
  needContent_(me);
  const ss = SpreadsheetApp.getActive();
  const t = threadRow_(ss, validId_(threadId));
  if (!t) throw err_('E_NOT_FOUND');  // never opens a thread outside the watch list
  needSee_(me, t);
  const msgs = threadMessages_(t, settings_());
  if (!msgs) throw err_('E_GONE');
  access_(ss, me.email, t, '');
  return msgs;
}

/** Mails of a watched thread with text + files; kept in the script cache until the thread changes. */
function threadMessages_(t, cfg) {
  const key = 'tm:' + t.threadId + ':' + t.lastAt + ':' + t.count;
  const hit = cacheGetBig_(key);
  if (hit) return hit;
  const th = GmailApp.getThreadById(t.threadId);
  if (!th) return null;
  const ours = oursMatcher_(cfg);
  const known = Object.create(null);
  (t.meta || []).forEach(x => { if (x.files) known[x.g] = x.files; });
  const msgs = th.getMessages().filter(m => !m.isDraft() && !m.isInTrash()).map(m => {
    const x = readMessage_(m);
    return {
      id: x.g, mid: x.mid, irt: x.irt, refs: x.refs, from: x.from, fromName: x.fromName, to: x.to, cc: x.cc,
      at: x.at, subject: x.sub, ours: ours(x.from), text: String(m.getPlainBody() || '').slice(0, 200000),
      html: looksHtml_(m.getBody()),
      files: (known[x.g] || x.files).map((f, i) => ({i: i, name: f[0], size: f[1], blocked: blockedFile_(f[0])})),
    };
  });
  cachePutBig_(key, msgs, 21600);
  return msgs;
}

/**
 * One mail as it was sent: cleaned HTML with its inline (cid:) pictures put back in place.
 * -> {html, remote: has pictures from the internet (the page blocks them until asked), quoted: has quoted older
 *     mail, skipped: inline pictures left out because the mail is too big}
 */
function apiMail(threadId, messageId) {
  const me = me_();
  needContent_(me, 'mail', 150);
  const m = watchedMessage_(threadId, messageId, me);
  return mailHtml_(m.getId(), m);
}

/** Cleaned HTML of one mail (cached). Only called with a message that belongs to a watched thread. */
function mailHtml_(messageId, m) {
  const key = 'mh:' + messageId;
  const hit = cacheGetBig_(key);
  if (hit) return hit;
  m = m || GmailApp.getMessageById(messageId);
  const raw = String(m.getBody() || '');
  let out;
  if (!looksHtml_(raw)) {
    out = {html: null, remote: false, quoted: false, skipped: 0};
  } else {
    let html = sanitizeHtml_(raw);
    let skipped = 0;
    if (/cid:/i.test(html)) {
      const res = cidImages_(m.getRawContent(), INLINE_IMAGES_MAX);
      skipped = res.skipped;
      html = html.replace(/(["'(]\s*)cid:([^"')\s>]+)/gi, (all, q, id) => {
        let k = id;
        try { k = decodeURIComponent(id); } catch (e) { k = id; }
        return q + (res.map[k.toLowerCase()] || 'data:,');
      });
    }
    out = {
      html: html,
      remote: /<img\b[^>]*\bsrc\s*=\s*["']?\s*(https?:)?\/\//i.test(html) || /url\(\s*["']?\s*(https?:)?\/\//i.test(html) ||
              /\bbackground\s*=\s*["']?\s*(https?:)?\/\//i.test(html),
      quoted: QUOTE_RE.test(html),
      skipped: skipped,
    };
  }
  cachePutBig_(key, out, 21600);
  return out;
}

/** One attachment of one watched mail -> {name, size, data (base64)}. Executable files are never sent. */
function apiFile(threadId, messageId, index) {
  const me = me_();
  needContent_(me, 'file', 40);
  const m = watchedMessage_(threadId, messageId, me);
  const atts = m.getAttachments({includeInlineImages: false});
  // a whole number only: null, "", "1.5", "-1" are refused (Number(null) would be 0)
  const i = typeof index === 'number' ? index : typeof index === 'string' && /^\d{1,4}$/.test(index) ? Number(index) : -1;
  if (!(Number.isInteger(i) && i >= 0 && i < atts.length)) throw err_('E_BAD_INPUT');
  const a = atts[i];
  const name = String(a.getName() || 'file');
  if (blockedFile_(name)) {
    security_(me.email, 'tải tệp bị chặn: ' + name.slice(0, 80));
    throw err_('E_BLOCKED');
  }
  if (a.getSize() > MAX_FILE_BYTES) throw err_('E_TOO_BIG', String(Math.round(MAX_FILE_BYTES / 1048576)));
  access_(SpreadsheetApp.getActive(), me.email, {threadId: threadId, subject: m.getSubject()}, name);
  return {name: name, size: a.getSize(), data: Utilities.base64Encode(a.getBytes())};
}

/** A Gmail message, but only when it belongs to a thread in the Threads tab (= the watch list) the person may see. */
function watchedMessage_(threadId, messageId, me) {
  threadId = validId_(threadId);
  messageId = validId_(messageId);
  const t = threadRow_(SpreadsheetApp.getActive(), threadId);
  if (!t) throw err_('E_NOT_FOUND');
  needSee_(me, t);
  let m = null;
  try { m = GmailApp.getMessageById(messageId); } catch (e) { m = null; }
  if (!m || m.getThread().getId() !== t.threadId || m.isDraft() || m.isInTrash()) throw err_('E_NOT_FOUND');
  return m;
}

function access_(ss, email, t, file) {
  const sh = ss.getSheetByName(TAB.ACCESS) || tab_(ss, TAB.ACCESS, ['Thời gian', 'Người xem', 'threadId', 'Tiêu đề', 'Tệp']);
  sh.getRange(sh.getLastRow() + 1, 1, 1, 5).setValues([[new Date(), email, "'" + t.threadId, safe_(t.subject), safe_(file || '')]]);
  if (sh.getLastRow() > 20000) sh.deleteRows(2, 2000);
}


// ================================================================ members (admins only)
/** The members list for the members screen. Admins manage members; only the mail account manages admins. */
function apiUsers() {
  return usersView_(admin_());
}

function admin_() {
  const me = me_();
  if (!me.admin) {
    security_(me.email, 'mở quản trị khi không phải admin');
    throw err_('E_ADMIN');
  }
  rate_(me, 'admin', 120, 600);
  return me;
}

function usersView_(me) {
  const owner = owner_();
  const list = users_();
  const o = list.filter(u => u.email === owner)[0];
  const rows = list.filter(u => u.email !== owner).map(u => ({
    email: u.email, name: u.name, role: u.role, active: u.active, content: u.content, edit: u.edit, owner: false,
    boxes: u.boxes || [], locked: u.email === me.email || (u.role === 'admin' && !me.owner)}));
  rows.sort((a, b) => (a.role === b.role ? 0 : a.role === 'admin' ? -1 : 1) || a.email.localeCompare(b.email));
  rows.unshift({email: owner, name: o && o.name || '', role: 'admin', active: true, content: true, edit: true, owner: true,
                boxes: [], locked: true});
  return {users: rows, canGrantAdmin: !!me.owner, me: me.email, labels: labelsOf_(boxes_()).map(l => l.label)};
}

/** Add or change one member: {email, name, role, active, content, edit, boxes: [label]}. */
function apiSaveUser(u) {
  const me = admin_();
  if (!u || typeof u !== 'object' || Array.isArray(u)) throw err_('E_BAD_INPUT');
  const email = String(u.email || '').trim().toLowerCase();
  if (email === owner_()) throw err_('E_OWNER_ONLY');
  if (email === me.email) throw err_('E_SELF');
  if (!domainAllowed_(email)) throw err_('E_EMAIL');
  const role = u.role === 'admin' ? 'admin' : 'member';
  const old = users_().filter(x => x.email === email)[0] || null;
  if (!me.owner && (role === 'admin' || (old && old.role === 'admin'))) throw err_('E_OWNER_ONLY');
  const next = {name: String(u.name == null ? '' : u.name).replace(/[\u0000-\u001F\u007F<>]/g, '').trim().slice(0, 60), role: role,
                active: u.active === true, content: u.content === true, edit: u.edit === true};
  // mailboxes: only labels that exist now, written as the "Hộp thư" tab spells them
  const want = Array.isArray(u.boxes) ? u.boxes.map(x => String(x).toLowerCase()) : [];
  next.boxes = labelsOf_(boxes_()).map(l => l.label).filter(l => want.indexOf(l.toLowerCase()) >= 0);
  const lock = LockService.getDocumentLock();
  lock.waitLock(20000);
  try {
    const sh = usersSheet_(SpreadsheetApp.getActive());
    const row = userRow_(sh, email);
    const values = [next.active, next.role, safe_(next.name), next.content, next.edit, safe_(next.boxes.join(', '))];
    if (row) sh.getRange(row, 3, 1, values.length).setValues([values]);
    else sh.getRange(Math.max(2, sh.getLastRow() + 1), 1, 1, USER_HEAD.length).setValues([[email, ''].concat(values)]);
  } finally {
    lock.releaseLock();
  }
  usersChanged_();
  const cmp = x => Object.assign({}, x, {boxes: (x.boxes || []).join(', ')});
  adminLog_(me.email, email, old ? changes_(cmp(old), cmp(next)) : 'thêm mới: ' + changes_({}, cmp(next)));
  return usersView_(me);
}

/** Remove a member from the list (they lose access at once). */
function apiRemoveUser(email) {
  const me = admin_();
  email = String(email || '').trim().toLowerCase();
  if (email === owner_()) throw err_('E_OWNER_ONLY');
  if (email === me.email) throw err_('E_SELF');
  const old = users_().filter(x => x.email === email)[0];
  if (!old) throw err_('E_NOT_FOUND');
  if (old.role === 'admin' && !me.owner) throw err_('E_OWNER_ONLY');
  const lock = LockService.getDocumentLock();
  lock.waitLock(20000);
  try {
    const sh = SpreadsheetApp.getActive().getSheetByName(TAB.USERS);
    const row = userRow_(sh, email);
    if (row) sh.deleteRow(row);
  } finally {
    lock.releaseLock();
  }
  usersChanged_();
  adminLog_(me.email, email, 'xóa khỏi danh sách');
  return usersView_(me);
}

function userRow_(sh, email) {
  if (sh.getLastRow() < 2) return 0;
  const col = sh.getRange(2, 1, sh.getLastRow() - 1, 1).getValues();
  for (let i = 0; i < col.length; i++) if (String(col[i][0]).trim().toLowerCase() === email) return i + 2;
  return 0;
}

function changes_(a, b) {
  const label = {active: 'đang dùng', role: 'vai trò', name: 'tên', content: 'xem nội dung', edit: 'đổi trạng thái',
                 boxes: 'hộp thư được xem'};
  return Object.keys(label).filter(k => a[k] !== b[k]).map(k => label[k] + ': ' + (a[k] === undefined ? '' : a[k] + ' → ') + b[k]).join('; ') || 'không đổi';
}

function adminLog_(admin, email, what) {
  const ss = SpreadsheetApp.getActive();
  const sh = ss.getSheetByName(TAB.ADMIN) || tab_(ss, TAB.ADMIN, ['Thời gian', 'Quản trị viên', 'Tài khoản', 'Thay đổi']);
  sh.getRange(sh.getLastRow() + 1, 1, 1, 4).setValues([[new Date(), admin, email, safe_(what)]]);
}


// ================================================================ watched mailboxes + labels (admins only)
/** Settings screen: the labelled addresses + addresses only in Settings -> watch (watched, but without a label). */
function apiBoxes() {
  admin_();
  return boxesView_();
}

function boxesView_() {
  const list = boxes_();
  const other = parseWatch_(rawSettings_().watch).map(normAddr_).filter(a => a && !list.some(b => b.addr === a));
  return {boxes: list, other: unique_(other)};
}

/** Add or change one labelled address: {orig: '' for a new one / the address it had, label, addr}. */
function apiSaveBox(b) {
  const me = admin_();
  if (!b || typeof b !== 'object' || Array.isArray(b)) throw err_('E_BAD_INPUT');
  const label = cleanLabel_(b.label);
  if (!label) throw err_('E_LABEL');
  const addr = normAddr_(b.addr);
  if (!addr || (addr.charAt(0) === '@' && FREE_MAIL.indexOf(addr.slice(1)) >= 0)) throw err_('E_ADDR');  // not all of gmail.com
  const orig = b.orig ? normAddr_(b.orig) : '';
  const ss = SpreadsheetApp.getActive();
  if (!ss.getSheetByName(TAB.BOXES)) seedBoxes_(ss);
  let before = null;
  const lock = LockService.getDocumentLock();
  lock.waitLock(20000);
  try {
    const sh = ss.getSheetByName(TAB.BOXES);
    const rows = sh.getLastRow() < 2 ? [] : sh.getRange(2, 1, sh.getLastRow() - 1, 2).getValues();
    const rowOf = a => { for (let i = 0; i < rows.length; i++) if (normAddr_(rows[i][1]) === a) return i + 2; return 0; };
    const at = orig ? rowOf(orig) : 0, dup = rowOf(addr);
    if (orig && !at) throw err_('E_NOT_FOUND');
    if (dup && dup !== at) throw err_('E_DUP');
    if (!at && rows.filter(r => String(r[1]).trim()).length >= MAX_BOXES) throw err_('E_BAD_INPUT');
    if (at) before = {label: cleanLabel_(rows[at - 2][0]), addr: orig};
    sh.getRange(at || Math.max(2, sh.getLastRow() + 1), 1, 1, 2).setValues([[safe_(label), safe_(addr)]]);
  } finally {
    lock.releaseLock();
  }
  boxesChanged_();
  if (before && before.label.toLowerCase() !== label.toLowerCase()) {
    const now = boxes_();
    const oldStays = now.some(x => x.label.toLowerCase() === before.label.toLowerCase());
    const joinsOther = now.some(x => x.addr !== addr && x.label.toLowerCase() === label.toLowerCase());
    // a pure rename keeps who sees it; moving into another label never gives anyone that label's other mail
    if (!oldStays) moveGrant_(me.email, before.label, joinsOther ? '' : label);
  }
  adminLog_(me.email, addr, before ? 'hộp thư: ' + before.label + ' <' + before.addr + '> → ' + label + ' <' + addr + '>'
                                   : 'thêm hộp thư: ' + label + ' <' + addr + '>');
  return boxesView_();
}

/**
 * Remove a label. Its conversations, statuses and notes all stay - only the filter goes (and no NEW mail is fetched
 * for the address unless it is also in Settings -> watch).
 */
function apiRemoveBox(addr) {
  const me = admin_();
  addr = normAddr_(addr);
  if (!addr) throw err_('E_BAD_INPUT');
  let label = '';
  const lock = LockService.getDocumentLock();
  lock.waitLock(20000);
  try {
    const sh = SpreadsheetApp.getActive().getSheetByName(TAB.BOXES);
    const rows = !sh || sh.getLastRow() < 2 ? [] : sh.getRange(2, 1, sh.getLastRow() - 1, 2).getValues();
    let row = 0;
    for (let i = 0; i < rows.length && !row; i++) if (normAddr_(rows[i][1]) === addr) { row = i + 2; label = cleanLabel_(rows[i][0]); }
    if (!row) throw err_('E_NOT_FOUND');
    sh.deleteRow(row);
  } finally {
    lock.releaseLock();
  }
  boxesChanged_();
  if (label && !boxes_().some(x => x.label.toLowerCase() === label.toLowerCase())) moveGrant_(me.email, label, '');
  adminLog_(me.email, addr, 'xóa hộp thư: ' + label + ' <' + addr + '>');
  return boxesView_();
}

/** Users tab, last column: label `from` becomes `to` ('' = taken away) for everyone who had it. */
function moveGrant_(admin, from, to) {
  const sh = SpreadsheetApp.getActive().getSheetByName(TAB.USERS);
  if (!sh || sh.getLastRow() < 2 || sh.getMaxColumns() < USER_HEAD.length) return;
  const f = from.toLowerCase();
  let n = 0;
  const lock = LockService.getDocumentLock();
  lock.waitLock(20000);
  try {
    const range = sh.getRange(2, USER_HEAD.length, sh.getLastRow() - 1, 1);
    const vals = range.getValues();
    vals.forEach(r => {
      const list = grantList_(r[0]);
      const i = list.findIndex(l => l.toLowerCase() === f);
      if (i < 0) return;
      if (to && !list.some(l => l.toLowerCase() === to.toLowerCase())) list[i] = to; else list.splice(i, 1);
      r[0] = safe_(list.join(', '));
      n++;
    });
    if (n) range.setValues(vals);
  } finally {
    lock.releaseLock();
  }
  if (!n) return;
  usersChanged_();
  adminLog_(admin, '', 'quyền hộp thư: ' + from + (to ? ' → ' + to : ' (bỏ)') + ' - ' + n + ' người');
}


// ================================================================ cache (big values in pieces)
function cacheGetBig_(key) {
  try {
    const cache = CacheService.getScriptCache();
    const n = Number(cache.get(key));
    if (!(n > 0)) return null;
    const keys = [];
    for (let i = 0; i < n; i++) keys.push(key + ':' + i);
    const parts = cache.getAll(keys);
    let text = '';
    for (let i = 0; i < n; i++) {
      if (parts[keys[i]] == null) return null;
      text += parts[keys[i]];
    }
    return JSON.parse(text);
  } catch (e) {
    return null;
  }
}

function cachePutBig_(key, value, seconds) {
  try {
    const text = JSON.stringify(value);
    const n = Math.max(1, Math.ceil(text.length / CACHE_CHUNK));
    if (n > 300) return;  // too big for the cache: simply not cached
    const all = {};
    for (let i = 0; i < n; i++) all[key + ':' + i] = text.slice(i * CACHE_CHUNK, (i + 1) * CACHE_CHUNK);
    all[key] = String(n);
    CacheService.getScriptCache().putAll(all, seconds);
  } catch (e) {
    // the cache is only for speed: never fail because of it
  }
}


// ================================================================ mail HTML
const QUOTE_RE = /class\s*=\s*["'][^"']*\b(gmail_quote|yahoo_quoted)\b|<blockquote\b[^>]*\btype\s*=\s*["']?cite|\bid\s*=\s*["']?(divRplyFwdMsg|appendonsend)\b/i;

/** Real HTML (a plain text mail that only has <br> line breaks is shown as text). */
function looksHtml_(body) {
  return /<(html|body|div|p|table|span|font|img|a)\b/i.test(String(body || ''));
}

/**
 * Removes everything that could run or load code. The page shows the result inside a sandboxed frame that
 * cannot run scripts and loads nothing from the internet unless the person asks - this is a second wall.
 */
function sanitizeHtml_(html) {
  let s = String(html || '');
  s = s.replace(/<!--[\s\S]*?-->/g, '');
  s = s.replace(/<(script|iframe|object|embed|applet|frameset|noscript|template|svg|math)\b[\s\S]*?<\/\1\s*>/gi, '');
  s = s.replace(/<\/?(script|iframe|object|embed|applet|frame|frameset|form|input|button|select|textarea|option|meta|link|base|noscript|template|svg|math|portal)\b[^>]*>/gi, '');
  s = s.replace(/<[a-z][^>]*>/gi, tag => tag
    .replace(/\s(on[a-z]+|formaction|srcdoc|srcset|ping|http-equiv)\s*=\s*("[^"]*"|'[^']*'|[^\s>]+)/gi, '')
    .replace(/\b(href|src|background|action|poster|xlink:href|dynsrc|lowsrc|cite|longdesc)\s*=\s*("([^"]*)"|'([^']*)'|([^\s>]+))/gi,
      (all, name, v, dq, sq, bare) => badUrl_(dq !== undefined ? dq : sq !== undefined ? sq : bare) ? name + '="#blocked"' : all));
  s = s.replace(/<a\b/gi, '<a target="_blank" rel="noopener noreferrer"');
  return s;
}

/** A link / picture address that could run code or read local data (also when hidden with &#..; or spaces). */
function badUrl_(value) {
  const v = String(value || '')
    .replace(/&#x([0-9a-f]+);?/gi, (m, h) => String.fromCharCode(parseInt(h, 16)))
    .replace(/&#(\d+);?/g, (m, d) => String.fromCharCode(Number(d)))
    .replace(/&colon;/gi, ':').replace(/&(tab|newline);/gi, '')
    .replace(/[\u0000-\u0020\u007F-\u00A0]/g, '').toLowerCase();
  return /^(javascript|vbscript|livescript|file|filesystem|blob|data(?!:image\/(png|jpe?g|gif|webp|bmp)[;,])):/.test(v);
}

/**
 * Inline pictures of a mail from its raw source: {map: {content-id: data URI}, skipped}. Only base64 image parts
 * (that is how mail programs send them); at most `max` characters of pictures per mail.
 */
function cidImages_(raw, max) {
  const map = Object.create(null);
  let total = 0, skipped = 0;
  const re = /Content-ID:\s*<([^>\r\n]+)>/gi;
  let hit;
  while ((hit = re.exec(raw))) {
    const id = hit[1].trim().toLowerCase();
    if (map[id]) continue;
    const start = raw.lastIndexOf('\n--', hit.index);
    const headEnd = raw.slice(hit.index).search(/\r?\n\r?\n/);
    if (start < 0 || headEnd < 0) continue;
    const head = raw.slice(start, hit.index + headEnd);
    const type = (/Content-Type:\s*([\w.+-]+\/[\w.+-]+)/i.exec(head) || [])[1];
    if (!type || !/^image\/(png|jpe?g|gif|webp|bmp)$/i.test(type) || !/Content-Transfer-Encoding:\s*base64/i.test(head)) continue;
    const bodyStart = hit.index + headEnd + raw.slice(hit.index + headEnd).match(/^\r?\n\r?\n/)[0].length;
    let bodyEnd = raw.indexOf('\n--', bodyStart);
    if (bodyEnd < 0) bodyEnd = raw.length;
    const data = raw.slice(bodyStart, bodyEnd).replace(/[^A-Za-z0-9+\/=]/g, '');
    if (total + data.length > max) { skipped++; continue; }
    total += data.length;
    map[id] = 'data:' + type.toLowerCase() + ';base64,' + data;
  }
  return {map: map, skipped: skipped};
}

/** Files that run code when opened: never sent by the page (the mail account can still get them in Gmail). */
function blockedFile_(name) {
  const ext = (String(name || '').toLowerCase().match(/\.([a-z0-9-]+)\s*$/) || [])[1] || '';
  return BLOCKED_EXT.indexOf(ext) >= 0;
}


// ================================================================ security helpers
/** Errors for the page: a code (translated in the browser) + optional detail. Never internal details. */
function err_(code, detail) {
  return new Error(code + (detail ? '|' + detail : ''));
}

/** Exact company domain: "a@monotos.biz" yes; "a@monotos.biz.evil.com", "a@xmonotos.biz" no. */
function domainAllowed_(email) {
  const parts = String(email || '').split('@');
  return parts.length === 2 && !!parts[0] && ALLOWED_DOMAINS.indexOf(parts[1]) >= 0;
}

function validId_(id) {
  id = String(id == null ? '' : id);
  if (!/^[A-Za-z0-9_-]{1,64}$/.test(id)) throw err_('E_BAD_INPUT');
  return id;
}

/** Note text: no control characters (except new line / tab), at most MAX_NOTE characters. */
function cleanNote_(note) {
  return String(note == null ? '' : note).replace(/[\u0000-\u0008\u000B\u000C\u000E-\u001F\u007F]/g, '').slice(0, MAX_NOTE);
}

/**
 * At most `max` calls of one kind per person per `seconds` (stops a person - or a stolen session - from pulling
 * everything quickly). The mail account itself is not limited.
 */
function rate_(me, kind, max, seconds) {
  if (me.owner) return;
  const cache = CacheService.getScriptCache();
  const key = 'rl:' + kind + ':' + me.email + ':' + Math.floor(Date.now() / 1000 / seconds);
  const n = Number(cache.get(key) || 0);
  if (n >= max) {
    security_(me.email, 'quá nhanh: ' + kind);
    throw err_('E_RATE');
  }
  cache.put(key, String(n + 1), seconds + 5);
}

/** Refused attempts -> "Bảo mật" tab (the same person + reason at most once per 10 minutes). */
function security_(email, reason) {
  try {
    const cache = CacheService.getScriptCache();
    const key = 'sec:' + (email || '-') + ':' + reason;
    if (cache.get(key)) return;
    cache.put(key, '1', 600);
    const ss = SpreadsheetApp.getActive();
    const sh = ss.getSheetByName(TAB.SECURITY) || tab_(ss, TAB.SECURITY, ['Thời gian', 'Tài khoản', 'Lý do']);
    sh.getRange(sh.getLastRow() + 1, 1, 1, 3).setValues([[new Date(), safe_(email || '(không rõ)'), safe_(reason)]]);
    if (sh.getLastRow() > 5000) sh.deleteRows(2, 500);
  } catch (e) {
    // logging must never open the door: the caller still refuses
  }
}


// ================================================================ log
function log_(what, changed, total, seconds, note) {
  const ss = SpreadsheetApp.getActive();
  const sh = ss.getSheetByName(TAB.LOG);
  if (!sh) return;
  sh.getRange(sh.getLastRow() + 1, 1, 1, 6).setValues([[new Date(), what, changed, total, seconds, safe_(note)]]);
  if (sh.getLastRow() > 1200) sh.deleteRows(2, 200);  // keep the log short
}
