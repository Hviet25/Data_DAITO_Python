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

  // A page asks for a login only when it shows the login form (ID / password /
  // OTP fields or the sign-in button). The URL says nothing: IDATEN serves the
  // logged-in portal at ".../EOCCAK001_login.html/?UnifyId=1&UIUserId=…" too.
  function isLoginForm(doc) {
    return Boolean(
      doc?.querySelector(
        'input[type="password"], input[name="userName"], #otp-code, #signin-button',
      ),
    );
  }
  // The login page's path; only meaningful together with isLoginForm().
  function isLoginPathUrl(url) {
    try {
      return /\/EOCCAK001_login\.html|\/login(?:[/?#]|$)/i.test(
        new URL(url).pathname + "/",
      );
    } catch (_) {
      return false;
    }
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
    const txt = bodyText(doc);
    // Decided by the page itself, never by the URL: after a time-out IDATEN shows
    // the LOGGED-IN portal at ".../EOCCAK001_login.html/?UnifyId=1&UIUserId=…".
    const hasLoginFields = isLoginForm(doc);
    const hasProductSignature = Boolean(
      title ||
      maker ||
      doc.querySelector("#jcarouselH li img.itemImgMaxWH111") ||
      /仕切価格/.test(txt),
    );

    if (hasLoginFields) {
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
      return [renderedText(th).trim(), renderedText(td).trim()];
    });
  }

  // innerText of a rendered page (tab / iframe). A document from DOMParser is never
  // rendered, so innerText there is plain textContent: rebuild the line breaks instead.
  function renderedText(el) {
    if (!el) return "";
    if (el.ownerDocument?.defaultView)
      return String(el.innerText || el.textContent || "");
    const copy = el.cloneNode(true);
    copy.querySelectorAll("script,style,noscript").forEach((n) => n.remove());
    copy.querySelectorAll("br").forEach((n) => n.replaceWith("\n"));
    copy
      .querySelectorAll("p,div,li,tr,dt,dd,h1,h2,h3,h4,h5,h6")
      .forEach((n) => n.append("\n"));
    return String(copy.textContent || "")
      .split("\n")
      .map((line) => line.replace(/[\s ]+/g, " ").trim())
      .filter(Boolean)
      .join("\n");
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
        if (
          isForceLoginUrl(current.url) ||
          (isLoginPathUrl(current.url) &&
            frame.dataset.idatenLoadedAt &&
            !isLoginForm(current.doc))
        )
          return { status: "force_login", url: current.url, snap: null, stable: false };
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

  function createHiddenFrame(url, sandbox = "") {
    const frame = document.createElement("iframe");
    frame.setAttribute("aria-hidden", "true");
    if (sandbox) frame.setAttribute("sandbox", sandbox); // must be set before src
    frame.tabIndex = -1;
    frame.style.cssText =
      "position:fixed!important;left:-12000px!important;top:0!important;width:1280px!important;height:900px!important;opacity:0!important;pointer-events:none!important;border:0!important;z-index:-2147483648!important;";
    frame.dataset.idatenLoadedAt = "";
    frame.addEventListener("load", () => {
      frame.dataset.idatenLoadedAt = String(Date.now());
    });
    frame.src = url;
    document.documentElement.appendChild(frame);
    return frame;
  }

  // --------------------------------------------------------------------
  // Session lost (after a while IDATEN redirects to EOCCCC704_forcelogin.html,
  // or to the login page): open the "continue" link (?forcelogin=1) and read
  // the code again. The tab running the crawl never navigates away.
  // --------------------------------------------------------------------
  const FORCE_LOGIN_RE = /EOCCCC704_forcelogin/i;
  const FORCE_LOGIN_PATH =
    "/portal/pub/comm/EOCCCC704_forcelogin.html/?forcelogin=1";
  const FORCE_LOGIN_BUTTON =
    "#main > div > div.resultSec01 > p.btn > a:nth-child(2)";
  // Link opened this many times in a row with no page read successfully in
  // between: it is not helping, so stop and ask for a new login.
  const FORCE_LOGIN_TRIES = 2;
  const FORCE_LOGIN_MAX_READS = 10; // safety cap on re-reads of one code
  let forceLoginTask = null;
  let forceLoginDoneAt = 0;
  let forceLoginStreak = 0;
  // Set when the link led to the login page: until a page reads fine again, a
  // lost session is reported at once (no new link-open while the user logs in).
  let loginNeededUrl = "";
  function isForceLoginUrl(url) {
    return FORCE_LOGIN_RE.test(String(url || ""));
  }

  // Opens the "continue" link with this tab's cookies (same as clicking the button).
  async function openForceLoginLink() {
    const link = new URL(FORCE_LOGIN_PATH, location.origin).href;
    const response = await fetchWithTimeout(
      link,
      {
        method: "GET",
        credentials: "include",
        cache: "no-store",
        redirect: "follow",
        headers: { Accept: "text/html,application/xhtml+xml" },
      },
      PRODUCT_LOAD_TIMEOUT_MS,
    );
    const finalUrl = response.url || link;
    const doc = new DOMParser().parseFromString(
      (await responseHtmlText(response)).text,
      "text/html",
    );
    // Still the page with the button (the link needs a real click): click it.
    if (doc.querySelector(FORCE_LOGIN_BUTTON)) return clickForceLogin(finalUrl);
    // The link normally lands on ".../EOCCAK001_login.html/?UnifyId=1&UIUserId=…",
    // which is the LOGGED-IN portal: session restored. Only a page that really
    // shows the login form needs the user (the extension stores no password).
    if (isLoginForm(doc)) {
      loginNeededUrl = finalUrl;
      const error = new Error("IDATEN yêu cầu đăng nhập lại");
      error.loginUrl = finalUrl;
      throw error;
    }
    return "opened";
  }

  async function clickForceLogin(url) {
    // No "allow-top-navigation": whatever the button does, it cannot replace this tab.
    const frame = createHiddenFrame(
      url,
      "allow-same-origin allow-scripts allow-forms",
    );
    try {
      let button = null;
      const deadline = Date.now() + PRODUCT_LOAD_TIMEOUT_MS;
      while (Date.now() < deadline && !button) {
        await delay(STABLE_INTERVAL_MS);
        const current = currentFrameDocument(frame);
        if (!current) continue;
        if (!isForceLoginUrl(current.url) && frame.dataset.idatenLoadedAt)
          return "not_needed"; // IDATEN no longer asks
        button = current.doc.querySelector(FORCE_LOGIN_BUTTON);
      }
      if (!button)
        throw new Error("không thấy nút tiếp tục trên trang forcelogin");
      const loadedBefore = frame.dataset.idatenLoadedAt;
      button.removeAttribute("target");
      button.click();
      const until = Date.now() + 20000;
      while (Date.now() < until) {
        await delay(STABLE_INTERVAL_MS);
        const current = currentFrameDocument(frame);
        if (
          frame.dataset.idatenLoadedAt !== loadedBefore &&
          current &&
          !isForceLoginUrl(current.url)
        ) {
          if (getPageStatus(current.doc, current.url).status === "login_required")
            throw new Error("IDATEN chuyển về trang đăng nhập sau khi bấm tiếp tục");
          return "clicked";
        }
      }
      throw new Error("đã bấm tiếp tục nhưng IDATEN không chuyển trang");
    } finally {
      frame.remove();
    }
  }

  // One link-open for all workers: requests that lose the session while it is in
  // progress wait for it; requests that started before the last one just retry.
  async function continueForceLogin(url, startedAt) {
    if (forceLoginDoneAt > startedAt) return;
    if (!forceLoginTask) {
      forceLoginTask = (async () => {
        try {
          forceLoginStreak += 1;
          await openForceLoginLink();
          forceLoginDoneAt = Date.now();
        } finally {
          forceLoginTask = null;
        }
      })();
    }
    await forceLoginTask;
  }

  const sessionLost = (result) =>
    ["force_login", "login_required"].includes(result?.status);

  // Runs one page read; when the session is lost opens the "continue" link and reads again.
  async function withForceLogin(read) {
    let last = null;
    for (let attempt = 0; attempt < FORCE_LOGIN_MAX_READS; attempt += 1) {
      const startedAt = Date.now();
      last = await read();
      if (!sessionLost(last)) {
        forceLoginStreak = 0; // a page was read: the session works again
        loginNeededUrl = "";
        return last;
      }
      if (loginNeededUrl)
        return {
          ...last,
          status: "login_required",
          loginUrl: loginNeededUrl,
          message: "Phiên IDATEN hết hạn, cần đăng nhập lại.",
        };
      if (forceLoginStreak >= FORCE_LOGIN_TRIES) break;
      try {
        await continueForceLogin(last.url, startedAt);
      } catch (error) {
        return {
          ...last,
          status: "login_required",
          loginUrl: error?.loginUrl || "",
          message: error?.loginUrl
            ? "Phiên IDATEN hết hạn, cần đăng nhập lại."
            : `Hết phiên IDATEN, mở link tiếp tục phiên không được: ${error?.message || error}. Hãy đăng nhập lại.`,
        };
      }
    }
    return {
      ...last,
      status: "login_required",
      message:
        "IDATEN vẫn hết phiên sau khi mở link tiếp tục phiên. Hãy đăng nhập lại.",
    };
  }

  async function scrapeProductViaHiddenFrame(
    code,
    jan,
    productUrl,
    ignoreNorm,
  ) {
    const frame = createHiddenFrame(productUrl);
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
        if (isForceLoginUrl(finalUrl)) return { status: "force_login", url: finalUrl };
        if (!response.ok)
          return {
            status: "fetch_error",
            ready: false,
            message: `IDATEN trả về HTTP ${response.status}.`,
            httpStatus: response.status,
            url: finalUrl,
          };
        const doc = new DOMParser().parseFromString(html, "text/html");
        // Sent to the (logged-in) portal instead of the product: the session needs
        // the "continue" link again. A real login form is handled just below.
        if (isLoginPathUrl(finalUrl) && !isLoginForm(doc))
          return { status: "force_login", url: finalUrl };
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
        // One complete server response: nothing changes while it is read, so it is "stable".
        // Whether the server HTML holds everything is decided by productMode (see below).
        return {
          ...buildScrapeResult(snap, code, jan, true, finalUrl, ignoreNorm),
          iframeUsed: false,
          extractionSource: "fetched_html",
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

  // How this tab reads product pages, learned from the first product with all its data:
  //  "fetch"   – name, price, spec and images are in the server HTML: one plain request (fast)
  //  "frame"   – some of it needs JavaScript: render the page in a hidden iframe
  //  "unknown" – not known yet: request the HTML, render to compare when something is missing
  let productMode = "unknown";
  function productPageComplete(result) {
    return Boolean(
      result?.status === "product_page" &&
        result.name &&
        hasDigit(result.priceText) &&
        !result.specTableMissing &&
        result.imageUrls?.length,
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
    const loggedOut = (result) => ({
      ...result,
      expectedCode,
      expectedJan,
      identity: { codeFound: false, janFound: null },
      priceText: "",
      specText: "",
      imageUrls: [],
      check: "LỖI: session chuyển về trang đăng nhập",
    });
    const viaFetch = async () => {
      try {
        return await fetchProductDocumentFallback(
          expectedCode,
          expectedJan,
          url,
          finalIgnoreNorm,
        );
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
        };
      }
    };
    const viaFrame = async () => {
      try {
        return await scrapeProductViaHiddenFrame(
          expectedCode,
          expectedJan,
          url,
          finalIgnoreNorm,
        );
      } catch (error) {
        return {
          status: "frame_error",
          message: error?.message || String(error),
          url,
        };
      }
    };
    const done = (result, extra = {}) => ({ ...result, productMode, ...extra });

    const readOnce = async () => {
      // Fast path: plain HTML request read with DOMParser — nothing rendered, no images/CSS/JS loaded.
      let fetched = null;
      if (productMode !== "frame") {
        fetched = await viaFetch();
        if (fetched.status === "force_login") return fetched;
        if (fetched.status === "login_required") return done(loggedOut(fetched));
        if (fetched.status === "product_page" && productPageComplete(fetched)) {
          productMode = "fetch";
          return done(fetched);
        }
        // The server HTML is known to hold everything: a missing part (or a page
        // without a product name) is the real answer, no need to render it.
        if (productMode === "fetch" && fetched.status === "product_page")
          return done(fetched);
        if (productMode === "fetch" && fetched.status === "empty_product")
          return done(fetched, {
            message: "LỖI: trang không có tên sản phẩm (mã không tồn tại?).",
            check: "LỖI: trang không có tên sản phẩm (mã không tồn tại?).",
          });
      }

      // Slow path: render the page in a hidden iframe (data that needs JavaScript).
      const framed = await viaFrame();
      if (framed.status === "force_login") return framed;
      if (framed.status === "login_required") return done(loggedOut(framed));
      if (framed.status === "product_page") {
        if (
          productMode === "unknown" &&
          productPageComplete(framed) &&
          !productPageComplete(fetched)
        )
          productMode = "frame";
        return done(framed);
      }
      // iframe could not be read (blocked, timeout…): fall back to the HTML request.
      if (!fetched) fetched = await viaFetch();
      if (fetched.status === "force_login") return fetched;
      if (fetched.status === "login_required") return done(loggedOut(fetched));
      return done(fetched, {
        frameFallbackReason:
          framed.message || framed.status || "iframe unavailable",
      });
    };

    // EOCCCC704_forcelogin: click "continue" and read this product again.
    const result = await withForceLogin(readOnce);
    return result.status === "login_required" && !result.check
      ? done(loggedOut(result))
      : result;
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
      // A fetched page is always a fresh response (cache: no-store): a short pause is enough.
      if (productMode === "fetch") await delay(attempt === 2 ? 300 : 600);
      else await delay(attempt === 2 ? 1000 : 2000);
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
  // 「Kiểm tra hết hàng」: bảng エリア別次回入荷予定 trên trang sản phẩm.
  // --------------------------------------------------------------------
  const RESTOCK_HEADING = "エリア別次回入荷予定";
  // Product name already rendered but no restock table: wait this long before
  // concluding the page has no table.
  const RESTOCK_NO_TABLE_GRACE_MS = 2500;
  // Frame fully loaded but neither name nor table: treat as "not found".
  const RESTOCK_EMPTY_PAGE_MS = 5000;
  // How this tab reads the restock table, learned from the first table seen:
  //  "fetch"   – the table is in the server HTML: one plain request per code (fast)
  //  "frame"   – the table needs JavaScript: render the page in a hidden iframe
  //  "unknown" – no table seen yet: try the HTML, confirm with the iframe if absent
  let restockMode = "unknown";

  function normalizeHeading(value) {
    return String(value || "")
      .normalize("NFKC")
      .replace(/[\s　]+/g, "");
  }

  function findRestockTable(doc) {
    const key = normalizeHeading(RESTOCK_HEADING);
    const isHeading = (h) => normalizeHeading(h.textContent).startsWith(key);
    const heading =
      Array.from(doc.querySelectorAll("h4.h4Spec01")).find(isHeading) ||
      Array.from(doc.querySelectorAll("h1,h2,h3,h4,h5,h6")).find(isHeading);
    if (!heading) return null;
    // Normally the table sits in the div right after the h4; look a little further
    // in case a spacer element was added, but never past the next heading.
    let el = heading.nextElementSibling;
    for (let i = 0; el && i < 3; i += 1, el = el.nextElementSibling) {
      if (/^H[1-6]$/.test(el.tagName)) break;
      const table = el.tagName === "TABLE" ? el : el.querySelector("table");
      if (table) return table;
    }
    return null;
  }

  // One entry per body row: No. (column 1), 物流エリア名称 (column 2),
  // 次回入荷予定 (column 3; a cell can hold several values, one per div).
  function readRestockRows(table) {
    return Array.from(table.querySelectorAll("tbody > tr"))
      .filter((tr) => tr.closest("table") === table)
      .map((tr) =>
        Array.from(tr.children).filter((c) => /^(?:TD|TH)$/.test(c.tagName)),
      )
      .filter((cells) => cells.some((c) => c.tagName === "TD"))
      .map((cells) => {
        const td3 = cells[2];
        const divs = td3
          ? Array.from(td3.querySelectorAll("div")).filter(
              (d) => !d.querySelector("div"),
            )
          : [];
        const values = (divs.length ? divs : td3 ? [td3] : [])
          .map(elementText)
          .filter(Boolean);
        return {
          no: elementText(cells[0]),
          area: elementText(cells[1]),
          values,
        };
      });
  }

  function snapshotRestock(doc, pageUrl) {
    const table = findRestockTable(doc);
    return {
      name: getProductName(doc),
      maker: getMakerName(doc),
      url: pageUrl,
      tableFound: Boolean(table),
      rows: table ? readRestockRows(table) : [],
    };
  }

  function restockResult(snap, extra = {}) {
    return {
      status: "product_page",
      name: snap.name,
      maker: snap.maker,
      url: snap.url,
      tableFound: snap.tableFound,
      rows: snap.rows,
      ...extra,
    };
  }

  async function readRestockViaFrame(productUrl) {
    const frame = createHiddenFrame(productUrl);
    try {
      const deadline = Date.now() + PRODUCT_LOAD_TIMEOUT_MS;
      let previous = "";
      let stableCount = 0;
      let last = null;
      let seenAt = 0;
      while (Date.now() < deadline) {
        const loadedAt = Number(frame.dataset.idatenLoadedAt || 0);
        const current = currentFrameDocument(frame);
        if (!current) {
          if (loadedAt > 0 && Date.now() - loadedAt >= 900)
            return {
              status: "frame_unavailable",
              message: "Chrome không cho đọc DOM của iframe IDATEN.",
            };
        } else {
          if (
            isForceLoginUrl(current.url) ||
            (isLoginPathUrl(current.url) && loadedAt > 0 && !isLoginForm(current.doc))
          )
            return { status: "force_login", url: current.url };
          if (getPageStatus(current.doc, current.url).status === "login_required")
            return {
              status: "login_required",
              message:
                "Request bị chuyển về trang đăng nhập. Hãy đăng nhập lại IDATEN.",
              url: current.url,
            };
          const snap = snapshotRestock(current.doc, current.url);
          if (snap.name || snap.tableFound) {
            if (!seenAt) seenAt = Date.now();
            last = snap;
            const fp = JSON.stringify([snap.name, snap.tableFound, snap.rows]);
            if (fp === previous) stableCount += 1;
            else {
              previous = fp;
              stableCount = 1;
            }
            if (snap.tableFound && stableCount >= 2)
              return restockResult(snap, { stable: true, source: "iframe" });
            if (
              !snap.tableFound &&
              loadedAt > 0 &&
              Date.now() - seenAt >= RESTOCK_NO_TABLE_GRACE_MS
            )
              return restockResult(snap, { stable: true, source: "iframe" });
          } else if (loadedAt > 0 && Date.now() - loadedAt >= RESTOCK_EMPTY_PAGE_MS) {
            return {
              status: "not_found",
              message: "Trang không có tên sản phẩm lẫn bảng 入荷予定 (mã không tồn tại?).",
              url: current.url,
            };
          }
        }
        await delay(STABLE_INTERVAL_MS);
      }
      if (last) return restockResult(last, { stable: false, source: "iframe" });
      return {
        status: "timeout",
        message: `Timeout: IDATEN không render trang trong ${PRODUCT_LOAD_TIMEOUT_MS / 1000} giây.`,
        url: productUrl,
      };
    } finally {
      frame.remove();
    }
  }

  async function fetchRestockFallback(productUrl) {
    const response = await fetchWithTimeout(
      productUrl,
      {
        method: "GET",
        credentials: "include",
        cache: "no-store",
        redirect: "follow",
        headers: { Accept: "text/html,application/xhtml+xml" },
      },
      PRODUCT_LOAD_TIMEOUT_MS,
    );
    const finalUrl = response.url || productUrl;
    if (isForceLoginUrl(finalUrl)) return { status: "force_login", url: finalUrl };
    if (!response.ok)
      return {
        status: "fetch_error",
        message: `IDATEN trả về HTTP ${response.status}.`,
        url: finalUrl,
      };
    const doc = new DOMParser().parseFromString(
      (await responseHtmlText(response)).text,
      "text/html",
    );
    // Sent to the (logged-in) portal instead of the product: needs the "continue" link again.
    if (isLoginPathUrl(finalUrl) && !isLoginForm(doc))
      return { status: "force_login", url: finalUrl };
    if (getPageStatus(doc, finalUrl).status === "login_required")
      return {
        status: "login_required",
        message: "Request trả về trang đăng nhập thay vì sản phẩm.",
        url: finalUrl,
      };
    const snap = snapshotRestock(doc, finalUrl);
    if (!snap.name && !snap.tableFound)
      return {
        status: "not_found",
        message: "Trang không có tên sản phẩm lẫn bảng 入荷予定 (mã không tồn tại?).",
        url: finalUrl,
      };
    return restockResult(snap, { stable: false, source: "fetched_html" });
  }

  async function fetchRestockTable(code, productUrl) {
    const url = String(productUrl || "");
    if (
      !/^https:\/\/www\.idaten\.ne\.jp\/portal\/pub\/prod\/EOCCXX005_2detail\.html\//i.test(
        url,
      )
    )
      throw new Error("URL sản phẩm không hợp lệ.");
    const done = (result, extra = {}) => ({
      ...result,
      input: code,
      restockMode,
      ...extra,
    });
    const final = (r) =>
      ["product_page", "login_required", "not_found", "force_login"].includes(
        r.status,
      );
    const viaFetch = async () => {
      try {
        return await fetchRestockFallback(url);
      } catch (error) {
        const message = error?.message || String(error);
        return {
          status: /TIMEOUT/i.test(message) ? "timeout" : "fetch_error",
          message: `LỖI: ${message}`,
          url,
        };
      }
    };
    const viaFrame = async () => {
      try {
        return await readRestockViaFrame(url);
      } catch (error) {
        return { status: "frame_error", message: error?.message || String(error), url };
      }
    };

    const readOnce = async () => {
      if (restockMode === "frame") {
        const framed = await viaFrame();
        if (final(framed)) return done(framed);
        return done(await viaFetch(), { frameFallbackReason: framed.message });
      }
      // Fast path: plain HTML request, nothing rendered.
      const fetched = await viaFetch();
      if (fetched.status === "product_page" && fetched.tableFound) {
        restockMode = "fetch";
        return done(fetched);
      }
      if (["login_required", "force_login"].includes(fetched.status))
        return done(fetched);
      // The table is known to come with the server HTML: "no table" is the real answer.
      if (restockMode === "fetch" && final(fetched)) return done(fetched);
      // Not known yet whether the table needs JavaScript: confirm with a rendered page.
      const framed = await viaFrame();
      if (framed.status === "product_page" && framed.tableFound)
        restockMode = "frame";
      if (final(framed)) return done(framed);
      return done(final(fetched) ? fetched : framed);
    };
    // EOCCCC704_forcelogin: click "continue" and read this code again.
    return done(await withForceLogin(readOnce));
  }

  function startOfDay(date) {
    return new Date(date.getFullYear(), date.getMonth(), date.getDate());
  }
  // Same day n months later/earlier; clamps 31 Jan + 1 month to 28/29 Feb.
  function addMonthsClamped(date, months) {
    const y = date.getFullYear();
    const m = date.getMonth() + months;
    const lastDay = new Date(y, m + 1, 0).getDate();
    return new Date(y, m, Math.min(date.getDate(), lastDay));
  }
  function formatYmd(date) {
    const pad = (n) => String(n).padStart(2, "0");
    return `${date.getFullYear()}/${pad(date.getMonth() + 1)}/${pad(date.getDate())}`;
  }

  // "2027年1月04日", "2027/01/04", "2027年1月上旬", "1月4日" → Date; anything else → null.
  function parseRestockDate(text, today) {
    const s = String(text || "")
      .normalize("NFKC")
      .replace(/\s+/g, "");
    const partDay = { 上旬: 5, 中旬: 15, 下旬: 25 };
    let y, mo, d;
    let approx = "";
    let m = s.match(/(\d{4})[年/.\-](\d{1,2})[月/.\-](\d{1,2})/);
    if (m) {
      [y, mo, d] = [Number(m[1]), Number(m[2]), Number(m[3])];
    } else if ((m = s.match(/(\d{4})[年/.\-](\d{1,2})月?(上旬|中旬|下旬|末)/))) {
      [y, mo] = [Number(m[1]), Number(m[2])];
      approx = m[3];
      d = approx === "末" ? new Date(y, mo, 0).getDate() : partDay[approx];
    } else if ((m = s.match(/(\d{1,2})月(\d{1,2})日/))) {
      [mo, d] = [Number(m[1]), Number(m[2])];
      y = today.getFullYear();
      // No year on the page: a date far in the past means next year.
      if (new Date(y, mo - 1, d) < addMonthsClamped(today, -6)) y += 1;
    } else return null;
    const date = new Date(y, mo - 1, d);
    if (
      date.getFullYear() !== y ||
      date.getMonth() !== mo - 1 ||
      date.getDate() !== d
    )
      return null;
    return { date, approx };
  }

  const RESTOCK_SOON_LABEL = "入荷予定(1ヶ月以内)";

  // Rule, compared with today's real date:
  //  - 次回入荷予定 is not a date (or no table) → 欠品
  //  - date MORE than 1 month from today       → 欠品
  //  - date within 1 month of today            → 入荷予定(1ヶ月以内), separate file
  // Several dates in one cell: the earliest one counts.
  function classifyRestock(values, now = new Date()) {
    const today = startOfDay(now);
    const parsed = (values || [])
      .map((v) => parseRestockDate(v, today))
      .filter(Boolean)
      .sort((a, b) => a.date - b.date);
    if (!parsed.length)
      return {
        verdict: "欠品",
        kind: "not_date",
        reason: "Không phải ngày tháng",
        date: "",
        diffDays: null,
      };
    const { date, approx } = parsed[0];
    const diffDays = Math.round((date - today) / 86400000);
    const within =
      date <= addMonthsClamped(today, 1) && date >= addMonthsClamped(today, -1);
    const dayText =
      diffDays >= 0 ? `còn ${diffDays} ngày` : `đã qua ${-diffDays} ngày`;
    const approxText = approx ? `; ngày ước tính từ「${approx}」` : "";
    return within
      ? {
          verdict: RESTOCK_SOON_LABEL,
          kind: "within_month",
          reason: `Trong vòng 1 tháng (${dayText})${approxText}`,
          date: formatYmd(date),
          diffDays,
        }
      : {
          verdict: "欠品",
          kind: "over_month",
          reason: `Chênh lệch hơn 1 tháng (${dayText})${approxText}`,
          date: formatYmd(date),
          diffDays,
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
    let forced = false;
    for (let attempt = 1; attempt <= MAX_FETCH_ATTEMPTS; attempt += 1) {
      const startedAt = Date.now();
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
        if (
          !forced &&
          (isForceLoginUrl(response.url) ||
            /\/EOCCAK001_login\.html|\/login(?:[/?#]|$)/i.test(response.url))
        ) {
          // Session lost: open the "continue" link, then download again.
          forced = true;
          await continueForceLogin(response.url, startedAt);
          attempt -= 1;
          continue;
        }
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
        .tabs{display:flex;gap:4px;padding:8px 12px 0;background:#f1f5f9;border-bottom:1px solid #dbe3ec}
        .tab{flex:1;border:1px solid transparent;border-bottom:0;background:transparent;padding:8px 10px;border-radius:8px 8px 0 0;cursor:pointer;font:600 12px Segoe UI,Arial,sans-serif;color:#475569}
        .tab:hover{background:#e2e8f0}.tab.active{background:#fff;border-color:#dbe3ec;color:#123c63;margin-bottom:-1px}
        textarea.single{height:150px;border-radius:7px;border-top:1px solid #cbd5e1}
        .chips{display:flex;gap:6px;margin:4px 0 2px}
        .chip{flex:1;text-align:center;padding:6px 8px;border-radius:8px;font-size:11px;font-weight:600}.chip b{display:block;font-size:16px}
        .chip.out{background:#fff1f2;color:#9f1239}.chip.soon{background:#fffbeb;color:#92400e}.chip.err{background:#f1f5f9;color:#475569}
        .tablewrap{max-height:240px;overflow:auto;border:1px solid #dce4ed;border-radius:8px;margin-top:9px}
        table.result{width:100%;border-collapse:collapse;font-size:11px}
        table.result th{position:sticky;top:0;background:#eaf1f8;color:#173b5c;text-align:left;padding:6px;font-weight:700;white-space:nowrap}
        table.result td{padding:5px 6px;border-top:1px solid #eef2f6;vertical-align:top;white-space:pre-line;overflow-wrap:anywhere}
        td.v-out{color:#9f1239;font-weight:700}td.v-soon{color:#92400e;font-weight:700}td.v-err{color:#64748b}
        td.empty{padding:14px;text-align:center;color:#94a3b8}
        button.danger{color:#9f1239;border-color:#fecdd3;background:#fff1f2}button.danger:hover{background:#ffe4e6}
      </style>
      <section class="panel">
        <header class="head" id="dragHead"><div class="brand"><b>IDATEN Extension</b></div><button id="minBtn" title="Thu gọn">−</button><button id="closeBtn" title="Đóng">×</button></header>
        <nav class="tabs" id="tabBar">
          <button class="tab active" data-tab="crawl">🖼️ Ảnh &amp; thông số</button>
          <button class="tab" data-tab="stock">📦 Kiểm tra hết hàng</button>
        </nav>
        <div class="body" id="panelBody">
          <div class="status" id="statusLine">Sẵn sàng.</div>
          <div id="tabCrawl">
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
            <button class="action" id="exportBatchBtn" disabled>Xuất file kết quả</button>
            <button class="action" id="readCurrentBtn">Đọc dữ liệu của tab IDATEN hiện tại</button>
          </div>
          <div id="tabStock" class="hidden">
            <label for="stockListInput">発注番号 hoặc JAN</label>
            <textarea class="grid-input single" id="stockListInput" spellcheck="false" autocomplete="off" placeholder="Mỗi dòng một mã — 発注番号 hoặc JAN đều được"></textarea>
            <div class="hint">Đọc bảng エリア別次回入荷予定, so 次回入荷予定 với hôm nay (<b id="stockToday"></b>):<br>• không có bảng / không phải ngày tháng / chênh lệch hơn 1 tháng → 欠品<br>• chênh lệch trong vòng 1 tháng → 入荷予定(1ヶ月以内), ghi ra file riêng<br>Mỗi mã 1 dòng; bảng nhiều dòng được gom vào cùng ô.</div>
            <div class="settings-row">
              <div>
                <label for="stockConcurrency">Số luồng song song (1–10)</label>
                <input id="stockConcurrency" type="number" min="1" max="10" step="1" value="5">
              </div>
              <div class="setting-note">Nhiều luồng = nhanh hơn nhưng IDATEN chịu tải nhiều hơn. Nếu thấy lỗi/timeout nhiều thì giảm xuống.</div>
            </div>
            <div class="status" id="stockInfo">Chưa có danh sách.</div>
            <progress id="stockProgressBar" value="0" max="1" aria-label="Tiến trình kiểm tra hết hàng"></progress>
            <div class="chips">
              <div class="chip out">欠品<b id="cntOut">0</b></div>
              <div class="chip soon">1ヶ月以内<b id="cntSoon">0</b></div>
              <div class="chip err">Lỗi<b id="cntErr">0</b></div>
            </div>
            <div class="smallrow"><button class="action primary" id="startStockBtn">Chạy / tiếp tục</button><button class="action" id="stopStockBtn" disabled>Dừng sau mã hiện tại</button></div>
            <div class="smallrow"><button class="action" id="exportStockBtn" disabled>Xuất file kết quả</button><button class="action" id="readStockCurrentBtn">Đọc bảng của tab hiện tại</button></div>
            <button class="action danger" id="resetStockBtn">Reset – xóa toàn bộ kết quả đã lưu</button>
            <div class="tablewrap"><table class="result">
              <thead><tr><th>Mã / JAN</th><th>No.</th><th>物流エリア名称</th><th>次回入荷予定</th><th>判定</th></tr></thead>
              <tbody id="stockTableBody"></tbody>
            </table></div>
          </div>
          <div class="rule"></div>
          <button class="action" id="checkBtn">Kiểm tra phiên IDATEN</button>
          <pre class="output" id="outputBox">Chưa có kết quả.</pre>
        </div>
      </section>`;
    document.documentElement.appendChild(host);

    const $ = (id) => root.getElementById(id);
    // Keep Google Sheets' global shortcuts from hijacking native textarea editing.
    // Do not preventDefault: Ctrl+A/C/V/X should retain the browser's normal behaviour.
    for (const eventName of ["keydown", "copy", "cut", "paste"]) {
      for (const id of ["stockListInput", "stockConcurrency"])
        $(id).addEventListener(
          eventName,
          (event) => event.stopPropagation(),
          true,
        );
    }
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
            : "Danh sách đã hoàn tất. Có thể xuất file kết quả hoặc nạp danh sách mới.",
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
              // IDATEN timed out: wait for the user to log in again, then redo this product.
              if (
                crawl?.product?.status === "login_required" &&
                !batchStopRequested
              ) {
                const back = await waitForRelogin(
                  crawl.product.loginUrl,
                  item.code,
                  () => batchStopRequested,
                );
                if (back) {
                  item.status = "pending";
                  i -= 1;
                  continue;
                }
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

    async function exportBatch() {
      if (!batchJob?.items?.some((x) => x.result)) {
        status("Chưa có kết quả để xuất.", "error");
        return;
      }

      let filename, text, mime;
      const stamp = new Date().toISOString().replace(/[:.]/g, "-");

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

    // ------------------------------------------------------------------
    // Tab 「Kiểm tra hết hàng」
    // ------------------------------------------------------------------
    const STOCK_STORAGE_KEY = "idatenStockJobV1";
    const STOCK_EXPORT_FOLDER = "IDATEN_STOCK";
    let stockJob = null;
    let stockRunning = false;
    let stockStopRequested = false;
    const STOCK_TABLE_LIMIT = 300; // rows drawn in the preview table
    const STOCK_SAVE_INTERVAL_MS = 3000;
    const STOCK_DEFAULT_WORKERS = 5;
    const STOCK_MAX_WORKERS = 10;
    let stockSaveTimer = null;
    let stockRenderTimer = null;
    let stockRunStats = { startedAt: 0, done: 0 };
    let lastStockOutput = null;
    // ------------------------------------------------------------------
    // IDATEN times out after a few hundred codes; its "continue" link then
    // leads to the login page. The extension stores no password, so: open the
    // login page in a new tab, ask the user to log in there, re-check every few
    // seconds, and carry on by itself once the session is back. All workers
    // share one wait. Returns true when logged in again, false on stop/timeout.
    // ------------------------------------------------------------------
    const RELOGIN_POLL_MS = 5000;
    const RELOGIN_MAX_WAIT_MS = 20 * 60 * 1000;
    let reloginTask = null;
    function waitForRelogin(loginUrl, probeCode, isStopped) {
      if (reloginTask) return reloginTask;
      reloginTask = (async () => {
        const opened = await chrome.runtime
          .sendMessage({ type: "OPEN_IDATEN_LOGIN", url: loginUrl || "" })
          .catch(() => null);
        status(
          `⏸ Phiên IDATEN hết hạn. ${opened?.ok ? "Đã mở trang đăng nhập IDATEN ở tab mới — h" : "H"}ãy đăng nhập lại (ID / Password / OTP). Tool sẽ tự chạy tiếp khi đăng nhập xong.`,
          "error",
        );
        const deadline = Date.now() + RELOGIN_MAX_WAIT_MS;
        while (Date.now() < deadline) {
          await delay(RELOGIN_POLL_MS);
          if (isStopped()) return false;
          const probe = await chrome.runtime
            .sendMessage({ type: "FETCH_RESTOCK_INFO", code: probeCode })
            .catch(() => null);
          if (probe && !probe.loginRequired && (probe.ok || probe.product)) {
            status("✓ Đã đăng nhập lại IDATEN, chạy tiếp…", "good");
            return true;
          }
        }
        status(
          "Hết 20 phút chờ đăng nhập lại. Hãy đăng nhập IDATEN rồi bấm Chạy / tiếp tục.",
          "error",
        );
        return false;
      })().finally(() => {
        reloginTask = null;
      });
      return reloginTask;
    }

    function stockConcurrency() {
      const n = Math.round(Number($("stockConcurrency").value));
      const workers = Number.isFinite(n)
        ? Math.min(STOCK_MAX_WORKERS, Math.max(1, n))
        : STOCK_DEFAULT_WORKERS;
      $("stockConcurrency").value = workers;
      return workers;
    }
    const stockInvalid = (item) => item.status === "invalid";
    const stockNeedsWork = (item) =>
      item.status !== "done" && !stockInvalid(item);
    // Lỗi = mã không đọc được (không mở được trang sản phẩm).
    const stockItemError = (item) =>
      item.status === "failed" || stockInvalid(item);

    function formatDateTime(iso) {
      const d = iso ? new Date(iso) : null;
      if (!d || Number.isNaN(d.getTime())) return "";
      const pad = (n) => String(n).padStart(2, "0");
      return `${formatYmd(d)} ${pad(d.getHours())}:${pad(d.getMinutes())}`;
    }

    function parseStockList(text) {
      const items = [];
      const seen = new Set();
      let duplicateCount = 0;
      for (const line of String(text || "").split(/\r?\n/)) {
        const input = line.normalize("NFKC").replace(/[\s\u3000]+/g, "");
        if (!input || headerKind(input)) continue; // blank line or a copied header
        if (seen.has(input)) {
          duplicateCount += 1;
          continue;
        }
        seen.add(input);
        items.push(
          /^[A-Za-z0-9._\/\\-]{1,100}$/.test(input)
            ? { input, status: "pending", result: null }
            : {
                input,
                status: "invalid",
                result: { error: "Mã có ký tự không được hỗ trợ." },
              },
        );
      }
      if (!items.length)
        throw new Error("Hãy nhập ít nhất một 発注番号 hoặc JAN (mỗi dòng một mã).");
      return { items, duplicateCount };
    }

    function stockCounts() {
      const counts = { out: 0, soon: 0, err: 0 };
      for (const item of stockJob?.items || []) {
        if (stockItemError(item)) counts.err += 1;
        else if (item.status !== "done") continue;
        else if (item.result?.kind === "within_month") counts.soon += 1;
        else counts.out += 1;
      }
      return counts;
    }

    function stockCell(text, className = "") {
      const td = document.createElement("td");
      td.textContent = text ?? "";
      if (className) td.className = className;
      return td;
    }

    function renderStock(extra = "") {
      $("stockToday").textContent = formatYmd(new Date());
      const items = stockJob?.items || [];
      const total = items.length;
      const finished = items.filter((x) =>
        ["done", "failed", "invalid"].includes(x.status),
      ).length;
      const progress = $("stockProgressBar");
      progress.max = Math.max(1, total);
      progress.value = finished;
      const counts = stockCounts();
      $("cntOut").textContent = counts.out;
      $("cntSoon").textContent = counts.soon;
      $("cntErr").textContent = counts.err;
      let speed = "";
      if (stockRunning && stockRunStats.done > 0) {
        const perMin =
          (stockRunStats.done * 60000) /
          Math.max(1, Date.now() - stockRunStats.startedAt);
        const minutesLeft = (total - finished) / perMin;
        speed = ` | ~${Math.round(perMin)} mã/phút, còn ~${
          minutesLeft >= 60
            ? `${Math.floor(minutesLeft / 60)} giờ ${Math.round(minutesLeft % 60)} phút`
            : `${Math.ceil(minutesLeft)} phút`
        }`;
      }
      $("stockInfo").textContent = total
        ? `${stockRunning ? "ĐANG CHẠY · " : ""}${total} mã | đã kiểm tra ${finished} | còn ${total - finished}${speed}${extra ? " · " + extra : ""}`
        : extra || "Chưa có danh sách.";
      $("startStockBtn").disabled = stockRunning;
      $("stopStockBtn").disabled = !stockRunning;
      $("resetStockBtn").disabled = stockRunning;
      $("exportStockBtn").disabled =
        stockRunning || !items.some((x) => x.result);

      // Only the most recently checked codes: redrawing 10k rows would stall the page.
      const shown = items
        .filter((x) => x.result && (x.status === "done" || stockItemError(x)))
        .sort((a, b) =>
          String(b.checkedAt || "").localeCompare(String(a.checkedAt || "")),
        );
      const body = $("stockTableBody");
      const rows = [];
      for (const item of shown.slice(0, STOCK_TABLE_LIMIT)) {
        if (item.status === "done") {
          const r = item.result;
          const cols = stockJoinedColumns(r);
          const tr = document.createElement("tr");
          tr.append(
            stockCell(item.input),
            stockCell(cols.no),
            stockCell(cols.area),
            stockCell(cols.values || "—"),
            stockCell(r.verdict, r.kind === "within_month" ? "v-soon" : "v-out"),
          );
          tr.title = r.reason || "";
          rows.push(tr);
        } else if (stockItemError(item)) {
          const tr = document.createElement("tr");
          const msg = stockCell(item.result?.error || "Lỗi", "v-err");
          msg.colSpan = 4;
          tr.append(stockCell(item.input), msg);
          rows.push(tr);
        }
      }
      if (!rows.length || shown.length > STOCK_TABLE_LIMIT) {
        const tr = document.createElement("tr");
        const td = stockCell(
          rows.length
            ? `Chỉ hiển thị ${STOCK_TABLE_LIMIT} mã kiểm tra gần nhất / ${shown.length}. Xem đầy đủ trong file xuất.`
            : "Chưa có kết quả.",
          "empty",
        );
        td.colSpan = 5;
        tr.append(td);
        rows.push(tr);
      }
      body.replaceChildren(...rows);
    }

    async function saveStockJob() {
      if (!stockJob) return;
      clearTimeout(stockSaveTimer);
      stockSaveTimer = null;
      stockJob.updatedAt = new Date().toISOString();
      try {
        await chrome.storage.local.set({ [STOCK_STORAGE_KEY]: stockJob });
      } catch (error) {
        status(`Không lưu được trạng thái kiểm tra: ${error.message}`, "error");
      }
      renderStock();
    }
    // While running: save at most every few seconds and redraw at most twice a
    // second, instead of after every code (that cost grows with the list size).
    function scheduleStockSave() {
      if (!stockSaveTimer)
        stockSaveTimer = setTimeout(() => saveStockJob(), STOCK_SAVE_INTERVAL_MS);
    }
    function scheduleStockRender() {
      if (stockRenderTimer) return;
      stockRenderTimer = setTimeout(() => {
        stockRenderTimer = null;
        renderStock();
        if (lastStockOutput) showOutput(lastStockOutput);
      }, 500);
    }

    function buildStockResult(product) {
      const rows = (product.rows || []).map((row) => ({
        no: row.no || "",
        area: row.area || "",
        values: Array.isArray(row.values) ? row.values : [],
      }));
      // One verdict per product. The area whose date is closest to today
      // decides (so one area restocking within a month → 1ヶ月以内 file).
      let verdict;
      if (!rows.length) {
        verdict = {
          verdict: "欠品",
          kind: "no_table",
          reason: product.tableFound
            ? "Bảng エリア別次回入荷予定 không có dữ liệu"
            : "Không tìm thấy bảng エリア別次回入荷予定",
          date: "",
        };
      } else {
        const dated = rows
          .map((row) => ({ row, cls: classifyRestock(row.values) }))
          .filter((x) => x.cls.date)
          .sort((a, b) => Math.abs(a.cls.diffDays) - Math.abs(b.cls.diffDays));
        if (!dated.length) {
          verdict = {
            verdict: "欠品",
            kind: "not_date",
            reason: "Không có giá trị nào là ngày tháng",
            date: "",
          };
        } else {
          const { row, cls } = dated[0];
          const where = row.area || (row.no ? `No.${row.no}` : "");
          verdict = {
            verdict: cls.verdict,
            kind: cls.kind,
            reason: `${where ? where + ": " : ""}${cls.reason}`,
            date: cls.date,
          };
        }
      }
      return {
        name: product.name || "",
        url: product.url || "",
        tableFound: Boolean(product.tableFound),
        rows,
        ...verdict,
        error: "",
      };
    }

    // All table rows of one product in a single line: each column's values are
    // stacked one per table row (same order), shown on separate lines in one cell.
    function stockJoinedColumns(result) {
      const rows = result?.rows || [];
      return {
        no: rows.map((r) => r.no).join("\n"),
        area: rows.map((r) => r.area).join("\n"),
        values: rows.map((r) => r.values.join(" / ") || "—").join("\n"),
      };
    }

    async function runStock() {
      if (stockRunning) return;
      const text = $("stockListInput").value;
      // A changed list starts a new job; the same list resumes the saved one.
      if (!stockJob || stockJob.sourceText !== text) {
        const parsed = parseStockList(text);
        stockJob = {
          version: 1,
          createdAt: new Date().toISOString(),
          sourceText: text,
          items: parsed.items,
        };
        if (parsed.duplicateCount)
          status(`Đã bỏ ${parsed.duplicateCount} mã trùng.`);
      }
      if (!stockJob.items.some(stockNeedsWork)) {
        renderStock();
        status(
          "Đã kiểm tra xong toàn bộ danh sách. Bấm Xuất file kết quả, hoặc sửa danh sách để kiểm tra lại.",
          "good",
        );
        return;
      }
      const workers = stockConcurrency();
      stockRunning = true;
      stockStopRequested = false;
      stockRunStats = { startedAt: Date.now(), done: 0 };
      let consecutiveErrors = 0;
      let stopReason = "";
      await saveStockJob();
      const queue = stockJob.items.filter(stockNeedsWork);
      let next = 0;
      status(`Đang kiểm tra với ${workers} luồng song song…`);

      // Each worker takes the next code from the shared queue until it is empty
      // or a stop is requested (codes already in flight still finish).
      const worker = async () => {
        while (!stockStopRequested && next < queue.length) {
          const item = queue[next++];
          item.status = "running";
          const check = async () => {
            let res;
            for (let attempt = 1; attempt <= 2; attempt += 1) {
              try {
                res = await chrome.runtime.sendMessage({
                  type: "FETCH_RESTOCK_INFO",
                  code: item.input,
                });
              } catch (error) {
                res = { ok: false, error: error?.message || String(error) };
              }
              // Retry once only for transient failures (timeout, network…), never
              // for "logged out" or "code does not exist".
              const transient =
                !res?.ok &&
                !res?.loginRequired &&
                res?.product?.status !== "not_found";
              if (!transient || stockStopRequested) break;
              await delay(500);
            }
            return res;
          };
          let res = await check();
          // IDATEN timed out: wait for the user to log in again, then redo this code.
          while (res?.loginRequired && !stockStopRequested) {
            const back = await waitForRelogin(
              res.product?.loginUrl,
              item.input,
              () => stockStopRequested,
            );
            if (!back) break;
            res = await check();
          }
          item.checkedAt = new Date().toISOString();
          if (res?.ok && res.product) {
            item.status = "done";
            item.result = buildStockResult(res.product);
            consecutiveErrors = 0;
          } else if (res?.loginRequired) {
            // Not this product's fault: keep it pending so "tiếp tục" retries it.
            item.status = "pending";
            stopReason =
              "Session IDATEN đã hết hạn. Hãy đăng nhập lại rồi bấm Chạy / tiếp tục.";
            stockStopRequested = true;
          } else {
            item.status = "failed";
            item.result = {
              url: res?.url || "",
              error: res?.error || res?.product?.message || "Không đọc được trang.",
            };
            consecutiveErrors += 1;
            if (consecutiveErrors >= MAX_CONSECUTIVE_ERRORS) {
              stopReason = `Đã tự dừng do ${MAX_CONSECUTIVE_ERRORS} lỗi liên tiếp. Kiểm tra mạng/session rồi bấm tiếp tục.`;
              stockStopRequested = true;
            }
          }
          if (item.status !== "pending") stockRunStats.done += 1;
          lastStockOutput = { input: item.input, status: item.status, result: item.result };
          scheduleStockSave();
          scheduleStockRender();
        }
      };
      try {
        await Promise.all(Array.from({ length: workers }, worker));
      } finally {
        stockRunning = false;
        clearTimeout(stockRenderTimer);
        stockRenderTimer = null;
        if (lastStockOutput) showOutput(lastStockOutput);
        await saveStockJob();
        const left = stockJob.items.filter(stockNeedsWork).length;
        if (stopReason) status(stopReason, "error");
        else if (stockStopRequested)
          status(`Đã dừng. Còn ${left} mã, bấm Chạy / tiếp tục để chạy tiếp.`);
        else if (left)
          status(`Đã chạy qua danh sách; còn ${left} mã lỗi, bấm Chạy / tiếp tục để thử lại.`);
        else status("Đã kiểm tra xong. Bấm Xuất file kết quả.", "good");
      }
    }

    function buildXlsHtml(headers, rows) {
      const esc = (value) =>
        String(value ?? "")
          .replace(/&/g, "&amp;")
          .replace(/</g, "&lt;")
          .replace(/>/g, "&gt;")
          .replace(/"/g, "&quot;")
          .replace(/\r?\n/g, '<br style="mso-data-placement:same-cell;" />');
      const head = headers.map((h) => `<th>${esc(h)}</th>`).join("");
      const body = rows
        .map((row) => `<tr>${row.map((v) => `<td>${esc(v)}</td>`).join("")}</tr>`)
        .join("");
      return `<html xmlns:o="urn:schemas-microsoft-com:office:office" xmlns:x="urn:schemas-microsoft-com:office:excel" xmlns="http://www.w3.org/TR/REC-html40">
      <head><meta http-equiv="Content-Type" content="text/html; charset=utf-8"/>
      <style>td{mso-number-format:'\\@';vertical-align:top;}th{background-color:#f2f2f2;font-weight:bold;}</style></head>
      <body><table border="1"><thead><tr>${head}</tr></thead><tbody>${body}</tbody></table></body></html>`;
    }

    async function exportStock() {
      if (!stockJob?.items?.some((x) => x.result)) {
        status("Chưa có kết quả để xuất.", "error");
        return;
      }
      const headers = [
        "入力値(発注番号/JAN)",
        "商品名",
        "No.",
        "物流エリア名称",
        "次回入荷予定",
        "判定",
        "理由",
        "確認日時",
        "URL",
      ];
      const outRows = [];
      const soonRows = [];
      const errorRows = [];
      for (const item of stockJob.items) {
        const r = item.result;
        if (!r) continue;
        const checked = formatDateTime(item.checkedAt);
        if (item.status === "done") {
          // One line per product; multi-row tables are stacked inside the cells.
          const cols = stockJoinedColumns(r);
          const line = [
            item.input,
            r.name,
            cols.no,
            cols.area,
            cols.values,
            r.verdict,
            r.reason,
            checked,
            r.url,
          ];
          (r.kind === "within_month" ? soonRows : outRows).push(line);
        } else {
          errorRows.push([
            item.input,
            r.name || "",
            "",
            "",
            "",
            "エラー",
            r.error || "Không đọc được",
            checked,
            r.url || "",
          ]);
        }
      }
      const now = new Date();
      const pad = (n) => String(n).padStart(2, "0");
      const stamp = `${now.getFullYear()}${pad(now.getMonth() + 1)}${pad(now.getDate())}_${pad(now.getHours())}${pad(now.getMinutes())}${pad(now.getSeconds())}`;
      const files = [
        [`欠品_${stamp}.xls`, outRows],
        [`入荷予定_1ヶ月以内_${stamp}.xls`, soonRows],
        [`エラー_${stamp}.xls`, errorRows],
      ].filter(([, rows]) => rows.length);
      const saved = [];
      for (const [filename, rows] of files) {
        const response = await chrome.runtime.sendMessage({
          type: "DOWNLOAD_BATCH_EXPORT",
          filename,
          folder: STOCK_EXPORT_FOLDER,
          text: buildXlsHtml(headers, rows),
          mime: "application/vnd.ms-excel;charset=utf-8",
        });
        if (!response?.ok)
          throw new Error(response?.error || `Không xuất được ${filename}.`);
        saved.push(`${response.filename} (${rows.length} dòng)`);
      }
      const unchecked = stockJob.items.filter((x) => !x.result).length;
      status(
        `Đã lưu ${saved.length} file vào Downloads/${STOCK_EXPORT_FOLDER}.${unchecked ? ` Còn ${unchecked} mã chưa kiểm tra nên chưa có trong file.` : ""}`,
        "good",
      );
      showOutput({ ok: true, files: saved });
    }

    function showTab(name) {
      for (const button of root.querySelectorAll(".tab"))
        button.classList.toggle("active", button.dataset.tab === name);
      $("tabCrawl").classList.toggle("hidden", name !== "crawl");
      $("tabStock").classList.toggle("hidden", name !== "stock");
      if (name === "stock") renderStock();
    }
    const activeTab = () =>
      $("tabStock").classList.contains("hidden") ? "crawl" : "stock";
    for (const button of root.querySelectorAll(".tab")) {
      button.addEventListener("click", () => {
        showTab(button.dataset.tab);
        chrome.storage.local
          .set({ idatenPanelTab: button.dataset.tab })
          .catch(() => {});
      });
    }

    $("resetStockBtn").addEventListener("click", async () => {
      if (stockRunning) {
        status("Đang chạy: bấm Dừng và chờ dừng hẳn rồi mới Reset.", "error");
        return;
      }
      const count = stockJob?.items?.length || 0;
      if (
        count &&
        !window.confirm(
          `Xóa toàn bộ kết quả kiểm tra đã lưu (${count} mã)? Không thể hoàn tác.\nDanh sách mã trong ô nhập vẫn giữ nguyên.`,
        )
      )
        return;
      clearTimeout(stockSaveTimer);
      stockSaveTimer = null;
      stockJob = null;
      lastStockOutput = null;
      try {
        await chrome.storage.local.remove(STOCK_STORAGE_KEY);
      } catch (error) {
        status(`Không xóa được dữ liệu đã lưu: ${error.message}`, "error");
        return;
      }
      renderStock();
      showOutput("Chưa có kết quả.");
      const lines = $("stockListInput").value.trim();
      status(
        lines
          ? "Đã reset. Bấm Chạy / tiếp tục để đọc lại danh sách mã và kiểm tra từ đầu."
          : "Đã reset. Dán danh sách mã rồi bấm Chạy / tiếp tục.",
        "good",
      );
    });
    $("stockConcurrency").addEventListener("change", () => {
      chrome.storage.local
        .set({ idatenStockWorkers: stockConcurrency() })
        .catch(() => {});
    });
    $("startStockBtn").addEventListener("click", () => {
      runStock().catch((error) => {
        stockRunning = false;
        renderStock();
        status(error.message || String(error), "error");
      });
    });
    $("stopStockBtn").addEventListener("click", () => {
      if (!stockRunning) return;
      stockStopRequested = true;
      $("stopStockBtn").disabled = true;
      status("Đã nhận yêu cầu dừng; sẽ dừng sau mã đang kiểm tra.");
    });
    $("exportStockBtn").addEventListener("click", () =>
      exportStock().catch((error) =>
        status(error.message || String(error), "error"),
      ),
    );
    $("readStockCurrentBtn").addEventListener("click", () => {
      const snap = snapshotRestock(document, location.href);
      if (!snap.tableFound && !snap.name) {
        status(
          "Tab hiện tại không phải trang sản phẩm IDATEN (không có tên sản phẩm lẫn bảng エリア別次回入荷予定).",
          "error",
        );
        showOutput(snap);
        return;
      }
      const result = buildStockResult({ ...snap, status: "product_page" });
      showOutput(result);
      status(
        `${snap.tableFound ? `Đã đọc ${result.rows.length} dòng` : "Không có bảng エリア別次回入荷予定"} → ${result.verdict} (${result.reason})`,
        "good",
      );
    });

    $("closeBtn").addEventListener("click", () => host.remove());
    $("minBtn").addEventListener("click", () => {
      const hidden = $("panelBody").classList.toggle("hidden");
      $("tabBar").classList.toggle("hidden", hidden);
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
        // Keep the actual Google Sheets row number in the exported results for a range loaded by the button.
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
      exportBatch().catch((error) =>
        status(error.message || String(error), "error"),
      ),
    );

    $("checkBtn").addEventListener("click", async () => {
      let candidate = null;
      if (activeTab() === "stock") {
        const first =
          stockJob?.items?.find((item) => !stockInvalid(item)) ||
          (() => {
            try {
              return parseStockList($("stockListInput").value).items.find(
                (item) => !stockInvalid(item),
              );
            } catch (_) {
              return null;
            }
          })();
        if (first) candidate = { code: first.input, jan: "" };
      } else {
        candidate = batchJob?.items?.find(
          (item) => item.code && !batchPermanentInvalid(item),
        );
      }
      if (!candidate && activeTab() === "crawl") {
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

    renderStock();
    chrome.storage.local
      .get([STOCK_STORAGE_KEY, "idatenPanelTab", "idatenStockWorkers"])
      .then(async (saved) => {
        if (saved?.idatenPanelTab === "stock") showTab("stock");
        if (saved?.idatenStockWorkers)
          $("stockConcurrency").value = saved.idatenStockWorkers;
        stockJob = saved?.[STOCK_STORAGE_KEY] || null;
        if (stockJob?.items?.length) {
          $("stockListInput").value = stockJob.sourceText || "";
          for (const item of stockJob.items) {
            if (item.status === "running") item.status = "pending";
            // Re-judge saved results with the current rules (older versions used
            // other rules / one verdict per table row). The table data is kept.
            if (item.status === "done" && item.result)
              item.result = buildStockResult(item.result);
          }
          await saveStockJob();
        }
      })
      .catch(() => {});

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
    if (message.type === "FETCH_RESTOCK_TABLE") {
      fetchRestockTable(String(message.code || ""), message.productUrl)
        .then(sendResponse)
        .catch((error) =>
          sendResponse({
            status: "fetch_error",
            message: error?.message || String(error),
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
