/* =========================================================
   GOOGLE TRANSLATE CONTENT SCRIPT
========================================================= */

let gTranslatorPort = null;

let gCurrentRequestId = 0;

let gObserver = null;

let gWaitTimer = null;

/* =========================================================
   CONNECT BACKGROUND
========================================================= */

function connectTranslator() {
  if (gTranslatorPort) {
    return;
  }

  try {
    console.log("[Translate] Connecting...");

    gTranslatorPort = chrome.runtime.connect({
      name: "translator",
    });

    console.log("[Translate] Connected");

    gTranslatorPort.onMessage.addListener(handleBackgroundMessage);

    gTranslatorPort.onDisconnect.addListener(() => {
      console.warn("[Translate] Background disconnected");

      gTranslatorPort = null;

      setTimeout(connectTranslator, 1000);
    });
  } catch (e) {
    console.error("[Translate] Connection error:", e);

    gTranslatorPort = null;

    setTimeout(connectTranslator, 1000);
  }
}

/* =========================================================
   FIND SOURCE TEXTAREA
========================================================= */

function findSourceTextarea() {
  const selectors = [
    'textarea[aria-label="Source text"]',

    'textarea[aria-label*="Source text"]',

    'textarea[placeholder*="source" i]',

    "textarea",
  ];

  for (const selector of selectors) {
    const el = document.querySelector(selector);

    if (el && isVisible(el)) {
      return el;
    }
  }

  return null;
}

/* =========================================================
   VISIBILITY
========================================================= */

function isVisible(element) {
  if (!element) {
    return false;
  }

  const style = window.getComputedStyle(element);

  if (style.display === "none" || style.visibility === "hidden") {
    return false;
  }

  const rect = element.getBoundingClientRect();

  return rect.width > 0 && rect.height > 0;
}

/* =========================================================
   SET TEXTAREA
========================================================= */

function setTextareaValue(textarea, value) {
  const prototype = Object.getPrototypeOf(textarea);

  const descriptor = Object.getOwnPropertyDescriptor(prototype, "value");

  if (descriptor?.set) {
    descriptor.set.call(textarea, value);
  } else {
    textarea.value = value;
  }

  /*
   React / Google Translate
   cần event.
  */

  textarea.dispatchEvent(
    new InputEvent("input", {
      bubbles: true,

      inputType: "insertText",

      data: value,
    }),
  );

  textarea.dispatchEvent(
    new Event("change", {
      bubbles: true,
    }),
  );
}

/* =========================================================
   CLEAR OLD RESULT
========================================================= */

function getTranslationCandidates() {
  const selectors = [
    "[data-language-for-alternatives]",

    ".ryNqvb",

    "[aria-live='polite']",
  ];

  const candidates = [];

  for (const selector of selectors) {
    const elements = document.querySelectorAll(selector);

    for (const el of elements) {
      if (!isVisible(el)) {
        continue;
      }

      const text = normalizeText(el.innerText || el.textContent || "");

      if (!text) {
        continue;
      }

      if (text === "Translating...") {
        continue;
      }

      if (text === "Translation") {
        continue;
      }

      candidates.push(text);
    }
  }

  return [...new Set(candidates)];
}

/* =========================================================
   NORMALIZE
========================================================= */

function normalizeText(str) {
  return (str || "").replace(/\s+/g, " ").trim();
}

/* =========================================================
   FIND RESULT TEXT
========================================================= */

function getTranslationText() {
  const candidates = getTranslationCandidates();

  if (!candidates.length) {
    return "";
  }

  /*
   Chọn candidate dài nhất.
   Vì result container thường
   chứa toàn bộ bản dịch.
  */

  candidates.sort((a, b) => b.length - a.length);

  return candidates[0];
}

/* =========================================================
   WAIT FOR RESULT
========================================================= */

function waitForTranslation(requestId, sourceText, timeoutMs = 10000) {
  const start = Date.now();

  /*
   Dọn observer cũ.
  */

  if (gObserver) {
    gObserver.disconnect();

    gObserver = null;
  }

  if (gWaitTimer) {
    clearTimeout(gWaitTimer);

    gWaitTimer = null;
  }

  const check = () => {
    /*
     Request cũ không được
     ghi đè request mới.
    */

    if (requestId !== gCurrentRequestId) {
      return;
    }

    const result = getTranslationText();

    if (result && result !== sourceText && result.length > 0) {
      finishTranslation(requestId, result);

      return;
    }

    if (Date.now() - start >= timeoutMs) {
      finishTranslation(
        requestId,
        "",
        "Timeout: không đọc được kết quả Google Translate.",
      );

      return;
    }

    gWaitTimer = setTimeout(check, 150);
  };

  /*
   MutationObserver giúp phản hồi
   nhanh hơn polling.
  */

  gObserver = new MutationObserver(() => {
    check();
  });

  gObserver.observe(document.body, {
    childList: true,

    subtree: true,

    characterData: true,
  });

  check();
}

/* =========================================================
   FINISH
========================================================= */

function finishTranslation(requestId, translation, error = "") {
  if (requestId !== gCurrentRequestId) {
    return;
  }

  if (gObserver) {
    gObserver.disconnect();

    gObserver = null;
  }

  if (gWaitTimer) {
    clearTimeout(gWaitTimer);

    gWaitTimer = null;
  }

  if (!gTranslatorPort) {
    return;
  }

  gTranslatorPort.postMessage({
    type: "TRANSLATION_RESULT",

    data: {
      requestId,

      translation,

      error,
    },
  });
}

/* =========================================================
   TRANSLATE
========================================================= */

async function translateText(data) {
  const requestId = ++gCurrentRequestId;

  const text = normalizeText(data?.text);

  if (!text) {
    return;
  }

  /*
   Tìm textarea.
  */

  let textarea = findSourceTextarea();

  /*
   Google Translate có thể
   chưa render xong.
  */

  if (!textarea) {
    for (let i = 0; i < 20; i++) {
      await new Promise((resolve) => setTimeout(resolve, 250));

      textarea = findSourceTextarea();

      if (textarea) {
        break;
      }
    }
  }

  if (!textarea) {
    finishTranslation(
      requestId,
      "",
      "Không tìm thấy Source text của Google Translate.",
    );

    return;
  }

  /*
   Xóa kết quả cũ trước.
  */

  const oldResult = getTranslationText();

  /*
   Input text.
  */

  setTextareaValue(textarea, text);

  /*
   Chờ Google Translate dịch.
  */

  waitForTranslation(requestId, text);
}

/* =========================================================
   BACKGROUND MESSAGE
========================================================= */

function handleBackgroundMessage(msg) {
  if (!msg?.type) {
    return;
  }

  if (msg.type === "TRANSLATE_TEXT") {
    translateText(msg.data);
  }
}

/* =========================================================
   START
========================================================= */

connectTranslator();
