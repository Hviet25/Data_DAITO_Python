const IDATEN_MATCH = "https://www.idaten.ne.jp/*";
const IDATEN_IMAGE_MATCH = "https://*.idaten.ne.jp/*";
// Default folder (inside Chrome Downloads) when a request has no folder of its own.
const IMAGE_OUTPUT_FOLDER = "IDATEN_IMAGE";
const PRODUCT_URL_BASE =
  "https://www.idaten.ne.jp/portal/pub/prod/EOCCXX005_2detail.html/";

chrome.action.onClicked.addListener(async (tab) => {
  if (!tab?.id) return;
  try {
    const response = await chrome.tabs.sendMessage(tab.id, {
      type: "TOGGLE_PANEL",
    });
    if (response?.ok) return;
  } catch (_) {}
  try {
    await chrome.scripting.executeScript({
      target: { tabId: tab.id },
      files: ["idaten/content.js"],
    });
    await chrome.tabs.sendMessage(tab.id, { type: "TOGGLE_PANEL" });
  } catch (error) {
    console.warn("IDATEN Helper cannot be shown on this page:", error);
  }
});

chrome.runtime.onMessage.addListener((message, sender, sendResponse) => {
  if (!message || typeof message.type !== "string") return;

  if (message.type === "CHECK_IDATEN_SESSION") {
    checkIdatenSession(message)
      .then(sendResponse)
      .catch((error) => sendResponse({ ok: false, error: error.message }));
    return true;
  }

  if (
    message.type === "CRAWL_PRODUCT_BACKGROUND" ||
    message.type === "CRAWL_TEST_PRODUCT"
  ) {
    crawlProductWithoutNewTab(message, sender?.tab?.id)
      .then(sendResponse)
      .catch(async (error) => {
        const result = { ok: false, error: error.message, stage: "background" };
        await saveLastResult(result);
        sendResponse(result);
      });
    return true;
  }

  if (message.type === "OPEN_IDATEN_LOGIN") {
    openIdatenLogin(message.url)
      .then(sendResponse)
      .catch((error) =>
        sendResponse({ ok: false, error: error?.message || String(error) }),
      );
    return true;
  }

  if (message.type === "FETCH_RESTOCK_INFO") {
    fetchRestockInfo(message)
      .then(sendResponse)
      .catch((error) =>
        sendResponse({ ok: false, error: error?.message || String(error) }),
      );
    return true;
  }

  if (message.type === "DOWNLOAD_PRODUCT_IMAGES") {
    downloadProductImages(message, sender?.tab?.id)
      .then(sendResponse)
      .catch(async (error) => {
        const result = {
          ok: false,
          error: error?.message || String(error),
          stage: "download_product_images",
        };
        await saveLastResult(result);
        if (sender?.tab?.id) await pushResult(sender.tab.id, result);
        sendResponse(result);
      });
    return true;
  }

  if (message.type === "RESERVE_IMAGE_FOLDER") {
    reserveImageFolder(message)
      .then(sendResponse)
      .catch((error) =>
        sendResponse({ ok: false, error: error?.message || String(error) }),
      );
    return true;
  }

  if (message.type === "DOWNLOAD_PROCESSED_IMAGE") {
    downloadProcessedImage(message)
      .then(sendResponse)
      .catch((error) =>
        sendResponse({ ok: false, error: error?.message || String(error) }),
      );
    return true;
  }

  if (message.type === "DOWNLOAD_BATCH_EXPORT") {
    downloadBatchExport(message)
      .then(sendResponse)
      .catch((error) =>
        sendResponse({ ok: false, error: error?.message || String(error) }),
      );
    return true;
  }

  if (message.type === "FETCH_IMAGE_BYTES_FALLBACK") {
    fetchImageBytesFallback(message)
      .then(sendResponse)
      .catch((error) =>
        sendResponse({ ok: false, error: error?.message || String(error) }),
      );
    return true;
  }

  if (message.type === "GET_LAST_RESULT") {
    chrome.storage.local
      .get(["lastProductResult", "lastProductResultAt"])
      .then((data) => sendResponse({ ok: true, ...data }))
      .catch((error) => sendResponse({ ok: false, error: error.message }));
    return true;
  }
});

