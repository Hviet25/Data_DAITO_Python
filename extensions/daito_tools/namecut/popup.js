// Name Cutter – shorten product names longer than LIMIT characters.
//   1) Names <= LIMIT are left exactly as they are.
//   2) Longer names: extract color(s) → if still too long, split on natural
//      delimiters and keep whole chunks only (never cut inside a word).
// Output per line (TSV): New Name \t Cut Part \t Color

const LIMIT = 50;

// ---------- Colors ----------
// A color = optional modifiers + one base color, e.g. ダーク+グレー, タイタニウム+シルバー.
// Add new words to these lists when the data has colors that are not detected.
const BASE_COLORS = [
  'ブラック', 'ホワイト', 'グレー', 'グレイ', 'シルバー', 'ゴールド', 'レッド', 'ブルー', 'グリーン',
  'イエロー', 'ピンク', 'パープル', 'オレンジ', 'ブラウン', 'ベージュ', 'ネイビー', 'カーキ',
  'アイボリー', 'ミント', 'ラベンダー', 'ボルドー', 'ターコイズ', 'シアン', 'マゼンタ', 'クリーム',
  'チャコール', 'グラファイト', 'ブロンズ', 'カッパー', 'コーラル', 'オリーブ', 'ライム', 'バイオレット',
  'インディゴ', 'モカ', 'テラコッタ', 'ワインレッド', 'スカイブルー'
];
const COLOR_MODIFIERS = [
  'ダーク', 'ライト', 'ディープ', 'ペール', 'ミッドナイト', 'スペース', 'シャンパン', 'ローズ', 'パール',
  'メタリック', 'マット', 'スカイ', 'ネイビー', 'セージ', 'ムーン', 'アイシー', 'プラチナ', 'ルナ',
  'クラウド', 'タイタニウム', 'チタン', 'スモーク', 'アイス', 'スノー', 'ジェット', 'オーシャン',
  'フォレスト', 'ミスティ', 'ミスト', 'ガン', 'ガンメタル', 'サンド', 'ストーン', 'ピュア', 'ブライト',
  'ソフト', 'パステル', 'ネオン', 'ロイヤル', 'ワイン', 'コスミック', 'スターライト', 'ミルキー',
  'グラファイト', 'シャドウ', 'オニキス', 'ファントム', 'アークティック', 'ポーラー', 'グロッシー',
  'クリスタル', 'サクラ', 'ベビー', 'ホット', 'ネオ', 'ブラック', 'ホワイト', 'シルバー', 'ゴールド'
];

const KATA = 'ァ-ヶー・';
const byLength = (a, b) => b.length - a.length; // longest first so ダークグレー beats グレー
const alt = (list) => [...new Set(list)].sort(byLength).join('|');
// Must not sit inside a longer katakana word (ホワイトボード, ブラックライト are not colors).
const COLOR_RE = new RegExp(
  `(?<![${KATA}])(?:(?:${alt(COLOR_MODIFIERS)})・?)*(?:${alt(BASE_COLORS)})(?![${KATA}])`,
  'g'
);

// ---------- Helpers ----------
const SPACE = ' 　';
const SLASH = '/／';
const OPEN_BRACKETS = '(（【[［';
const len = (s) => [...s].length; // count characters, not UTF-16 units
const TRIM_EDGE_RE = new RegExp(`^[${SPACE}${SLASH}]+|[${SPACE}${SLASH}]+$`, 'g');
const TRAIL_RE = new RegExp(`[${SPACE}${SLASH}]+$`);
const LEAD_RE = new RegExp(`^[${SPACE}${SLASH}]+`);

const MARK = ''; // placeholder where a color was removed

// Apply regex replacements until the text stops changing.
function untilStable(s, pairs) {
  let prev;
  do {
    prev = s;
    for (const [re, to] of pairs) s = s.replace(re, to);
  } while (s !== prev);
  return s;
}

function extractColors(text) {
  const colors = [];
  let s = text.replace(COLOR_RE, (m) => {
    colors.push(m);
    return MARK;
  });
  if (!colors.length) return { colors, rest: text };
  // Slashes that belonged to a removed color go with it:
  //   A/ブラック/B → A/B,  A ブラック/ホワイト B → A B,  A/ブラック → A
  s = untilStable(s, [
    [/([/／])[ 　]*[ 　]*[/／]/g, '$1'],
    [/[ 　]*[/／]/g, MARK],
    [/[/／][ 　]*/g, MARK]
  ]);
  return { colors, rest: cleanUp(s.split(MARK).join(' ')) };
}

// Remove what a deleted color leaves behind: empty brackets, doubled slashes, double spaces.
function cleanUp(s) {
  return s
    .replace(/[(（【[［][ 　]*[)）】\]］]/g, ' ')
    .replace(/[ 　]*[/／](?:[ 　]*[/／])+[ 　]*/g, (m) => {
      const i = m.search(/[/／]/);
      return m.slice(0, i + 1) + (/[ 　]$/.test(m) ? m.slice(-1) : '');
    })
    .replace(/[ 　]{2,}/g, (m) => m[0])
    .replace(TRIM_EDGE_RE, '');
}

const BRACKET_PAIRS = { '(': ')', '（': '）', '【': '】', '[': ']', '［': '］' };

// Index of the bracket that closes chars[start], or -1 if it is never closed.
function findClose(chars, start) {
  const stack = [];
  for (let j = start; j < chars.length; j += 1) {
    const c = chars[j];
    if (BRACKET_PAIRS[c]) stack.push(BRACKET_PAIRS[c]);
    else if (c === stack[stack.length - 1]) {
      stack.pop();
      if (!stack.length) return j;
    }
  }
  return -1;
}

