"""TASK - Rinrei Check (logic from rinrei_check.py).

1) Kiem tra hang loat ma (JAN / 製品コード / ten san pham) co ton tai tren https://www.rinrei.co.jp/product_all/
2) (Tuy chon) Vao trang san pham, tai anh, dua ve khung 598x598, dat ten JAN_画像番号.jpg (bo trong 画像番号 -> JAN.jpg)
3) (Tuy chon) Trich xuat 特長 / 使い方 / 製品概要 -> cot "noi_dung" + 3 cot rieng

Ba khung nhap (Ma | JAN | 画像番号) khop nhau theo SO DONG. JAN va 画像番号 co the bo trong.
"""
import csv
import io
import os
import re
import sys
import time
import unicodedata
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup, NavigableString, Tag
from bs4.element import PreformattedString      # Comment, CDATA, Doctype... -> bo qua
from PIL import Image

URL = "https://www.rinrei.co.jp/product_all/"
HEADERS = {
    "User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                   "(KHTML, like Gecko) Chrome/120.0 Safari/537.36"),
    "Accept-Language": "ja,en;q=0.8",
}
SIZE = 598          # khung anh vuong 598x598
PAGE_DELAY = 0.5    # giay nghi truoc moi lan tai trang/anh
COLUMNS = ["ma_nhap", "JAN_nhap", "画像番号", "ket_qua", "khop_theo", "ten_san_pham", "JAN",
           "ma_san_pham", "danh_muc", "link", "ten_anh", "trang_thai_anh", "anh_nguon",
           "noi_dung", "特長", "使い方", "製品概要", "ghi_chu"]
SEP = " || "   # ngan cach khi 1 ma khop nhieu san pham


# ----------------------------------------------------------------- doc trang web
def nfkc(s):
    return unicodedata.normalize("NFKC", s or "")


def clean(s):
    """Gon khoang trang, GIU NGUYEN ky tu goc (dung de hien thi)."""
    return re.sub(r"\s+", " ", s or "").strip()


def digits(s):
    return re.sub(r"\D", "", nfkc(s))


def cell_numbers(cell, min_len):
    """Moi dong (cach nhau boi <br>) -> day so; bo dong khong co so (VD '（本体）') hoac qua ngan."""
    out = []
    for line in cell.get_text("\n").split("\n"):
        d = digits(line)
        if len(d) >= min_len:
            out.append(d)
    return out


def parse_products(html):
    """Doc tat ca bang co cot 製品名 / JANコード / 製品コード trong trang."""
    soup = BeautifulSoup(html, "html.parser")
    products = []
    for table in soup.find_all("table"):
        rows = table.find_all("tr")
        if not rows:
            continue
        heads = [clean(nfkc(c.get_text(" "))) for c in rows[0].find_all(["th", "td"])]

        def idx(key):
            return next((i for i, h in enumerate(heads) if key in h), None)

        i_jan, i_code, i_name = idx("JAN"), idx("製品コード"), idx("製品名")
        if i_jan is None or i_code is None:
            continue
        i_name = 0 if i_name is None else i_name
        head_tag = table.find_previous(["h2", "h3", "h4"])
        category = clean(head_tag.get_text()) if head_tag else ""
        discontinued = "製造終了" in category or "終売" in category

        for tr in rows[1:]:
            cells = tr.find_all(["td", "th"], recursive=False)
            if len(cells) <= max(i_name, i_jan, i_code):
                continue
            a = cells[i_name].find("a")
            products.append({
                "name": clean(cells[i_name].get_text(" ")),
                "jan": cell_numbers(cells[i_jan], 8),
                "code": cell_numbers(cells[i_code], 5),
                "category": category,
                "discontinued": discontinued,
                "url": urljoin(URL, a["href"]) if a and a.get("href") else "",
            })
    return products


def http_get(url):
    r = requests.get(url, headers=HEADERS, timeout=30)
    r.raise_for_status()
    return r.content


def fetch_products():
    products = parse_products(http_get(URL))   # bytes -> BeautifulSoup tu nhan dang bang ma (UTF-8 / Shift_JIS)
    if not products:
        raise RuntimeError("Khong doc duoc bang san pham nao tu trang web (cau truc trang co the da thay doi).")
    return products


# ----------------------------------------------------------------- kiem tra
def is_near(a, b):
    """Cung do dai va lech toi da 1 chu so, hoac dao cho 2 chu so ke nhau (VD 4903... <-> 4093...)."""
    if len(a) != len(b):
        return False
    diff = [i for i, (x, y) in enumerate(zip(a, b)) if x != y]
    if len(diff) <= 1:
        return True
    return len(diff) == 2 and diff[1] == diff[0] + 1 and a[diff[0]] == b[diff[1]] and a[diff[1]] == b[diff[0]]


def parse_row(raw):
    """'MA<Tab>JAN<Tab>画像番号' (hoac phan cach bang , ;) -> (ma, jan, so_anh). Bo trong duoc."""
    parts = [p.strip() for p in re.split(r"\t|,|;", raw or "")]
    code = parts[0] if parts else ""
    if not code:
        return None
    jan = re.sub(r"\s+", "", nfkc(parts[1])) if len(parts) > 1 else ""      # JAN: bo dau cach
    no = nfkc(parts[2]).strip() if len(parts) > 2 else ""
    return code, jan, no


