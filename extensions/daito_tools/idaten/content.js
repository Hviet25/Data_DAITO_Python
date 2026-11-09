(() => {
  if (window.__IDATEN_HELPER_STEP10_LOADED__) return;
  window.__IDATEN_HELPER_STEP10_LOADED__ = true;

  const SHEET_HOST =
    location.hostname === "docs.google.com" &&
    location.pathname.startsWith("/spreadsheets/");
  const ROOT_ID = "idaten-helper-step10-root";

  function cleanText(value) {
    return String(value || "")
      .replace(/\u00a0/g, " ")
      .replace(/[\t ]+/g, " ")
      .trim();
  }
  function rawPageText(doc = document) {
    return String(doc.body?.innerText || doc.body?.textContent || "")
      .replace(/\u00a0/g, " ")
      .replace(/\r/g, "");
  }
  function bodyText(doc = document) {
    return cleanText(rawPageText(doc));
  }

  function getPageStatus(doc = document, pageUrl = location.href) {
    if (doc === document && SHEET_HOST) {
      return {
        ready: document.readyState === "complete",
        status: "google_sheets",
        message:
          "Đã nhận diện Google Sheets. Hãy quét chọn cả vùng dữ liệu có JANコード và 発注番号 rồi nạp vùng đang chọn.",
        url: pageUrl,
        pageTitle: doc.title,
      };
    }
    const title = cleanText(
      doc.querySelector(".titSec01 p.tit02")?.innerText ||
        doc.querySelector(".titSec01 p.tit02")?.textContent,
    );
    const maker = cleanText(
      doc.querySelector(".titSec01 p.tit01")?.innerText ||
        doc.querySelector(".titSec01 p.tit01")?.textContent,
    );
    const pathname = String(pageUrl || "").toLowerCase();
    const txt = bodyText(doc);
    const hasLoginFields = Boolean(
      doc.querySelector('input[type="password"]') ||
      doc.querySelector("#otp-code") ||
      doc.querySelector("#signin-button") ||
      (/ログイン/.test(txt) && /パスワード|ID|認証/.test(txt) && !title),
    );
    const hasProductSignature = Boolean(
      title ||
      maker ||
      doc.querySelector("#jcarouselH li img.itemImgMaxWH111") ||
      /仕切価格/.test(txt),
    );

    if (hasLoginFields || pathname.includes("login")) {
      return {
        ready: true,
        status: "login_required",
        message: "Trang trả về có vẻ đang yêu cầu đăng nhập.",
        title,
        maker,
        url: pageUrl,
      };
    }
    if (hasProductSignature) {
      return {
        ready: true,
        status: "product_page",
        message: "Phát hiện cấu trúc trang sản phẩm.",
        title,
        maker,
        url: pageUrl,
      };
    }
    return {
      ready: doc.readyState === "complete",
      status: "unknown_page",
      message:
        "Đã đọc phản hồi nhưng chưa xác định được là trang sản phẩm hay trang đăng nhập.",
      pageTitle: doc.title,
      url: pageUrl,
      bodyPreview: txt.slice(0, 300),
    };
  }

  const PRODUCT_LOAD_TIMEOUT_MS = 10000;
  const PRICE_WAIT_TIMEOUT_MS = 3000;
  const STABLE_INTERVAL_MS = 180;
  const IMAGE_FETCH_TIMEOUT_MS = 15000;
  const IMAGE_MAX_BYTES = 25 * 1024 * 1024;
  const IMAGE_WIDTH = 598;
  const IMAGE_HEIGHT = 598;
  const IMAGE_CONCURRENCY = 3;
  const MAX_FETCH_ATTEMPTS = 2;
  const BATCH_DELAY_MS = 150;
  const MAX_CONSECUTIVE_ERRORS = 15;
  const PRODUCT_RETRY_COUNT = 2;
  // Kept in sync with IGNORE_KEYWORDS from Python run_comment_crawl().
  const DEFAULT_IGNORE_SPEC_LABELS = [
    "注意事項",
    "グリーン購入法",
    "VCCI",
    "PCリサイクル",
    "エコリーフ",
    "GPN(グリーン購入ネットワーク)",
    "国際エネルギースター",
    "PCグリーンラベル",
    "その他環境及び安全規格",
    "CO2排出量",
    "電波法備考",
    "電気通信事業法備考",
    "電気用品安全法(本体)",
    "RoHS",
    "J-Moss",
    "アスベスト",
    "環境",
    "電気用品安全法(付属品等)",
    "電気用品安全法(備考)",
    "法規関連確認日",
    "電波法",
    "電気通信事業法",
    "電気用品安全法",
    "法規",
    "エコマーク",
  ];
  const SRGB_ICC_BASE64 =
    "AAACTGxjbXMEQAAAbW50clJHQiBYWVogB+oACgAVAAcAMQA2YWNzcEFQUEwAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAPbWAAEAAAAA0y1sY21zAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAALZGVzYwAAAQgAAAA2Y3BydAAAAUAAAABMd3RwdAAAAYwAAAAUY2hhZAAAAaAAAAAsclhZWgAAAcwAAAAUYlhZWgAAAeAAAAAUZ1hZWgAAAfQAAAAUclRSQwAAAggAAAAgZ1RSQwAAAggAAAAgYlRSQwAAAggAAAAgY2hybQAAAigAAAAkbWx1YwAAAAAAAAABAAAADGVuVVMAAAAaAAAAHABzAFIARwBCACAAYgB1AGkAbAB0AC0AaQBuAABtbHVjAAAAAAAAAAEAAAAMZW5VUwAAADAAAAAcAE4AbwAgAGMAbwBwAHkAcgBpAGcAaAB0ACwAIAB1AHMAZQAgAGYAcgBlAGUAbAB5WFlaIAAAAAAAAPbWAAEAAAAA0y1zZjMyAAAAAAABDEIAAAXe///zJQAAB5MAAP2Q///7of///aIAAAPcAADAblhZWiAAAAAAAABvoAAAOPUAAAOQWFlaIAAAAAAAACSfAAAPhAAAtsNYWVogAAAAAAAAYpcAALeHAAAY2XBhcmEAAAAAAAMAAAACZmYAAPKnAAANWQAAE9AAAApbY2hybQAAAAAAAwAAAACj1wAAVHsAAEzNAACZmgAAJmYAAA9c";

  function cleanExcelText(value) {
    return String(value ?? "")
      .replace(/[\u0000-\u0008\u000B\u000C\u000E-\u001F]/g, "")
      .trim();
  }
  function elementText(element) {
    return cleanText(element?.innerText || element?.textContent || "");
  }
  function normalizeSpecLabel(value) {
    return String(value || "")
      .normalize("NFKC")
      .replace(/[\s\u3000]+/g, "")
      .toLocaleLowerCase();
  }
  function hasDigit(value) {
    return /\d/.test(String(value || ""));
  }
  function delay(ms) {
    return new Promise((resolve) => setTimeout(resolve, ms));
  }
  function isNoImageUrl(value) {
    try {
      return /(?:^|\/)noimage(?:\.[a-z0-9]+)?(?:$|[?#])/i.test(
        new URL(value).pathname + new URL(value).search,
      );
    } catch (_) {
      return /noimage/i.test(String(value || ""));
    }
  }
  function normalizeIgnoreLabels(ignoreNorm) {
    const source =
      Array.isArray(ignoreNorm) && ignoreNorm.length
        ? ignoreNorm
        : DEFAULT_IGNORE_SPEC_LABELS;
    return source.map(normalizeSpecLabel).filter(Boolean);
  }
  function ignoredSpecLabel(label, ignoreNorm) {
    const normalized = normalizeSpecLabel(label);
    return normalizeIgnoreLabels(ignoreNorm).some((part) =>
      normalized.includes(part),
    );
  }

  function getProductName(doc) {
    return cleanExcelText(elementText(doc.querySelector(".titSec01 p.tit02")));
  }
  function getMakerName(doc) {
    return cleanExcelText(elementText(doc.querySelector(".titSec01 p.tit01")));
  }

  function collectPriceInfo(doc) {
    const norm = (value) => String(value || "").normalize("NFKC");
    const flat = (value) => norm(value).replace(/\s+/g, " ").trim();
    let best = null,
      first = null,
      count = 0;
    for (const tr of Array.from(
      doc.querySelectorAll('[class*="explanationSec01"] tr'),
    )) {
      const th = tr.querySelector("th");
      const td = tr.querySelector("td");
      if (!th || !td) continue;
      const label = norm(th.textContent).replace(/\s+/g, "");
      if (!label.includes("仕切価格")) continue;
      count += 1;
      const priceDiv = td.querySelector("div");
      let text = priceDiv ? flat(priceDiv.textContent) : "";
      if (!/\d/.test(text)) text = flat(td.textContent);
      const item = { label, text };
      if (!first) first = item;
      if (!best && label.includes("税抜")) best = item;
    }
    const picked = best || first;
    return {
      price_text: picked ? picked.text : "",
      price_label: picked ? picked.label : "",
      price_rows: count,
      price_exact: Boolean(best),
    };
  }

  const SPEC_MARKERS = [
    "本体サイズ",
    "本体重量",
    "本体カラー",
    "外形寸法",
    "製品サイズ",
    "製品重量",
    "メモリ",
    "インターフェース",
    "対応OS",
    "RoHS指令",
    "解像度",
    "画素数",
    "最大解像度",
    "電源",
    "材質",
    "カラー",
    "色",
    "質量",
    "重量",
    "サイズ",
  ];
  const PRICE_OR_STOCK_LABELS = [
    "仕切価格",
    "標準価格",
    "在庫",
    "最小発注数",
    "発注単位",
  ];

  function tableRowsAsKeyValues(table, ignoreNorm) {
    const output = [];
    const trs = Array.from(table.querySelectorAll("tr")).filter(
      (tr) => tr.closest("table") === table,
    );
    for (const tr of trs) {
      const cellEls = Array.from(tr.querySelectorAll("th, td")).filter(
        (cell) => cell.closest("tr") === tr && cell.closest("table") === table,
      );
      const values = cellEls.map(elementText).filter((x) => x !== "");
      if (values.length < 2) {
        const rowText = elementText(tr);
        if (/RoHS指令\s*[:：]?/.test(rowText)) break;
        continue;
      }
      const rowText = values.join(" ");
      if (
        /RoHS指令\s*[:：]?/.test(rowText) ||
        values.some((value) => /RoHS指令\s*[:：]?/.test(value))
      )
        break;

      let label = "";
      let value = "";
      const firstTh = cellEls.findIndex(
        (cell) => cell.tagName.toLowerCase() === "th",
      );
      if (firstTh >= 0) {
        label = values[0] || "";
        value = values.slice(1).join(" ");
      } else {
        label = values[0] || "";
        value = values.slice(1).join(" ");
      }
      label = cleanExcelText(label.replace(/[:：]\s*$/, ""));
      value = cleanExcelText(value);
      if (!label || !value) continue;
      if (
        /^(?:スペック情報|商品情報|製品情報)$/u.test(label) &&
        value.length > 100
      )
        continue;
      if (
        PRICE_OR_STOCK_LABELS.some((key) =>
          normalizeSpecLabel(label).includes(normalizeSpecLabel(key)),
        )
      )
        continue;
      if (ignoredSpecLabel(label, ignoreNorm)) continue;
      output.push([label, value]);
    }
    return output;
  }

  function scoreSpecTable(table, rows) {
    const normalizedText = normalizeSpecLabel(rows.flat().join(" "));
    const labels = rows.map(([label]) => normalizeSpecLabel(label));
    let score = 0;
    for (const marker of SPEC_MARKERS) {
      const m = normalizeSpecLabel(marker);
      if (labels.some((label) => label.includes(m)))
        score +=
          marker === "本体サイズ" ||
          marker === "本体重量" ||
          marker === "本体カラー"
            ? 6
            : 3;
    }
    const badCount = PRICE_OR_STOCK_LABELS.filter((marker) =>
      normalizedText.includes(normalizeSpecLabel(marker)),
    ).length;
    score += Math.min(rows.length, 35) / 5;
    score -= badCount * 8;
    if (normalizedText.includes(normalizeSpecLabel("スペック情報"))) score += 1;
    return score;
  }

  function parseDefinitionList(doc, ignoreNorm) {
    const output = [];
    const dts = Array.from(doc.querySelectorAll("dt"));
    for (const dt of dts) {
      const label = elementText(dt).replace(/[:：]\s*$/, "");
      const dd =
        dt.nextElementSibling?.tagName?.toLowerCase() === "dd"
          ? dt.nextElementSibling
          : dt.parentElement?.querySelector("dd");
      const value = elementText(dd);
      if (/RoHS指令\s*[:：]?/.test(label)) break;
      if (!label || !value || ignoredSpecLabel(label, ignoreNorm)) continue;
      if (
        PRICE_OR_STOCK_LABELS.some((key) =>
          normalizeSpecLabel(label).includes(normalizeSpecLabel(key)),
        )
      )
        continue;
      output.push([cleanExcelText(label), cleanExcelText(value)]);
    }
    return output;
  }

  function fallbackSpecRowsFromText(doc, ignoreNorm) {
    const raw = rawPageText(doc);
    const stopAt = raw.search(/RoHS指令\s*[:：]?/);
    const beforeRoHS = stopAt >= 0 ? raw.slice(0, stopAt) : raw;
    const headingRegex = /スペック情報\s*[:：]?/g;
    const matches = [...beforeRoHS.matchAll(headingRegex)];
    if (!matches.length) return [];
    const match = matches[matches.length - 1];
    const section = beforeRoHS.slice(match.index + match[0].length);
    const lines = section
      .split(/\n+/)
      .map((line) => cleanText(line))
      .filter(Boolean);
    const out = [];
    for (let i = 0; i + 1 < lines.length; i += 1) {
      const label = lines[i].replace(/[:：]\s*$/, "");
      const value = lines[i + 1];
      if (/RoHS指令\s*[:：]?/.test(label)) break;
      if (
        PRICE_OR_STOCK_LABELS.some((key) =>
          normalizeSpecLabel(label).includes(normalizeSpecLabel(key)),
        )
      ) {
        i += 1;
        continue;
      }
      if (ignoredSpecLabel(label, ignoreNorm)) {
        i += 1;
        continue;
      }
      if (
        label.length > 80 ||
        value.length > 500 ||
        /^(?:スペック情報|商品情報|商品名|仕切価格|標準価格|在庫)$/.test(label)
      )
        continue;
      if (
        /本体サイズ|本体重量|本体カラー|JANコード|型番|メーカー型番|インターフェース|対応OS|メモリ|材質|カラー|重量|サイズ|画素|電源|対応規格|付属品|保証期間|質量/.test(
          label,
        )
      ) {
        out.push([cleanExcelText(label), cleanExcelText(value)]);
        i += 1;
      }
    }
    return out;
  }

  function directTextOf(element) {
    if (!element) return "";
    return Array.from(element.childNodes || [])
      .filter((node) => node.nodeType === Node.TEXT_NODE)
      .map((node) => node.nodeValue || "")
      .join(" ")
      .replace(/[\s\u3000]+/g, " ")
      .trim();
  }

  function isBeforeOrContains(a, b) {
    if (!a || !b) return false;
    if (a === b || a.contains?.(b)) return true;
    try {
      return Boolean(
        a.compareDocumentPosition(b) & Node.DOCUMENT_POSITION_FOLLOWING,
      );
    } catch (_) {
      return false;
    }
  }

  function findSpecHeading(doc) {
    const selector =
      "h1,h2,h3,h4,h5,h6,p,div,span,strong,b,dt,th,td,caption,legend,summary,a";
    const hits = Array.from(doc.querySelectorAll(selector)).filter(
      (element) => {
        const text = cleanText(elementText(element));
        return text.length <= 48 && /^スペック情報\s*[:：]?$/u.test(text);
      },
    );
    if (!hits.length) return null;
    hits.sort((a, b) => {
      const aDirect = /^スペック情報\s*[:：]?$/u.test(
        cleanText(directTextOf(a)),
      )
        ? 0
        : 1;
      const bDirect = /^スペック情報\s*[:：]?$/u.test(
        cleanText(directTextOf(b)),
      )
        ? 0
        : 1;
      if (aDirect !== bDirect) return aDirect - bDirect;
      const aChildren = a.querySelectorAll("*").length;
      const bChildren = b.querySelectorAll("*").length;
      return aChildren - bChildren;
    });
    return hits[0];
  }

  function findRoHSBreakNode(doc, heading) {
    const hits = Array.from(
      doc.querySelectorAll("th,td,dt,dd,p,span,div,li"),
    ).filter((element) => {
      const text = cleanText(elementText(element));
      return (
        text.length <= 100 &&
        /RoHS指令/i.test(text) &&
        isBeforeOrContains(heading, element)
      );
    });
    if (!hits.length) return null;
    hits.sort((a, b) => {
      const aLabel = /^(?:RoHS指令)\s*[:：]?$/i.test(cleanText(elementText(a)))
        ? 0
        : 1;
      const bLabel = /^(?:RoHS指令)\s*[:：]?$/i.test(cleanText(elementText(b)))
        ? 0
        : 1;
      if (aLabel !== bLabel) return aLabel - bLabel;
      return (
        cleanText(elementText(a)).length - cleanText(elementText(b)).length
      );
    });
    return hits[0];
  }

  function extractSpecRows(doc, ignoreNorm) {
    const heading = findSpecHeading(doc);
    if (heading) {
      const stopNode = findRoHSBreakNode(doc, heading);
      const tables = Array.from(doc.querySelectorAll("table")).filter(
        (table) => {
          if (!isBeforeOrContains(heading, table)) return false;
          if (!stopNode || table.contains(stopNode) || stopNode.contains(table))
            return true;
          return isBeforeOrContains(table, stopNode);
        },
      );
      const candidates = [];
      for (const table of tables) {
        const rows = tableRowsAsKeyValues(table, ignoreNorm);
        if (!rows.length) continue;
        const score = scoreSpecTable(table, rows);
        candidates.push({ table, rows, score });
      }
      const plausible = candidates.filter((candidate) => candidate.score > 0);
      if (plausible.length) {
        plausible.sort((a, b) => {
          const scoreDiff = b.score - a.score;
          if (scoreDiff) return scoreDiff;
          const aNested = a.table.querySelectorAll("table").length;
          const bNested = b.table.querySelectorAll("table").length;
          if (aNested !== bNested) return aNested - bNested;
          const order = a.table.compareDocumentPosition(b.table);
          const aBefore = Boolean(order & Node.DOCUMENT_POSITION_FOLLOWING);
          const bBefore = Boolean(order & Node.DOCUMENT_POSITION_PRECEDING);
          if (aBefore && !bBefore) return -1;
          if (bBefore && !aBefore) return 1;
          return b.rows.length - a.rows.length;
        });
        return plausible[0].rows;
      }
      if (candidates.length) {
        candidates.sort((a, b) => {
          const order = a.table.compareDocumentPosition(b.table);
          const aBefore = Boolean(order & Node.DOCUMENT_POSITION_FOLLOWING);
          const bBefore = Boolean(order & Node.DOCUMENT_POSITION_PRECEDING);
          if (aBefore && !bBefore) return -1;
          if (bBefore && !aBefore) return 1;
          return b.rows.length - a.rows.length;
        });
        return candidates[0].rows;
      }
    }

    const candidates = [];
    for (const table of Array.from(doc.querySelectorAll("table"))) {
      const rows = tableRowsAsKeyValues(table, ignoreNorm);
      if (!rows.length) continue;
      const score = scoreSpecTable(table, rows);
      candidates.push({ table, rows, score });
    }
    candidates.sort(
      (a, b) => b.score - a.score || b.rows.length - a.rows.length,
    );
    if (candidates.length && candidates[0].score > 0) return candidates[0].rows;

    const definitions = parseDefinitionList(doc, ignoreNorm);
    if (definitions.length) return definitions;
    return fallbackSpecRowsFromText(doc, ignoreNorm);
  }

  function parsePriceNumber(priceText) {
    const text = String(priceText || "");
    const withCurrency = text.match(/[¥￥]\s*(\d[\d,]*)/);
    if (withCurrency) return Number(withCurrency[1].replace(/,/g, ""));
    const firstNumber = text.match(/\d[\d,]*/);
    return firstNumber ? Number(firstNumber[0].replace(/,/g, "")) : null;
  }

  function getImageUrls(doc, pageUrl) {
    const imageEls = Array.from(
      doc.querySelectorAll(
        "#jcarouselH li img.itemImgMaxWH111, img.itemImgMaxWH111",
      ),
    );
    const urls = [];
    for (const img of imageEls) {
      const attrs = [
        img.getAttribute("data-original"),
        img.getAttribute("data-src"),
        img.getAttribute("data-lazy-src"),
        img.getAttribute("src"),
        img.currentSrc,
        img.src,
      ].filter(Boolean);
      let picked = attrs.find((src) => !isNoImageUrl(src)) || attrs[0];
      if (!picked) continue;
      let absolute;
      try {
        absolute = new URL(picked, pageUrl).href;
      } catch (_) {
        continue;
      }
      if (!absolute.startsWith("https://") || isNoImageUrl(absolute)) continue;
      try {
        const host = new URL(absolute).hostname.toLowerCase();
        if (!(host === "idaten.ne.jp" || host.endsWith(".idaten.ne.jp")))
          continue;
      } catch (_) {
        continue;
      }
      urls.push(absolute);
    }
    return [...new Set(urls)];
  }

  function extractPythonSpecRows(doc) {
    const h3 = Array.from(doc.querySelectorAll("h3")).find((h) =>
      String(h.textContent || "").includes("スペック情報"),
    );
    if (!h3) return null;
    let sibling = h3.nextElementSibling;
    while (
      sibling &&
      !(
        sibling.tagName === "DIV" &&
        String(sibling.className || "").includes("divTableSpec01")
      )
    ) {
      sibling = sibling.nextElementSibling;
    }
    if (!sibling) return null;
    return Array.from(sibling.querySelectorAll("tr")).map((tr) => {
      const th = tr.querySelector("th");
      const td = tr.querySelector("td");
      return [
        th ? String(th.innerText || th.textContent || "").trim() : "",
        td ? String(td.innerText || td.textContent || "").trim() : "",
      ];
    });
  }

  function snapshotProductDocument(
    expectedCode,
    expectedJan,
    doc = document,
    pageUrl = location.href,
    ignoreNorm = DEFAULT_IGNORE_SPEC_LABELS,
  ) {
    const name = getProductName(doc);
    const maker = getMakerName(doc);
    const allText = rawPageText(doc);
    const hiddenFieldText = Array.from(
      doc.querySelectorAll(
        "input, textarea, [value], [data-shohin-code], [data-jan]",
      ),
    )
      .map((el) =>
        [
          el.value,
          el.getAttribute("value"),
          el.getAttribute("data-shohin-code"),
          el.getAttribute("data-jan"),
        ]
          .filter(Boolean)
          .join(" "),
      )
      .join(" ");
    const identityText = `${allText} ${hiddenFieldText}`;
    const stripIdentity = (value) =>
      String(value || "")
        .normalize("NFKC")
        .toUpperCase()
        .replace(/[\s\u002D\u2010-\u2015\u2212]/g, "");
    const normalizedPage = stripIdentity(identityText);
    const normalizedCode = stripIdentity(expectedCode);
    const normalizedJan = String(expectedJan || "").replace(/\D/g, "");
    const codeInPage =
      normalizedCode.length >= 6 && normalizedPage.includes(normalizedCode);
    const janInPage =
      normalizedJan.length >= 8 && normalizedPage.includes(normalizedJan);
    const priceInfo = collectPriceInfo(doc);
    const spec = extractPythonSpecRows(doc);
    const fingerprint = JSON.stringify([name, spec]);
    return {
      name,
      maker,
      url: pageUrl,
      price_text: priceInfo.price_text,
      price_label: priceInfo.price_label,
      price_rows: priceInfo.price_rows,
      price_exact: priceInfo.price_exact,
      spec,
      spec_table_missing: spec === null,
      code_in_page: Boolean(codeInPage),
      jan_in_page: Boolean(janInPage),
      image_urls: getImageUrls(doc, pageUrl),
      fingerprint,
    };
  }

  function buildScrapeResult(
    snap,
    expectedCode,
    expectedJan,
    stable,
    finalUrl,
    ignoreNorm = DEFAULT_IGNORE_SPEC_LABELS,
  ) {
    const verifiedBy = [];
    if (snap.code_in_page) verifiedBy.push("mã");
    if (snap.jan_in_page) verifiedBy.push("JAN");
    const notes = [];
    if (!stable) notes.push("dữ liệu trang chưa ổn định");
    if (snap.price_rows > 1 && !snap.price_exact) {
      notes.push(
        `nhiều dòng 仕切価格 nhưng không xác định được dòng 税抜, lấy dòng đầu: ${snap.price_label || ""}`,
      );
    }
    const price = parsePriceNumber(snap.price_text);
    const pythonIgnore = (
      Array.isArray(ignoreNorm) && ignoreNorm.length
        ? ignoreNorm
        : DEFAULT_IGNORE_SPEC_LABELS
    ).map((x) => String(x || "").normalize("NFKC"));
    const filteredSpecRows = (snap.spec || []).filter(([label, value]) => {
      const labelNorm = String(label || "").normalize("NFKC");
      return (
        Boolean(label && value) &&
        !pythonIgnore.some((key) => key && labelNorm.includes(key))
      );
    });
    const specLines = filteredSpecRows.map(
      ([label, value]) => `${label}: ${value}`,
    );
    const spec = cleanExcelText(specLines.join("\n")) || null;
    return {
      status: "product_page",
      ready: true,
      message: "Đã đọc cấu trúc trang sản phẩm IDATEN.",
      expectedCode,
      expectedJan,
      title: snap.name,
      maker: snap.maker,
      url: finalUrl || snap.url,
      identity: {
        codeFound: snap.code_in_page,
        janFound: expectedJan ? snap.jan_in_page : null,
      },
      name: cleanExcelText(snap.name),
      price,
      priceText: snap.price_text || "",
      priceLabel: snap.price_label || "",
      priceRows: snap.price_rows || 0,
      priceExact: Boolean(snap.price_exact),
      specText: spec || "",
      specRows: filteredSpecRows,
      specTableMissing: Boolean(snap.spec_table_missing),
      imageUrls: snap.image_urls || [],
      imageWarning: snap.image_urls?.length
        ? ""
        : "Không tìm thấy URL ảnh sản phẩm thật; có thể trang chỉ có noimage hoặc selector ảnh đã đổi.",
      verified: verifiedBy.join("+"),
      fingerprint: JSON.stringify([snap.name, snap.spec]),
      stable,
      check: notes.length ? `CHECK: ${notes.join("; ")}` : "OK",
      extractionSource: "hidden_iframe_live_dom",
    };
  }

  function currentFrameDocument(frame) {
    try {
      const doc = frame.contentDocument || frame.contentWindow?.document;
      const url = frame.contentWindow?.location?.href || frame.src || "";
      if (!doc || !url || url === "about:blank") return null;
      return { doc, url };
    } catch (_) {
      return null;
    }
  }

  async function stableReadInFrame(
    frame,
    expectedCode,
    expectedJan,
    timeoutMs,
    ignoreNorm,
  ) {
    const deadline = Date.now() + timeoutMs;
    let previousFingerprint = "";
    let stableCount = 0;
    let lastSnap = null;
    let lastUrl = frame.src;
    while (Date.now() < deadline) {
      const current = currentFrameDocument(frame);
      if (!current) {
        const loadedAt = Number(frame.dataset.idatenLoadedAt || 0);
        if (loadedAt > 0 && Date.now() - loadedAt >= 900) {
          return {
            status: "frame_unavailable",
            message:
              "Chrome không cho đọc DOM của iframe IDATEN; chuyển sang request nền có xử lý charset.",
            url: frame.src,
            snap: null,
            stable: false,
          };
        }
      }
      if (current) {
        lastUrl = current.url;
        const pageStatus = getPageStatus(current.doc, current.url);
        if (pageStatus.status === "login_required") {
          return {
            status: "login_required",
            message: pageStatus.message,
            url: current.url,
            snap: null,
            stable: false,
          };
        }
        const snap = snapshotProductDocument(
          expectedCode,
          expectedJan,
          current.doc,
          current.url,
          ignoreNorm,
        );
        if (snap.name) {
          lastSnap = snap;
          if (snap.fingerprint === previousFingerprint) stableCount += 1;
          else {
            previousFingerprint = snap.fingerprint;
            stableCount = 1;
          }
          // Two identical reads separated by the stable interval: equivalent to the Selenium stable_read loop.
          if (stableCount >= 2)
            return {
              status: "product_page",
              snap,
              stable: true,
              url: current.url,
            };
        }
      }
      await delay(STABLE_INTERVAL_MS);
    }
    if (lastSnap?.name)
      return {
        status: "product_page",
        snap: lastSnap,
        stable: false,
        url: lastUrl,
      };
    return {
      status: "timeout",
      message: `Timeout: IDATEN không render được tên sản phẩm trong ${timeoutMs / 1000} giây.`,
      url: lastUrl,
      snap: null,
      stable: false,
    };
  }

  async function waitForPriceInFrame(
    frame,
    expectedCode,
    expectedJan,
    initialSnap,
    ignoreNorm,
  ) {
    if (hasDigit(initialSnap?.price_text)) return initialSnap;
    const deadline = Date.now() + PRICE_WAIT_TIMEOUT_MS;
    let latest = initialSnap;
    while (Date.now() < deadline) {
      await delay(STABLE_INTERVAL_MS);
      const current = currentFrameDocument(frame);
      if (!current) continue;
      const snap = snapshotProductDocument(
        expectedCode,
        expectedJan,
        current.doc,
        current.url,
        ignoreNorm,
      );
      if (snap.name === initialSnap?.name && hasDigit(snap.price_text))
        return snap;
      if (snap.name === initialSnap?.name) latest = snap;
    }
    return latest;
  }

  async function scrapeProductViaHiddenFrame(
    code,
    jan,
    productUrl,
    ignoreNorm,
  ) {
    const frame = document.createElement("iframe");
    frame.setAttribute("aria-hidden", "true");
    frame.tabIndex = -1;
    frame.style.cssText =
      "position:fixed!important;left:-12000px!important;top:0!important;width:1280px!important;height:900px!important;opacity:0!important;pointer-events:none!important;border:0!important;z-index:-2147483648!important;";
    frame.dataset.idatenLoadedAt = "";
    frame.addEventListener("load", () => {
      frame.dataset.idatenLoadedAt = String(Date.now());
    });
    frame.src = productUrl;
    document.documentElement.appendChild(frame);
    try {
      const read = await stableReadInFrame(
        frame,
        code,
        jan,
        PRODUCT_LOAD_TIMEOUT_MS,
        ignoreNorm,
      );
      if (read.status !== "product_page") return read;
      let snap = read.snap;
      if (!snap?.name)
        return {
          status: "empty_product",
          message:
            "LỖI: trang không có tên sản phẩm (chưa render hoặc không tìm thấy sản phẩm).",
          url: read.url,
          snap,
        };
      if (!hasDigit(snap.price_text))
        snap = await waitForPriceInFrame(frame, code, jan, snap, ignoreNorm);
      const result = buildScrapeResult(
        snap,
        code,
        jan,
        read.stable,
        read.url,
        ignoreNorm,
      );
      return { ...result, iframeUsed: true };
    } finally {
      frame.remove();
    }
  }

  async function fetchWithTimeout(url, options = {}, timeoutMs = 10000) {
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), timeoutMs);
    try {
      return await fetch(url, { ...options, signal: controller.signal });
    } catch (error) {
      if (controller.signal.aborted || error?.name === "AbortError") {
        throw new Error(
          `TIMEOUT: kết nối quá ${timeoutMs / 1000} giây khi truy cập ${new URL(url).hostname}.`,
        );
      }
      throw error;
    } finally {
      clearTimeout(timeout);
    }
  }

  function countMatches(text, regex) {
    return (String(text || "").match(regex) || []).length;
  }

  function htmlEncodingScore(text) {
    const s = String(text || "");
    const japanese = countMatches(s, /[\u3040-\u30ff\u3400-\u9fff]/g);
    const replacements = countMatches(s, /\uFFFD/g);
    const suspicious = countMatches(s, /(?:Ã.|â€|\uFFFD|縺|繧|譁)/g);
    return japanese * 2 - replacements * 100 - suspicious * 8;
  }

  function readDeclaredCharset(contentType, headerText) {
    const fromHeader =
      String(contentType || "").match(/charset\s*=\s*["']?([^;\s"']+)/i)?.[1] ||
      "";
    const fromMeta =
      String(headerText || "").match(
        /<meta[^>]+charset\s*=\s*["']?([^\s"'/>;]+)/i,
      )?.[1] ||
      String(headerText || "").match(
        /<meta[^>]+content\s*=\s*["'][^"']*charset\s*=\s*([^\s;"']+)/i,
      )?.[1] ||
      "";
    const headerNorm = fromHeader.toLowerCase().replace(/[_ ]/g, "-");
    const metaNorm = fromMeta.toLowerCase().replace(/[_ ]/g, "-");
    // Old servers sometimes send a generic latin1 header while the page's meta tag
    // correctly declares Shift_JIS. Prefer the page declaration in that case.
    const genericWestern =
      /^(?:iso-8859-1|latin1|us-ascii|ascii|windows-1252)$/;
    const raw = (
      genericWestern.test(headerNorm) && metaNorm
        ? fromMeta
        : fromHeader || fromMeta
    )
      .toLowerCase()
      .replace(/[_ ]/g, "-");
    if (!raw) return "";
    if (/^(?:shift-jis|shiftjis|sjis|windows-31j|cp932|ms-kanji)$/.test(raw))
      return "shift_jis";
    if (/^(?:euc-jp|x-euc-jp)$/.test(raw)) return "euc-jp";
    if (/^(?:iso-2022-jp|jis)$/.test(raw)) return "iso-2022-jp";
    if (/^(?:utf-8|utf8)$/.test(raw)) return "utf-8";
    return raw;
  }

  async function responseHtmlText(response) {
    const bytes = new Uint8Array(await response.arrayBuffer());
    const headerView = new TextDecoder("latin1").decode(
      bytes.subarray(0, Math.min(bytes.length, 8192)),
    );
    const declared = readDeclaredCharset(
      response.headers.get("content-type"),
      headerView,
    );
    const tryDecode = (encoding) => {
      try {
        return new TextDecoder(encoding, { fatal: false }).decode(bytes);
      } catch (_) {
        return null;
      }
    };
    if (declared) {
      const decoded = tryDecode(declared);
      if (decoded) {
        // Some legacy servers declare UTF-8 while sending Japanese legacy bytes.
        if (declared !== "utf-8" || !decoded.includes("\uFFFD"))
          return { text: decoded, encoding: declared };
      }
    }
    const utf8 = tryDecode("utf-8") || "";
    if (!utf8.includes("\uFFFD")) return { text: utf8, encoding: "utf-8" };
    const alternatives = ["shift_jis", "euc-jp", "iso-2022-jp"]
      .map((encoding) => ({ encoding, text: tryDecode(encoding) }))
      .filter((item) => item.text !== null)
      .sort((a, b) => htmlEncodingScore(b.text) - htmlEncodingScore(a.text));
    const best = alternatives[0];
    return best && htmlEncodingScore(best.text) > htmlEncodingScore(utf8)
      ? { text: best.text, encoding: best.encoding }
      : { text: utf8, encoding: "utf-8" };
  }

  async function fetchProductDocumentFallback(
    code,
    jan,
    productUrl,
    ignoreNorm,
  ) {
    let lastError = null;
    for (let attempt = 1; attempt <= MAX_FETCH_ATTEMPTS; attempt += 1) {
      try {
        const response = await fetchWithTimeout(
          productUrl,
          {
            method: "GET",
            credentials: "include",
            cache: "no-store",
            redirect: "follow",
            referrer: location.href,
            referrerPolicy: "unsafe-url",
            headers: { Accept: "text/html,application/xhtml+xml" },
          },
          PRODUCT_LOAD_TIMEOUT_MS,
        );
        const decodedHtml = await responseHtmlText(response);
        const html = decodedHtml.text;
        const finalUrl = response.url || productUrl;
        if (/\/EOCCAK001_login\.html|\/login(?:[/?#]|$)/i.test(finalUrl)) {
          return {
            status: "login_required",
            ready: true,
            message:
              "Request bị chuyển về trang đăng nhập. Hãy đăng nhập lại trong IDATEN.",
            url: finalUrl,
          };
        }
        if (!response.ok)
          return {
            status: "fetch_error",
            ready: false,
            message: `IDATEN trả về HTTP ${response.status}.`,
            httpStatus: response.status,
            url: finalUrl,
          };
        const doc = new DOMParser().parseFromString(html, "text/html");
        const pageStatus = getPageStatus(doc, finalUrl);
        if (pageStatus.status === "login_required")
          return {
            ...pageStatus,
            message: "Request trả về trang đăng nhập thay vì sản phẩm.",
            url: finalUrl,
          };
        const snap = snapshotProductDocument(
          code,
          jan,
          doc,
          finalUrl,
          ignoreNorm,
        );
        if (!snap.name) {
          return {
            status: "empty_product",
            ready: false,
            message:
              "LỖI: phản hồi HTML không có tên sản phẩm; trang có thể cần JavaScript render hoặc selector đã đổi.",
            url: finalUrl,
            bodyPreview: bodyText(doc).slice(0, 350),
          };
        }
        // HTML fetch is the fallback only; unlike a live frame it cannot observe client-side rendering.
        return {
          ...buildScrapeResult(snap, code, jan, false, finalUrl, ignoreNorm),
          iframeUsed: false,
          extractionSource: "fetched_html_fallback",
          extractionEncoding: decodedHtml.encoding,
          httpStatus: response.status,
        };
      } catch (error) {
        lastError = error;
        if (attempt < MAX_FETCH_ATTEMPTS) await delay(STABLE_INTERVAL_MS);
      }
    }
    throw new Error(
      lastError?.message || "Không thể kết nối IDATEN sau khi thử lại.",
    );
  }

  async function fetchAndExtractProductOnce(code, jan, productUrl, ignoreNorm) {
    const expectedCode = String(code || "").trim();
    const expectedJan = String(jan || "").trim();
    const url = String(productUrl || "");
    if (
      !/^https:\/\/www\.idaten\.ne\.jp\/portal\/pub\/prod\/EOCCXX005_2detail\.html\//i.test(
        url,
      )
    ) {
      throw new Error("URL sản phẩm không hợp lệ.");
    }
    const finalIgnoreNorm =
      Array.isArray(ignoreNorm) && ignoreNorm.length
        ? ignoreNorm
        : DEFAULT_IGNORE_SPEC_LABELS;
    let frameResult;
    try {
      frameResult = await scrapeProductViaHiddenFrame(
        expectedCode,
        expectedJan,
        url,
        finalIgnoreNorm,
      );
      if (frameResult?.status === "product_page") return frameResult;
      if (frameResult?.status === "login_required") {
        return {
          ...frameResult,
          expectedCode,
          expectedJan,
          identity: { codeFound: false, janFound: null },
          priceText: "",
          specText: "",
          imageUrls: [],
          check: "LỖI: session chuyển về trang đăng nhập",
        };
      }
    } catch (error) {
      frameResult = {
        status: "frame_error",
        message: error?.message || String(error),
        url,
      };
    }

    // Fallback for sites that prohibit an embedded same-origin page. This still uses the existing tab/session
    // and never creates or navigates a browser tab.
    try {
      const fallback = await fetchProductDocumentFallback(
        expectedCode,
        expectedJan,
        url,
        finalIgnoreNorm,
      );
      if (fallback.status === "product_page")
        return {
          ...fallback,
          frameFallbackReason:
            frameResult?.message || frameResult?.status || "iframe unavailable",
        };
      if (fallback.status === "login_required") {
        return {
          ...fallback,
          expectedCode,
          expectedJan,
          identity: { codeFound: false, janFound: null },
          priceText: "",
          specText: "",
          imageUrls: [],
          check: "LỖI: session chuyển về trang đăng nhập",
        };
      }
      return {
        ...fallback,
        frameFallbackReason:
          frameResult?.message || frameResult?.status || "iframe unavailable",
      };
    } catch (error) {
      const message = error?.message || String(error);
      return {
        status: /TIMEOUT/i.test(message) ? "timeout" : "fetch_error",
        ready: false,
        message: `LỖI: ${message}`,
        check: `LỖI: ${message}`,
        expectedCode,
        expectedJan,
        url,
        identity: { codeFound: false, janFound: null },
        priceText: "",
        specText: "",
        imageUrls: [],
        frameFallbackReason:
          frameResult?.message || frameResult?.status || "iframe unavailable",
      };
    }
  }

  // Python scrape_product identity behavior: accept if JAN/code is visible; otherwise
  // independently reload and require matching name+spec fingerprints (up to 3 attempts).
  async function fetchAndExtractProduct(code, jan, productUrl, ignoreNorm) {
    const expectedCode = String(code || "").trim();
    const expectedJan = String(jan || "").trim();
    let first = await fetchAndExtractProductOnce(
      expectedCode,
      expectedJan,
      productUrl,
      ignoreNorm,
    );
    if (first?.status !== "product_page") return first;
    const isVerified = (result) =>
      Boolean(result?.identity?.codeFound || result?.identity?.janFound);
    if (isVerified(first)) return first;

    let previous = first;
    for (let attempt = 2; attempt <= 3; attempt += 1) {
      await delay(attempt === 2 ? 1000 : 2000);
      let current;
      try {
        current = await fetchAndExtractProductOnce(
          expectedCode,
          expectedJan,
          productUrl,
          ignoreNorm,
        );
      } catch (_) {
        continue;
      }
      if (current?.status !== "product_page") continue;
      if (isVerified(current)) return current;
      if (
        previous?.fingerprint &&
        current.fingerprint === previous.fingerprint
      ) {
        current.verified = "tải lại 2 lần";
        current.identityVerification = "reload_match";
        if (attempt === 3 && first.fingerprint !== previous.fingerprint) {
          const note =
            "lần tải đầu đọc khác, đã dùng kết quả ổn định ở lần sau";
          current.check =
            current.check && current.check !== "OK"
              ? `${current.check}; ${note}`
              : `CHECK: ${note}`;
        }
        return current;
      }
      previous = current;
    }

    // Never export potentially mismatched product fields when neither code nor JAN
    // verifies the page and separate reads are inconsistent.
    return {
      ...first,
      status: "identity_unverified",
      ready: false,
      message:
        "LỖI: nội dung trang thay đổi giữa các lần tải, không xác minh được trang đúng sản phẩm; đã để trống dữ liệu để tránh gán nhầm mã.",
      name: null,
      title: null,
      maker: null,
      price: null,
      priceText: "",
      specText: "",
      specRows: [],
      imageUrls: [],
      check:
        "LỖI: nội dung trang thay đổi giữa các lần tải, không xác minh được trang đúng sản phẩm",
      verified: "",
      identityVerification: "mismatch",
    };
  }

  // --------------------------------------------------------------------
  // Image pipeline equivalent to Python download_and_process_image().
  // Browser color management renders source images into an sRGB canvas. We
  // then embed an sRGB ICC profile in the exported JPEG APP2 marker.
  // --------------------------------------------------------------------
  function decodeBase64Bytes(base64) {
    const binary = atob(base64);
    const bytes = new Uint8Array(binary.length);
    for (let i = 0; i < binary.length; i += 1) bytes[i] = binary.charCodeAt(i);
    return bytes;
  }
  function concatenateBytes(...arrays) {
    const total = arrays.reduce((sum, arr) => sum + arr.length, 0);
    const out = new Uint8Array(total);
    let offset = 0;
    for (const arr of arrays) {
      out.set(arr, offset);
      offset += arr.length;
    }
    return out;
  }
  async function embedSrgbIccProfile(jpegBlob) {
    const profile = decodeBase64Bytes(SRGB_ICC_BASE64);
    const jpeg = new Uint8Array(await jpegBlob.arrayBuffer());
    if (jpeg.length < 4 || jpeg[0] !== 0xff || jpeg[1] !== 0xd8) {
      throw new Error("Ảnh đầu ra không phải JPEG hợp lệ.");
    }
    const identifier = new TextEncoder().encode("ICC_PROFILE\0");
    const payload = concatenateBytes(
      identifier,
      new Uint8Array([1, 1]),
      profile,
    );
    const segmentLength = payload.length + 2;
    if (segmentLength > 65535)
      throw new Error("ICC profile quá lớn để nhúng vào JPEG.");
    const header = new Uint8Array([
      0xff,
      0xe2,
      (segmentLength >> 8) & 0xff,
      segmentLength & 0xff,
    ]);
    const app2 = concatenateBytes(header, payload);
    const output = concatenateBytes(jpeg.slice(0, 2), app2, jpeg.slice(2));
    return new Blob([output], { type: "image/jpeg" });
  }
  function base64ToBlob(base64, mimeType) {
    const binary = atob(base64);
    const bytes = new Uint8Array(binary.length);
    for (let i = 0; i < binary.length; i += 1) bytes[i] = binary.charCodeAt(i);
    return new Blob([bytes], { type: mimeType || "application/octet-stream" });
  }
  async function fetchImageBytesFallback(imageUrl, referer) {
    try {
      const fallback = await chrome.runtime.sendMessage({
        type: "FETCH_IMAGE_BYTES_FALLBACK",
        imageUrl,
        referer,
      });
      if (fallback?.ok && fallback.base64)
        return base64ToBlob(fallback.base64, fallback.contentType);
      throw new Error(fallback?.error || "Background fetch không thành công.");
    } catch (error) {
      throw new Error(
        `Fallback tải ảnh từ extension cũng thất bại: ${error?.message || String(error)}`,
      );
    }
  }
  async function fetchImageBytes(imageUrl, referer) {
    let lastError = null;
    for (let attempt = 1; attempt <= MAX_FETCH_ATTEMPTS; attempt += 1) {
      try {
        const parsed = new URL(imageUrl);
        if (
          parsed.protocol !== "https:" ||
          !(
            parsed.hostname === "idaten.ne.jp" ||
            parsed.hostname.endsWith(".idaten.ne.jp")
          )
        ) {
          throw new Error(
            "Bỏ qua URL ảnh ngoài domain IDATEN vì lý do an toàn.",
          );
        }
        const response = await fetchWithTimeout(
          imageUrl,
          {
            method: "GET",
            credentials: "include",
            cache: "no-store",
            redirect: "follow",
            referrer: referer,
            referrerPolicy: "unsafe-url",
            headers: {
              Accept: "image/avif,image/webp,image/apng,image/*,*/*;q=0.8",
            },
          },
          IMAGE_FETCH_TIMEOUT_MS,
        );
        if (!response.ok)
          throw new Error(`HTTP ${response.status} khi tải ảnh.`);
        const contentType = String(
          response.headers.get("content-type") || "",
        ).toLowerCase();
        if (
          contentType &&
          !contentType.startsWith("image/") &&
          !contentType.includes("octet-stream")
        ) {
          throw new Error(
            `Server không trả dữ liệu ảnh (Content-Type: ${contentType}). Có thể session hết hạn.`,
          );
        }
        const blob = await response.blob();
        if (!blob.size) throw new Error("Dữ liệu ảnh rỗng.");
        if (blob.size > IMAGE_MAX_BYTES)
          throw new Error(
            `Ảnh quá lớn (${Math.round(blob.size / 1024 / 1024)} MB), vượt giới hạn xử lý 25 MB.`,
          );
        return blob;
      } catch (error) {
        lastError = error;
        const message = String(error?.message || error);
        // A cross-subdomain image may be displayed by <img> but denied to fetch() by CORS.
        // The extension service worker has explicit host permissions, so try that context once.
        if (
          /failed to fetch|networkerror|cors|cross-origin|HTTP (?:401|403)\b/i.test(
            message,
          ) ||
          error?.name === "TypeError"
        ) {
          try {
            const fallbackBlob = await fetchImageBytesFallback(
              imageUrl,
              referer,
            );
            if (!fallbackBlob.size)
              throw new Error("Fallback trả về dữ liệu rỗng.");
            if (fallbackBlob.size > IMAGE_MAX_BYTES)
              throw new Error("Ảnh vượt giới hạn xử lý 25 MB.");
            return fallbackBlob;
          } catch (fallbackError) {
            lastError = new Error(
              `${message}; ${fallbackError?.message || String(fallbackError)}`,
            );
            break;
          }
        }
        if (attempt < MAX_FETCH_ATTEMPTS) await delay(STABLE_INTERVAL_MS);
      }
    }
    const reason =
      lastError?.message || String(lastError || "lỗi không xác định");
    if (/failed to fetch|networkerror|cors/i.test(reason)) {
      throw new Error(
        `Không lấy được byte ảnh do lỗi mạng/CORS hoặc quyền truy cập: ${reason}`,
      );
    }
    throw new Error(reason);
  }
  function canvasToBlob(canvas, type, quality) {
    return new Promise((resolve, reject) => {
      canvas.toBlob(
        (blob) =>
          blob
            ? resolve(blob)
            : reject(new Error("Không mã hóa được ảnh JPEG.")),
        type,
        quality,
      );
    });
  }
  function blobToDataUrl(blob) {
    return new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => resolve(String(reader.result || ""));
      reader.onerror = () => reject(new Error("Không đọc được ảnh đã xử lý."));
      reader.readAsDataURL(blob);
    });
  }
  function sanitizeFilename(value) {
    return (
      String(value || "IDATEN")
        .normalize("NFKC")
        .replace(/[\\/:*?"<>|\u0000-\u001F]/g, "_")
        .replace(/\s+/g, "_")
        .slice(0, 150) || "IDATEN"
    );
  }
  // Same rules as sanitizeImageFolderName() in background.js – keep the two in sync.
  function sanitizeFolderName(value) {
    return String(value || "")
      .normalize("NFKC")
      .replace(/[\\/:*?"<>|\u0000-\u001F]/g, "_")
      .replace(/\s+/g, "_")
      .replace(/^\.+|\.+$/g, "")
      .slice(0, 100);
  }
  // File name of the open Google Spreadsheet (empty when not on Sheets).
  function getSpreadsheetName() {
    if (!SHEET_HOST) return "";
    // 1) Title box at the top-left of Sheets
    const input = document.querySelector("input.docs-title-input");
    const label = document.querySelector(".docs-title-input-label-inner");
    const fromDom = String(input?.value || label?.textContent || "").trim();
    if (fromDom) return fromDom;
    // 2) Tab title: "<name> - Google Sheets" (suffix depends on UI language)
    return String(document.title || "")
      .replace(/\s+-\s+Google\s+\S.*$/i, "")
      .trim();
  }
  function defaultImageFolder() {
    const fileName = getSpreadsheetName();
    return (
      sanitizeFolderName(fileName ? `image_${fileName}` : "") ||
      "image_IDATEN"
    );
  }
  async function downloadAndProcessImage(imageUrl, filename, referer) {
    let originalBlob;
    try {
      originalBlob = await fetchImageBytes(imageUrl, referer);
    } catch (error) {
      return {
        ok: false,
        filename,
        url: imageUrl,
        reason: error?.message || String(error),
      };
    }
    let bitmap;
    try {
      bitmap = await createImageBitmap(originalBlob, {
        colorSpaceConversion: "default",
        premultiplyAlpha: "default",
      });
      const origW = bitmap.width;
      const origH = bitmap.height;
      if (!origW || !origH) throw new Error("Kích thước ảnh gốc không hợp lệ.");

      const scale = Math.min(1, IMAGE_WIDTH / origW, IMAGE_HEIGHT / origH); // only shrink, matching Pillow logic
      const resizedW = Math.max(1, Math.round(origW * scale));
      const resizedH = Math.max(1, Math.round(origH * scale));
      const canvas = document.createElement("canvas");
      canvas.width = IMAGE_WIDTH;
      canvas.height = IMAGE_HEIGHT;
      const context =
        canvas.getContext("2d", { alpha: false, colorSpace: "srgb" }) ||
        canvas.getContext("2d", { alpha: false });
      if (!context) throw new Error("Không tạo được canvas xử lý ảnh.");
      context.fillStyle = "#ffffff";
      context.fillRect(0, 0, IMAGE_WIDTH, IMAGE_HEIGHT);
      const x = Math.floor((IMAGE_WIDTH - resizedW) / 2);
      const y = Math.floor((IMAGE_HEIGHT - resizedH) / 2);
      context.imageSmoothingEnabled = true;
      context.imageSmoothingQuality = "high";
      context.drawImage(bitmap, x, y, resizedW, resizedH);
      bitmap.close?.();
      bitmap = null;

      const jpeg = await canvasToBlob(canvas, "image/jpeg", 1.0); // quality 100
      const srgbJpeg = await embedSrgbIccProfile(jpeg);
      const dataUrl = await blobToDataUrl(srgbJpeg);
      const download = await chrome.runtime.sendMessage({
        type: "DOWNLOAD_PROCESSED_IMAGE",
        filename,
        dataUrl,
      });
      if (!download?.ok)
        throw new Error(
          download?.error || "Chrome không chấp nhận yêu cầu lưu ảnh.",
        );
      return {
        ok: true,
        filename,
        originalWidth: origW,
        originalHeight: origH,
        outputWidth: IMAGE_WIDTH,
        outputHeight: IMAGE_HEIGHT,
        outputFormat: "JPEG",
        quality: 100,
        iccProfile: "sRGB",
        downloadId: download.downloadId,
      };
    } catch (error) {
      bitmap?.close?.();
      return {
        ok: false,
        filename,
        url: imageUrl,
        reason: `Lỗi xử lý ảnh: ${error?.name || "Error"}: ${error?.message || String(error)}`,
      };
    }
  }

  async function processProductImages(message) {
    const product = message.product || {};
    const imageUrls = Array.isArray(product.imageUrls) ? product.imageUrls : [];
    const code = String(message.code || product.expectedCode || "").trim();
    const jan = String(message.jan || product.expectedJan || "").trim();
    const filenameMode = message.filenameMode === "code" ? "code" : "jan";
    const codeBase = code.normalize("NFKC").replace(/[-/\\]/g, "");
    const base = sanitizeFilename(
      filenameMode === "code" ? codeBase : jan || codeBase,
    );
    const referer = String(product.url || message.productUrl || location.href);
    const folder =
      sanitizeFolderName(message.imageFolder) || "IDATEN_IMAGE";
    if (!imageUrls.length)
      return {
        ok: false,
        total: 0,
        results: [],
        error: product.imageWarning || "Không tìm thấy URL ảnh sản phẩm thật.",
      };

    const requestedIndexes =
      Array.isArray(message.imageIndexes) &&
      message.imageIndexes.length === imageUrls.length
        ? message.imageIndexes.map((value, i) =>
            Number.isInteger(value) && value >= 0 ? value : i,
          )
        : imageUrls.map((_, i) => i);
    const results = new Array(imageUrls.length);
    let nextIndex = 0;
    const workerCount = Math.min(IMAGE_CONCURRENCY, imageUrls.length);
    const workers = Array.from({ length: workerCount }, async () => {
      while (true) {
        const i = nextIndex++;
        if (i >= imageUrls.length) return;
        const originalIndex = requestedIndexes[i];
        // Hình chính có tên gốc; hình 2 mới là _1, hình 3 là _2...
        const imageName =
          originalIndex === 0 ? `${base}.jpg` : `${base}_${originalIndex}.jpg`;
        const filename = `${folder}/${imageName}`;
        const itemResult = await downloadAndProcessImage(
          imageUrls[i],
          filename,
          referer,
        );
        results[i] = { ...itemResult, index: originalIndex, url: imageUrls[i] };
      }
    });
    await Promise.all(workers);
    return {
      ok: results.some((x) => x.ok),
      total: results.length,
      succeeded: results.filter((x) => x.ok).length,
      failed: results.filter((x) => !x.ok).length,
      outputFolder: `Chrome Downloads/${folder}`,
      targetSize: `${IMAGE_WIDTH}x${IMAGE_HEIGHT}`,
      colorSpace: "sRGB",
      results,
    };
  }

  function extractProductFromDocument(
    expectedCode,
    expectedJan,
    doc = document,
    pageUrl = location.href,
  ) {
    const status = getPageStatus(doc, pageUrl);
    if (status.status !== "product_page") {
      return {
        ...status,
        expectedCode,
        expectedJan,
        identity: { codeFound: false, janFound: false },
        priceText: "",
        specText: "",
        specRows: [],
        imageUrls: [],
      };
    }
    const snap = snapshotProductDocument(
      expectedCode,
      expectedJan,
      doc,
      pageUrl,
      DEFAULT_IGNORE_SPEC_LABELS,
    );
    return buildScrapeResult(snap, expectedCode, expectedJan, true, pageUrl);
  }

  function headerKind(value) {
    const n = String(value || "")
      .normalize("NFKC")
      .replace(/[\s　]/g, "")
      .toLowerCase();
    if (n.includes("janコード") || n === "jan" || n === "janコード")
      return "jan";
    if (n.includes("発注番号")) return "code";
    return "";
  }

  function addPanel() {
    if (document.getElementById(ROOT_ID)) return;
    const host = document.createElement("div");
    host.id = ROOT_ID;
    host.style.cssText =
      "all:initial; position:fixed; z-index:2147483647; top:14px; right:14px; width:560px; max-width:calc(100vw - 28px);";
    const root = host.attachShadow({ mode: "open" });
    root.innerHTML = `
      <style>
        *{box-sizing:border-box}:host{all:initial;font-family:Segoe UI,Arial,sans-serif;color:#1f2937}
        .panel{background:#fff;border:1px solid #cfd7e2;border-radius:14px;box-shadow:0 16px 50px rgba(15,23,42,.25);overflow:hidden;font:13px/1.45 Segoe UI,Arial,sans-serif;color:#1f2937}
        .head{display:flex;align-items:center;gap:10px;padding:12px 14px;background:#123c63;color:#fff;cursor:move;user-select:none}
        .brand{flex:1;min-width:0}.brand b{display:block;font-size:14px}.brand small{display:block;color:#c8d9e8;font-size:11px}
        .head button{background:transparent;color:#fff;border:0;padding:3px 7px;cursor:pointer;font-size:17px;border-radius:5px}
        .head button:hover{background:rgba(255,255,255,.15)}
        .body{padding:12px;max-height:min(78vh,760px);overflow:auto}.context{font-size:11px;color:#556477;margin:0 0 10px}
        label{display:block;font-weight:650;margin:10px 0 4px;font-size:12px}
        input,select,textarea{width:100%;border:1px solid #cbd5e1;border-radius:7px;padding:8px 9px;background:#fff;color:#111827;font:12px Segoe UI,Arial,sans-serif;outline:none}
        textarea{resize:vertical;min-height:76px;line-height:1.4}input:focus,select:focus,textarea:focus{border-color:#2475bd;box-shadow:0 0 0 2px rgba(36,117,189,.12)}
        button.action{width:100%;border:1px solid #cbd5e1;border-radius:8px;background:#f8fafc;color:#1f2937;padding:9px 10px;margin:7px 0 0;cursor:pointer;font:600 12px Segoe UI,Arial,sans-serif;text-align:left}
        button.action:hover{background:#eef4f9}button.primary{background:#155e9b;border-color:#155e9b;color:#fff}button.primary:hover{background:#104a7a}button:disabled{opacity:.55;cursor:wait}
        .hint{font-size:11px;line-height:1.45;color:#64748b;margin:7px 0}.output{white-space:pre-wrap;overflow-wrap:anywhere;max-height:250px;overflow:auto;border:1px solid #dce4ed;background:#f8fafc;border-radius:8px;padding:9px;margin-top:9px;font:11px/1.45 Consolas,monospace;color:#334155}
        .status{font-size:11px;padding:7px 8px;border-radius:7px;background:#eff6ff;color:#1e40af;margin:8px 0}.status.error{background:#fff1f2;color:#9f1239}.status.good{background:#f0fdf4;color:#166534}progress{width:100%;height:10px;margin:0 0 6px;accent-color:#155e9b}
        .rule{height:1px;background:#e2e8f0;margin:12px 0}.hidden{display:none!important}.footer{font-size:10px;color:#8490a0;margin-top:10px}
        .smallrow{display:grid;grid-template-columns:1fr 1fr;gap:8px}
        .product-grid{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:9px;margin:7px 0 2px}
        .grid-col{min-width:0}
        .grid-head{padding:8px 9px;border:1px solid #cbd5e1;border-radius:7px 7px 0 0;background:#eaf1f8;color:#173b5c;font-weight:750;font-size:12px}
        textarea.grid-input{display:block;width:100%;height:170px;min-height:120px;border-radius:0 0 7px 7px;border-top:0;resize:vertical;white-space:pre;overflow:auto;font:12px/1.55 Consolas,monospace}
        .settings-row{display:grid;grid-template-columns:1fr 1fr;gap:9px;align-items:end}
        .setting-note{font-size:10px;line-height:1.4;color:#64748b;padding:4px 0 8px}
      </style>
      <section class="panel">
        <header class="head" id="dragHead"><div class="brand"><b>IDATEN Extension</b></div><button id="minBtn" title="Thu gọn">−</button><button id="closeBtn" title="Đóng">×</button></header>
        <div class="body" id="panelBody">
          <p class="context" id="contextLine"></p>
          <div class="status" id="statusLine">Sẵn sàng.</div>
          <div class="settings-row">
            <div>
              <label for="filenameMode">Đặt tên ảnh theo</label>
              <select id="filenameMode"><option value="jan">JAN</option><option value="code">発注番号</option></select>
            </div>
          </div>
          <label for="imageFolderInput">Thư mục lưu ảnh (trong Downloads)</label>
          <input id="imageFolderInput" spellcheck="false" autocomplete="off">
          <div class="setting-note" id="imageFolderNote"></div>
          <label>Danh sách sản phẩm</label>
          <div class="product-grid">
            <div class="grid-col"><div class="grid-head">JAN</div><textarea class="grid-input" id="janListInput" rows="8" spellcheck="false" autocomplete="off" aria-label="Danh sách JAN; hỗ trợ Ctrl+A, Ctrl+C, Ctrl+V" placeholder="Mỗi dòng một JAN; có thể để trống"></textarea></div>
            <div class="grid-col"><div class="grid-head">発注番号 *</div><textarea class="grid-input" id="codeListInput" rows="8" spellcheck="false" autocomplete="off" aria-label="Danh sách 発注番号; hỗ trợ Ctrl+A, Ctrl+C, Ctrl+V" placeholder="Mỗi dòng một 発注番号 (bắt buộc)"></textarea></div>
          </div>
          <button class="action" id="parseBatchBtn">Đọc danh sách</button>
          <div class="status" id="batchInfo">Chưa có danh sách.</div>
          <progress id="batchProgressBar" value="0" max="1" aria-label="Tiến trình"></progress>
          <div class="smallrow"><button class="action primary" id="startBatchBtn" disabled>Chạy / tiếp tục</button><button class="action" id="stopBatchBtn" disabled>Dừng sau sản phẩm hiện tại</button></div>
          <div class="smallrow"><button class="action" id="exportBatchBtn" disabled>Xuất file kết quả</button><button class="action" id="exportBatchJsonBtn" disabled>Xuất file JSON kết quả</button></div>
          <button class="action" id="checkBtn">Kiểm tra phiên IDATEN</button>
          <button class="action" id="readCurrentBtn">Đọc dữ liệu của tab IDATEN hiện tại</button>
          <button class="action" id="downloadBtn">Tải JSON kết quả gần nhất</button>
          <pre class="output" id="outputBox">Chưa có kết quả.</pre>
        </div>
      </section>`;
    document.documentElement.appendChild(host);

    const $ = (id) => root.getElementById(id);
    // Keep Google Sheets' global shortcuts from hijacking native textarea editing.
    // Do not preventDefault: Ctrl+A/C/V/X should retain the browser's normal behaviour.
    for (const input of [$("janListInput"), $("codeListInput")]) {
      if (!input) continue;
      input.addEventListener("input", () => {
        loadedSheetSourceRows = null;
      });
      input.style.userSelect = "text";
      input.style.webkitUserSelect = "text";
      input.addEventListener(
        "keydown",
        (event) => {
          if (
            (event.ctrlKey || event.metaKey) &&
            ["a", "c", "v", "x"].includes(String(event.key || "").toLowerCase())
          ) {
            event.stopPropagation();
          }
        },
        true,
      );
      for (const eventName of ["copy", "cut", "paste"]) {
        input.addEventListener(
          eventName,
          (event) => event.stopPropagation(),
          true,
        );
      }
    }
    // Image folder: defaults to image_<spreadsheet file name>; follows the file
    // name (e.g. after a rename) until the user types their own name.
    let imageFolderEdited = false;
    const folderInput = $("imageFolderInput");
    folderInput.value = defaultImageFolder();
    folderInput.addEventListener("input", () => {
      imageFolderEdited = folderInput.value.trim() !== "";
      updateBatchInfo();
    });
    folderInput.addEventListener("focus", () => {
      if (!imageFolderEdited) folderInput.value = defaultImageFolder();
    });
    for (const eventName of ["keydown", "copy", "cut", "paste"]) {
      // Stop Google Sheets shortcuts from grabbing keys typed in this box.
      folderInput.addEventListener(eventName, (e) => e.stopPropagation(), true);
    }
    function updateFolderNote() {
      $("imageFolderNote").textContent = batchJob?.imageFolder
        ? `Danh sách hiện tại đang lưu vào: Downloads/${batchJob.imageFolder} (danh sách mới sẽ dùng tên ở ô trên).`
        : "Khi bấm Chạy: nếu thư mục cùng tên đã có sẽ tự đổi thành _1, _2…";
    }

    const status = (message, type = "") => {
      $("statusLine").textContent = message;
      $("statusLine").className = `status ${type}`.trim();
    };
    const showOutput = (value) => {
      $("outputBox").textContent =
        typeof value === "string" ? value : JSON.stringify(value, null, 2);
    };

    // Batch state is persisted after each product so a refreshed sheet can resume.
    let batchJob = null;
    let batchRunning = false;
    let batchStopRequested = false;
    let loadedSheetSourceRows = null;
    const BATCH_STORAGE_KEY = "idatenBatchJobV2";
    const batchDone = (item) => item.status === "done";
    const batchPermanentInvalid = (item) =>
      item.status === "failed" &&
      (String(item.result?.error || "").includes(
        "発注番号 có ký tự không được hỗ trợ",
      ) ||
        item.result?.error === "LỖI: thiếu 発注番号");
    const batchNeedsWork = (item) =>
      !batchDone(item) && !batchPermanentInvalid(item);

    function updateBatchInfo(extra = "") {
      updateFolderNote();
      const info = $("batchInfo");
      if (!batchJob?.items?.length) {
        info.textContent = extra || "Chưa có danh sách hàng loạt.";
        const progress = $("batchProgressBar");
        progress.max = 1;
        progress.value = 0;
        $("startBatchBtn").disabled = true;
        $("stopBatchBtn").disabled = true;
        $("exportBatchBtn").disabled = true;
        $("exportBatchJsonBtn").disabled = true;
        return;
      }
      const total = batchJob.items.length;
      const done = batchJob.items.filter(batchDone).length;
      const partial = batchJob.items.filter(
        (x) => x.status === "partial",
      ).length;
      const failed = batchJob.items.filter((x) => x.status === "failed").length;
      const pending = total - done - partial - failed;
      const progress = $("batchProgressBar");
      progress.max = Math.max(1, total);
      progress.value = batchJob.items.filter((x) =>
        ["done", "partial", "failed", "running"].includes(x.status),
      ).length;
      info.textContent = `${batchRunning ? "ĐANG CHẠY · " : ""}${total} sản phẩm | hoàn tất ${done} | chưa đủ ${partial} | lỗi ${failed} | còn ${pending}${extra ? " · " + extra : ""}`;
      $("startBatchBtn").disabled =
        batchRunning || !batchJob.items.some(batchNeedsWork);
      $("stopBatchBtn").disabled = !batchRunning;
      $("exportBatchBtn").disabled = !batchJob.items.some((x) => x.result);
      $("exportBatchJsonBtn").disabled = !batchJob.items.some((x) => x.result);
    }

    async function saveBatchJob() {
      if (!batchJob) return;
      batchJob.updatedAt = new Date().toISOString();
      try {
        await chrome.storage.local.set({ [BATCH_STORAGE_KEY]: batchJob });
      } catch (error) {
        status(
          `Không lưu được trạng thái hàng loạt: ${error.message}`,
          "error",
        );
      }
      updateBatchInfo();
    }

    function parseTsv(text) {
      // TSV clipboard can quote cells that contain tabs or line breaks.
      const rows = [];
      let row = [],
        cell = "",
        quoted = false;
      const src = String(text || "").replace(/^\uFEFF/, "");
      for (let i = 0; i < src.length; i += 1) {
        const ch = src[i];
        if (ch === '"') {
          if (quoted && src[i + 1] === '"') {
            cell += '"';
            i += 1;
          } else quoted = !quoted;
        } else if (ch === "\t" && !quoted) {
          row.push(cell);
          cell = "";
        } else if ((ch === "\n" || ch === "\r") && !quoted) {
          if (ch === "\r" && src[i + 1] === "\n") i += 1;
          row.push(cell);
          rows.push(row);
          row = [];
          cell = "";
        } else cell += ch;
      }
      if (cell.length || row.length) {
        row.push(cell);
        rows.push(row);
      }
      return rows;
    }

    function parseColumnLines(text, expectedKind) {
      const normalized = String(text || "")
        .replace(/^\uFEFF/, "")
        .replace(/\r\n?/g, "\n");
      const lines = normalized.split("\n");
      const hadHeader =
        lines.length > 0 && headerKind(lines[0]) === expectedKind;
      if (hadHeader) lines.shift();
      // Keep empty interior lines. They carry row alignment when JAN is missing.
      return { lines: lines.map((value) => cleanText(value)), hadHeader };
    }

    function findTsvColumns(text) {
      const grid = parseTsv(text);
      for (let r = 0; r < grid.length; r += 1) {
        let janCol = -1,
          codeCol = -1;
        grid[r].forEach((value, index) => {
          const kind = headerKind(value);
          if (kind === "jan") janCol = index;
          if (kind === "code") codeCol = index;
        });
        if (janCol >= 0 && codeCol >= 0) {
          return {
            rows: grid.slice(r + 1).map((row) => ({
              jan: cleanText(row[janCol] || ""),
              code: cleanText(row[codeCol] || ""),
            })),
            headerIndex: r,
          };
        }
      }
      return null;
    }

    function parseBatchColumns(janText, codeText) {
      let janParsed = parseColumnLines(janText, "jan");
      let codeParsed = parseColumnLines(codeText, "code");
      let alignedRows = null;
      let headerIndex = janParsed.hadHeader || codeParsed.hadHeader ? 0 : -1;

      // Backward-compatible convenience: if a full copied TSV was pasted into either grid,
      // detect JAN/code headers and split it into the two visible columns automatically.
      const combinedText = String(janText || "").includes("\t")
        ? janText
        : String(codeText || "").includes("\t")
          ? codeText
          : "";
      if (combinedText) {
        const tsv = findTsvColumns(combinedText);
        if (tsv) {
          alignedRows = tsv.rows;
          headerIndex = tsv.headerIndex;
          $("janListInput").value = alignedRows
            .map((row) => row.jan)
            .join("\n");
          $("codeListInput").value = alignedRows
            .map((row) => row.code)
            .join("\n");
          janParsed = {
            lines: alignedRows.map((row) => row.jan),
            hadHeader: false,
          };
          codeParsed = {
            lines: alignedRows.map((row) => row.code),
            hadHeader: false,
          };
        }
      }

      const janRows = janParsed.lines;
      const codeRows = codeParsed.lines;
      const totalRows = Math.max(janRows.length, codeRows.length);
      const items = [];
      let noCodeCount = 0,
        duplicateCount = 0;
      const seen = new Set();
      let last = totalRows - 1;
      while (
        last >= 0 &&
        !cleanText(janRows[last] || "") &&
        !cleanText(codeRows[last] || "")
      )
        last -= 1;
      const sourceOffset = headerIndex >= 0 ? headerIndex + 2 : 1;

      for (let r = 0; r <= last; r += 1) {
        const jan = cleanText(janRows[r] || "");
        const code = cleanText(codeRows[r] || "");
        if (!jan && !code) continue;
        const sourceRow = sourceOffset + r;
        if (!code) {
          noCodeCount += 1;
          items.push({
            sourceRow,
            jan,
            code: "",
            status: "failed",
            result: { error: "LỖI: thiếu 発注番号" },
          });
          continue;
        }
        // Product numbers may legitimately contain '/' or '\\'. Escape '/' in a regex literal,
        // otherwise it terminates the JavaScript regex before the character class is complete.
        if (!/^[A-Za-z0-9._\/\\-]{1,100}$/.test(code)) {
          items.push({
            sourceRow,
            jan,
            code,
            status: "failed",
            result: {
              error:
                "発注番号 có ký tự không được hỗ trợ (chỉ cho phép chữ, số, dấu . _ - / \\).",
            },
          });
          continue;
        }
        const key = `${jan}|${code}`;
        if (seen.has(key)) duplicateCount += 1;
        seen.add(key);
        items.push({ sourceRow, jan, code, status: "pending", result: null });
      }
      if (!items.length)
        throw new Error(
          "Không tìm thấy dòng sản phẩm. Hãy nhập ít nhất một 発注番号 vào cột bên phải.",
        );
      return { items, headerIndex, duplicateCount, noCodeCount };
    }

    function summarizeProductResult(crawl, images) {
      const p = crawl?.product || {};
      return {
        crawlOk: Boolean(crawl?.ok && p.status === "product_page"),
        crawlError: crawl?.ok
          ? ""
          : p.message || p.check || crawl?.error || "Crawl không thành công.",
        name: p.name || p.title || "",
        maker: p.maker || "",
        price: p.price ?? null,
        priceLabel: p.priceLabel || p.priceText || "",
        specText: p.specText || "",
        url: p.url || crawl?.url || "",
        check: p.check || "",
        verified: p.verified || "",
        identity: p.identity || null,
        fingerprint: p.fingerprint || "",
        specTableMissing: Boolean(p.specTableMissing),
        extractionSource: p.extractionSource || "",
        extractionEncoding: p.extractionEncoding || "",
        imageUrls: Array.isArray(p.imageUrls) ? p.imageUrls : [],
        images: images
          ? {
              ok: Boolean(images.ok),
              error: images.error || "",
              total: images.total || 0,
              succeeded: images.succeeded || 0,
              failed: images.failed || 0,
              results: (images.results || []).map((x) => ({
                ok: x.ok,
                index: Number.isInteger(x.index) ? x.index : null,
                url: x.url || "",
                filename: x.filename,
                reason: x.reason || "",
                originalWidth: x.originalWidth || null,
                originalHeight: x.originalHeight || null,
                outputWidth: x.outputWidth || null,
                outputHeight: x.outputHeight || null,
              })),
            }
          : null,
      };
    }

    async function runBatch() {
      if (batchRunning) return;
      if (!batchJob?.items?.length) {
        status(
          "Hãy dán danh sách Sheet và nhấn Đọc / chuẩn bị danh sách trước.",
          "error",
        );
        return;
      }
      if (!batchJob.items.some(batchNeedsWork)) {
        const invalidCount = batchJob.items.filter(
          batchPermanentInvalid,
        ).length;
        status(
          invalidCount
            ? `Đã chạy hết danh sách; có ${invalidCount} dòng 発注番号 không hợp lệ cần sửa rồi nạp lại.`
            : "Danh sách đã hoàn tất. Có thể xuất CSV/JSON hoặc nạp danh sách mới.",
          invalidCount ? "error" : "good",
        );
        updateBatchInfo();
        return;
      }
      // Fix the output folder once per list, so resuming keeps using the same folder.
      if (!batchJob.imageFolder) {
        if (!imageFolderEdited) folderInput.value = defaultImageFolder();
        const reserved = await chrome.runtime.sendMessage({
          type: "RESERVE_IMAGE_FOLDER",
          base: sanitizeFolderName(folderInput.value) || defaultImageFolder(),
        });
        if (!reserved?.ok || !reserved.folder) {
          status(
            `Không chọn được thư mục lưu ảnh: ${reserved?.error || "không có phản hồi"}`,
            "error",
          );
          return;
        }
        batchJob.imageFolder = reserved.folder;
        await saveBatchJob();
        status(`Ảnh sẽ được lưu vào Downloads/${reserved.folder}`, "good");
      }
      batchRunning = true;
      batchStopRequested = false;
      let consecutiveErrors = 0;
      $("startBatchBtn").disabled = true;
      $("stopBatchBtn").disabled = false;
      updateBatchInfo();
      try {
        for (let i = 0; i < batchJob.items.length; i += 1) {
          const item = batchJob.items[i];
          if (batchStopRequested) break;
          if (batchDone(item)) continue;
          if (batchPermanentInvalid(item)) continue;
          const canRetryImagesOnly =
            item.status === "partial" &&
            item.result?.crawlOk &&
            Array.isArray(item.result.imageUrls) &&
            item.result.imageUrls.length > 0 &&
            Array.isArray(item.result.images?.results) &&
            item.result.images.results.some((x) => !x.ok);
          item.status = "running";
          item.startedAt = new Date().toISOString();
          await saveBatchJob();
          status(
            `Đang crawl ${i + 1}/${batchJob.items.length}: ${item.code}`,
            "",
          );
          showOutput({
            batch: true,
            current: i + 1,
            total: batchJob.items.length,
            jan: item.jan,
            code: item.code,
            message: canRetryImagesOnly
              ? "Đang thử lại riêng các ảnh lỗi, không crawl lại thông tin sản phẩm…"
              : "Đang lấy tên, giá, thông số…",
          });
          let crawl = null,
            images = null;
          try {
            if (canRetryImagesOnly) {
              const previous = item.result;
              const oldImageResults = previous.images.results;
              const failedRows = oldImageResults.filter((x) => !x.ok);
              const inferIndex = (x) => {
                if (Number.isInteger(x.index) && x.index >= 0) return x.index;
                const file = String(x.filename || "")
                  .split(/[\\/]/)
                  .pop();
                const m = file.match(/_(\d+)\.(?:jpe?g)$/i);
                if (m) return Number(m[1]);
                if (/\.jpe?g$/i.test(file)) return 0;
                return -1;
              };
              const failedIndexes = [
                ...new Set(
                  failedRows
                    .map(inferIndex)
                    .filter(
                      (idx) => idx >= 0 && idx < previous.imageUrls.length,
                    ),
                ),
              ];
              if (failedIndexes.length) {
                const retryProduct = {
                  status: "product_page",
                  expectedCode: item.code,
                  expectedJan: item.jan,
                  title: previous.name,
                  name: previous.name,
                  maker: previous.maker,
                  url: previous.url,
                  imageUrls: failedIndexes.map(
                    (idx) => previous.imageUrls[idx],
                  ),
                };
                images = await chrome.runtime.sendMessage({
                  type: "DOWNLOAD_PRODUCT_IMAGES",
                  imageFolder: batchJob.imageFolder,
                  code: item.code,
                  jan: item.jan,
                  filenameMode:
                    batchJob.filenameMode || $("filenameMode").value,
                  product: retryProduct,
                  imageIndexes: failedIndexes,
                  silentProgress: true,
                });
                const merged = new Map();
                for (const result of oldImageResults) {
                  const idx = inferIndex(result);
                  if (idx >= 0) merged.set(idx, { ...result, index: idx });
                }
                for (const result of images?.results || []) {
                  const idx = Number.isInteger(result.index)
                    ? result.index
                    : inferIndex(result);
                  if (idx >= 0) merged.set(idx, { ...result, index: idx });
                }
                const mergedResults = [...merged.values()].sort(
                  (a, b) => a.index - b.index,
                );
                const mergedImages = {
                  ok:
                    mergedResults.length > 0 &&
                    mergedResults.every((x) => x.ok),
                  total: previous.imageUrls.length,
                  succeeded: mergedResults.filter((x) => x.ok).length,
                  failed: mergedResults.filter((x) => !x.ok).length,
                  error: mergedResults.some((x) => !x.ok)
                    ? "Một hoặc nhiều ảnh vẫn tải thất bại."
                    : "",
                  results: mergedResults,
                };
                item.result.images = mergedImages;
                item.status = mergedImages.failed ? "partial" : "done";
                item.finishedAt = new Date().toISOString();
                consecutiveErrors = 0; // Product crawl itself already succeeded.
              } else {
                // Old partial cache didn't retain failed image indexes; do a full refresh once.
                item.status = "pending";
                item.result = null;
                i -= 1;
                continue;
              }
            } else {
              // Retry transient crawl failures once, but do not hammer a known-expired session.
              for (
                let attempt = 1;
                attempt <= PRODUCT_RETRY_COUNT;
                attempt += 1
              ) {
                crawl = await chrome.runtime.sendMessage({
                  type: "CRAWL_PRODUCT_BACKGROUND",
                  code: item.code,
                  jan: item.jan,
                  ignoreNorm: DEFAULT_IGNORE_SPEC_LABELS,
                });
                const productStatus = crawl?.product?.status || "";
                if (crawl?.ok && productStatus === "product_page") break;
                const combined = `${crawl?.error || ""} ${crawl?.product?.message || ""} ${productStatus}`;
                const sessionError =
                  /login_required|session.*(?:hết hạn|chưa sử dụng được)|đăng nhập|ログイン|認証/i.test(
                    combined,
                  );
                if (attempt >= PRODUCT_RETRY_COUNT || sessionError) break;
                await delay(220);
              }
              const product = crawl?.product;
              if (crawl?.ok && product?.status === "product_page") {
                consecutiveErrors = 0;
                status(
                  `Đã crawl ${i + 1}/${batchJob.items.length}: ${item.code} · đang xử lý ảnh…`,
                  "",
                );
                if (
                  Array.isArray(product.imageUrls) &&
                  product.imageUrls.length
                ) {
                  images = await chrome.runtime.sendMessage({
                    type: "DOWNLOAD_PRODUCT_IMAGES",
                    imageFolder: batchJob.imageFolder,
                    code: item.code,
                    jan: item.jan,
                    filenameMode:
                      batchJob.filenameMode || $("filenameMode").value,
                    product,
                    silentProgress: true,
                  });
                } else {
                  images = {
                    ok: false,
                    total: 0,
                    succeeded: 0,
                    failed: 0,
                    results: [],
                    error: "Không tìm thấy ảnh sản phẩm thật.",
                  };
                }
                const summary = summarizeProductResult(crawl, images);
                item.result = summary;
                item.finishedAt = new Date().toISOString();
                if (!summary.crawlOk) item.status = "failed";
                else if (
                  !images?.ok ||
                  (images.failed || 0) > 0 ||
                  !(images.total > 0)
                )
                  item.status = "partial";
                else item.status = "done";
              } else {
                const summary = summarizeProductResult(crawl, images);
                item.result = summary;
                item.finishedAt = new Date().toISOString();
                item.status = "failed";
                consecutiveErrors += 1;
              }
            }
          } catch (error) {
            item.status = "failed";
            item.finishedAt = new Date().toISOString();
            item.result = summarizeProductResult(crawl, images);
            item.result.error = error?.message || String(error);
            consecutiveErrors += 1;
          }
          await saveBatchJob();
          updateBatchInfo();
          const result = item.result || {};
          const stateText =
            item.status === "done"
              ? "hoàn tất"
              : item.status === "partial"
                ? "crawl xong nhưng ảnh còn lỗi"
                : "thất bại";
          status(
            `${i + 1}/${batchJob.items.length} · ${item.code}: ${stateText}`,
            item.status === "done"
              ? "good"
              : item.status === "partial"
                ? ""
                : "error",
          );
          showOutput({
            row: item.sourceRow,
            jan: item.jan,
            code: item.code,
            status: item.status,
            consecutiveErrors,
            result,
          });
          if (consecutiveErrors >= MAX_CONSECUTIVE_ERRORS) {
            batchStopRequested = true;
            status(
              `Đã tự dừng do ${MAX_CONSECUTIVE_ERRORS} lỗi liên tiếp. Trạng thái đã được lưu; kiểm tra mạng/session rồi bấm tiếp tục.`,
              "error",
            );
            await saveBatchJob();
            break;
          }
          // Faster than v0.6 while retaining a brief pause between product requests.
          await delay(BATCH_DELAY_MS);
        }
      } finally {
        batchRunning = false;
        await saveBatchJob();
        updateBatchInfo(
          batchStopRequested
            ? "đã yêu cầu dừng / tự dừng do lỗi liên tiếp"
            : "xử lý lượt hiện tại xong",
        );
        const unfinished = batchJob.items.filter(batchNeedsWork).length;
        const invalidCount = batchJob.items.filter(
          batchPermanentInvalid,
        ).length;
        status(
          batchStopRequested
            ? `Đã dừng sau sản phẩm hiện tại hoặc do lỗi liên tiếp. Còn ${unfinished} sản phẩm có thể tiếp tục.`
            : unfinished
              ? `Đã chạy qua danh sách; còn ${unfinished} sản phẩm lỗi/chưa đủ ảnh, có thể bấm tiếp tục để thử lại.`
              : invalidCount
                ? `Đã chạy hết các dòng hợp lệ; còn ${invalidCount} dòng 発注番号 không hợp lệ cần sửa và nạp lại.`
                : "Đã hoàn tất toàn bộ danh sách.",
          unfinished || invalidCount ? "" : "good",
        );
      }
    }

    async function exportBatch(format) {
      if (!batchJob?.items?.some((x) => x.result)) {
        status("Chưa có kết quả để xuất.", "error");
        return;
      }

      let filename, text, mime;
      const stamp = new Date().toISOString().replace(/[:.]/g, "-");

      if (format === "json") {
        filename = `IDATEN_batch_${stamp}.json`;
        text = JSON.stringify(
          {
            createdAt: batchJob.createdAt,
            updatedAt: batchJob.updatedAt,
            total: batchJob.items.length,
            items: batchJob.items,
          },
          null,
          2,
        );
        mime = "application/json;charset=utf-8";
      } else {
        const headers = [
          "source_row",
          "jan",
          "発注番号",
          "spec",
          "price",
          "product_name",
          "page_url",
          "verified_by",
          "check",
          "status",
          "image_total",
          "image_succeeded",
          "image_failed",
          "error",
          "extraction_source",
          "extraction_encoding",
        ];

        const esc = (str) =>
          String(str ?? "")
            .replace(/&/g, "&amp;")
            .replace(/</g, "&lt;")
            .replace(/>/g, "&gt;")
            .replace(/"/g, "&quot;");

        let rowsHtml = "";
        for (const item of batchJob.items) {
          const r = item.result || {},
            im = r.images || {};
          const failedReasons = (im.results || [])
            .filter((x) => !x.ok && x.reason)
            .map((x) => x.reason)
            .join("; ");
          const error =
            r.error || r.crawlError || im.error || failedReasons || "";

          const specHtml = esc(r.specText).replace(
            /\r?\n/g,
            '<br style="mso-data-placement:same-cell;" />',
          );

          rowsHtml += `<tr>
            <td>${item.sourceRow}</td>
            <td style="mso-number-format:'\\@';">${esc(item.jan)}</td>
            <td style="mso-number-format:'\\@';">${esc(item.code)}</td>
            <td style="white-space:pre-wrap;">${specHtml}</td>
            <td>${r.price ?? ""}</td>
            <td>${esc(r.name)}</td>
            <td>${esc(r.url)}</td>
            <td>${esc(r.verified)}</td>
            <td>${esc(r.check)}</td>
            <td>${esc(item.status)}</td>
            <td>${im.total || 0}</td>
            <td>${im.succeeded || 0}</td>
            <td>${im.failed || 0}</td>
            <td>${esc(error)}</td>
            <td>${esc(r.extractionSource)}</td>
            <td>${esc(r.extractionEncoding)}</td>
          </tr>`;
        }

        text = `<html xmlns:o="urn:schemas-microsoft-microsoft-com:office:office" xmlns:x="urn:schemas-microsoft-microsoft-com:office:excel" xmlns="http://www.w3.org/TR/REC-html40">
        <head>
          <meta http-equiv="Content-Type" content="text/html; charset=utf-8"/>
          <style>
            td { mso-number-format:'\\@'; vertical-align: top; }
            th { background-color: #f2f2f2; font-weight: bold; }
          </style>
        </head>
        <body>
          <table border="1">
            <thead><tr>${headers.map((h) => `<th>${esc(h)}</th>`).join("")}</tr></thead>
            <tbody>${rowsHtml}</tbody>
          </table>
        </body>
        </html>`;

        filename = `IDATEN_batch_${stamp}.xls`;
        mime = "application/vnd.ms-excel;charset=utf-8";
      }

      const response = await chrome.runtime.sendMessage({
        type: "DOWNLOAD_BATCH_EXPORT",
        filename,
        text,
        mime,
      });
      if (!response?.ok)
        throw new Error(response?.error || "Không xuất được file kết quả.");
      status(`Đã gửi yêu cầu tải ${filename}.`, "good");
      showOutput({
        ok: true,
        filename,
        total: batchJob.items.length,
        downloadId: response.downloadId,
      });
    }

    $("closeBtn").addEventListener("click", () => host.remove());
    $("minBtn").addEventListener("click", () => {
      const hidden = $("panelBody").classList.toggle("hidden");
      $("minBtn").textContent = hidden ? "+" : "−";
    });
    let drag = null;
    $("dragHead").addEventListener("pointerdown", (event) => {
      if (event.target.closest("button")) return;
      const rect = host.getBoundingClientRect();
      drag = {
        x: event.clientX,
        y: event.clientY,
        left: rect.left,
        top: rect.top,
      };
      $("dragHead").setPointerCapture?.(event.pointerId);
    });
    $("dragHead").addEventListener("pointermove", (event) => {
      if (!drag) return;
      const left = Math.max(
        0,
        Math.min(window.innerWidth - 80, drag.left + event.clientX - drag.x),
      );
      const top = Math.max(
        0,
        Math.min(window.innerHeight - 50, drag.top + event.clientY - drag.y),
      );
      host.style.left = `${left}px`;
      host.style.top = `${top}px`;
      host.style.right = "auto";
    });
    $("dragHead").addEventListener("pointerup", () => {
      drag = null;
    });
    $("dragHead").addEventListener("pointercancel", () => {
      drag = null;
    });

    $("filenameMode").addEventListener("change", async () => {
      if (batchJob) {
        batchJob.filenameMode = $("filenameMode").value;
        await saveBatchJob();
        status(
          `Đã cập nhật cách đặt tên ảnh cho batch: ${batchJob.filenameMode === "jan" ? "JAN" : "発注番号"}.`,
          "good",
        );
      }
    });

    $("parseBatchBtn").addEventListener("click", async () => {
      try {
        const parsed = parseBatchColumns(
          $("janListInput").value,
          $("codeListInput").value,
        );
        // Keep the actual Google Sheets row number in CSV/JSON results for a range loaded by the button.
        if (loadedSheetSourceRows) {
          for (const item of parsed.items) {
            const inputIndex = Number(item.sourceRow) - 1;
            if (Number.isInteger(loadedSheetSourceRows[inputIndex]))
              item.sourceRow = loadedSheetSourceRows[inputIndex];
          }
        }
        batchJob = {
          version: 2,
          createdAt: new Date().toISOString(),
          updatedAt: new Date().toISOString(),
          filenameMode: $("filenameMode").value,
          source: "Google Sheets two-column lists",
          headerRowInCopiedRange: parsed.headerIndex + 1,
          duplicateCount: parsed.duplicateCount,
          noCodeCount: parsed.noCodeCount,
          items: parsed.items,
        };
        await saveBatchJob();
        updateBatchInfo(
          `phát hiện ${parsed.duplicateCount} dòng trùng (đã giữ nguyên), ${parsed.noCodeCount} dòng JAN có dữ liệu nhưng thiếu 発注番号`,
        );
        status(
          `Đã chuẩn bị ${parsed.items.length} dòng. JAN có thể trống; 発注番号 phải có. Bấm Chạy / tiếp tục hàng loạt.`,
          "good",
        );
        showOutput({
          ok: true,
          total: parsed.items.length,
          duplicateCount: parsed.duplicateCount,
          noCodeCount: parsed.noCodeCount,
          filenameMode: batchJob.filenameMode,
          sample: parsed.items.slice(0, 5),
        });
      } catch (error) {
        status(error.message || String(error), "error");
        showOutput({ ok: false, error: error.message || String(error) });
      }
    });
    $("startBatchBtn").addEventListener("click", () => {
      runBatch().catch((error) =>
        status(error.message || String(error), "error"),
      );
    });
    $("stopBatchBtn").addEventListener("click", () => {
      if (!batchRunning) return;
      batchStopRequested = true;
      status(
        "Đã nhận yêu cầu dừng; sẽ dừng sau khi sản phẩm đang chạy kết thúc.",
      );
      $("stopBatchBtn").disabled = true;
    });
    $("exportBatchBtn").addEventListener("click", () =>
      exportBatch("csv").catch((error) =>
        status(error.message || String(error), "error"),
      ),
    );
    $("exportBatchJsonBtn").addEventListener("click", () =>
      exportBatch("json").catch((error) =>
        status(error.message || String(error), "error"),
      ),
    );

    $("checkBtn").addEventListener("click", async () => {
      let candidate = batchJob?.items?.find(
        (item) => item.code && !batchPermanentInvalid(item),
      );
      if (!candidate) {
        try {
          const parsed = parseBatchColumns(
            $("janListInput").value,
            $("codeListInput").value,
          );
          candidate = parsed.items.find(
            (item) => item.code && !batchPermanentInvalid(item),
          );
        } catch (_) {}
      }
      const code = candidate?.code || "";
      const jan = candidate?.jan || "";
      status(
        code
          ? `Đang xác nhận session bằng mã đầu tiên trong danh sách: ${code}…`
          : "Đang kiểm tra các tab IDATEN…",
      );
      try {
        const result = await chrome.runtime.sendMessage({
          type: "CHECK_IDATEN_SESSION",
          code,
          jan,
        });
        showOutput(result);
        const type =
          result.sessionStatus === "authenticated"
            ? "good"
            : result.sessionStatus === "unknown" ||
                result.sessionStatus === "login_required"
              ? "error"
              : "";
        status(result.message || "Đã kiểm tra.", type);
      } catch (error) {
        status(error.message, "error");
        showOutput({ ok: false, error: error.message });
      }
    });

    $("readCurrentBtn").addEventListener("click", () => {
      const result = extractProductFromDocument(
        "",
        "",
        document,
        location.href,
      );
      showOutput(result);
      status(
        result.status === "product_page"
          ? "Đã đọc DOM của tab IDATEN hiện tại."
          : result.message,
        result.status === "product_page" ? "good" : "error",
      );
    });

    $("downloadBtn").addEventListener("click", async () => {
      try {
        const result = await chrome.runtime.sendMessage({
          type: "DOWNLOAD_LAST_RESULT",
        });
        status(
          result?.message || result?.error || "Đã xử lý yêu cầu tải.",
          result?.ok ? "good" : "error",
        );
        if (result?.ok) showOutput(result);
      } catch (error) {
        status(error.message, "error");
      }
    });

    chrome.storage.local
      .get([BATCH_STORAGE_KEY])
      .then(async (saved) => {
        batchJob = saved?.[BATCH_STORAGE_KEY] || null;
        if (batchJob?.items?.length) {
          if (
            batchJob.filenameMode === "jan" ||
            batchJob.filenameMode === "code"
          )
            $("filenameMode").value = batchJob.filenameMode;
          for (const item of batchJob.items)
            if (item.status === "running") item.status = "pending";
          await saveBatchJob();
          updateBatchInfo(
            "đã khôi phục trạng thái đã lưu; kiểm tra kiểu đặt tên ảnh ở phía trên",
          );
        } else updateBatchInfo();
      })
      .catch(() => {});

    chrome.runtime
      .sendMessage({ type: "GET_LAST_RESULT" })
      .then((cached) => {
        if (cached?.lastProductResult) {
          showOutput({
            savedAt: cached.lastProductResultAt,
            ...cached.lastProductResult,
          });
          status(
            "Đã khôi phục kết quả crawl gần nhất từ chrome.storage.local.",
          );
        }
      })
      .catch(() => {});
  }

  chrome.runtime.onMessage.addListener((message, _sender, sendResponse) => {
    if (!message || typeof message.type !== "string") return;
    if (message.type === "TOGGLE_PANEL") {
      const existing = document.getElementById(ROOT_ID);
      if (existing) existing.remove();
      else addPanel();
      sendResponse({ ok: true, visible: !existing });
      return;
    }
    if (message.type === "CHECK_PAGE_STATUS") {
      sendResponse(getPageStatus());
      return;
    }
    if (message.type === "EXTRACT_PRODUCT_TEST") {
      sendResponse(
        extractProductFromDocument(
          String(message.expectedCode || ""),
          String(message.expectedJan || ""),
          document,
          location.href,
        ),
      );
      return;
    }
    if (message.type === "FETCH_AND_EXTRACT_PRODUCT") {
      fetchAndExtractProduct(
        message.code,
        message.jan,
        message.productUrl,
        message.ignoreNorm,
      )
        .then(sendResponse)
        .catch((error) =>
          sendResponse({
            status: "fetch_error",
            message: error.message,
            url: message.productUrl || "",
          }),
        );
      return true;
    }
    if (message.type === "PROCESS_PRODUCT_IMAGES") {
      processProductImages(message)
        .then(sendResponse)
        .catch((error) =>
          sendResponse({ ok: false, error: error?.message || String(error) }),
        );
      return true;
    }
    if (message.type === "CRAWL_RESULT_PUSH") {
      const root = document.getElementById(ROOT_ID)?.shadowRoot;
      if (root) {
        const output = root.getElementById("outputBox");
        const status = root.getElementById("statusLine");
        if (output)
          output.textContent = JSON.stringify(message.result, null, 2);
        if (status) {
          status.textContent = message.result?.ok
            ? "Crawl hoàn thành ở nền."
            : message.result?.error || "Crawl không thành công.";
          status.className = `status ${message.result?.ok ? "good" : "error"}`;
        }
      }
      sendResponse({ ok: true });
    }
  });
})();