async function checkIdatenSession(message = {}) {
  const code = String(message.code || "").trim();
  const jan = String(message.jan || "").trim();
  const tabs = await chrome.tabs.query({ url: [IDATEN_MATCH] });
  if (!tabs.length) {
    return {
      ok: true,
      sessionStatus: "no_tab",
      foundTabs: 0,
      message:
        "Chưa có tab IDATEN trong Chrome profile này. Hãy mở IDATEN trước; extension không tự mở tab crawl.",
    };
  }

  const results = [];
  for (const tab of tabs) {
    if (!tab.id) continue;
    let page = await sendToContent(tab.id, { type: "CHECK_PAGE_STATUS" }, 2);
    if (!page) {
      await injectContentScript(tab.id);
      page = await sendToContent(tab.id, { type: "CHECK_PAGE_STATUS" }, 2);
    }

    let probe = null;
    if (code) {
      probe = await sendToContent(
        tab.id,
        {
          type: "FETCH_AND_EXTRACT_PRODUCT",
          code,
          jan,
          ignoreNorm: message.ignoreNorm,
          productUrl: buildProductUrl(code),
        },
        2,
      );
      if (!probe) {
        await injectContentScript(tab.id);
        probe = await sendToContent(
          tab.id,
          {
            type: "FETCH_AND_EXTRACT_PRODUCT",
            code,
            jan,
            ignoreNorm: message.ignoreNorm,
            productUrl: buildProductUrl(code),
          },
          2,
        );
      }
    }

    const sessionStatus =
      probe?.status === "product_page"
        ? "authenticated"
        : probe?.status === "login_required"
          ? "login_required"
          : code
            ? "unknown"
            : page?.status === "login_required"
              ? "not_probed_login_url"
              : "not_probed";

    results.push({
      tabId: tab.id,
      title: tab.title || "IDATEN",
      url: tab.url || "",
      ...(page || {
        ready: false,
        status: "no_response",
        message: "Không nhận được phản hồi từ trang.",
      }),
      sessionStatus,
      ...(probe
        ? {
            probe: {
              status: probe.status,
              message: probe.message || "",
              url: probe.url || probe.fetchedUrl || "",
              title: probe.title || "",
              maker: probe.maker || "",
              priceText: probe.priceText || "",
              codeFound: probe.identity?.codeFound ?? null,
            },
          }
        : {}),
    });
  }

  const authenticated = results.some(
    (r) => r.sessionStatus === "authenticated",
  );
  const loginRequired = results.some(
    (r) => r.sessionStatus === "login_required",
  );
  let sessionStatus = "unknown";
  let messageText;
  if (authenticated) {
    sessionStatus = "authenticated";
    messageText =
      "Đã xác nhận session bằng request sản phẩm thực tế. Có thể crawl; không cần mở tab sản phẩm mới.";
  } else if (code && loginRequired) {
    sessionStatus = "login_required";
    messageText =
      "Request sản phẩm bị chuyển về trang đăng nhập. Session hiện tại chưa sử dụng được; hãy đăng nhập IDATEN lại rồi kiểm tra lại bằng cùng mã.";
  } else if (code) {
    sessionStatus = "unknown";
    messageText =
      "Đã thử request sản phẩm nhưng chưa xác định được session. Xem trường probe trong kết quả để biết request bị lỗi ở đâu.";
  } else if (results.some((r) => r.status === "login_required")) {
    sessionStatus = "not_probed_login_url";
    messageText =
      "Tab đang hiển thị URL đăng nhập, nhưng chỉ URL không đủ để kết luận cookie/session hết hạn. Nhập 発注番号 rồi kiểm tra lại để thử request sản phẩm thật.";
  } else {
    sessionStatus = "not_probed";
    messageText =
      "Đã tìm thấy tab IDATEN. Nhập 発注番号 rồi kiểm tra để xác nhận session bằng request sản phẩm thực tế.";
  }
  return {
    ok: true,
    sessionStatus,
    foundTabs: results.length,
    message: messageText,
    results,
  };
}