def build_rows(codes_text, jans_text, nos_text):
    """3 khung nhap (Ma | JAN | 画像番号) khop nhau theo SO DONG -> ([(ma, jan, so_anh)], [canh_bao]).
    Van chap nhan dan ca dong 'MA<Tab>JAN<Tab>番号' vao khung Ma; khung JAN/画像番号 (neu co) se ghi de."""
    codes, jans, nos = codes_text.splitlines(), jans_text.splitlines(), nos_text.splitlines()
    rows, warns = [], []
    for i in range(max(len(codes), len(jans), len(nos))):
        c = codes[i] if i < len(codes) else ""
        j = jans[i].split("\t")[0] if i < len(jans) else ""
        k = nos[i].split("\t")[0] if i < len(nos) else ""
        parsed = parse_row(c)
        if not parsed:
            if j.strip() or k.strip():
                warns.append(f"Dòng {i + 1}: có JAN/画像番号 nhưng khung Mã đang trống")
            continue
        code, jan, no = parsed
        if j.strip():
            jan = re.sub(r"\s+", "", nfkc(j))
        if k.strip():
            no = nfkc(k).strip()
        rows.append((code, jan, no))
    return rows, warns


def find_matches(raw, products):
    q = nfkc(raw).strip()
    q_num = re.sub(r"[\s\-‐ー]", "", q)       # '4903339 435030' / '4903339-435030' -> '4903339435030'
    matches = []
    if q_num.isdigit():
        for p in products:
            kinds = []
            if q_num in p["jan"]:
                kinds.append("JAN")
            if q_num in p["code"]:
                kinds.append("製品コード")
            if kinds:
                matches.append((p, "+".join(kinds)))
    elif q:
        ql = q.lower()
        for p in products:
            if ql in nfkc(p["name"]).lower():
                matches.append((p, "Tên sản phẩm"))
    return q, q_num, matches


# ----------------------------------------------------------------- noi dung trang san pham
INFO_SECTIONS = [   # (ten muc = ten cot, cac tieu de chap nhan tren trang - thu lan luot)
    ("特長", ("特長", "特徴", "製品の特長", "商品の特長")),
    ("使い方", ("使い方", "使用方法", "ご使用方法", "使いかた")),
    ("製品概要", ("製品概要", "製品仕様", "仕様")),
]
OTHER_TITLES = ("用途・使えないもの", "用途", "使えないもの", "使用上の注意", "関連リンク", "関連製品",
                "オンラインショップ", "よくあるご質問", "Q&A", "お問い合わせ")    # gap cac tieu de nay -> het muc
SKIP_LABELS = ("関連資料",)   # dong bo qua trong 製品概要 (VD "関連資料: SDS")
_HEADS = ("h1", "h2", "h3", "h4", "h5", "h6")
_BLOCKS = set(_HEADS) | {"p", "div", "li", "ul", "ol", "dl", "dt", "dd", "table", "thead", "tbody", "tfoot",
                         "tr", "th", "td", "section", "article", "aside", "blockquote", "figure", "figcaption",
                         "caption", "header", "footer", "main", "pre", "hr"}
_IGNORE = {"script", "style", "noscript", "template", "img", "svg", "picture", "video", "iframe", "button",
           "form", "input", "select", "textarea", "map"}
_NOT_HEADING = ("a", "nav", "button", "li", "th", "td", "dt", "dd", "option", "label", "title",
                "script", "style", "noscript")     # chu nam trong cac the nay khong phai tieu de muc
_ROOT = ("body", "html", "[document]")
_HAS_JA = re.compile(r"[぀-ヿ㐀-鿿＀-￯]")   # co chu Nhat -> la noi dung that


def _key(s):
    return re.sub(r"\s+", "", nfkc(s))


_TITLE_KEYS = {_key(t) for _, names in INFO_SECTIONS for t in names} | {_key(t) for t in OTHER_TITLES}


def _heading_candidates(root, keys):
    """Cac tieu de (h2, div.ttl, ...) co chu DUNG BANG 1 trong keys -> [(phan_tu, cap_h hoac None)].
    Bo qua chu nam trong link / menu / o bang / dong danh sach (VD menu nhay '特長 | 使い方')."""
    out = []
    for s in root.find_all(string=lambda t: _key(t) in keys):
        if isinstance(s, PreformattedString):
            continue
        el = s.parent
        if el is None or el.name in _NOT_HEADING or el.name in _IGNORE or el.find_parent(_NOT_HEADING):
            continue
        key, level = _key(s), None
        while True:            # leo len cac the boc chi chua dung chu tieu de: <div class="ttl"><h2>特長</h2></div>
            if level is None and el.name in _HEADS:
                level = int(el.name[1])
            par = el.parent
            if par is None or par.name in _ROOT or _key(par.get_text()) != key:
                break
            el = par
        out.append((el, level))
    return out


def _is_stop(tag, level):
    """Phan tu anh em phia sau tieu de co phai la bat dau muc moi khong."""
    hs = ([tag] if tag.name in _HEADS else []) + tag.find_all(_HEADS)
    if any(int(h.name[1]) <= (level or 2) for h in hs):
        return True
    return bool(_heading_candidates(tag, _TITLE_KEYS))