// Split on / ／ space full-width-space (delimiter stays at the END of its chunk)
// and before ( （ 【 [ ［ (bracket stays at the START of the next chunk).
// A closed bracket group "(...)" is ONE chunk: it is kept or cut as a whole,
// so New Name never ends with a half-open bracket like "PC (Intel".
function toChunks(s) {
  const chars = [...s];
  const chunks = [];
  let cur = '';
  for (let i = 0; i < chars.length; i += 1) {
    const ch = chars[i];
    if (OPEN_BRACKETS.includes(ch)) {
      if (cur) chunks.push(cur);
      const end = findClose(chars, i);
      if (end > i) {
        cur = chars.slice(i, end + 1).join('');
        i = end;
      } else {
        cur = ch; // unclosed bracket → split normally
      }
    } else {
      cur += ch;
      if (SPACE.includes(ch) || SLASH.includes(ch)) {
        chunks.push(cur);
        cur = '';
      }
    }
  }
  if (cur) chunks.push(cur);
  return chunks;
}

function processLine(raw) {
  const original = raw.replace(/\r/g, '');
  const trimmed = original.trim();
  if (!trimmed) return { kind: 'blank', name: '', cut: '', color: '' };

  // Colors are extracted from EVERY name; cutting only happens when still > LIMIT.
  const { colors, rest } = extractColors(trimmed);
  const color = colors.join('/');
  if (len(rest) <= LIMIT) {
    return colors.length
      ? { kind: 'color', name: rest, cut: '', color }
      : { kind: 'skip', name: original, cut: '', color: '' };
  }

  const chunks = toChunks(rest);
  let name = '';
  let i = 0;
  for (; i < chunks.length; i += 1) {
    const candidate = name + chunks[i];
    // Trailing delimiters are dropped at the end, so don't count them now.
    if (len(candidate.replace(TRAIL_RE, '')) <= LIMIT) name = candidate;
    else break;
  }
  name = name.replace(TRAIL_RE, '');
  const cut = chunks.slice(i).join('').replace(LEAD_RE, '').replace(TRAIL_RE, '');
  // First chunk alone is > LIMIT → nothing can be kept without breaking a word.
  return { kind: name ? 'cut' : 'warn', name, cut, color };
}

// ---------- UI ----------
const $ = (id) => document.getElementById(id);
const esc = (s) =>
  String(s).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c]);
let results = [];

$('limitText').textContent = LIMIT;

function setStatus(text, type = '') {
  $('status').textContent = text;
  $('status').className = 'status ' + type;
}

function toTsv() {
  const lines = results.map((r) => `${r.name}\t${r.cut}\t${r.color}`);
  if ($('withHeader').checked) lines.unshift('New Name\tCut Part\tColor');
  return lines.join('\n');
}

async function copyResult() {
  try {
    await navigator.clipboard.writeText(toTsv());
    return true;
  } catch (_) {
    return false;
  }
}

function renderTable() {
  const onlyLong = $('onlyLong').checked;
  const rows = results
    .map((r, i) => ({ ...r, line: i + 1 }))
    .filter((r) => !onlyLong || (r.kind !== 'skip' && r.kind !== 'blank'));
  $('tbody').innerHTML = rows.length
    ? rows
        .map(
          (r) => `<tr class="${r.kind}">
            <td class="num">${r.line}</td>
            <td>${esc(r.name)}${r.kind === 'warn' ? '<span class="badge warn">từ đầu dài &gt; ' + LIMIT + ', không cắt được</span>' : ''}</td>
            <td class="len">${r.kind === 'blank' ? '' : len(r.name)}</td>
            <td class="cut">${esc(r.cut)}</td>
            <td class="color">${esc(r.color)}</td>
          </tr>`
        )
        .join('')
    : `<tr><td class="empty" colspan="5">Không có dòng nào thay đổi.</td></tr>`;

  const count = (k) => results.filter((r) => r.kind === k).length;
  const changed = results.length - count('skip') - count('blank');
  $('count').textContent =
    `${results.length} dòng · ${changed} dòng thay đổi: cắt ${count('cut')}, chỉ tách màu ${count('color')}` +
    (count('warn') ? `, ⚠ không cắt được ${count('warn')}` : '');
}

$('process').addEventListener('click', async () => {
  const lines = $('input').value.replace(/\r/g, '').split('\n');
  while (lines.length && !lines[lines.length - 1].trim()) lines.pop(); // trailing blanks from Excel copy
  if (!lines.length) {
    setStatus('Chưa có tên sản phẩm nào.', 'error');
    return;
  }
  results = lines.map(processLine);
  $('result').classList.remove('hidden');
  renderTable();
  const ok = await copyResult();
  setStatus(
    ok
      ? `Đã xử lý ${results.length} dòng và copy kết quả (TSV, đúng thứ tự dòng) – dán vào Excel/Sheets.`
      : `Đã xử lý ${results.length} dòng. Chưa copy được – bấm Copy Result.`,
    ok ? 'good' : 'error'
  );
});

$('copy').addEventListener('click', async () => {
  const ok = await copyResult();
  setStatus(ok ? `Đã copy ${results.length} dòng.` : 'Không copy được.', ok ? 'good' : 'error');
});

$('onlyLong').addEventListener('change', () => results.length && renderTable());