// IDATEN timed out and wants a new login: open its login page in a new tab for
// the user (the extension stores no password). Only IDATEN URLs are opened.
async function openIdatenLogin(url) {
  const target = /^https:\/\/www\.idaten\.ne\.jp\//i.test(String(url || ""))
    ? url
    : "https://www.idaten.ne.jp/portal/EOCCAK001_login.html?UnifyId=1";
  const tab = await chrome.tabs.create({ url: target, active: true });
  try {
    if (tab.windowId) await chrome.windows.update(tab.windowId, { focused: true });
  } catch (_) {}
  return { ok: true, tabId: tab.id };
}

// Tabs sitting on the login page are skipped while any other IDATEN tab
// exists: that is where the user is logging in again, requests must not touch it.
function withoutLoginTabs(candidates) {
  const usable = candidates.filter((c) => c.priority < 2);
  return usable.length ? usable : candidates;
}

function buildProductUrl(code) {
  return (
    PRODUCT_URL_BASE +
    "?findDataExecute-method=method" +
    "&eOCCXX005E01I01.yobidasimotoKbn=1" +
    "&eOCCXX005E01I01.shohinCd=" +
    encodeURIComponent(code)
  );
}

async function crawlProductWithoutNewTab(message, sourceTabId) {
  const code = String(message.code || "").trim();
  const jan = String(message.jan || "").trim();
  if (!code) throw new Error("Vui lòng nhập 発注番号 trước khi crawl.");
  if (!/^[A-Za-z0-9._\/\\-]{1,100}$/.test(code)) {
    throw new Error(
      "発注番号 có ký tự bất thường. Hãy kiểm tra lại mã sản phẩm.",
    );
  }

  const url = buildProductUrl(code);
  const tabs = await chrome.tabs.query({ url: [IDATEN_MATCH] });
  if (!tabs.length) {
    const result = {
      ok: false,
      url,
      error:
        "Không tìm thấy tab IDATEN đang mở. Hãy mở IDATEN và đăng nhập bằng Chrome profile hiện tại một lần. Extension sẽ dùng tab có sẵn để gửi request nền, không mở tab sản phẩm mới.",
      storage: "chrome.storage.local",
    };
    await saveLastResult(result);
    await pushResult(sourceTabId, result);
    return result;
  }

  const candidates = [];
  for (const tab of tabs) {
    if (!tab.id) continue;
    let status = await sendToContent(tab.id, { type: "CHECK_PAGE_STATUS" }, 3);
    if (!status) {
      await injectContentScript(tab.id);
      status = await sendToContent(tab.id, { type: "CHECK_PAGE_STATUS" }, 3);
    }

    const priority =
      status?.status === "product_page"
        ? 0
        : status?.status === "login_required"
          ? 2
          : 1;
    candidates.push({ tab, status, priority });
  }
  candidates.sort((a, b) => a.priority - b.priority);

  if (!candidates.length) {
    const result = {
      ok: false,
      url,
      error:
        "Không có tab IDATEN phù hợp để gửi request. Hãy mở IDATEN trong cùng Chrome profile rồi thử lại.",
      storage: "chrome.storage.local",
    };
    await saveLastResult(result);
    await pushResult(sourceTabId, result);
    return result;
  }

  const failures = [];
  for (const candidate of withoutLoginTabs(candidates)) {
    const tabId = candidate.tab.id;
    let extracted = await sendToContent(
      tabId,
      {
        type: "FETCH_AND_EXTRACT_PRODUCT",
        code,
        jan,
        ignoreNorm: message.ignoreNorm,
        productUrl: url,
      },
      2,
    );

    if (!extracted) {
      await injectContentScript(tabId);
      extracted = await sendToContent(
        tabId,
        {
          type: "FETCH_AND_EXTRACT_PRODUCT",
          code,
          jan,
          ignoreNorm: message.ignoreNorm,
          productUrl: url,
        },
        2,
      );
    }

    if (extracted?.status === "product_page") {
      const result = {
        ok: true,
        mode: "fetch_using_existing_idaten_tab",
        fetchedViaTabId: tabId,
        url,
        product: extracted,
        storage: "chrome.storage.local",
        note: "Không tạo hoặc điều hướng tab sản phẩm. Kết quả mới nhất chỉ được lưu trong bộ nhớ cục bộ của extension, chưa ghi vào Sheet/Excel.",
      };
      await saveLastResult(result);
      await pushResult(sourceTabId, result);
      return result;
    }
    failures.push({
      tabId,
      title: candidate.tab.title,
      result: extracted || { error: "Không nhận được phản hồi từ tab IDATEN." },
    });
    if (extracted?.status === "login_required") continue;
  }

  const lastAttempt = failures.length
    ? failures[failures.length - 1].result
    : null;
  const result = {
    ok: false,
    url,
    // Preserve the last per-product extraction result. Batch logic uses this to
    // report the actual failure (login, timeout, identity mismatch, missing spec)
    // rather than collapsing every failure into one generic message.
    product:
      lastAttempt && typeof lastAttempt === "object" ? lastAttempt : null,
    error:
      lastAttempt?.message ||
      lastAttempt?.check ||
      "Không đọc được trang sản phẩm bằng request nền. IDATEN có thể chặn request, chuyển hướng sang đăng nhập hoặc cần một request khác. Không có tab mới nào được mở.",
    attempts: failures,
    storage: "chrome.storage.local",
  };
  await saveLastResult(result);
  await pushResult(sourceTabId, result);
  return result;
}

