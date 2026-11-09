/**
 * Content script – lấy metadata sheet từ Google Sheets
 */
(function () {
  function getSpreadsheetId() {
    const m = location.pathname.match(/\/spreadsheets\/d\/([a-zA-Z0-9-_]+)/);
    return m ? m[1] : null;
  }

  function getActiveGid() {
    const hash = location.hash || '';
    const m = hash.match(/gid=(\d+)/);
    if (m) return m[1];
    const params = new URLSearchParams(location.search);
    return params.get('gid') || '0';
  }

  /** Parse nhiều pattern metadata Google embeds trong HTML */
  function getSheetsFromPageSource() {
    const html = document.documentElement.innerHTML;
    const map = new Map(); // gid -> name

    function add(gid, title) {
      if (!gid) return;
      gid = String(gid);
      title = String(title || '')
        .replace(/\\"/g, '"')
        .replace(/\\u([0-9a-fA-F]{4})/g, (_, c) =>
          String.fromCharCode(parseInt(c, 16))
        )
        .replace(/\\\\/g, '\\')
        .trim();
      if (!title) return;
      // keep first non-empty name
      if (!map.has(gid) || !map.get(gid)) map.set(gid, title);
    }

    const patterns = [
      // {"sheetId":123,"title":"Name"
      /\{"sheetId"\s*:\s*(\d+)\s*,\s*"title"\s*:\s*"((?:\\.|[^"\\])*)"/g,
      // "title":"Name","sheetId":123
      /"title"\s*:\s*"((?:\\.|[^"\\])*)"\s*,\s*"sheetId"\s*:\s*(\d+)/g,
      // "name":"Name","sheetId":123
      /"name"\s*:\s*"((?:\\.|[^"\\])*)"\s*,\s*"sheetId"\s*:\s*(\d+)/g,
      // sheetId first then name
      /"sheetId"\s*:\s*(\d+)[^}]{0,200}?"(?:title|name)"\s*:\s*"((?:\\.|[^"\\])*)"/g,
    ];

    for (const re of patterns) {
      let m;
      // reset lastIndex
      re.lastIndex = 0;
      while ((m = re.exec(html)) !== null) {
        // figure out which group is gid vs title based on pattern
        if (/sheetId"\s*:\s*\(\\d\+\)/.test(re.source) && re.source.indexOf('sheetId') < re.source.indexOf('title') || re.source.indexOf('sheetId') < re.source.indexOf('name')) {
          // gid is group 1, title group 2  -- for patterns starting with sheetId
          if (re.source.startsWith('\\{"sheetId') || re.source.startsWith('"sheetId')) {
            add(m[1], m[2]);
          } else if (re.source.includes('title') && re.source.indexOf('title') < re.source.indexOf('sheetId')) {
            add(m[2], m[1]);
          } else if (re.source.includes('"name"')) {
            add(m[2], m[1]);
          } else {
            add(m[1], m[2]);
          }
        } else {
          // heuristic: numeric group is gid
          if (/^\d+$/.test(m[1])) add(m[1], m[2]);
          else add(m[2], m[1]);
        }
      }
    }

    // Broader fallback: any "sheetId":N near a quoted name within 300 chars
    const broad = /"sheetId"\s*:\s*(\d+)/g;
    let bm;
    while ((bm = broad.exec(html)) !== null) {
      const gid = bm[1];
      if (map.has(gid)) continue;
      const start = Math.max(0, bm.index - 250);
      const end = Math.min(html.length, bm.index + 250);
      const window = html.slice(start, end);
      const nameMatch =
        window.match(/"(?:title|name)"\s*:\s*"((?:\\.|[^"\\])*)"/) ||
        window.match(/"((?:\\.|[^"\\]){1,60})"\s*,\s*"sheetId"/);
      if (nameMatch) add(gid, nameMatch[1]);
    }

    return [...map.entries()].map(([gid, name]) => ({ name, gid }));
  }

  function getSheetTabsFromDom() {
    const tabs = [];
    const seen = new Set();

    // Try multiple selectors used by Google Sheets over time
    const nodes = document.querySelectorAll(
      [
        '.docs-sheet-tab',
        '.docs-sheet-tab-name',
        '[role="tablist"] [role="tab"]',
        'div.grid-bottom-bar div[aria-label]',
        'div[id^="sheet-button"]',
        '.docs-sheet-container .docs-sheet-tab'
      ].join(',')
    );

    nodes.forEach((el) => {
      let name =
        el.getAttribute('aria-label') ||
        (el.classList.contains('docs-sheet-tab-name') ? el.textContent : null) ||
        (el.querySelector && el.querySelector('.docs-sheet-tab-name')
          ? el.querySelector('.docs-sheet-tab-name').textContent
          : null) ||
        el.textContent ||
        '';
      name = String(name)
        .replace(/\s+/g, ' ')
        .replace(/\s*tab$/i, '')
        .trim();
      if (!name || name.length > 80 || seen.has(name)) return;
      seen.add(name);

      let gid = null;
      // walk up a few levels looking for id / data attributes with numbers
      let cur = el;
      for (let i = 0; i < 4 && cur; i++) {
        const id = cur.getAttribute('id') || cur.getAttribute('data-id') || cur.getAttribute('data-sheet-id') || '';
        const gm = String(id).match(/(\d{3,})/);
        if (gm) {
          gid = gm[1];
          break;
        }
        cur = cur.parentElement;
      }
      tabs.push({ name, gid });
    });
    return tabs;
  }

  /**
   * Last resort: switch through hash? too invasive.
   * Instead expose raw list for popup to decide.
   */
  chrome.runtime.onMessage.addListener((msg, sender, sendResponse) => {
    if (msg.action === 'getSheetInfo') {
      const spreadsheetId = getSpreadsheetId();
      const activeGid = String(getActiveGid());

      let sheets = getSheetsFromPageSource();
      const domSheets = getSheetTabsFromDom();

      // Merge: prefer page-source (has gid), fill names from DOM
      const byGid = new Map();
      const byName = new Map();

      sheets.forEach((s) => {
        if (s.gid) byGid.set(String(s.gid), s);
        if (s.name) byName.set(s.name.trim().toUpperCase(), s);
      });

      domSheets.forEach((s) => {
        const key = (s.name || '').trim().toUpperCase();
        if (!key) return;
        if (s.gid && !byGid.has(String(s.gid))) {
          byGid.set(String(s.gid), s);
        }
        if (!byName.has(key)) {
          byName.set(key, s);
        } else if (s.gid && !byName.get(key).gid) {
          byName.get(key).gid = s.gid;
        }
      });

      // Build final list
      const final = [];
      const seenG = new Set();
      const seenN = new Set();
      for (const s of [...byGid.values(), ...byName.values()]) {
        const g = s.gid ? String(s.gid) : null;
        const n = (s.name || '').trim();
        if (g && seenG.has(g)) continue;
        if (!g && n && seenN.has(n.toUpperCase())) continue;
        if (g) seenG.add(g);
        if (n) seenN.add(n.toUpperCase());
        final.push({ name: n || '(unnamed)', gid: g });
      }

      if (activeGid && !final.some((s) => String(s.gid) === activeGid)) {
        final.unshift({ name: '(sheet đang mở)', gid: activeGid });
      }

      sendResponse({
        ok: true,
        spreadsheetId,
        activeGid,
        sheets: final,
        url: location.href,
        debug: {
          fromSource: sheets.length,
          fromDom: domSheets.length,
          merged: final.length
        }
      });
      return true;
    }
    return false;
  });
})();
