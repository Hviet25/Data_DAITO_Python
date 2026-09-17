let gTranslatorPort = null;
let gObserver = null;
let gWaitTimer = null;
let gCurrentIndex = -1;

function connectTranslator() {
  if (gTranslatorPort) return;
  try {
    gTranslatorPort = chrome.runtime.connect({ name: "translator" });
    gTranslatorPort.onMessage.addListener(handleBackgroundMessage);
    gTranslatorPort.onDisconnect.addListener(() => {
      gTranslatorPort = null;
      setTimeout(connectTranslator, 1000);
    });
  } catch (e) {
    gTranslatorPort = null;
    setTimeout(connectTranslator, 1000);
  }
}

function findSourceTextarea() {
  const selectors = [
    'textarea[aria-label*="Source text"]',
    'textarea[aria-label*="Văn bản nguồn"]',
    "textarea",
  ];
  for (const selector of selectors) {
    const el = document.querySelector(selector);
    if (el && el.offsetHeight > 0) return el;
  }
  return null;
}

function setTextareaValue(textarea, value) {
  const prototype = Object.getPrototypeOf(textarea);
  const descriptor = Object.getOwnPropertyDescriptor(prototype, "value");
  if (descriptor?.set) {
    descriptor.set.call(textarea, value);
  } else {
    textarea.value = value;
  }
  textarea.dispatchEvent(
    new InputEvent("input", {
      bubbles: true,
      inputType: "insertText",
      data: value,
    }),
  );
  textarea.dispatchEvent(new Event("change", { bubbles: true }));
}

function getTranslationText() {
  const spans = document.querySelectorAll(".ryNqvb");
  if (spans.length > 0) {
    return Array.from(spans)
      .map((el) => el.textContent || "")
      .join(" ")
      .replace(/\s+/g, " ")
      .trim();
  }
  return "";
}

function waitForTranslation(index, timeoutMs = 3000) {
  const start = Date.now();

  if (gObserver) {
    gObserver.disconnect();
    gObserver = null;
  }
  if (gWaitTimer) {
    clearTimeout(gWaitTimer);
    gWaitTimer = null;
  }

  const check = () => {
    if (index !== gCurrentIndex) return;

    const result = getTranslationText();
    if (result && result.length > 0) {
      setTimeout(() => {
        if (index === gCurrentIndex) {
          finishTranslation(index, getTranslationText());
        }
      }, 150);
      return;
    }

    if (Date.now() - start >= timeoutMs) {
      finishTranslation(index, "", "Timeout Google Translate.");
      return;
    }

    gWaitTimer = setTimeout(check, 100);
  };

  gObserver = new MutationObserver(check);
  gObserver.observe(document.body, {
    childList: true,
    subtree: true,
    characterData: true,
  });
  check();
}

function finishTranslation(index, translation, error = "") {
  if (index !== gCurrentIndex) return;

  if (gObserver) {
    gObserver.disconnect();
    gObserver = null;
  }
  if (gWaitTimer) {
    clearTimeout(gWaitTimer);
    gWaitTimer = null;
  }

  const payload = {
    type: "TRANSLATION_RESULT",
    data: { index, translation, error },
  };

  let sent = false;
  if (gTranslatorPort) {
    try {
      gTranslatorPort.postMessage(payload);
      sent = true;
    } catch (e) {
      gTranslatorPort = null;
    }
  }

  if (!sent) {
    try {
      chrome.runtime.sendMessage(payload);
    } catch (e) {}
  }
}

async function translateText(data) {
  gCurrentIndex = data.index;
  const text = (data?.text || "").trim();
  if (!text) return;

  let textarea = findSourceTextarea();
  if (!textarea) {
    finishTranslation(gCurrentIndex, "", "Không tìm thấy ô nhập text.");
    return;
  }

  setTextareaValue(textarea, "");
  await new Promise((r) => setTimeout(r, 80));

  setTextareaValue(textarea, text);
  waitForTranslation(gCurrentIndex);
}

function handleBackgroundMessage(msg) {
  if (msg?.type === "TRANSLATE_TEXT") {
    translateText(msg.data);
  }
}

// Lắng nghe thêm kênh Message dự phòng
chrome.runtime.onMessage.addListener((msg) => {
  handleBackgroundMessage(msg);
});

connectTranslator();
