// Macaron – map a JAN list against the product table on the current page,
// show the result as a filterable table, copy (filtered) rows as TSV.
// Injected by the DAITO Tools menu; running it again toggles the panel.
(() => {
  const ROOT_ID = "daito-macaron-root";
  const existing = document.getElementById(ROOT_ID);
  if (existing) {
    existing.remove();
    return;
  }

  const HEAD_JAN = "JANコード";
  const HEAD_MAKER = "メーカー名";
  const HEAD_IMAGE = "画像";
  const IMG_CELL_CLASS = "product_img_num";

  const ST_PRICE = "Đăng ký giá";
  const ST_NEW = "Đăng ký mới";
  const IMG_YES = "Đã có hình";
  const IMG_NO = "Chưa có hình";
  const BLANK_LABEL = "(Trống)";

  // A table counts as a product table when its header has one of these words
  // (or it has td.product_img_num cells).
  const KNOWN_HEADS = [
    HEAD_JAN,
    HEAD_MAKER,
    "商品コード",
    "商品名",
    "品番",
    "型番",
    "発注",
    "マカロン",
    "コード",
  ];
  const MIN_TOKEN = 4; // parts of a cell shorter than this are not indexed (avoid matching "1", "OK"...)

  // Result columns. `filter: true` → Excel-style filter in the header.
  // TSV keeps the old order (Input, Status, Maker, Image) and adds 2 columns at the end.
  const COLUMNS = [
    { key: "line", label: "#", tsv: null, filter: false, num: true },
    { key: "input", label: "Mã nhập", tsv: "Input", filter: true, mono: true },
    { key: "status", label: "Trạng thái", tsv: "Mapping Status", filter: true },
    { key: "maker", label: "メーカー名", tsv: "Manufacturer", filter: true },
    { key: "image", label: "Hình", tsv: "Image Status", filter: true },
    { key: "matchCol", label: "Khớp cột", tsv: "Matched Column", filter: true },
    {
      key: "jan",
      label: "JAN (trang)",
      tsv: "JAN Code",
      filter: true,
      mono: true,
    },
  ];

  const clean = (s) =>
    String(s ?? "")
      .replace(/\s+/g, " ")
      .trim();
  // Compare codes on half-width, upper-case text without spaces (full-width → normal).
  const normKey = (s) =>
    String(s ?? "")
      .normalize("NFKC")
      .toUpperCase()
      .replace(/\s+/g, "");
  // Looser key: also ignore hyphens / dots / underscores (ABC-123 = ABC123).
  const looseKey = (s) => normKey(s).replace(/[-‐‑–—−_.]/g, "");
  const normHead = (s) => clean(s).normalize("NFKC").replace(/\s+/g, "");
  const esc = (s) =>
    String(s ?? "").replace(
      /[&<>"']/g,
      (c) =>
        ({
          "&": "&amp;",
          "<": "&lt;",
          ">": "&gt;",
          '"': "&quot;",
          "'": "&#39;",
        })[c],
    );

  // ---------- Table parsing ----------
  function allDocuments() {
    const docs = [document];
    for (const frame of document.querySelectorAll("iframe, frame")) {
      try {
        if (frame.contentDocument) docs.push(frame.contentDocument);
      } catch (_) {} // cross-origin frame
    }
    return docs;
  }

  // Text of a cell, ignoring cells that only wrap another (layout) table.
  const cellText = (c) => (c.querySelector("table") ? "" : c.textContent);

  function findHeaderRow(table) {
    const wants = KNOWN_HEADS.map(normHead);
    for (const row of table.rows) {
      const texts = [...row.cells].map((c) => normHead(cellText(c)));
      if (texts.some((t) => wants.some((w) => t.includes(w)))) return row;
    }
    return null;
  }

  function colIndex(headerRow, label) {
    const want = normHead(label);
    const cells = [...headerRow.cells].map((c) => normHead(cellText(c)));
    let idx = cells.findIndex((t) => t === want);
    if (idx === -1) idx = cells.findIndex((t) => t.includes(want));
    return idx;
  }

  // Visible text of a cell + values typed in its inputs.
  function cellValues(cell) {
    const vals = [cell.textContent];
    for (const el of cell.querySelectorAll("input, textarea")) {
      if (
        !/^(hidden|checkbox|radio|button|submit|image)$/i.test(el.type) &&
        el.value
      )
        vals.push(el.value);
    }
    return vals;
  }

  /**
   * Index EVERY cell of every product table, so any code (JAN, 商品コード,
   * マカロンコード, 発注コード, ...) can be looked up.
   *   exact: whole cell value   token: parts of a cell split on space / , 、 ; |
   *   loose: whole cell value without - . _
   * Each key → [{ product, col }] (one entry per product row).
   */
  function readTables() {
    const index = { exact: new Map(), token: new Map(), loose: new Map() };
    const add = (map, key, hit) => {
      if (!key) return;
      const list = map.get(key);
      if (!list) map.set(key, [hit]);
      else if (!list.some((h) => h.product === hit.product)) list.push(hit);
    };
    let tableCount = 0;
    let productCount = 0;

    for (const doc of allDocuments()) {
      for (const table of doc.querySelectorAll("table")) {
        if (table.closest("#" + ROOT_ID)) continue;
        const header = findHeaderRow(table);
        if (!header && !table.querySelector("td." + IMG_CELL_CLASS)) continue;
        const labels = header
          ? [...header.cells].map((c) => clean(cellText(c)))
          : [];
        const idx = (label) => (header ? colIndex(header, label) : -1);
        const janIdx = idx(HEAD_JAN);
        const makerIdx = idx(HEAD_MAKER);
        const imgIdx = idx(HEAD_IMAGE);
        let rowsHere = 0;

        for (const row of table.rows) {
          if (
            row === header ||
            (row.querySelector("th") && !row.querySelector("td"))
          )
            continue;
          const cells = [...row.cells];
          const text = (i) =>
            i >= 0 && cells[i] ? clean(cells[i].textContent) : "";
          const imgCell =
            row.querySelector("td." + IMG_CELL_CLASS) ||
            (imgIdx >= 0 ? cells[imgIdx] : null);
          const product = {
            jan: text(janIdx),
            maker: text(makerIdx),
            hasImage: !!imgCell?.querySelector('img[src]:not([src=""])'),
          };

          let indexed = false;
          cells.forEach((cell, ci) => {
            if (cell === imgCell || cell.querySelector("table")) return;
            const hit = { product, col: labels[ci] || `Cột ${ci + 1}` };
            for (const raw of cellValues(cell)) {
              const full = normKey(raw);
              if (!full) continue;
              indexed = true;
              add(index.exact, full, hit);
              add(index.loose, looseKey(raw), hit);
              for (const part of String(raw)
                .normalize("NFKC")
                .toUpperCase()
                .split(/[\s/,、;|]+/)) {
                if (part.length >= MIN_TOKEN && part !== full)
                  add(index.token, part, hit);
              }
            }
          });
          if (indexed) rowsHere += 1;
        }
        if (rowsHere) {
          tableCount += 1;
          productCount += rowsHere;
        }
      }
    }
    return { index, tableCount, productCount };
  }

  // Exact cell value first, then a part of a cell, then ignoring - . _
  function lookup(index, value) {
    return (
      index.exact.get(normKey(value)) ||
      index.token.get(normKey(value)) ||
      index.loose.get(looseKey(value)) ||
      null
    );
  }

  // ---------- Mapping ----------
  // Each line = one product. A line may have several values separated by TAB
  // (several columns pasted from Excel): the first value that matches wins.
  function runMapping(inputText) {
    const lines = String(inputText).replace(/\r/g, "").split("\n");
    while (lines.length && !lines[lines.length - 1].trim()) lines.pop(); // trailing blank lines

    const { index, tableCount, productCount } = readTables();
    if (!tableCount)
      throw new Error(
        `Không tìm thấy bảng sản phẩm trên trang (cần bảng có tiêu đề như ${HEAD_JAN}, ${HEAD_MAKER}, 商品コード...).`,
      );

    const rows = lines.map((line, i) => {
      const values = line.split("\t").map(clean).filter(Boolean);
      const base = {
        line: i + 1,
        input: values.join(" | "),
        status: "",
        maker: "",
        image: "",
        matchCol: "",
        jan: "",
        hits: 0,
      };
      if (!values.length) return base; // blank line keeps alignment
      for (const v of values) {
        const hits = lookup(index, v);
        if (!hits) continue;
        const { product, col } = hits[0]; // several products → take the first one on the page
        return {
          ...base,
          status: ST_PRICE,
          maker: product.maker,
          image: product.hasImage ? IMG_YES : IMG_NO,
          matchCol: col,
          jan: product.jan,
          hits: hits.length,
        };
      }
      return { ...base, status: ST_NEW };
    });
    return { rows, tableCount, foundOnPage: productCount };
  }

  async function copyText(text) {
    try {
      if (navigator.clipboard && window.isSecureContext) {
        await navigator.clipboard.writeText(text);
        return true;
      }
    } catch (_) {}
    // Fallback for http:// pages or when the Clipboard API is blocked
    const ta = document.createElement("textarea");
    ta.value = text;
    ta.style.cssText = "position:fixed;top:-1000px;left:-1000px;opacity:0;";
    document.body.appendChild(ta);
    ta.select();
    let ok = false;
    try {
      ok = document.execCommand("copy");
    } catch (_) {}
    ta.remove();
    return ok;
  }

  // ---------- State ----------
  let allRows = [];
  const filters = {}; // key → Set of allowed values (missing = no filter)
  let sort = { key: "line", dir: 1 };
  let openMenuKey = null;

  const rowPasses = (row, exceptKey) =>
    Object.entries(filters).every(
      ([key, set]) => key === exceptKey || set.has(row[key]),
    );

  function visibleRows() {
    const col = COLUMNS.find((c) => c.key === sort.key);
    return allRows
      .filter((r) => rowPasses(r))
      .sort((a, b) => {
        const x = a[sort.key];
        const y = b[sort.key];
        const cmp = col?.num
          ? x - y
          : String(x).localeCompare(String(y), "ja", { numeric: true });
        return cmp * sort.dir || a.line - b.line;
      });
  }

  // ---------- UI ----------
  const host = document.createElement("div");
  host.id = ROOT_ID;
  host.style.cssText = "position:fixed;top:16px;right:16px;z-index:2147483647;";
  const root = host.attachShadow({ mode: "open" });
  root.innerHTML = `
    <style>
      *{box-sizing:border-box;margin:0;padding:0}
      .panel{width:360px;max-width:calc(100vw - 32px);background:#fff;color:#1f2937;border:1px solid #e5e7eb;border-radius:12px;
        box-shadow:0 12px 32px rgba(0,0,0,.18);font:13px/1.45 "Segoe UI",Arial,sans-serif;overflow:hidden;display:flex;flex-direction:column;max-height:calc(100vh - 32px)}

      header{display:flex;align-items:center;gap:8px;padding:10px 12px;background:#fdf2f8;border-bottom:1px solid #fbcfe8;cursor:move;user-select:none;flex:none}
      header b{flex:1;font-size:14px;color:#9d174d}
      .x{border:0;background:none;font-size:18px;line-height:1;color:#9d174d;cursor:pointer;padding:2px 6px;border-radius:6px}
      .x:hover{background:#fce7f3}
      .body{padding:12px;overflow:auto;display:flex;flex-direction:column;gap:8px;min-height:0}
      label.lbl{font-weight:600;font-size:12px}
      textarea{width:100%;height:170px;resize:vertical;border:1px solid #d1d5db;border-radius:8px;padding:8px;
        font:12px/1.5 Consolas,monospace;color:#111827;background:#fff;outline:none}
      .wide textarea{height:70px}
      textarea:focus,input[type=search]:focus{border-color:#db2777;box-shadow:0 0 0 2px rgba(219,39,119,.15)}
      button{font:600 12px "Segoe UI",Arial,sans-serif;cursor:pointer}
      .btn{border:1px solid #d1d5db;border-radius:8px;padding:7px 10px;background:#fff;color:#374151}
      .btn:hover{background:#f9fafb}
      .btn.primary{border-color:#db2777;background:#db2777;color:#fff}
      .btn.primary:hover{background:#be185d}
      .btn:disabled{opacity:.5;cursor:default}
      .row{display:flex;gap:8px;align-items:center;flex-wrap:wrap}
      .grow{flex:1}
      .status{font-size:12px;padding:7px 9px;border-radius:8px;background:#f9fafb;color:#374151}
      .status.error{background:#fef2f2;color:#991b1b}
      .status.good{background:#f0fdf4;color:#166534}
      .chips{display:flex;gap:6px;flex-wrap:wrap}
      .chip{border:1px solid #e5e7eb;border-radius:999px;padding:4px 10px;background:#fff;color:#374151;font-weight:600}
      .chip b{margin-left:4px}
      .chip.price{border-color:#bfdbfe;color:#1d4ed8}
      .chip.new{border-color:#fde68a;color:#b45309}
      .chip.yes{border-color:#bbf7d0;color:#15803d}
      .chip.no{border-color:#fecaca;color:#b91c1c}
      .chip.on{box-shadow:inset 0 0 0 2px currentColor}
      .tablewrap{border:1px solid #e5e7eb;border-radius:8px;overflow:auto;max-height:52vh;min-height:80px}
      table{border-collapse:collapse;width:100%;font-size:12px}
      th{position:sticky;top:0;background:#f9fafb;border-bottom:1px solid #e5e7eb;text-align:left;padding:6px 8px;white-space:nowrap;z-index:1}
      th .h{display:flex;align-items:center;gap:4px}
      th .t{cursor:pointer;flex:1}
      th .arrow{color:#9ca3af;font-size:10px}
      .fbtn{border:1px solid #d1d5db;background:#fff;border-radius:5px;padding:0 5px;font-size:11px;line-height:18px;color:#6b7280}
      .fbtn.active{background:#db2777;border-color:#db2777;color:#fff}
      td{padding:5px 8px;border-bottom:1px solid #f3f4f6;white-space:nowrap}
      td.num{color:#9ca3af;text-align:right}
      td.mono{font-family:Consolas,monospace}
      .hits{display:inline-block;margin-left:6px;padding:0 6px;border-radius:999px;background:#fef3c7;color:#b45309;font:600 10px "Segoe UI",Arial,sans-serif}
      .panel.wide{width:920px}
      tr:hover td{background:#fdf2f8}
      .tag{display:inline-block;padding:1px 8px;border-radius:999px;font-size:11px;font-weight:600}
      .tag.price{background:#dbeafe;color:#1d4ed8}
      .tag.new{background:#fef3c7;color:#b45309}
      .tag.yes{background:#dcfce7;color:#15803d}
      .tag.no{background:#fee2e2;color:#b91c1c}
      .empty{padding:16px;text-align:center;color:#9ca3af}
      .opt{display:flex;align-items:center;gap:5px;font-size:12px;color:#4b5563}
      .muted{color:#6b7280;font-size:12px}
      /* filter menu */
      .menu{position:fixed;width:240px;background:#fff;border:1px solid #d1d5db;border-radius:10px;box-shadow:0 10px 28px rgba(0,0,0,.2);
        padding:8px;z-index:5;display:flex;flex-direction:column;gap:6px;font-size:12px}
      .menu .sortbtn{text-align:left;border:0;background:none;padding:5px 6px;border-radius:6px;color:#374151;font-weight:500}
      .menu .sortbtn:hover{background:#f3f4f6}
      .menu hr{border:0;border-top:1px solid #e5e7eb}
      .menu input[type=search]{width:100%;border:1px solid #d1d5db;border-radius:6px;padding:5px 7px;font-size:12px;outline:none}
      .menu .list{max-height:200px;overflow:auto;border:1px solid #f3f4f6;border-radius:6px;padding:4px}
      .menu .list label{display:flex;align-items:center;gap:6px;padding:3px 4px;border-radius:4px;cursor:pointer;white-space:nowrap}
      .menu .list label:hover{background:#f9fafb}
      .menu .list .cnt{margin-left:auto;color:#9ca3af}
      .menu .list .all{font-weight:600;border-bottom:1px solid #f3f4f6;margin-bottom:2px}
      .hidden{display:none!important}
    </style>
    <div class="panel" id="panel">
      <header id="drag"><b>Macaron Mapping</b><button class="x" id="close" title="Đóng">×</button></header>
      <div class="body">
        <label class="lbl" for="jans">Dán mã cần tìm </label>
        <textarea id="jans" spellcheck="false" placeholder="4901234567890&#10;ABC-12345&#10;MC0001234&#10;... (dán nhiều cột từ Excel cũng được: khớp cột nào lấy cột đó)"></textarea>
        <button class="btn primary" id="run">Run Mapping</button>
        <div class="status" id="status">Tìm sản phẩm trên hệ thống trước, rồi dán danh sách mã và bấm Run Mapping. Mã được so với MỌI cột của bảng.</div>

        <section id="results" class="hidden" style="display:flex;flex-direction:column;gap:8px">
          <div class="chips" id="chips"></div>
          <div class="tablewrap"><table><thead><tr id="thead"></tr></thead><tbody id="tbody"></tbody></table></div>
          <div class="row">
            <span class="muted grow" id="count"></span>
            <button class="btn" id="clearFilters">Xóa lọc</button>
          </div>
          <div class="row">
            <label class="opt grow"><input type="checkbox" id="withHeader"> Kèm dòng tiêu đề</label>
            <button class="btn" id="copyAll" title="Copy tất cả theo thứ tự đã dán – dán thẳng cạnh cột mã gốc">Copy tất cả</button>
            <button class="btn primary" id="copyFiltered">Copy dòng đang hiển thị</button>
          </div>
        </section>
      </div>
      <div class="menu hidden" id="menu"></div>
    </div>`;
  document.documentElement.appendChild(host);

  const $ = (id) => root.getElementById(id);
  const setStatus = (text, type = "") => {
    $("status").textContent = text;
    $("status").className = "status " + type;
  };

  // Keep the host page's keyboard shortcuts away from our inputs.
  for (const ev of ["keydown", "keyup", "keypress", "copy", "cut", "paste"]) {
    host.addEventListener(ev, (e) => e.stopPropagation());
  }

  const tagClass = {
    [ST_PRICE]: "price",
    [ST_NEW]: "new",
    [IMG_YES]: "yes",
    [IMG_NO]: "no",
  };
  const cellHtml = (key, row) => {
    const value = row[key];
    if ((key === "status" || key === "image") && tagClass[value])
      return `<span class="tag ${tagClass[value]}">${esc(value)}</span>`;
    if (key === "input" && row.hits > 1)
      return `${esc(value)}<span class="hits" title="Khớp ${row.hits} sản phẩm – đang lấy sản phẩm đầu tiên trên trang">×${row.hits}</span>`;
    return esc(value);
  };

  // ---------- Render ----------
  function renderHeader() {
    $("thead").innerHTML = COLUMNS.map((c) => {
      const arrow = sort.key === c.key ? (sort.dir > 0 ? "▲" : "▼") : "";
      const fbtn = c.filter
        ? `<button class="fbtn ${filters[c.key] ? "active" : ""}" data-filter="${c.key}" title="Lọc">▾</button>`
        : "";
      return `<th><div class="h"><span class="t" data-sort="${c.key}">${esc(c.label)} <span class="arrow">${arrow}</span></span>${fbtn}</div></th>`;
    }).join("");
  }

  function renderChips() {
    const count = (key, val) => allRows.filter((r) => r[key] === val).length;
    const chip = (cls, key, val) => {
      const on =
        filters[key] && filters[key].size === 1 && filters[key].has(val);
      return `<button class="chip ${cls} ${on ? "on" : ""}" data-chip-key="${key}" data-chip-val="${esc(val)}">${esc(val)}<b>${count(key, val)}</b></button>`;
    };
    $("chips").innerHTML =
      chip("price", "status", ST_PRICE) +
      chip("new", "status", ST_NEW) +
      chip("yes", "image", IMG_YES) +
      chip("no", "image", IMG_NO);
  }

  function renderBody() {
    const rows = visibleRows();
    $("tbody").innerHTML = rows.length
      ? rows
          .map(
            (r) =>
              `<tr>${COLUMNS.map(
                (c) =>
                  `<td class="${c.num ? "num" : ""} ${c.mono ? "mono" : ""}">${cellHtml(c.key, r)}</td>`,
              ).join("")}</tr>`,
          )
          .join("")
      : `<tr><td class="empty" colspan="${COLUMNS.length}">Không có dòng nào khớp bộ lọc.</td></tr>`;
    const active = Object.keys(filters).length;
    $("count").textContent =
      `Hiển thị ${rows.length} / ${allRows.length} dòng${active ? ` · đang lọc ${active} cột` : ""}`;
    $("clearFilters").disabled = !active;
  }

  function render() {
    renderHeader();
    renderChips();
    renderBody();
  }

  // ---------- Filter menu (Excel-like) ----------
  function openMenu(key, anchor) {
    openMenuKey = key;
    const menu = $("menu");
    // Values available given the OTHER columns' filters (like Excel)
    const counts = new Map();
    for (const r of allRows)
      if (rowPasses(r, key)) counts.set(r[key], (counts.get(r[key]) || 0) + 1);
    const values = [...counts.keys()].sort((a, b) =>
      a === ""
        ? 1
        : b === ""
          ? -1
          : String(a).localeCompare(String(b), "ja", { numeric: true }),
    );
    const indexOf = new Map(values.map((v, i) => [v, i]));
    const current = filters[key];
    const checked = new Set(values.filter((v) => !current || current.has(v)));

    menu.innerHTML = `
      <button class="sortbtn" data-dir="1">↑ Sắp xếp A → Z</button>
      <button class="sortbtn" data-dir="-1">↓ Sắp xếp Z → A</button>
      <hr>
      <input type="search" id="fsearch" placeholder="Tìm giá trị...">
      <div class="list" id="flist"></div>
      <div class="row">
        <button class="btn" id="fclear">Bỏ lọc cột</button>
        <span class="grow"></span>
        <button class="btn" id="fcancel">Hủy</button>
        <button class="btn primary" id="fok">OK</button>
      </div>`;

    const list = menu.querySelector("#flist");
    const search = menu.querySelector("#fsearch");
    const shown = () => {
      const q = search.value.trim().toLowerCase();
      return values.filter(
        (v) =>
          !q || (v === "" ? BLANK_LABEL : String(v)).toLowerCase().includes(q),
      );
    };
    const drawList = () => {
      const vis = shown();
      const allOn = vis.length > 0 && vis.every((v) => checked.has(v));
      list.innerHTML =
        `<label class="all"><input type="checkbox" data-all ${allOn ? "checked" : ""}> (Chọn tất cả)</label>` +
        vis
          .map(
            (v) =>
              `<label><input type="checkbox" data-i="${indexOf.get(v)}"${checked.has(v) ? "checked" : ""}> ${esc(v === "" ? BLANK_LABEL : v)}<span class="cnt">${counts.get(v)}</span></label>`,
          )
          .join("");
    };
    drawList();

    search.addEventListener("input", drawList);
    list.addEventListener("change", (e) => {
      const box = e.target;
      if (box.hasAttribute("data-all")) {
        for (const v of shown())
          box.checked ? checked.add(v) : checked.delete(v);
      } else {
        const v = values[Number(box.dataset.i)];
        box.checked ? checked.add(v) : checked.delete(v);
      }
      drawList();
    });
    menu.querySelectorAll(".sortbtn").forEach((b) =>
      b.addEventListener("click", () => {
        sort = { key, dir: Number(b.dataset.dir) };
        closeMenu();
        render();
      }),
    );
    menu.querySelector("#fclear").addEventListener("click", () => {
      delete filters[key];
      closeMenu();
      render();
    });
    menu.querySelector("#fcancel").addEventListener("click", closeMenu);
    menu.querySelector("#fok").addEventListener("click", () => {
      // When searching, Excel keeps only the matching ticked values
      const pool = search.value.trim() ? shown() : values;
      const keep = new Set(pool.filter((v) => checked.has(v)));
      if (keep.size === values.length) delete filters[key];
      else filters[key] = keep;
      closeMenu();
      render();
    });

    // Position under the header button, kept inside the viewport
    menu.classList.remove("hidden");
    const a = anchor.getBoundingClientRect();
    const w = menu.offsetWidth;
    const h = menu.offsetHeight;
    menu.style.left =
      Math.max(8, Math.min(a.left, window.innerWidth - w - 8)) + "px";
    menu.style.top =
      Math.max(8, Math.min(a.bottom + 4, window.innerHeight - h - 8)) + "px";
    search.focus();
  }

  function closeMenu() {
    openMenuKey = null;
    $("menu").classList.add("hidden");
  }

  // ---------- Events ----------
  $("close").addEventListener("click", () => host.remove());

  $("thead").addEventListener("click", (e) => {
    const fb = e.target.closest("[data-filter]");
    if (fb) {
      e.stopPropagation();
      if (openMenuKey === fb.dataset.filter) closeMenu();
      else openMenu(fb.dataset.filter, fb);
      return;
    }
    const s = e.target.closest("[data-sort]");
    if (s) {
      const key = s.dataset.sort;
      sort = { key, dir: sort.key === key ? -sort.dir : 1 };
      render();
    }
  });

  $("chips").addEventListener("click", (e) => {
    const c = e.target.closest("[data-chip-key]");
    if (!c) return;
    const key = c.dataset.chipKey;
    const val = c.dataset.chipVal;
    const on = filters[key] && filters[key].size === 1 && filters[key].has(val);
    if (on) delete filters[key];
    else filters[key] = new Set([val]);
    render();
  });

  // Close the filter menu when clicking elsewhere in the panel
  root.addEventListener("mousedown", (e) => {
    if (
      openMenuKey &&
      !e.composedPath().includes($("menu")) &&
      !e.target.closest?.("[data-filter]")
    )
      closeMenu();
  });
  root.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && openMenuKey) closeMenu();
  });

  $("clearFilters").addEventListener("click", () => {
    for (const k of Object.keys(filters)) delete filters[k];
    render();
  });

  $("run").addEventListener("click", () => {
    const text = $("jans").value;
    if (!text.trim()) {
      setStatus("Chưa có mã nào trong ô nhập.", "error");
      return;
    }
    try {
      const r = runMapping(text);
      allRows = r.rows;
      for (const k of Object.keys(filters)) delete filters[k];
      sort = { key: "line", dir: 1 };
      closeMenu();
      $("panel").classList.add("wide");
      $("results").classList.remove("hidden");
      render();
      setStatus(
        `Đã map ${allRows.length} dòng với ${r.foundOnPage} sản phẩm trên trang (${r.tableCount} bảng).`,
        "good",
      );
    } catch (e) {
      setStatus(e.message || String(e), "error");
    }
  });

  async function copyRows(rows, what) {
    const cols = COLUMNS.filter((c) => c.tsv);
    const lines = rows.map((r) => cols.map((c) => r[c.key]).join("\t"));
    if ($("withHeader").checked)
      lines.unshift(cols.map((c) => c.tsv).join("\t"));
    const ok = await copyText(lines.join("\n"));
    setStatus(
      ok
        ? `Đã copy ${rows.length} dòng (${what}) – dán vào Excel/Sheets.`
        : "Không copy được – hãy click vào trang rồi thử lại.",
      ok ? "good" : "error",
    );
  }
  $("copyFiltered").addEventListener("click", () =>
    copyRows(visibleRows(), "đang hiển thị"),
  );
  $("copyAll").addEventListener("click", () =>
    copyRows(
      [...allRows].sort((a, b) => a.line - b.line),
      "tất cả, đúng thứ tự đã dán",
    ),
  );

  // Drag the panel by its header
  $("drag").addEventListener("mousedown", (e) => {
    if (e.target.closest("button")) return;
    const rect = host.getBoundingClientRect();
    const dx = e.clientX - rect.left;
    const dy = e.clientY - rect.top;
    closeMenu();
    const move = (ev) => {
      host.style.left = Math.max(0, ev.clientX - dx) + "px";
      host.style.top = Math.max(0, ev.clientY - dy) + "px";
      host.style.right = "auto";
    };
    const up = () => {
      document.removeEventListener("mousemove", move);
      document.removeEventListener("mouseup", up);
    };
    document.addEventListener("mousemove", move);
    document.addEventListener("mouseup", up);
  });

  $("jans").focus();
})();