def _section_nodes(head, level):
    """Cac node noi dung nam sau tieu de, toi truoc tieu de muc ke tiep."""
    node = head
    for _ in range(4):
        nodes, stopped = [], False
        for sib in node.next_siblings:
            if isinstance(sib, Tag):
                if _is_stop(sib, level):
                    stopped = True
                    break
                nodes.append(sib)
            elif not isinstance(sib, PreformattedString) and sib.strip():
                nodes.append(sib)
        if stopped or any(_HAS_JA.search(t) for _, t in _lines(nodes)):
            return nodes
        # tieu de nam cuoi 1 khung rieng (<div class="hd"><h2>特長</h2><p>FEATURE</p></div><div>noi dung</div>)
        par = node.parent
        if par is None or par.name in _ROOT or len(_heading_candidates(par, _TITLE_KEYS)) > 1:
            break
        node = par
    return []


def _lines(nodes):
    """Node HTML -> [(loai, chu)]. loai: 'pair' (bang / dl -> 'nhan: gia tri'), 'head' (tieu de nho), 'text'."""
    out, buf = [], []

    def flush():
        s = clean("".join(buf))
        buf.clear()
        if s:
            out.append(("text", s))

    def inner(tag, joiner=" "):
        return joiner.join(t for _, t in _lines(list(tag.children)))

    def walk(n):
        if isinstance(n, NavigableString):
            if not isinstance(n, PreformattedString):
                buf.append(str(n))          # giu nguyen: 1m<sup>2</sup> -> '1m2'
            return
        name = n.name
        if name in _IGNORE:
            return
        if name == "br":
            flush()
            return
        if name == "tr":
            flush()
            cells = [inner(c, " / ") for c in n.find_all(["th", "td"], recursive=False)]
            cells = [c for c in cells if c]
            if len(cells) >= 2:
                out.append(("pair", f"{cells[0]}: {' / '.join(cells[1:])}"))
            elif cells:
                out.append(("head", cells[0]))
            return
        if name == "dl":
            flush()
            pairs = []
            for c in n.find_all(["dt", "dd"]):
                if c.find_parent("dl") is not n:
                    continue
                t = inner(c, " / ")
                if c.name == "dt":
                    pairs.append([t, []])
                elif pairs:
                    pairs[-1][1].append(t)
                elif t:
                    out.append(("text", t))
            for lab, vals in pairs:
                vals = [v for v in vals if v]
                if lab and vals:
                    out.append(("pair", f"{lab}: {' / '.join(vals)}"))
                elif lab or vals:
                    out.append(("head" if lab else "text", lab or " / ".join(vals)))
            return
        if name in _HEADS or name == "caption":
            flush()
            t = inner(n)
            if t:
                out.append(("head", t))
            return
        if name in _BLOCKS:
            flush()
            for c in n.children:
                walk(c)
            flush()
            return
        for c in n.children:
            walk(c)

    for n in nodes:
        walk(n)
    flush()
    return out


_NOTE_SPLIT = re.compile(r"(?:(?<=[。．）)])\s*|\s+)(?=※)")       # '...ます。 ※室内で...' -> 2 dong
_STEP_NO = re.compile(r"^(STEP|ステップ)?\s*[0-9０-９]{1,2}\s*[.．、:：)）]?$", re.I)  # dong chi co so buoc '1'


def _count_tables(nodes):
    n = 0
    for x in nodes:
        if isinstance(x, Tag):
            n += (x.name in ("table", "dl")) + len(x.find_all(["table", "dl"]))
    return n


def _format_section(name, items, n_tables):
    if name == "製品概要" and any(k == "pair" for k, _ in items):
        lines = []
        for k, t in items:
            if k == "pair":
                if not any(t.startswith(lab + ":") for lab in SKIP_LABELS):
                    lines.append(t)
            elif t.startswith("※"):
                lines.append(t)
            elif n_tables > 1:              # nhieu bang (nhieu dung tich) -> giu ten tung bang
                lines.append(f"［{t}］")    # 1 bang -> bo dong ten san pham dau bang
    else:
        lines = [t for _, t in items]
    out = []
    for t in lines:
        for part in _NOTE_SPLIT.split(t):
            part = part.strip()
            if part and not _STEP_NO.match(part) and (not out or out[-1] != part):
                out.append(part)
    return "\n".join(out)


def extract_info(soup):
    """Trang san pham -> {"特長": "...", "使い方": "...", "製品概要": "..."} (muc khong tim thay -> khong co key)."""
    info = {}
    for name, titles in INFO_SECTIONS:
        for title in titles:
            cands = _heading_candidates(soup, {_key(title)})
            if not cands:
                continue
            head, level = next((c for c in cands if c[1]), cands[0])     # uu tien the h1-h6
            nodes = _section_nodes(head, level)
            text = _format_section(name, _lines(nodes), _count_tables(nodes))
            if text:
                info[name] = text
                break
    return info


def format_info(info):
    """Gop 3 muc thanh 1 khoi chu (dung de dan / luu cot noi_dung)."""
    return "\n\n".join(f"{name}:\n{info[name]}" for name, _ in INFO_SECTIONS if info.get(name))