// 「Kiểm tra hết hàng」: đọc bảng エリア別次回入荷予定 của một mã (発注番号 hoặc JAN)
// qua tab IDATEN đang mở, không mở tab mới.
let restockTabId = null;
async function fetchRestockInfo(message) {
  const input = String(message.code || "").trim();
  if (!input) return { ok: false, error: "Thiếu 発注番号 / JAN." };
  if (!/^[A-Za-z0-9._\/\\-]{1,100}$/.test(input))
    return { ok: false, error: "Mã có ký tự không được hỗ trợ." };

  const url = buildProductUrl(input);
  const payload = { type: "FETCH_RESTOCK_TABLE", code: input, productUrl: url };
  const finish = (res) =>
    res?.status === "product_page"
      ? { ok: true, url, product: res }
      : {
          ok: false,
          url,
          product: res,
          loginRequired: res?.status === "login_required",
          error: res?.message || "Không nhận được phản hồi từ tab IDATEN.",
        };

  // Fast path: reuse the tab that answered last time (no tab scan per code).
  if (restockTabId) {
    const res = await sendToContent(restockTabId, payload, 1);
    if (res && res.status !== "login_required") return finish(res);
    restockTabId = null; // tab closed / logged out: pick a tab again
  }

  const tabs = await chrome.tabs.query({ url: [IDATEN_MATCH] });
  if (!tabs.length) {
    return {
      ok: false,
      url,
      error:
        "Không tìm thấy tab IDATEN đang mở. Hãy mở IDATEN và đăng nhập trong Chrome profile này.",
    };
  }

  const candidates = [];
  for (const tab of tabs) {
    if (!tab.id) continue;
    let page = await sendToContent(tab.id, { type: "CHECK_PAGE_STATUS" }, 2);
    if (!page) {
      await injectContentScript(tab.id);
      page = await sendToContent(tab.id, { type: "CHECK_PAGE_STATUS" }, 2);
    }
    const priority =
      page?.status === "product_page"
        ? 0
        : page?.status === "login_required"
          ? 2
          : 1;
    candidates.push({ tabId: tab.id, priority });
  }
  candidates.sort((a, b) => a.priority - b.priority);

  let last = null;
  for (const { tabId } of withoutLoginTabs(candidates)) {
    let res = await sendToContent(tabId, payload, 2);
    if (!res) {
      await injectContentScript(tabId);
      res = await sendToContent(tabId, payload, 2);
    }
    last = res;
    if (res && res.status !== "login_required") {
      restockTabId = tabId;
      break;
    }
  }
  return finish(last);
}

