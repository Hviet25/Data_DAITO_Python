// =========================================================
// VI -> JA Subtitles — Translator
// =========================================================
// Google Translate web endpoint (same one background.js uses for JA -> VI,
// kept separate on purpose so this module has no dependency on core files).

const GT_ENDPOINT = "https://translate.googleapis.com/translate_a/single";
const TIMEOUT_MS = 6000;
const CACHE_LIMIT = 300;

const gCache = new Map(); // vi text -> ja text (insertion-ordered LRU)

export async function translateViToJa(text) {
  const q = String(text || "").trim();
  if (!q) return "";

  const cached = gCache.get(q);
  if (cached) return cached;

  const params = new URLSearchParams({ client: "gtx", sl: "vi", tl: "ja", dt: "t", q });
  const response = await fetch(`${GT_ENDPOINT}?${params}`, {
    credentials: "omit",
    signal: AbortSignal.timeout(TIMEOUT_MS),
  });
  if (!response.ok) throw new Error(`Google Translate HTTP ${response.status}`);

  // Response shape: [[["translated", "source", ...], ...], ...]
  const data = await response.json();
  const segments = Array.isArray(data?.[0]) ? data[0] : [];
  const translation = segments
    .map((seg) => (Array.isArray(seg) ? seg[0] || "" : ""))
    .join("")
    .trim();
  if (!translation) throw new Error("Google Translate trả về kết quả rỗng.");

  gCache.set(q, translation);
  if (gCache.size > CACHE_LIMIT) gCache.delete(gCache.keys().next().value);
  return translation;
}
