// DEJE 仕入先 – điền sẵn form https://hrnb.diyfactory.jp/deje-supplier/create
//
// App DATA DAITO (SC → 仕入先別 → cột HORUNBA → Mở HRNB) mở trang này trên trình duyệt mặc định với
//   #daito_deje=1&supplier=<仕入先CD>&stock=direct|nanko
// Fragment (#...) không bao giờ được gửi lên server.
//
// Bảo mật:
// - Chỉ chạy khi URL có #daito_deje và đúng trang create; xóa fragment khỏi thanh địa chỉ ngay.
// - Chỉ điền khi form #deje-form có trên trang (= user đã đăng nhập). Chưa đăng nhập → trang login → không làm gì.
// - Không đọc cookie, không gọi mạng, không bấm lưu: user tự kiểm tra rồi lưu.
// - Chỉ chọn những giá trị cố định bên dưới + 仕入先CD đã kiểm tra định dạng; nội dung mail
//   (#tinymce) là văn bản cố định MAIL_LINES, ghi bằng textContent (không chèn HTML).
//
// FRAME: chưa thử trên trang thật. Selector lấy từ yêu cầu; option được chọn theo CHỮ hiển thị
// (không theo thứ tự nth-child) để tránh chọn nhầm khi danh sách thay đổi.
(() => {
  if (window.__DAITO_DEJE_LOADED__) return;
  window.__DAITO_DEJE_LOADED__ = true;

  const CREATE_PATH = "/deje-supplier/create";
  const SUPPLIER_PATTERN = /^[A-Za-z0-9_-]{1,20}$/; // same check as tabs/sc_supplier_count.py
  const WAIT_MS = 10000;

  // Mail text for #tinymce (body of the TinyMCE editor iframe) - written exactly as is, "" = empty line.
  const MAIL_LINES = [
    "ご担当者 様",
    "",
    "いつもお世話になっております。",
    "下記発注につきまして、EDIにて納期のご回答がいただけておりません。",
    "---------------------------",
    "【発注番号】:",
    "---------------------------",
    "",
    "◇対応につきまして",
    "EDIにてご回答をお願いいたします。",
    "",
    "▽納期回答方法",
    "受注日から1ヶ月以内に出荷可能の場合：概算納期でのEDI納期回答をお願い致します。",
    "受注日から1ヶ月以内に出荷不可の場合：欠品にてキャンセルをお願いいたします。",
    "",
    "▽概算納期の納期回答の仕方",
    "上旬/初旬の場合：10日",
    "中旬の場合　　 ：15日",
    "下旬/月末の場合：25日",
    "※長期で納期未確定の場合、「欠品」にてご回答をお願い致します。",
    "",
    "入れ違いで回答済みの場合は失礼をお許しください。",
    "恐れ入りますが、ご対応のほどよろしくお願いいたします。",
  ];

  const FIXED = [
    // [label, select selector, option text]
    ["対応状況", "#process_status-input", "仕入先未対応"],
    ["大都担当者", "#dai_tantou-input", "ルビー Hồng Ngọc"],
    ["対応内容", "#business_stype-input", "【入荷】納期未回答"],
  ];
  const STOCK = { direct: "直送", nanko: "南港" }; // 倉庫
  const STOCK_SELECT = "#stock_id-input";
  // select2 of 仕入先: "#deje-form > div:nth-child(1) > div.col-md-2 > div > span > span.selection > span"
  const SUPPLIER_BOX = "#deje-form > div:nth-child(1) > div.col-md-2";

  if (location.pathname.replace(/\/+$/, "") !== CREATE_PATH) return;
  const params = new URLSearchParams(location.hash.slice(1));
  if (params.get("daito_deje") !== "1") return;
  history.replaceState(null, "", location.pathname + location.search); // không để lại dữ liệu trên URL / khi F5

  const supplier = (params.get("supplier") || "").trim();
  const stock = params.get("stock") || "";
  if (!SUPPLIER_PATTERN.test(supplier) || !STOCK[stock]) return;

  const norm = (text) =>
    String(text || "")
      .normalize("NFKC")
      .replace(/\s+/g, " ")
      .trim();
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

  async function waitFor(check, timeout = WAIT_MS) {
    const end = Date.now() + timeout;
    while (Date.now() < end) {
      const found = check();
      if (found) return found;
      await sleep(200);
    }
    return null;
  }

  // set a <select> (plain or select2) to the option with this text; select2 follows the change event
  function selectByText(select, text) {
    if (!select) return false;
    const want = norm(text);
    const option = [...select.options].find(
      (o) => norm(o.textContent) === want,
    );
    if (!option) return false;
    select.value = option.value;
    select.dispatchEvent(new Event("input", { bubbles: true }));
    select.dispatchEvent(new Event("change", { bubbles: true }));
    return true;
  }

  // 仕入先: option already in the list → pick it; select2 with AJAX → type the code in its search box,
  // pick the result only when exactly one matches, otherwise leave the dropdown open for the user.
  async function selectSupplier() {
    const box = document.querySelector(SUPPLIER_BOX);
    const select = box && box.querySelector("select");
    if (!select) return false;
    const starts = new RegExp(`^${supplier}(\\D|$)`);
    const option = [...select.options].find(
      (o) => o.value === supplier || starts.test(norm(o.textContent)),
    );
    if (option) {
      select.value = option.value;
      select.dispatchEvent(new Event("change", { bubbles: true }));
      return true;
    }
    const selection = box.querySelector("span.selection > span");
    if (!selection) return false;
    selection.dispatchEvent(
      new MouseEvent("mousedown", { bubbles: true, button: 0 }),
    );
    const search = await waitFor(
      () =>
        document.querySelector(
          ".select2-container--open .select2-search__field",
        ),
      3000,
    );
    if (!search) return false;
    search.value = supplier;
    search.dispatchEvent(new Event("input", { bubbles: true }));
    search.dispatchEvent(new KeyboardEvent("keyup", { bubbles: true }));
    const results = await waitFor(() => {
      const items = [
        ...document.querySelectorAll(
          ".select2-container--open .select2-results__option",
        ),
      ].filter(
        (li) =>
          !li.classList.contains("loading-results") &&
          !li.classList.contains("select2-results__message"),
      );
      return items.length ? items : null;
    }, 5000);
    const hits = (results || []).filter((li) =>
      starts.test(norm(li.textContent)),
    );
    if (hits.length !== 1) return false;
    hits[0].dispatchEvent(
      new MouseEvent("mouseup", { bubbles: true, button: 0 }),
    );
    return true;
  }

  // #tinymce is the <body> inside TinyMCE's iframe (same origin) - look in the page and in each iframe.
  function findEditor() {
    const direct = document.querySelector("#tinymce");
    if (direct) return direct;
    for (const frame of document.querySelectorAll("iframe")) {
      try {
        const body =
          frame.contentDocument &&
          frame.contentDocument.querySelector("#tinymce");
        if (body) return body;
      } catch (e) {
        // other-origin iframe: skip
      }
    }
    return null;
  }

  // Paragraph spacing of every mail line: line spacing single (1.0), before 0pt, after 5pt.
  // Inline style -> kept in the saved HTML, not only in the editor view.
  const MAIL_PARAGRAPH_STYLE = "line-height: 1.0; margin-top: 0pt; margin-bottom: 5pt;";

  // one <p> per line, text only (no HTML from outside); TinyMCE reads its body when the form is saved
  function writeMail(body) {
    const doc = body.ownerDocument;
    body.replaceChildren(
      ...MAIL_LINES.map((line) => {
        const p = doc.createElement("p");
        p.style.cssText = MAIL_PARAGRAPH_STYLE;
        if (line) p.textContent = line;
        else p.appendChild(doc.createElement("br"));
        return p;
      }),
    );
    body.dispatchEvent(new Event("input", { bubbles: true }));
    body.dispatchEvent(new Event("change", { bubbles: true }));
  }

  function toast(lines, ok) {
    const box = document.createElement("div");
    box.style.cssText =
      "position:fixed;right:16px;bottom:16px;z-index:2147483647;max-width:360px;padding:12px 14px;" +
      "border-radius:8px;font:13px/1.5 'Segoe UI',Meiryo,sans-serif;color:#fff;white-space:pre-line;" +
      `box-shadow:0 4px 16px rgba(0,0,0,.25);background:${ok ? "#2b8a3e" : "#B42318"}`;
    box.textContent = ["DAITO – DEJE", ...lines].join("\n"); // textContent only, no HTML
    box.title = "Bấm để đóng";
    box.addEventListener("click", () => box.remove());
    document.body.appendChild(box);
    setTimeout(() => box.remove(), 15000);
  }

  (async () => {
    // not logged in → no form → do nothing at all
    const form = await waitFor(() => document.querySelector("#deje-form"));
    if (!form) return;
    await waitFor(() => form.querySelector(".select2-container"), 3000); // let select2 start

    const failed = [];
    for (const [label, selector, text] of FIXED) {
      if (!selectByText(document.querySelector(selector), text))
        failed.push(`${label}: ${text}`);
    }
    if (!selectByText(document.querySelector(STOCK_SELECT), STOCK[stock]))
      failed.push(`倉庫: ${STOCK[stock]}`);
    if (!(await selectSupplier()))
      failed.push(`仕入先: ${supplier} (chọn tay)`);
    const editor = await waitFor(findEditor, 5000);
    if (editor) writeMail(editor);
    else failed.push("本文 (#tinymce)");

    toast(
      failed.length
        ? ["Chưa điền được:", ...failed, "Kiểm tra rồi tự bấm lưu."]
        : [
            `Đã điền 仕入先 ${supplier} • ${STOCK[stock]}.`,
            "Kiểm tra rồi tự bấm lưu.",
          ],
      !failed.length,
    );
  })();
})();