async function downloadProductImages(message, sourceTabId) {
  const code = String(message.code || "").trim();
  const jan = String(message.jan || "").trim();
  const filenameMode = message.filenameMode === "code" ? "code" : "jan";
  if (!code)
    return { ok: false, error: "Vui lòng nhập 発注番号 trước khi tải ảnh." };
  if (!/^[A-Za-z0-9._\/\\-]{1,100}$/.test(code))
    return { ok: false, error: "発注番号 có ký tự không được hỗ trợ." };

  const url = buildProductUrl(code);
  const tabs = await chrome.tabs.query({ url: [IDATEN_MATCH] });
  if (!tabs.length) {
    const result = {
      ok: false,
      error: "Không tìm thấy tab IDATEN đang mở trong Chrome profile này.",
      storage: "chrome.storage.local",
    };
    await saveLastResult(result);
    return result;
  }

  const candidates = [];
  for (const tab of tabs) {
    if (!tab.id) continue;
    let status = await sendToContent(tab.id, { type: "CHECK_PAGE_STATUS" }, 2);
    if (!status) {
      await injectContentScript(tab.id);
      status = await sendToContent(tab.id, { type: "CHECK_PAGE_STATUS" }, 2);
    }
    const priority =
      status?.status === "product_page"
        ? 0
        : status?.status === "login_required"
          ? 2
          : 1;
    candidates.push({ tab, priority });
  }
  candidates.sort((a, b) => a.priority - b.priority);

  // Batch mode passes the already crawled product to avoid hitting IDATEN twice per SKU.
  const suppliedProduct =
    message.product?.status === "product_page" ? message.product : null;
  const attempts = [];
  for (const item of candidates) {
    const tabId = item.tab.id;
    let product = suppliedProduct;
    if (!product) {
      product = await sendToContent(
        tabId,
        {
          type: "FETCH_AND_EXTRACT_PRODUCT",
          code,
          jan,
          ignoreNorm: message.ignoreNorm,
          productUrl: url,
        },
        2,
      );
      if (!product) {
        await injectContentScript(tabId);
        product = await sendToContent(
          tabId,
          {
            type: "FETCH_AND_EXTRACT_PRODUCT",
            code,
            jan,
            ignoreNorm: message.ignoreNorm,
            productUrl: url,
          },
          2,
        );
      }
    }
    if (product?.status !== "product_page") {
      attempts.push({
        tabId,
        status: product?.status || "no_response",
        message: product?.message || "Không nhận được dữ liệu sản phẩm.",
      });
      continue;
    }
    const processed = await sendToContent(
      tabId,
      {
        type: "PROCESS_PRODUCT_IMAGES",
        code,
        jan,
        filenameMode,
        imageFolder: message.imageFolder,
        product,
        imageIndexes: message.imageIndexes,
        productUrl: url,
      },
      2,
    );
    if (!processed) {
      attempts.push({
        tabId,
        status: "image_processor_no_response",
        message: "Không nhận được phản hồi từ bộ xử lý ảnh.",
      });
      continue;
    }
    const result = {
      ...processed,
      mode: suppliedProduct
        ? "image_processing_using_supplied_product"
        : "image_processing_using_existing_idaten_tab",
      code,
      jan,
      productUrl: url,
      productTitle: product.title || product.name || "",
      filenameMode,
      storage: "chrome.storage.local",
      note: "Không tạo tab Chrome mới. Ảnh chính dùng BASE.jpg; các ảnh tiếp theo dùng BASE_1.jpg, BASE_2.jpg...",
    };
    await saveLastResult(result);
    if (sourceTabId && !message.silentProgress)
      await pushResult(sourceTabId, result);
    return result;
  }

  const result = {
    ok: false,
    error:
      "Không thể lấy thông tin sản phẩm để tải ảnh. Kiểm tra session IDATEN, mã 発注番号 hoặc selector ảnh.",
    attempts,
    productUrl: url,
    storage: "chrome.storage.local",
  };
  await saveLastResult(result);
  return result;
}

function arrayBufferToBase64(buffer) {
  const bytes = new Uint8Array(buffer);
  const chunkSize = 0x8000;
  let binary = "";
  for (let offset = 0; offset < bytes.length; offset += chunkSize) {
    binary += String.fromCharCode(
      ...bytes.subarray(offset, Math.min(offset + chunkSize, bytes.length)),
    );
  }
  return btoa(binary);
}