def load_page(url, cache):
    """Tai + phan tich trang san pham 1 lan (luu cache theo URL) -> (trang, loi)."""
    if url not in cache:
        try:
            time.sleep(PAGE_DELAY)
            soup = BeautifulSoup(http_get(url), "html.parser")
        except Exception as e:
            return None, f"Lỗi tải trang: {e}"
        try:
            info, info_err = extract_info(soup), ""
        except Exception as e:
            info, info_err = {}, f"lỗi đọc nội dung: {e}"
        cache[url] = {"images": find_page_images(soup, url), "info": info, "info_error": info_err}
    return cache[url], ""


# ----------------------------------------------------------------- anh san pham
_SKIP_IN_SRC = ("n_common", "/common/", "icon", "ico_", "btn", "bnr", "banner", "logo", "star", "arrow",
                "pagetop", "spacer", "tab_", "ttl", "head", "foot", "navi", "menu", "sns", "line_", "blank")


def find_page_images(html, page_url):
    """Tra ve list URL anh san pham tren trang, theo thu tu xuat hien.
    Uu tien khung anh san pham cua trang gia dung: ul.listItemPh > li > img.
    Neu khong co (trang khac cau truc) -> quet anh trong #contents, bo anh giao dien/nut/banner."""
    soup = html if isinstance(html, BeautifulSoup) else BeautifulSoup(html, "html.parser")
    imgs = soup.select("ul.listItemPh img")
    if not imgs:
        scope = soup.select_one("#contents") or soup
        for im in scope.find_all("img"):
            src = (im.get("src") or im.get("data-src") or "").strip()
            low = src.lower()
            if not src or low.endswith(".gif") or any(k in low for k in _SKIP_IN_SRC):
                continue
            w, h = im.get("width", ""), im.get("height", "")
            if w.isdigit() and h.isdigit() and max(int(w), int(h)) < 60:
                continue
            a = im.find_parent("a")
            if a and a.get("href", "").startswith("http") and "rinrei.co.jp" not in a["href"]:
                continue    # nut sang cua hang ngoai (Rakuten, Amazon...)
            imgs.append(im)
    urls = []
    for im in imgs:
        src = (im.get("src") or im.get("data-src") or "").strip()
        if src:
            full = urljoin(page_url, src)
            if full not in urls:
                urls.append(full)
    return urls