async function fetchImageBytesFallback(message) {
  const imageUrl = String(message.imageUrl || "");
  const referer = String(message.referer || "");
  let parsed;
  try {
    parsed = new URL(imageUrl);
  } catch (_) {
    return { ok: false, error: "URL ảnh không hợp lệ." };
  }
  if (
    parsed.protocol !== "https:" ||
    !(
      parsed.hostname === "idaten.ne.jp" ||
      parsed.hostname.endsWith(".idaten.ne.jp")
    )
  ) {
    return { ok: false, error: "Chỉ cho phép tải ảnh từ domain IDATEN." };
  }

  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), 15000);
  try {
    let response;
    try {
      response = await fetch(imageUrl, {
        method: "GET",
        credentials: "include",
        cache: "no-store",
        redirect: "follow",
        referrer: /^https:\/\/www\.idaten\.ne\.jp\//i.test(referer)
          ? referer
          : "",
        referrerPolicy: "unsafe-url",
        headers: {
          Accept: "image/avif,image/webp,image/apng,image/*,*/*;q=0.8",
        },
        signal: controller.signal,
      });
    } catch (firstError) {
      // In some Chrome versions the extension context cannot set a page-origin Referer.
      // Retry without it; the endpoint may allow the image request without a Referer.
      if (controller.signal.aborted)
        throw new Error(
          "TIMEOUT: quá 15 giây khi tải ảnh ở extension context.",
        );
      response = await fetch(imageUrl, {
        method: "GET",
        credentials: "include",
        cache: "no-store",
        redirect: "follow",
        headers: {
          Accept: "image/avif,image/webp,image/apng,image/*,*/*;q=0.8",
        },
        signal: controller.signal,
      });
    }

    const finalUrl = response.url || imageUrl;
    let finalParsed;
    try {
      finalParsed = new URL(finalUrl);
    } catch (_) {
      throw new Error("URL sau redirect không hợp lệ.");
    }
    if (
      !(
        finalParsed.hostname === "idaten.ne.jp" ||
        finalParsed.hostname.endsWith(".idaten.ne.jp")
      )
    ) {
      throw new Error(
        "Ảnh bị redirect ra ngoài domain IDATEN; đã chặn tải để bảo đảm an toàn.",
      );
    }
    if (!response.ok)
      throw new Error(
        `HTTP ${response.status} khi tải ảnh trong extension context.`,
      );
    const contentType = String(
      response.headers.get("content-type") || "application/octet-stream",
    ).toLowerCase();
    if (
      !contentType.startsWith("image/") &&
      !contentType.includes("octet-stream")
    ) {
      throw new Error(
        `Extension context nhận về ${contentType}, không phải ảnh. Session hoặc Referer có thể không được chấp nhận.`,
      );
    }
    const buffer = await response.arrayBuffer();
    if (!buffer.byteLength) throw new Error("Dữ liệu ảnh rỗng.");
    if (buffer.byteLength > 25 * 1024 * 1024)
      throw new Error("Ảnh vượt giới hạn 25 MB.");
    return {
      ok: true,
      contentType,
      base64: arrayBufferToBase64(buffer),
      byteLength: buffer.byteLength,
      source: "extension_fetch_fallback",
    };
  } finally {
    clearTimeout(timeout);
  }
}

async function downloadProcessedImage(message) {
  const dataUrl = String(message.dataUrl || "");
  if (!/^data:image\/jpeg;base64,/i.test(dataUrl)) {
    return {
      ok: false,
      error: "Dữ liệu gửi để tải không phải JPEG base64 hợp lệ.",
    };
  }
  // Expected shape: "<folder>/<image>.jpg" – always exactly one folder level.
  const parts = String(message.filename || "IDATEN.jpg")
    .split(/[\\/]+/)
    .filter(Boolean);
  let base = (parts.pop() || "IDATEN.jpg")
    .replace(/[<>:"|?*\u0000-\u001f]/g, "_")
    .replace(/^\.+/, "_");
  if (
    !base.toLowerCase().endsWith(".jpg") &&
    !base.toLowerCase().endsWith(".jpeg")
  )
    base += ".jpg";
  const folder =
    sanitizeImageFolderName(parts.join("_")) || IMAGE_OUTPUT_FOLDER;
  const filename = `${folder}/${base}`;
  const downloadId = await chrome.downloads.download({
    url: dataUrl,
    filename,
    conflictAction: "overwrite",
    saveAs: false,
  });
  return {
    ok: true,
    downloadId,
    filename,
    message: `Đã gửi yêu cầu lưu ảnh ${filename}.`,
  };
}

// Same rules as sanitizeFolderName() in content.js – keep the two in sync.
function sanitizeImageFolderName(value) {
  return String(value || "")
    .normalize("NFKC")
    .replace(/[\\/:*?"<>|\u0000-\u001F]/g, "_")
    .replace(/\s+/g, "_")
    .replace(/^\.+|\.+$/g, "")
    .slice(0, 100);
}

// A folder counts as "existing" if Chrome's download history has a file
// directly inside a folder with this name that is still on disk.
// Folders created outside Chrome (or after clearing history) are not visible here.
async function isImageFolderUsed(name) {
  const escaped = name.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  const items = await chrome.downloads.search({
    filenameRegex: `(?i)[\\\\/]${escaped}[\\\\/][^\\\\/]+$`,
    exists: true,
    limit: 1,
  });
  return items.length > 0;
}

// Pick "<base>", or "<base>_1", "<base>_2"... if that folder already exists.
async function reserveImageFolder(message) {
  const base = sanitizeImageFolderName(message.base) || "image_IDATEN";
  for (let n = 0; n < 1000; n += 1) {
    const name = n === 0 ? base : `${base}_${n}`;
    if (!(await isImageFolderUsed(name))) return { ok: true, folder: name };
  }
  return { ok: false, error: `Không tìm được tên thư mục trống cho ${base}.` };
}

async function pushResult(tabId, result) {
  if (!tabId) return;
  try {
    await chrome.tabs.sendMessage(tabId, { type: "CRAWL_RESULT_PUSH", result });
  } catch (_) {}
}

async function saveLastResult(result) {
  await chrome.storage.local.set({
    lastProductResult: result,
    lastProductResultAt: new Date().toISOString(),
  });
}

async function downloadBatchExport(message) {
  const filenameRaw = String(message.filename || "IDATEN_batch_results.csv");
  const filename = filenameRaw
    .replace(/[\\/:*?"<>|\u0000-\u001f]/g, "_")
    .replace(/\.\.(?:[\\/]|$)/g, "_")
    .slice(0, 180);
  const text = String(message.text || "");
  const mime = String(message.mime || "text/csv;charset=utf-8");
  if (!text) return { ok: false, error: "Nội dung xuất rỗng." };
  if (text.length > 8_000_000)
    return {
      ok: false,
      error:
        "File xuất vượt giới hạn an toàn 8 MB. Hãy chia danh sách thành nhiều phần nhỏ hơn.",
    };
  const dataUrl = `data:${mime},${encodeURIComponent(text)}`;
  // With a folder: save straight into Downloads/<folder>/ (several files at once,
  // no Save As dialog for each). Without: ask where to save, as before.
  const folder = sanitizeImageFolderName(message.folder || "");
  const target = folder ? `${folder}/${filename}` : filename;
  const downloadId = await chrome.downloads.download({
    url: dataUrl,
    filename: target,
    conflictAction: "uniquify",
    saveAs: !folder,
  });
  return {
    ok: true,
    downloadId,
    filename: target,
    message: `Đã gửi yêu cầu tải ${target}.`,
  };
}

async function injectContentScript(tabId) {
  try {
    await chrome.scripting.executeScript({
      target: { tabId },
      files: ["idaten/content.js"],
    });
  } catch (_) {}
}

async function sendToContent(tabId, payload, attempts) {
  for (let i = 0; i < attempts; i += 1) {
    try {
      const response = await chrome.tabs.sendMessage(tabId, payload);
      if (response) return response;
    } catch (_) {}
    await new Promise((resolve) => setTimeout(resolve, 500));
  }
  return null;
}