def to_square(img, size=SIZE):
    """Anh lon hon size -> thu nho (giu ty le) cho vua khung.
    Anh nho hon hoac bang size -> GIU NGUYEN anh goc, bu nen trang xung quanh. Ket qua luon size x size."""
    if img.mode in ("RGBA", "LA", "P"):
        img = img.convert("RGBA")
        bg = Image.new("RGB", img.size, "white")
        bg.paste(img, mask=img.split()[-1])
        img = bg
    else:
        img = img.convert("RGB")
    if img.width > size or img.height > size:
        scale = min(size / img.width, size / img.height)
        img = img.resize((max(1, round(img.width * scale)), max(1, round(img.height * scale))), Image.LANCZOS)
    canvas = Image.new("RGB", (size, size), "white")
    canvas.paste(img, ((size - img.width) // 2, (size - img.height) // 2))
    return canvas


def save_product_image(p, page, err, code, jan, no, out_dir):
    """p = san pham khop (co link), page = ket qua load_page. Tra ve (trang_thai, ten_file, url_nguon)."""
    if page is None:
        return err, "", ""
    urls = page["images"]
    if not urls:
        return "Trang không có ảnh sản phẩm", "", ""

    idx = int(no) if no.isdigit() and int(no) >= 1 else 1
    if idx > len(urls):
        return f"Trang chỉ có {len(urls)} ảnh (cần ảnh số {idx})", "", ""
    src = urls[idx - 1]
    try:
        time.sleep(PAGE_DELAY)
        im = Image.open(io.BytesIO(http_get(src)))
        im.load()
    except Exception as e:
        return f"Lỗi tải ảnh: {e}", "", src

    base = jan or (p["jan"][0] if p["jan"] else "") or digits(code) or code
    name = f"{base}_{no}" if no else base
    fname = re.sub(r'[\\/:*?"<>|\s]', "_", name) + ".jpg"
    os.makedirs(out_dir, exist_ok=True)
    to_square(im).save(os.path.join(out_dir, fname), "JPEG", quality=95)
    action = "thu nhỏ" if max(im.width, im.height) > SIZE else "giữ nguyên + bù nền trắng"
    return f"Đã lưu (ảnh gốc {im.width}x{im.height} → {action}; trang có {len(urls)} ảnh)", fname, src


# ----------------------------------------------------------------- kiem tra 1 ma
def check_one(raw, products, jan="", no="", out_dir=None, cache=None, with_info=False):
    res = {c: "" for c in COLUMNS}
    res["ma_nhap"], res["JAN_nhap"], res["画像番号"] = raw, jan, no
    q, q_num, matches = find_matches(raw, products)
    cache = {} if cache is None else cache

    notes = []
    if matches:
        res["ket_qua"] = "CÓ"
        res["khop_theo"] = SEP.join(dict.fromkeys(k for _, k in matches))
        res["ten_san_pham"] = SEP.join(p["name"] for p, _ in matches)
        res["JAN"] = SEP.join("/".join(p["jan"]) or "－" for p, _ in matches)
        res["ma_san_pham"] = SEP.join("/".join(p["code"]) or "－" for p, _ in matches)
        res["danh_muc"] = SEP.join(dict.fromkeys(p["category"] for p, _ in matches))
        res["link"] = SEP.join(dict.fromkeys(p["url"] for p, _ in matches if p["url"]))
        if len(matches) > 1:
            notes.append(f"Khớp {len(matches)} sản phẩm"
                         + (" (ảnh/nội dung lấy từ sản phẩm đầu tiên có link)" if out_dir or with_info else ""))
        if any(p["discontinued"] for p, _ in matches):
            notes.append("NẰM TRONG MỤC NGỪNG SẢN XUẤT/NGỪNG BÁN (製造終了／終売)")
        if out_dir or with_info:
            p = next((p for p, _ in matches if p["url"]), None)
            page, err = load_page(p["url"], cache) if p else (None, "Không có link trang sản phẩm")
            if with_info:
                info = page["info"] if page else {}
                for name, _ in INFO_SECTIONS:
                    res[name] = info.get(name, "")
                res["noi_dung"] = format_info(info)
                missing = [n for n, _ in INFO_SECTIONS if not info.get(n)]
                if page is None:
                    notes.append(f"Nội dung: {err}")
                elif page["info_error"]:
                    notes.append(f"Nội dung: {page['info_error']}")
                elif len(missing) == len(INFO_SECTIONS):
                    notes.append("Nội dung: không tìm thấy 特長/使い方/製品概要 trên trang")
                elif missing:
                    notes.append("Nội dung: thiếu " + "、".join(missing))
            if out_dir:
                res["trang_thai_anh"], res["ten_anh"], res["anh_nguon"] = save_product_image(
                    p, page, err, q, jan, no, out_dir)
    else:
        res["ket_qua"] = "KHÔNG CÓ" if q else ""
        if q_num.isdigit() and len(q_num) >= 8:
            near = [(p, j) for p in products for j in p["jan"] if is_near(j, q_num)]
            if near:
                notes.append("Gần giống (lệch/đảo 1–2 chữ số, có thể trang web ghi sai): "
                             + "; ".join(f"{j} – {p['name']}" for p, j in near))
        if out_dir:
            res["trang_thai_anh"] = "Bỏ qua (không có sản phẩm)"
    res["ghi_chu"] = " | ".join(notes)
    return res


def check_many(lines, products, out_dir=None, progress=None, with_info=False, stop=lambda: False):
    """lines: cac dong nhap (MA[Tab]JAN[Tab]画像番号). out_dir: neu co -> tai anh vao thu muc do.
    with_info: True -> trich xuat 特長/使い方/製品概要. stop(): True -> dung, tra ve ket qua da xong."""
    out, cache = [], {}
    rows = [r for r in ((parse_row(l) if isinstance(l, str) else l) for l in lines) if r]
    for i, (code, jan, no) in enumerate(rows, 1):
        if stop():
            break
        if progress:
            progress(i, len(rows), code)
        out.append(check_one(code, products, jan, no, out_dir, cache, with_info))
    return out


def save_csv(results, path):
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNS)
        w.writeheader()
        w.writerows(results)


def to_clipboard_text(results):
    """Ket qua -> chu dang Tab de dan vao Excel. O co xuong dong (noi_dung...) duoc dat trong "..."
    de Excel giu nguyen trong 1 o."""
    def cell(v):
        v = str(v)
        return '"' + v.replace('"', '""') + '"' if ("\n" in v or "\t" in v or v.startswith('"')) else v
    return "\n".join(["\t".join(COLUMNS)] + ["\t".join(cell(r[c]) for c in COLUMNS) for r in results])



# ----------------------------------------------------------------- UI
import threading
import pandas as pd
import customtkinter as ctk
from tkinter import filedialog, messagebox, ttk
from tksheet import Sheet

MUTED = ("gray45", "gray60")
VIEW_COLS = ["ma_nhap", "ket_qua", "khop_theo", "ten_san_pham", "ten_anh", "trang_thai_anh", "noi_dung", "ghi_chu"]
VIEW_HEADERS = ["Mã nhập", "Kết quả", "Khớp theo", "Tên sản phẩm", "Tên ảnh", "Trạng thái ảnh",
                "Nội dung (chọn dòng để xem đủ)", "Ghi chú"]
VIEW_WIDTHS = [110, 80, 80, 200, 150, 210, 240, 220]
TABLE_COLORS = {
    "Light": dict(bg="#FFFFFF", fg="#111827", head_bg="#EEF1F5", grid="#E5E7EB", select="#DBEAFE",
                  yes="#DFF5E1", warn="#FFF3C4", no="#FBDCDC", scroll="#C7CDD6", scroll_hover="#9AA3AF"),
    "Dark": dict(bg="#1F2226", fg="#E5E7EB", head_bg="#2A2E33", grid="#33373D", select="#1E3A5F",
                 yes="#1E3A26", warn="#3A3320", no="#3A1F1F", scroll="#4B5563", scroll_hover="#6B7280"),
}


def row_tag(r):
    if r["ket_qua"] != "CÓ":
        return "no"
    if "NGỪNG" in r["ghi_chu"] or "Nội dung:" in r["ghi_chu"] or (r["trang_thai_anh"] and not r["ten_anh"]):
        return "warn"
    return "yes"


class RinreiCheckTab(ctk.CTkFrame):
    def __init__(self, master, **kwargs):
        super().__init__(master, fg_color="transparent", **kwargs)
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)
        self.results = []
        self.stop_flag = False
        self._syncing = False

        header = ctk.CTkFrame(self, fg_color="transparent")
        header.grid(row=0, column=0, sticky="ew", padx=24, pady=(18, 4))
        ctk.CTkLabel(header, text="Rinrei Check",
                     font=ctk.CTkFont(family="Segoe UI", size=22, weight="bold")).pack(anchor="w")
        ctk.CTkLabel(header, text="Kiểm tra mã trên rinrei.co.jp/product_all + tải ảnh 598×598 + trích xuất "
                                  "特長 / 使い方 / 製品概要.  Ba khung khớp nhau theo SỐ DÒNG; JAN và 画像番号 có thể "
                                  "bỏ trống (tên ảnh = JAN_画像番号.jpg, bỏ trống 画像番号 → JAN.jpg).",
                     font=ctk.CTkFont(family="Segoe UI", size=13), text_color=MUTED,
                     wraplength=1000, justify="left").pack(anchor="w", pady=(2, 0))

        self._build_input()
        self._build_results()

        self.apply_table_theme(ctk.get_appearance_mode())
        ctk.AppearanceModeTracker.add(lambda mode: self.apply_table_theme(mode.capitalize()), self)

    # ------------------------------------------------------------ layout
    def _build_input(self):
        card = ctk.CTkFrame(self, corner_radius=12)
        card.grid(row=1, column=0, sticky="ew", padx=24, pady=6)
        card.grid_columnconfigure(0, weight=1)

        inp = ctk.CTkFrame(card, fg_color="transparent")
        inp.grid(row=0, column=0, sticky="ew", padx=16, pady=(12, 6))
        self.inputs = []
        self.scroll = ctk.CTkScrollbar(inp, orientation="vertical", command=self._yview_all)
        for i, (title, weight) in enumerate((("Mã (JAN hoặc 製品コード)", 4), ("JAN (để đặt tên ảnh)", 3),
                                             ("画像番号", 1))):
            inp.grid_columnconfigure(i, weight=weight, uniform="inp")
            ctk.CTkLabel(inp, text=title, font=ctk.CTkFont(size=12, weight="bold")
                         ).grid(row=0, column=i, sticky="w", padx=(0, 6))
            box = ctk.CTkTextbox(inp, height=130, wrap="none", undo=True, activate_scrollbars=False,
                                 border_width=1, border_color="gray40", font=ctk.CTkFont(family="Consolas", size=12))
            box.grid(row=1, column=i, sticky="nsew", padx=(0, 6))
            box.configure(yscrollcommand=lambda f, l, src=box: self._on_scroll(src, f, l))
            for ev in ("<KeyRelease>", "<ButtonRelease-1>", "<<Paste>>", "<<Cut>>"):
                box.bind(ev, lambda e: self.after_idle(self._equalize), add="+")
            self.inputs.append(box)
        self.scroll.grid(row=1, column=3, sticky="ns")

        opt = ctk.CTkFrame(card, fg_color="transparent")
        opt.grid(row=1, column=0, sticky="ew", padx=16, pady=4)
        opt.grid_columnconfigure(2, weight=1)
        self.var_info = ctk.BooleanVar(value=True)
        ctk.CTkCheckBox(opt, text="Trích xuất nội dung (特長 / 使い方 / 製品概要)", variable=self.var_info
                        ).grid(row=0, column=0, padx=(0, 16), sticky="w")
        self.var_img = ctk.BooleanVar(value=True)
        ctk.CTkCheckBox(opt, text="Tải ảnh về thư mục:", variable=self.var_img).grid(row=0, column=1, sticky="w")
        self.entry_dir = ctk.CTkEntry(opt, height=34, corner_radius=8)
        self.entry_dir.insert(0, os.path.join(os.path.expanduser("~"), "rinrei_output"))
        self.entry_dir.grid(row=0, column=2, padx=8, sticky="ew")
        ctk.CTkButton(opt, text="Duyệt...", width=90, height=34, corner_radius=8,
                      command=self.browse_dir).grid(row=0, column=3)

        bar = ctk.CTkFrame(card, fg_color="transparent")
        bar.grid(row=2, column=0, sticky="ew", padx=16, pady=(6, 12))
        bar.grid_columnconfigure(6, weight=1)
        bold = ctk.CTkFont(family="Segoe UI", size=13, weight="bold")
        self.btn_start = ctk.CTkButton(bar, text="▶ Kiểm tra", width=130, height=38, corner_radius=8, font=bold,
                                       fg_color="#2b8a3e", hover_color="#1b5e20", command=self.start)
        self.btn_start.grid(row=0, column=0, padx=(0, 8))
        self.btn_stop = ctk.CTkButton(bar, text="■ Dừng", width=90, height=38, corner_radius=8, font=bold,
                                      fg_color="gray45", hover_color="gray35", state="disabled",
                                      command=lambda: setattr(self, "stop_flag", True))
        self.btn_stop.grid(row=0, column=1, padx=(0, 8))
        for col, (text, cmd) in enumerate((("Xuất Excel", self.export), ("Copy kết quả", self.copy_results),
                                           ("Mở thư mục ảnh", self.open_dir), ("Xóa", self.clear_all)), start=2):
            ctk.CTkButton(bar, text=text, width=110, height=38, corner_radius=8, command=cmd
                          ).grid(row=0, column=col, padx=(0, 8))
        self.lbl_status = ctk.CTkLabel(bar, text="Sẵn sàng.", text_color=MUTED, anchor="e")
        self.lbl_status.grid(row=0, column=6, sticky="ew")

    def _build_results(self):
        bottom = ctk.CTkFrame(self, fg_color="transparent")
        bottom.grid(row=2, column=0, sticky="nsew", padx=24, pady=(6, 10))
        bottom.grid_columnconfigure(0, weight=3)
        bottom.grid_columnconfigure(1, weight=2)
        bottom.grid_rowconfigure(0, weight=1)

        table_card = ctk.CTkFrame(bottom, corner_radius=12)
        table_card.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        table_card.grid_columnconfigure(0, weight=1)
        table_card.grid_rowconfigure(0, weight=1)
        ttk.Style(self).theme_use("clam")   # lets tksheet colour its scrollbars (same as the SC tab)
        self.sheet = Sheet(table_card, headers=VIEW_HEADERS, data=[], show_row_index=False, show_top_left=False,
                           font=("Segoe UI", 10, "normal"), header_font=("Meiryo UI", 10, "bold"),
                           default_row_height=26, default_header_height=30)
        self.sheet.enable_bindings("single_select", "drag_select", "ctrl_select", "row_select",
                                   "column_width_resize", "double_click_column_resize", "arrowkeys", "copy",
                                   "select_all")
        self.sheet.set_column_widths(VIEW_WIDTHS)
        self.sheet.grid(row=0, column=0, padx=12, pady=12, sticky="nsew")
        self.sheet.bind("<<SheetSelect>>", self.on_select, add="+")

        detail_card = ctk.CTkFrame(bottom, corner_radius=12)
        detail_card.grid(row=0, column=1, sticky="nsew", padx=(8, 0))
        detail_card.grid_columnconfigure(0, weight=1)
        detail_card.grid_rowconfigure(1, weight=1)
        ctk.CTkLabel(detail_card, text="Nội dung của dòng đang chọn:", font=ctk.CTkFont(weight="bold")
                     ).grid(row=0, column=0, padx=15, pady=(10, 5), sticky="w")
        ctk.CTkButton(detail_card, text="Copy", width=70, height=28, corner_radius=6,
                      command=self.copy_detail).grid(row=0, column=1, padx=15, pady=(10, 5), sticky="e")
        self.txt_detail = ctk.CTkTextbox(detail_card, wrap="word", corner_radius=8, border_width=1,
                                         border_color="gray30", font=ctk.CTkFont(family="Meiryo UI", size=12))
        self.txt_detail.grid(row=1, column=0, columnspan=2, padx=15, pady=(0, 15), sticky="nsew")

    def apply_table_theme(self, mode):
        self.colors = c = TABLE_COLORS["Dark" if mode == "Dark" else "Light"]
        self.sheet.change_theme("dark" if mode == "Dark" else "light blue", redraw=False)
        self.sheet.set_options(
            table_bg=c["bg"], table_fg=c["fg"], table_grid_fg=c["grid"], frame_bg=c["bg"],
            header_bg=c["head_bg"], header_fg=c["fg"], header_grid_fg=c["grid"], header_border_fg=c["grid"],
            table_selected_cells_bg=c["select"], table_selected_rows_bg=c["select"],
            table_selected_cells_fg=c["fg"], table_selected_rows_fg=c["fg"],
            header_selected_cells_bg=c["head_bg"], header_selected_cells_fg=c["fg"], redraw=False)
        scroll = {}
        for side in ("vertical", "horizontal"):
            scroll.update({f"{side}_scroll_troughcolor": c["bg"], f"{side}_scroll_bordercolor": c["bg"],
                           f"{side}_scroll_background": c["scroll"], f"{side}_scroll_not_active_bg": c["scroll"],
                           f"{side}_scroll_active_bg": c["scroll_hover"], f"{side}_scroll_pressed_bg": c["scroll_hover"],
                           f"{side}_scroll_lightcolor": c["scroll"], f"{side}_scroll_darkcolor": c["scroll"]})
        self.sheet.set_options(**scroll, redraw=False)
        self.apply_highlights()

    def apply_highlights(self):
        c = self.colors
        self.sheet.dehighlight_all(redraw=False)
        for tag in ("yes", "warn", "no"):
            rows = [i for i, r in enumerate(self.results) if row_tag(r) == tag]
            if rows:
                self.sheet.highlight_rows(rows, bg=c[tag], fg=c["fg"], redraw=False)
        self.sheet.redraw()

    # ------------------------------------------------------------ 3 input boxes scroll together
    def _n_lines(self, box):
        return int(box.index("end-1c").split(".")[0])

    def _equalize(self):
        """Keep the 3 boxes at the SAME line count so synced scrolling never drifts."""
        most = max(self._n_lines(b) for b in self.inputs)
        for b in self.inputs:
            missing = most - self._n_lines(b)
            if missing > 0:
                b.insert("end", "\n" * missing)

    def _on_scroll(self, src, first, last):
        self.scroll.set(first, last)
        if self._syncing:
            return
        self._syncing = True
        try:
            for b in self.inputs:
                if b is not src:
                    b.yview_moveto(first)
        finally:
            self._syncing = False

    def _yview_all(self, *args):
        for b in self.inputs:
            b.yview(*args)

    # ------------------------------------------------------------ helpers
    def ui(self, fn, *args):
        self.after(0, lambda: fn(*args))

    def set_status(self, text):
        self.lbl_status.configure(text=text)

    def set_detail(self, text):
        self.txt_detail.delete("1.0", "end")
        self.txt_detail.insert("1.0", text)

    def browse_dir(self):
        folder = filedialog.askdirectory()
        if folder:
            self.entry_dir.delete(0, "end")
            self.entry_dir.insert(0, folder)

    def open_dir(self):
        folder = self.entry_dir.get().strip()
        if os.path.isdir(folder):
            os.startfile(folder)
        else:
            messagebox.showinfo("Thông báo", "Thư mục ảnh chưa tồn tại (chưa tải ảnh nào).")

    def on_select(self, _event=None):
        sel = self.sheet.get_currently_selected()
        if not sel or sel.row is None or not (0 <= sel.row < len(self.results)):
            return
        r = self.results[sel.row]
        self.set_detail(r["noi_dung"] or "(Không có nội dung – xem cột Ghi chú)\n\n" + r["ghi_chu"])

    def copy_detail(self):
        text = self.txt_detail.get("1.0", "end").strip()
        if text:
            self.clipboard_clear()
            self.clipboard_append(text)

    def copy_results(self):
        if not self.results:
            return
        self.clipboard_clear()
        self.clipboard_append(to_clipboard_text(self.results))
        self.set_status("Đã copy kết quả – dán thẳng vào Excel (nội dung nhiều dòng nằm gọn trong 1 ô).")

    def export(self):
        if not self.results:
            return
        path = filedialog.asksaveasfilename(defaultextension=".xlsx", initialfile="ket_qua_rinrei.xlsx",
                                            filetypes=[("Excel", "*.xlsx"), ("CSV", "*.csv")])
        if not path:
            return
        try:
            if path.lower().endswith(".csv"):
                save_csv(self.results, path)
            else:
                pd.DataFrame(self.results, columns=COLUMNS).to_excel(path, index=False)
        except PermissionError:
            messagebox.showerror("Lỗi", "Không ghi được file. Hãy đóng file này nếu đang mở trong Excel.")
            return
        self.set_status(f"Đã lưu: {path}")

    def clear_all(self):
        for b in self.inputs:
            b.delete("1.0", "end")
        self.results = []
        self.sheet.set_sheet_data([], redraw=False)
        self.apply_highlights()
        self.set_detail("")
        self.set_status("Sẵn sàng.")

    # ------------------------------------------------------------ run
    def start(self):
        rows, warns = build_rows(*(b.get("1.0", "end") for b in self.inputs))
        if warns:
            messagebox.showwarning("Kiểm tra lại dữ liệu nhập", "\n".join(warns[:15]))
            return
        if not rows:
            messagebox.showwarning("Cảnh báo", "Vui lòng nhập ít nhất 1 mã!")
            return
        img_dir = self.entry_dir.get().strip() if self.var_img.get() else None
        if self.var_img.get() and not img_dir:
            messagebox.showwarning("Cảnh báo", "Vui lòng chọn thư mục lưu ảnh!")
            return
        with_info = self.var_info.get()
        self.stop_flag = False
        self.btn_start.configure(state="disabled", text="Đang chạy...")
        self.btn_stop.configure(state="normal")
        self.set_status("Đang tải trang danh sách Rinrei…")

        def progress(i, n, code):
            self.ui(self.set_status, f"Đang xử lý {i}/{n}: {code}")

        def work():
            try:
                products = fetch_products()
                results = check_many(rows, products, img_dir, progress, with_info, stop=lambda: self.stop_flag)
                self.ui(self.show, results, with_info, bool(img_dir))
            except Exception as e:
                err = f"{type(e).__name__}: {e}"
                self.ui(self.set_status, "Lỗi.")
                self.ui(messagebox.showerror, "Lỗi", err)
            finally:
                self.after(0, lambda: (self.btn_start.configure(state="normal", text="▶ Kiểm tra"),
                                       self.btn_stop.configure(state="disabled")))

        threading.Thread(target=work, daemon=True).start()

    def show(self, results, with_info, with_img):
        self.results = results
        data = [[r[c].replace("\n", " ") if c == "noi_dung" else r[c] for c in VIEW_COLS] for r in results]
        self.sheet.set_sheet_data(data, reset_col_positions=False, redraw=False)
        self.apply_highlights()
        self.set_detail("")
        n_yes = sum(r["ket_qua"] == "CÓ" for r in results)
        msg = f"Đã kiểm tra {len(results)} mã: {n_yes} CÓ, {len(results) - n_yes} KHÔNG CÓ."
        if with_img:
            msg += f"  Đã lưu {sum(bool(r['ten_anh']) for r in results)} ảnh."
        if with_info:
            msg += f"  Lấy được nội dung {sum(bool(r['noi_dung']) for r in results)} mã."
        if self.stop_flag:
            msg = "ĐÃ DỪNG. " + msg
        self.set_status(msg)
