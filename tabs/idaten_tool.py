import calendar
import io
import json
import os
import queue
import re
import sys
import threading
import time
import traceback
import unicodedata
from datetime import date, datetime
from tkinter import filedialog, messagebox
from urllib.parse import parse_qs, quote, urlparse

import customtkinter as ctk
import pandas as pd
import requests
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from PIL import Image, ImageCms
from requests.adapters import HTTPAdapter
from selenium import webdriver
from selenium.common.exceptions import TimeoutException
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.by import By
from selenium.webdriver.edge.options import Options as EdgeOptions
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait
from urllib3.util.retry import Retry

from layout.widgets import (ERROR_TEXT, MUTED, OK_TEXT, SMALL, TILE, WARN_TEXT, PageSwitch, PrimaryButton, TileRow,
                            action_buttons, caption, code_input, ghost_button, page_header, progress_log, result_panel,
                            side_panel)

# ----------------------------------------------------------------------
# Cấu hình
# ----------------------------------------------------------------------
STABLE_INTERVAL = 0.2        # giây giữa 2 lần đọc để xác nhận trang render đã ổn định
EXTRA_WAIT = 3               # chờ thêm tối đa N giây cho giá / ảnh render trễ
MAX_CONSECUTIVE_ERRORS = 15  # quá số lỗi liên tiếp này thì dừng
AUTOSAVE_EVERY = 200         # lưu file tạm sau mỗi N sản phẩm
IDENTITY_RETRIES = 2         # số lần đọc lại khi chưa đọc được trang
REQUEST_DELAY = 0.1          # nghỉ giữa các sản phẩm (giây)
CACHE_CLEAR_EVERY = 200      # xoá cache trình duyệt (giữ đăng nhập) sau mỗi N sản phẩm
IMAGE_DOWNLOAD_ATTEMPTS = 4  # số lần thử tải 1 ảnh khi lỗi mạng/máy chủ
IMAGE_RETRY_BACKOFF = 1.5    # chờ 1.5s, 3s, 6s... giữa các lần thử
IMAGE_DELAY = 0.1            # nghỉ sau mỗi ảnh
IMAGE_MAX_BYTES = 25 * 1024 * 1024
IMAGE_SIZE = 598

PAGE_TIMEOUT = 10            # giây chờ 1 trang (fetch hoặc render)
RESTOCK_PROBE_EVERY = 20     # đang render trang: cứ N mã thử fetch lại 1 lần, đọc được bảng thì quay về fetch
RESTOCK_NO_TABLE_GRACE = 2.5 # có tên SP nhưng chưa có bảng: chờ thêm rồi mới kết luận "không có bảng"
RESTOCK_EMPTY_PAGE = 5       # trang không có tên lẫn bảng sau N giây → mã không tồn tại
STOCK_FOLDER = "IDATEN_STOCK"

# Tài nguyên không cần khi render trang (chặn bằng CDP → trang tải nhanh hơn; URL ảnh vẫn đọc được từ thẻ <img>)
BLOCKED_RESOURCES = ["*.jpg", "*.jpeg", "*.png", "*.gif", "*.webp", "*.bmp", "*.svg", "*.ico",
                     "*.woff", "*.woff2", "*.ttf", "*.otf", "*.eot", "*.mp4", "*.webm"]

LOGIN_URL = "https://www.idaten.ne.jp/portal/EOCCAK001_login.html?UnifyId=1"
LOGIN_URL_RE = re.compile(r"/EOCCAK001_login\.html|/login(?:[/?#]|$)", re.I)
# Sau một thời gian IDATEN chuyển sang trang này; bấm nút để tiếp tục phiên rồi chạy tiếp
FORCE_LOGIN_RE = re.compile(r"EOCCCC704_forcelogin", re.I)
FORCE_LOGIN_PATH = "/portal/pub/comm/EOCCCC704_forcelogin.html/?forcelogin=1"   # link của nút tiếp tục phiên
FORCE_LOGIN_BUTTON = "#main > div > div.resultSec01 > p.btn > a:nth-child(2)"
FORCE_LOGIN_TRIES = 2        # mở link liên tiếp mà vẫn không đọc được trang nào → phải đăng nhập lại
CODE_RE = re.compile(r"^[A-Za-z0-9._/\\-]{1,100}$")
JAN_RE = re.compile(r"^(?:\d{8}|\d{12,14})$")
ILLEGAL_EXCEL_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")
RESTOCK_HEADING = "エリア別次回入荷予定"
RESTOCK_SOON_LABEL = "入荷予定(1ヶ月以内)"

LOGIN_STATES = {
    "out": ("Chưa đăng nhập", MUTED),
    "busy": ("Đang đăng nhập...", WARN_TEXT),
    "otp": ("Chờ mã OTP", WARN_TEXT),
    "in": ("Đã đăng nhập", OK_TEXT),
}
IMAGE_NAMING = {"JAN": "jan", "発注番号": "shohin_code"}     # nhãn trên giao diện → cách đặt tên ảnh
# (khoá, tiêu đề, màu, quy tắc) của các ô số liệu "Kiểm tra hết hàng"
STOCK_TILES = [("out", "欠品", WARN_TEXT, "Không phải ngày, hoặc cách hơn 1 tháng"),
               ("soon", "1ヶ月以内", OK_TEXT, "Trong 1 tháng, hoặc không có bảng"),
               ("err", "Lỗi", ERROR_TEXT, "Không đọc được trang, mã không tồn tại")]

IGNORE_KEYWORDS = [
    "注意事項", "グリーン購入法", "VCCI",
    "PCリサイクル", "エコリーフ", "GPN(グリーン購入ネットワーク)",
    "国際エネルギースター", "PCグリーンラベル", "その他環境及び安全規格",
    "CO2排出量", "電波法備考", "電気通信事業法備考",
    "電気用品安全法(本体)", "RoHS", "J-Moss",
    "アスベスト", "環境", "電気用品安全法(付属品等)",
    "電気用品安全法(備考)", "法規関連確認日", "電波法",
    "電気通信事業法", "電気用品安全法", "法規", "エコマーク",
]
IGNORE_NORM = [unicodedata.normalize("NFKC", k) for k in IGNORE_KEYWORDS]

APP_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

_PF = [os.environ.get(k, "") for k in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA")]
CHROME_PATHS = [os.path.join(b, "Google", "Chrome", "Application", "chrome.exe") for b in _PF if b]
EDGE_PATHS = [os.path.join(b, "Microsoft", "Edge", "Application", "msedge.exe") for b in _PF if b]
BLOCKED_BROWSERS = set()     # trình duyệt đã không mở được trong lần chạy app này → lần sau bỏ qua


def installed_browser(paths):
    return next((p for p in paths if os.path.isfile(p)), None)


class SessionExpiredError(Exception):
    """Phiên đăng nhập hết hạn (bị chuyển về trang login)."""


# ----------------------------------------------------------------------
# JavaScript chạy trong trình duyệt. Cùng 1 bộ hàm đọc được cả trang đang hiển thị (document)
# lẫn HTML lấy về bằng fetch() rồi phân tích bằng DOMParser (không render → nhanh).
# ----------------------------------------------------------------------
JS_LIB = r"""
function clean(s) { return String(s || '').replace(/\u00a0/g, ' ').replace(/[\t ]+/g, ' ').trim(); }
function norm(s) { return String(s || '').normalize('NFKC'); }
function flat(s) { return norm(s).replace(/\s+/g, ' ').trim(); }
// Giống innerText, dùng được cả cho tài liệu từ DOMParser (không được render nên không có innerText thật)
function textOf(el) {
    if (!el) return '';
    if (el.ownerDocument === document) return String(el.innerText || el.textContent || '');
    const c = el.cloneNode(true);
    c.querySelectorAll('script,style,noscript').forEach(n => n.remove());
    c.querySelectorAll('br').forEach(n => n.replaceWith('\n'));
    c.querySelectorAll('p,div,li,tr,dt,dd,h1,h2,h3,h4,h5,h6').forEach(n => n.append('\n'));
    return String(c.textContent || '').split('\n').map(s => s.replace(/[\s\u00a0]+/g, ' ').trim())
        .filter(Boolean).join('\n');
}
// Chỉ dựa vào form đăng nhập trên trang, không dựa vào URL: sau khi time out IDATEN hiển thị
// trang ĐÃ đăng nhập ở ".../EOCCAK001_login.html/?UnifyId=1&UIUserId=…".
function isLoginDoc(doc, name) {
    return !!doc.querySelector('input[type="password"], input[name="userName"], #otp-code, #signin-button');
}
function isNoImage(v) {
    try { const u = new URL(v); return /(?:^|\/)noimage(?:\.[a-z0-9]+)?(?:$|[?#])/i.test(u.pathname + u.search); }
    catch (e) { return /noimage/i.test(String(v || '')); }
}
function allowedImage(abs) {
    const u = new URL(abs);
    return u.protocol === 'https:' && (u.hostname === 'idaten.ne.jp' || u.hostname.endsWith('.idaten.ne.jp'));
}
function snapProduct(doc, pageUrl, codeArg, janArg) {
    const strip = s => norm(s).toUpperCase().replace(/[\s\u002D\u2010-\u2015\u2212]/g, '');
    const name = clean(textOf(doc.querySelector('.titSec01 p.tit02')));
    const maker = clean(textOf(doc.querySelector('.titSec01 p.tit01')));

    let best = null, first = null, count = 0;
    doc.querySelectorAll('[class*="explanationSec01"] tr').forEach(tr => {
        const th = tr.querySelector('th'), td = tr.querySelector('td');
        if (!th || !td) return;
        const label = norm(th.textContent).replace(/\s+/g, '');
        if (label.indexOf('仕切価格') === -1) return;
        count++;
        const cell = td.querySelector('div');
        let t = cell ? flat(cell.textContent) : '';
        if (!/\d/.test(t)) t = flat(td.textContent);
        const item = {label: label, text: t};
        if (!first) first = item;
        if (!best && label.indexOf('税抜') !== -1) best = item;
    });
    const pick = best || first;

    let spec = null;
    const h3 = Array.from(doc.querySelectorAll('h3')).find(h => String(h.textContent || '').indexOf('スペック情報') !== -1);
    if (h3) {
        let sib = h3.nextElementSibling;
        while (sib && !(sib.tagName === 'DIV' && String(sib.className || '').indexOf('divTableSpec01') !== -1)) {
            sib = sib.nextElementSibling;
        }
        if (sib) {
            spec = Array.from(sib.querySelectorAll('tr')).map(tr => {
                const th = tr.querySelector('th'), td = tr.querySelector('td');
                return [th ? textOf(th).trim() : '', td ? textOf(td).trim() : ''];
            });
        }
    }

    const urls = [];
    doc.querySelectorAll('#jcarouselH li img.itemImgMaxWH111, img.itemImgMaxWH111').forEach(img => {
        const attrs = [img.getAttribute('data-original'), img.getAttribute('data-src'), img.getAttribute('data-lazy-src'),
                       img.getAttribute('src'), img.currentSrc, img.src].filter(Boolean);
        const picked = attrs.find(s => !isNoImage(s)) || attrs[0];
        if (!picked) return;
        let abs;
        try { abs = new URL(picked, pageUrl).href; if (isNoImage(abs) || !allowedImage(abs)) return; } catch (e) { return; }
        urls.push(abs);
    });

    const hidden = Array.from(doc.querySelectorAll('input, textarea, [value], [data-shohin-code], [data-jan]'))
        .map(el => [el.value, el.getAttribute('value'), el.getAttribute('data-shohin-code'), el.getAttribute('data-jan')]
            .filter(Boolean).join(' ')).join(' ');
    const identity = strip(textOf(doc.body) + ' ' + hidden);
    const code = strip(codeArg || '');
    const jan = String(janArg || '').replace(/\D/g, '');
    return {
        url: pageUrl,
        login: isLoginDoc(doc, name),
        name: name,
        maker: maker,
        price_text: pick ? pick.text : '',
        price_label: pick ? pick.label : '',
        price_rows: count,
        price_exact: !!best,
        spec: spec,
        image_urls: Array.from(new Set(urls)),
        code_in_page: code.length >= 6 && identity.indexOf(code) !== -1,
        jan_in_page: jan.length >= 8 && identity.indexOf(jan) !== -1
    };
}
function snapRestock(doc, pageUrl, heading) {
    const nh = s => norm(s).replace(/[\s\u3000]+/g, '');
    const key = nh(heading);
    const isH = h => nh(h.textContent).startsWith(key);
    const head = Array.from(doc.querySelectorAll('h4.h4Spec01')).find(isH) ||
                 Array.from(doc.querySelectorAll('h1,h2,h3,h4,h5,h6')).find(isH);
    let table = null;
    if (head) {
        let el = head.nextElementSibling;
        for (let i = 0; el && i < 3; i++, el = el.nextElementSibling) {
            if (/^H[1-6]$/.test(el.tagName)) break;
            const t = el.tagName === 'TABLE' ? el : el.querySelector('table');
            if (t) { table = t; break; }
        }
    }
    const one = el => clean(textOf(el).replace(/\s+/g, ' '));
    const rows = !table ? [] : Array.from(table.querySelectorAll('tbody > tr'))
        .filter(tr => tr.closest('table') === table)
        .map(tr => Array.from(tr.children).filter(c => /^(?:TD|TH)$/.test(c.tagName)))
        .filter(cells => cells.some(c => c.tagName === 'TD'))
        .map(cells => {
            const td3 = cells[2];
            const divs = td3 ? Array.from(td3.querySelectorAll('div')).filter(d => !d.querySelector('div')) : [];
            const values = (divs.length ? divs : (td3 ? [td3] : [])).map(one).filter(Boolean);
            return {no: one(cells[0]), area: one(cells[1]), values: values};
        });
    const name = clean(textOf(doc.querySelector('.titSec01 p.tit02')));
    return {name: name, url: pageUrl, login: isLoginDoc(doc, name), tableFound: !!table, rows: rows};
}
"""

# Đọc trang đang hiển thị (sau driver.get)
JS_PRODUCT = JS_LIB + "\nreturn snapProduct(document, location.href, arguments[0], arguments[1]);"
JS_RESTOCK = JS_LIB + "\nreturn snapRestock(document, location.href, arguments[0]);"

# Trình duyệt tự fetch HTML (dùng cookie đăng nhập của chính nó), phân tích bằng DOMParser, trả về kết quả.
# Không render, không tải ảnh/CSS/JS của trang → nhanh hơn driver.get nhiều lần.
JS_FETCH = JS_LIB + r"""
const url = arguments[0], code = arguments[1], jan = arguments[2], what = arguments[3], heading = arguments[4];
const timeoutMs = arguments[5];
const done = arguments[arguments.length - 1];
async function decodeHtml(r) {
    const buf = await r.arrayBuffer();
    let cs = ((r.headers.get('content-type') || '').match(/charset=["']?([\w-]+)/i) || [])[1];
    if (!cs) {
        const head = new TextDecoder('windows-1252').decode(new Uint8Array(buf.slice(0, 4096)));
        cs = (head.match(/<meta[^>]+charset=["']?([\w-]+)/i) || [])[1];
    }
    const dec = (c, fatal) => { try { return new TextDecoder(c, {fatal: fatal}).decode(buf); } catch (e) { return null; } };
    return (cs && dec(cs.toLowerCase(), false)) || dec('utf-8', true) || dec('shift_jis', false) || '';
}
const ctrl = new AbortController();
const timer = setTimeout(() => ctrl.abort(), timeoutMs);
(async () => {
    try {
        const r = await fetch(url, {credentials: 'include', cache: 'no-store', redirect: 'follow', signal: ctrl.signal,
                                    headers: {Accept: 'text/html,application/xhtml+xml'}});
        const finalUrl = r.url || url;
        if (/EOCCCC704_forcelogin/i.test(finalUrl)) return done({status: 'force_login', url: finalUrl});
        if (!r.ok) return done({status: 'fetch_error', message: 'IDATEN trả về HTTP ' + r.status, url: finalUrl});
        const doc = new DOMParser().parseFromString(await decodeHtml(r), 'text/html');
        const loginPath = /\/EOCCAK001_login\.html|\/login(?:[\/?#]|$)/i.test(new URL(finalUrl).pathname + '/');
        if (loginPath && isLoginDoc(doc)) return done({status: 'login_required', url: finalUrl});
        // Bị đưa về trang portal (đã đăng nhập) thay vì trang sản phẩm: cần mở lại link tiếp tục phiên
        if (loginPath) return done({status: 'force_login', url: finalUrl});
        const data = what === 'restock' ? snapRestock(doc, finalUrl, heading) : snapProduct(doc, finalUrl, code, jan);
        done({status: 'ok', url: finalUrl, data: data});
    } catch (e) {
        done({status: e && e.name === 'AbortError' ? 'timeout' : 'fetch_error',
              message: String((e && e.message) || e), url: url});
    } finally {
        clearTimeout(timer);
    }
})();
"""


# ----------------------------------------------------------------------
# Hàm thuần (không phụ thuộc giao diện)
# ----------------------------------------------------------------------
def find_resource(*relative_paths):
    """Tìm file đi kèm: cạnh mã nguồn, trong gói .exe, hoặc cạnh file .exe."""
    bases = []
    if getattr(sys, "frozen", False):
        bases += [getattr(sys, "_MEIPASS", ""), os.path.dirname(sys.executable)]
    bases.append(APP_ROOT)
    for rel in relative_paths:
        for base in bases:
            path = os.path.join(base, rel) if base else ""
            if path and os.path.exists(path):
                return path
    return None


def clean_text(value):
    return re.sub(r"\s+", " ", str(value or "").replace("\u00a0", " ")).strip()


def clean_excel_text(text):
    if text is None:
        return None
    return ILLEGAL_EXCEL_CHARS.sub("", str(text))


def header_kind(value):
    n = re.sub(r"[\s\u3000]", "", unicodedata.normalize("NFKC", str(value or ""))).lower()
    if "janコード" in n or n == "jan":
        return "jan"
    if "発注番号" in n:
        return "code"
    return ""


def parse_crawl_list(text):
    """
    Mỗi dòng: 発注番号, hoặc 2 cột JAN<Tab>発注番号 dán từ Excel/Sheets.
    Có dòng tiêu đề (jan / JANコード / 発注番号) thì lấy cột theo tiêu đề.
    """
    rows = [[re.sub(r"[\s\u3000]+", "", unicodedata.normalize("NFKC", c)) for c in line.split("\t")]
            for line in str(text or "").splitlines()]
    jan_i = code_i = None
    start = 0
    for idx, cells in enumerate(rows):
        if any(cells):
            kinds = [header_kind(c) for c in cells]
            if any(kinds):
                start = idx + 1
                code_i = kinds.index("code") if "code" in kinds else None
                jan_i = kinds.index("jan") if "jan" in kinds else None
            break
    items = []
    for line_no, cells in enumerate(rows[start:], start=start + 1):
        if not any(cells):
            continue
        if code_i is not None:
            code = cells[code_i] if code_i < len(cells) else ""
            jan = cells[jan_i] if jan_i is not None and jan_i < len(cells) else ""
        else:
            values = [c for c in cells if c]
            if len(values) == 1:
                jan, code = "", values[0]
            else:
                a, b = values[0], values[1]
                jan, code = (b, a) if JAN_RE.match(b) and not JAN_RE.match(a) else (a, b)
        items.append({"line": line_no, "jan": jan, "code": code})
    return items


def sanitize_filename(value):
    text = unicodedata.normalize("NFKC", str(value or ""))
    text = re.sub(r'[\\/:*?"<>|\x00-\x1f]', "_", text)
    return re.sub(r"\s+", "_", text)[:150]


def parse_price(price_text):
    text = price_text or ""
    m = re.search(r"[¥￥]\s*(\d[\d,]*)", text) or re.search(r"(\d[\d,]*)", text)
    return int(m.group(1).replace(",", "")) if m else None


def snap_complete(d, want, spec_table=True):
    """Ảnh chụp trang đã có đủ phần cần lấy chưa (tên + giá/spec nếu lấy thông số + URL ảnh nếu lấy ảnh)."""
    if not d or not d.get("name"):
        return False
    if want["spec"]:
        if not re.search(r"\d", d.get("price_text") or ""):
            return False
        if spec_table and d.get("spec") is None:
            return False
    return not want["images"] or bool(d.get("image_urls"))


def add_months_clamped(d, months):
    """Cùng ngày n tháng sau/trước; 31/1 + 1 tháng → 28/29/2."""
    total = d.year * 12 + (d.month - 1) + months
    y, m = divmod(total, 12)
    m += 1
    return date(y, m, min(d.day, calendar.monthrange(y, m)[1]))


def parse_restock_date(text, today):
    """'2027年1月04日', '2027/01/04', '2027年1月上旬', '1月4日' → (date, ước tính); còn lại → None."""
    s = re.sub(r"\s+", "", unicodedata.normalize("NFKC", str(text or "")))
    approx = ""
    m = re.search(r"(\d{4})[年/.\-](\d{1,2})[月/.\-](\d{1,2})", s)
    try:
        if m:
            y, mo, d = (int(g) for g in m.groups())
        else:
            m = re.search(r"(\d{4})[年/.\-](\d{1,2})月?(上旬|中旬|下旬|末)", s)
            if m:
                y, mo, approx = int(m.group(1)), int(m.group(2)), m.group(3)
                if approx == "末":
                    d = calendar.monthrange(y, mo)[1]
                else:
                    d = {"上旬": 5, "中旬": 15, "下旬": 25}[approx]
            else:
                m = re.search(r"(\d{1,2})月(\d{1,2})日", s)
                if not m:
                    return None
                mo, d = int(m.group(1)), int(m.group(2))
                y = today.year
                try:
                    candidate = date(y, mo, d)
                except ValueError:
                    candidate = None
                # Không có năm trên trang: ngày đã qua quá xa nghĩa là năm sau
                if candidate is None or candidate < add_months_clamped(today, -6):
                    y += 1
        return date(y, mo, d), approx
    except (ValueError, calendar.IllegalMonthError):
        return None


def classify_restock(values, today):
    """
    So với ngày thực tế hôm nay:
      - 次回入荷予定 không phải ngày tháng   → 欠品
      - chênh lệch HƠN 1 tháng              → 欠品
      - trong vòng 1 tháng                   → 入荷予定(1ヶ月以内), file riêng
    Nhiều ngày trong 1 ô: lấy ngày sớm nhất.
    """
    parsed = sorted((p for p in (parse_restock_date(v, today) for v in values or []) if p), key=lambda p: p[0])
    if not parsed:
        return {"verdict": "欠品", "kind": "not_date", "reason": "Không phải ngày tháng", "date": "", "diff_days": None}
    when, approx = parsed[0]
    diff = (when - today).days
    within = add_months_clamped(today, -1) <= when <= add_months_clamped(today, 1)
    day_text = f"còn {diff} ngày" if diff >= 0 else f"đã qua {-diff} ngày"
    approx_text = f"; ngày ước tính từ「{approx}」" if approx else ""
    if within:
        return {"verdict": RESTOCK_SOON_LABEL, "kind": "within_month",
                "reason": f"Trong vòng 1 tháng ({day_text}){approx_text}",
                "date": when.strftime("%Y/%m/%d"), "diff_days": diff}
    return {"verdict": "欠品", "kind": "over_month",
            "reason": f"Chênh lệch hơn 1 tháng ({day_text}){approx_text}",
            "date": when.strftime("%Y/%m/%d"), "diff_days": diff}


def build_stock_result(product, today):
    """
    1 kết luận / sản phẩm: khu vực có ngày gần hôm nay nhất quyết định.
    Trang không có bảng エリア別次回入荷予定 → gộp chung nhóm "trong vòng 1 tháng" (không phải 欠品).
    """
    rows = [{"no": r.get("no") or "", "area": r.get("area") or "", "values": list(r.get("values") or [])}
            for r in product.get("rows") or []]
    if not product.get("tableFound"):
        verdict = {"verdict": RESTOCK_SOON_LABEL, "kind": "no_table", "date": "",
                   "reason": "Không tìm thấy bảng エリア別次回入荷予定"}
    elif not rows:
        verdict = {"verdict": "欠品", "kind": "empty_table", "date": "",
                   "reason": "Bảng エリア別次回入荷予定 không có dữ liệu"}
    else:
        dated = [(row, cls) for row in rows for cls in [classify_restock(row["values"], today)] if cls["date"]]
        if not dated:
            verdict = {"verdict": "欠品", "kind": "not_date", "date": "",
                       "reason": "Không có giá trị nào là ngày tháng"}
        else:
            row, cls = min(dated, key=lambda x: abs(x[1]["diff_days"]))
            where = row["area"] or (f"No.{row['no']}" if row["no"] else "")
            verdict = {"verdict": cls["verdict"], "kind": cls["kind"], "date": cls["date"],
                       "reason": f"{where + ': ' if where else ''}{cls['reason']}"}
    return {"name": product.get("name") or "", "url": product.get("url") or "",
            "tableFound": bool(product.get("tableFound")), "rows": rows, "error": "", **verdict}


def is_keppin(item):
    """Mã đã kiểm tra xong và kết luận 欠品 (= các mã được ghi vào file 欠品_….xlsx)."""
    return item["status"] == "done" and item["result"]["verdict"] == "欠品"


def stock_joined_columns(result):
    """Mọi dòng của bảng gom vào 1 hàng: mỗi cột xếp giá trị theo từng dòng (xuống dòng trong ô)."""
    rows = result.get("rows") or []
    return {
        "no": "\n".join(r["no"] for r in rows),
        "area": "\n".join(r["area"] for r in rows),
        "values": "\n".join(" / ".join(r["values"]) or "—" for r in rows),
    }


def normalize_code(value):
    return re.sub(r"[\s\u3000]+", "", unicodedata.normalize("NFKC", str(value or "")))


def parse_stock_list(text):
    items, seen, duplicates = [], set(), 0
    for line in str(text or "").splitlines():
        value = normalize_code(line)
        if not value or header_kind(value):
            continue
        if value in seen:
            duplicates += 1
            continue
        seen.add(value)
        if CODE_RE.match(value):
            items.append({"input": value, "status": "pending", "result": None, "checked_at": None})
        else:
            items.append({"input": value, "status": "invalid", "checked_at": None,
                          "result": {"error": "Mã có ký tự không được hỗ trợ."}})
    return items, duplicates


def write_table_xlsx(path, headers, rows):
    """Ghi bảng ra .xlsx (ô xuống dòng, cột nhập là chữ). File đang mở → lưu tên khác."""
    wb = Workbook()
    ws = wb.active
    ws.title = "result"
    ws.append(headers)
    for row in rows:
        ws.append(["" if v is None else clean_excel_text(v) if isinstance(v, str) else v for v in row])
    top = Alignment(vertical="top", wrap_text=True)
    for row in ws.iter_rows():
        for c in row:
            c.alignment = top
    for c in ws[1]:
        c.font = Font(bold=True)
        c.fill = PatternFill("solid", fgColor="F2F2F2")
    ws.freeze_panes = "A2"
    widths = [22, 40, 6, 18, 26, 18, 40, 17, 60]
    for i, w in enumerate(widths[:len(headers)]):
        ws.column_dimensions[chr(ord("A") + i)].width = w
    try:
        wb.save(path)
        return path
    except PermissionError:
        alt = os.path.splitext(path)[0] + f"_{time.strftime('%H%M%S')}.xlsx"
        wb.save(alt)
        return alt


def save_excel_safe(df, path):
    """Lưu Excel; nếu file đang mở trong Excel thì lưu sang tên khác thay vì mất dữ liệu."""
    try:
        df.to_excel(path, index=False)
        return path
    except PermissionError:
        alt = os.path.splitext(path)[0] + f"_{time.strftime('%Y%m%d_%H%M%S')}.xlsx"
        df.to_excel(alt, index=False)
        return alt


def mount_retry(session):
    """Tự thử lại ở tầng kết nối (bị reset, 429/5xx)."""
    kwargs = dict(total=2, connect=2, read=2, status=2, backoff_factor=1.0,
                  status_forcelist=(429, 500, 502, 503, 504), respect_retry_after_header=True)
    try:
        retry = Retry(allowed_methods=frozenset(["GET"]), **kwargs)
    except TypeError:                      # urllib3 bản cũ
        retry = Retry(method_whitelist=frozenset(["GET"]), **kwargs)
    adapter = HTTPAdapter(max_retries=retry, pool_connections=2, pool_maxsize=2)
    session.mount("https://", adapter)
    session.mount("http://", adapter)


# ----------------------------------------------------------------------
# Giao diện
# ----------------------------------------------------------------------
class IdatenTab(ctk.CTkFrame):
    LOGIN_PREFIX = ""                     # chữ thêm vào trước trạng thái đăng nhập

    def __init__(self, master, **kwargs):
        super().__init__(master, fg_color="transparent", **kwargs)

        self.SRGB_PROFILE = ImageCms.createProfile("sRGB")
        self.SRGB_ICC = ImageCms.ImageCmsProfile(self.SRGB_PROFILE).tobytes()
        self.driver = None
        self.session = None               # chỉ dùng tải file ảnh, cookie lấy từ trình duyệt
        self.ui_queue = queue.Queue()
        self.running = None               # None | "crawl" | "stock"
        self.stop_event = threading.Event()
        self.crawl_job = None
        self.stock_job = None
        # Cách đọc trang, tự học từ sản phẩm đầu tiên đọc được đủ dữ liệu:
        #   "fetch"   – dữ liệu có sẵn trong HTML: trình duyệt fetch + DOMParser, không render (nhanh)
        #   "frame"   – dữ liệu cần JavaScript: mở trang bằng driver.get và chờ render
        #   "unknown" – chưa biết: fetch trước, thiếu thì render để so sánh
        self.product_mode = "unknown"
        self.restock_mode = "unknown"
        self.frame_reads = 0              # số mã đã đọc bằng render kể từ lúc chuyển sang render
        self.probe_fetch = False          # vừa khôi phục phiên: mã kế tiếp thử fetch lại trước
        self.recover_streak = 0          # số lần khôi phục phiên liên tiếp chưa đọc được trang nào
        self.credentials = ("", "")       # ID/Password của lần đăng nhập (chỉ trong bộ nhớ) để tự đăng nhập lại
        self.otp_request = None           # {"event", "code"} khi đang chờ người dùng nhập OTP lúc đăng nhập lại
        self.stock_stats = {"start": 0.0, "done": 0}

        self.build_ui()
        self.update_buttons()
        self.after(100, self.drain_ui)

    # ------------------------------------------------------------------
    # Dựng giao diện
    # ------------------------------------------------------------------
    def build_ui(self):
        """Tab 662 - Daiwabo (tabs/keppinhanbai.py) kế thừa lớp này và thay phần giao diện."""
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(3, weight=1)

        head = page_header(self, "Idaten Tool", "Lấy ảnh, thông số và kiểm tra hết hàng theo 発注番号")
        head.grid(row=0, column=0, padx=20, pady=(16, 8), sticky="ew")
        self.build_login_status(head).grid(row=0, column=1, rowspan=2, sticky="e")

        self.build_login_form(self, vertical=False).grid(row=1, column=0, padx=20, pady=(0, 8), sticky="ew")

        bar = ctk.CTkFrame(self, fg_color="transparent")
        bar.grid(row=2, column=0, padx=20, pady=(0, 8), sticky="ew")
        bar.grid_columnconfigure(1, weight=1)
        self.switch = PageSwitch(bar)
        self.switch.grid(row=0, column=0, padx=(0, 16))
        self.entry_out = ctk.CTkEntry(bar, placeholder_text="Thư mục lưu kết quả...", height=32, corner_radius=8)
        self.entry_out.grid(row=0, column=1, sticky="ew")
        ghost_button(bar, "Chọn thư mục", self.browse_output, width=110).grid(row=0, column=2, padx=(8, 0))

        for name, build in (("Ảnh & thông số", self.build_crawl_page), ("Kiểm tra hết hàng", self.build_stock_page)):
            page = ctk.CTkFrame(self, fg_color="transparent")
            page.grid(row=3, column=0, padx=20, pady=(0, 16), sticky="nsew")
            page.grid_columnconfigure(1, weight=1)
            page.grid_rowconfigure(0, weight=1)
            build(page)
            self.switch.add(name, page)
        self.switch.show("Ảnh & thông số")

    # ---------- đăng nhập
    def build_login_status(self, parent):
        """Trạng thái đăng nhập + nút mở lại form (form tự ẩn sau khi đăng nhập xong)."""
        box = ctk.CTkFrame(parent, fg_color="transparent")
        self.lbl_login = ctk.CTkLabel(box, height=28, corner_radius=14, fg_color=TILE, font=SMALL)
        self.lbl_login.pack(side="right")
        self.btn_relogin = ghost_button(box, "Đăng nhập lại", self.toggle_login_form, width=86, height=28, font=SMALL)
        return box

    def build_login_form(self, parent, vertical):
        """Form ID / Password → OTP: 1 hàng ngang (tab IDATEN) hoặc xếp dọc (panel trái của tab 662)."""
        form = self.login_form = ctk.CTkFrame(parent, corner_radius=12, **({"fg_color": "transparent"} if vertical else {}))
        self.entry_id = ctk.CTkEntry(form, placeholder_text="IDATEN ID", height=34, corner_radius=8)
        self.entry_pass = ctk.CTkEntry(form, placeholder_text="Mật khẩu", show="*", height=34, corner_radius=8)
        self.btn_send_credentials = PrimaryButton(form, text="1. Gửi ID & Pass", height=34, width=120, font=ctk.CTkFont(size=13),
                                                  command=self.start_step1_thread)
        self.entry_otp = ctk.CTkEntry(form, placeholder_text="Mã OTP", height=34, width=90, corner_radius=8)
        self.btn_send_otp = PrimaryButton(form, text="2. Xác nhận OTP", height=34, width=120, font=ctk.CTkFont(size=13),
                                          state="disabled", command=self.start_step2_thread)
        self.entry_otp.configure(state="disabled")
        self.entry_pass.bind("<Return>", lambda e: self.btn_send_credentials.invoke(), add="+")
        self.entry_otp.bind("<Return>", lambda e: self.btn_send_otp.invoke(), add="+")
        widgets = (self.entry_id, self.entry_pass, self.btn_send_credentials, self.entry_otp, self.btn_send_otp)
        if vertical:
            form.grid_columnconfigure((0, 1), weight=1, uniform="login")
            for widget, cell in zip(widgets, ((0, 0, 1), (0, 1, 1), (1, 0, 2), (2, 0, 1), (2, 1, 1))):
                row, col, span = cell
                widget.grid(row=row, column=col, columnspan=span, pady=(0, 6), sticky="ew",
                            padx=0 if span == 2 else (0, 3) if col == 0 else (3, 0))
        else:
            form.grid_columnconfigure((0, 1, 3), weight=1)
            for col, widget in enumerate(widgets):
                widget.grid(row=0, column=col, pady=12, sticky="ew",
                            padx=(12 if col == 0 else 4, 12 if col in (2, 4) else 4))
        self.set_login_state("out")
        return form

    def toggle_login_form(self):
        if self.login_form.winfo_manager():
            self.login_form.grid_remove()
        else:
            self.login_form.grid()

    def set_login_state(self, state):
        """state: khoá của LOGIN_STATES. Đăng nhập xong thì ẩn form; cần thao tác (OTP, lỗi) thì hiện lại."""
        text, color = LOGIN_STATES[state]
        self.lbl_login.configure(text=f"●  {self.LOGIN_PREFIX}{text}", text_color=color)
        if state == "in":
            self.login_form.grid_remove()
            self.btn_relogin.pack(side="right", padx=(0, 8))
        else:
            self.btn_relogin.pack_forget()
            self.login_form.grid()

    # ---------- 2 trang công việc
    def build_code_input(self, panel, hint, count):
        return code_input(panel, "Danh sách mã", hint, count)

    def build_run_buttons(self, panel, row, start, reset):
        """Bắt đầu / Dừng / Làm mới ở cuối panel trái."""
        return action_buttons(panel, row, "Bắt đầu / Tiếp tục", start, ("Dừng", self.request_stop), ("Làm mới", reset))

    build_progress = staticmethod(progress_log)
    build_result_panel = staticmethod(result_panel)

    def build_crawl_page(self, page):
        left = side_panel(page, 250)
        left.grid(row=0, column=0, sticky="ns")
        self.txt_crawl_input = self.build_code_input(
            left, "Mỗi dòng 1 発注番号, hoặc dán 2 cột JAN + 発注番号 từ Excel.",
            lambda text: f"{len(parse_crawl_list(text)):,} mã")
        options = ctk.CTkFrame(left, fg_color="transparent")
        options.grid(row=4, column=0, padx=14, sticky="ew")
        options.grid_columnconfigure((0, 1), weight=1)
        caption(options, "Tên ảnh theo").grid(row=0, column=0, sticky="w")
        self.seg_naming = ctk.CTkSegmentedButton(options, values=list(IMAGE_NAMING), height=28, font=("Meiryo UI", 11))
        self.seg_naming.set("JAN")
        self.seg_naming.grid(row=0, column=1, sticky="e")
        self.var_images = ctk.BooleanVar(value=True)
        self.var_spec = ctk.BooleanVar(value=True)
        for col, (text, var) in enumerate((("Lấy ảnh", self.var_images), ("Lấy thông số", self.var_spec))):
            ctk.CTkCheckBox(options, text=text, variable=var, width=90, checkbox_width=18, checkbox_height=18,
                            font=("Segoe UI", 12)).grid(row=1, column=col, pady=(10, 2), sticky="w")
        self.btn_crawl_start, self.btn_crawl_stop, self.btn_crawl_reset = self.build_run_buttons(
            left, 5, self.start_crawl, self.reset_crawl)

        right = self.build_result_panel(page)
        self.crawl_tiles = TileRow(right, [("done", "Xong", OK_TEXT, ""), ("partial", "Thiếu ảnh", WARN_TEXT, ""),
                                           ("failed", "Lỗi", ERROR_TEXT, ""), ("left", "Chưa chạy", None, "")])
        self.crawl_tiles.grid(row=0, column=0, padx=14, pady=(14, 8), sticky="ew")
        self.lbl_crawl, self.bar_crawl, self.txt_log = self.build_progress(
            right, 1, "Dừng giữa chừng thì bấm Bắt đầu / Tiếp tục để chạy tiếp, chỉ tải lại ảnh lỗi.")

    def build_stock_page(self, page):
        def count(text):
            items, duplicates = parse_stock_list(text)
            return f"{len(items):,} mã" + (f" · bỏ {duplicates:,} mã trùng" if duplicates else "")

        left = side_panel(page, 250)
        left.grid(row=0, column=0, sticky="ns")
        self.txt_stock_input = self.build_code_input(left, "Mỗi dòng 1 発注番号 hoặc JAN.", count)
        self.btn_stock_start, self.btn_stock_stop, self.btn_stock_reset = self.build_run_buttons(
            left, 4, self.start_stock, self.reset_stock)

        right = self.build_result_panel(page)
        self.stock_tiles = TileRow(right, STOCK_TILES)
        self.stock_tiles.grid(row=0, column=0, padx=14, pady=(14, 8), sticky="ew")
        self.lbl_stock, self.bar_stock, self.txt_stock_log = self.build_progress(
            right, 1, f"Kết quả lưu ở thư mục con {STOCK_FOLDER}, mỗi nhóm 1 file Excel.")

    # ------------------------------------------------------------------
    # Tiện ích UI (mọi thay đổi giao diện từ luồng chạy nền đều đi qua post())
    # ------------------------------------------------------------------
    def post(self, fn, *args):
        self.ui_queue.put((fn, args))

    def drain_ui(self):
        try:
            for _ in range(500):
                fn, args = self.ui_queue.get_nowait()
                try:
                    fn(*args)
                except Exception:
                    traceback.print_exc()
        except queue.Empty:
            pass
        self.after(100, self.drain_ui)

    @staticmethod
    def append_line(box, text):
        box.add(text)

    def log(self, text):
        self.post(self.append_line, self.txt_log, text)

    def log_stock(self, text):
        self.post(self.append_line, self.txt_stock_log, text)

    def browse_output(self):
        folder_path = filedialog.askdirectory()
        if folder_path:
            self.entry_out.delete(0, "end")
            self.entry_out.insert(0, folder_path)

    def logged_in(self):
        return self.driver is not None and self.session is not None

    def update_buttons(self):
        idle = self.running is None
        can_start = "normal" if idle and self.logged_in() else "disabled"
        self.btn_crawl_start.configure(state=can_start)
        self.btn_stock_start.configure(state=can_start)
        self.btn_crawl_stop.configure(state="normal" if self.running == "crawl" else "disabled")
        self.btn_stock_stop.configure(state="normal" if self.running == "stock" else "disabled")
        self.btn_crawl_reset.configure(state="normal" if idle else "disabled")
        self.btn_stock_reset.configure(state="normal" if idle else "disabled")

    def set_running(self, name):
        self.running = name
        self.update_buttons()

    def request_stop(self):
        if self.running:
            self.stop_event.set()
            (self.log if self.running == "crawl" else self.log_stock)("⏸ Đang dừng sau mã hiện tại...")

    def check_ready(self):
        if not self.logged_in():
            messagebox.showerror("Lỗi", "Vui lòng đăng nhập Idaten và xác nhận OTP trước!")
            return None
        output_dir = self.entry_out.get().strip()
        if not output_dir or not os.path.isdir(output_dir):
            messagebox.showerror("Lỗi", "Vui lòng chọn đúng thư mục lưu kết quả!")
            return None
        return output_dir

    # ------------------------------------------------------------------
    # Đăng nhập: ID & Password → OTP
    # ------------------------------------------------------------------
    def browser_candidates(self):
        """
        Trình duyệt thử lần lượt. Bản Chrome for Testing trong driver/chrome-win64 KHÔNG có chữ ký số nên
        Windows Smart App Control / chính sách bảo mật có thể chặn; khi đó dùng Chrome cài trên máy
        hoặc Microsoft Edge (đều có chữ ký hợp lệ, không bị chặn).
        """
        candidates = []
        bundled = find_resource(os.path.join("driver", "chrome-win64", "chrome.exe"))
        if bundled:
            candidates.append(("Chrome (driver/chrome-win64)", "chrome", bundled))
        if installed_browser(CHROME_PATHS):
            candidates.append(("Chrome cài trên máy", "chrome", None))
        if installed_browser(EDGE_PATHS):
            candidates.append(("Microsoft Edge", "edge", None))
        usable = [c for c in candidates if c[0] not in BLOCKED_BROWSERS]
        return usable or candidates or [("Chrome", "chrome", None)]

    def build_driver(self):
        """Mở trình duyệt headless đầu tiên chạy được; cái bị chặn sẽ được bỏ qua ở các lần đăng nhập sau."""
        errors = []
        for label, kind, binary in self.browser_candidates():
            options = EdgeOptions() if kind == "edge" else Options()
            options.page_load_strategy = "eager"
            options.add_argument("--headless=new")  # giữ sandbox của trình duyệt (không dùng --no-sandbox)
            options.add_argument("--disable-gpu")
            options.add_argument("--window-size=1920,1080")
            if binary:
                options.binary_location = binary
            try:
                if kind == "edge":
                    # Selenium Manager tự tải msedgedriver (có chữ ký Microsoft) khớp phiên bản Edge
                    driver = webdriver.Edge(options=options)
                else:
                    driver_path = find_resource(os.path.join("driver", "chromedriver.exe"),
                                                os.path.join("driver", "chromedriver-win64", "chromedriver.exe"))
                    # Không có chromedriver đi kèm: Selenium Manager tự tải bản khớp (cần mạng lần đầu)
                    driver = (webdriver.Chrome(service=Service(driver_path), options=options) if driver_path
                              else webdriver.Chrome(options=options))
            except Exception as e:
                reason = str(getattr(e, "msg", "") or e).splitlines()[0][:200]
                BLOCKED_BROWSERS.add(label)
                errors.append(f"{label}: {reason}")
                hint = " (có thể bị Smart App Control / phần mềm bảo mật chặn)" if "create" in reason.lower() else ""
                self.log(f"⚠ Không mở được {label}{hint} → thử trình duyệt khác...")
                continue
            driver.set_page_load_timeout(60)
            driver.set_script_timeout(PAGE_TIMEOUT + 15)
            self.log(f"Dùng trình duyệt: {label}")
            return driver
        raise RuntimeError("Không mở được trình duyệt nào:\n" + "\n".join(errors))

    def speed_up_driver(self):
        """Sau khi đăng nhập: chặn tải ảnh/font/video khi render trang (CDP) → trang mở nhanh hơn."""
        try:
            self.driver.execute_cdp_cmd("Network.enable", {})
            self.driver.execute_cdp_cmd("Network.setBlockedURLs", {"urls": BLOCKED_RESOURCES})
        except Exception as e:
            self.log(f"(Không bật được chặn tải ảnh khi render: {e})")

    def close_driver(self):
        driver, self.driver, self.session = self.driver, None, None
        if driver is not None:
            try:
                driver.quit()
            except Exception:
                pass

    def start_step1_thread(self):
        if self.running:
            messagebox.showerror("Lỗi", "Hãy dừng tác vụ đang chạy trước khi đăng nhập lại.")
            return
        user_id = self.entry_id.get().strip()
        user_pass = self.entry_pass.get().strip()
        if not user_id or not user_pass:
            messagebox.showerror("Lỗi", "Vui lòng nhập đầy đủ ID và Mật khẩu!")
            return
        self.close_driver()
        # Giữ trong bộ nhớ (không ghi ra file) để tự đăng nhập lại khi IDATEN time out giữa chừng
        self.credentials = (user_id, user_pass)
        self.update_buttons()
        self.set_login_state("busy")
        self.btn_send_credentials.configure(state="disabled", text="Đang gửi...")
        self.btn_send_otp.configure(state="disabled", text="2. Xác nhận OTP")
        threading.Thread(target=self.run_step1, args=(user_id, user_pass), daemon=True).start()

    def run_step1(self, user_id, user_pass):
        try:
            self.driver = self.build_driver()
            self.log("Đang mở URL đăng nhập Idaten...")
            self.driver.get(LOGIN_URL)

            self.log("Đang nhập ID...")
            WebDriverWait(self.driver, 20).until(EC.presence_of_element_located((By.NAME, "userName"))).send_keys(user_id)
            self.driver.find_element(By.ID, "signin-button").click()

            self.log("Đang nhập Password...")
            WebDriverWait(self.driver, 20).until(EC.presence_of_element_located((By.NAME, "password"))).send_keys(user_pass)
            self.driver.find_element(By.ID, "signin-button").click()

            def ok():
                self.append_line(self.txt_log, "Đã gửi ID & Password thành công. Vui lòng nhập mã OTP vừa nhận!")
                self.entry_otp.configure(state="normal")
                self.entry_otp.delete(0, "end")
                self.btn_send_otp.configure(state="normal")
                self.btn_send_credentials.configure(text="Đã gửi ID & Pass")
                self.set_login_state("otp")
            self.post(ok)

        except Exception as e:
            err = f"{type(e).__name__}: {e}"
            self.close_driver()

            def fail():
                self.append_line(self.txt_log, f"Lỗi Bước 1: {err}")
                self.btn_send_credentials.configure(state="normal", text="1. Gửi ID & Pass")
                self.set_login_state("out")
                messagebox.showerror("Lỗi", f"Không thể hoàn tất bước nhập ID/Pass: {err}")
            self.post(fail)

    def start_step2_thread(self):
        user_otp = self.entry_otp.get().strip()
        if not user_otp:
            messagebox.showerror("Lỗi", "Vui lòng nhập mã OTP!")
            return
        if self.otp_request is not None:          # đang tự đăng nhập lại giữa chừng: trả OTP cho tác vụ đang chờ
            self.btn_send_otp.configure(state="disabled", text="Đang xác thực...")
            self.otp_request["code"] = user_otp
            self.otp_request["event"].set()
            return
        self.btn_send_otp.configure(state="disabled", text="Đang xác thực...")
        threading.Thread(target=self.run_step2, args=(user_otp,), daemon=True).start()

    def run_step2(self, user_otp):
        try:
            self.log("Đang xác thực mã OTP...")
            WebDriverWait(self.driver, 20).until(EC.presence_of_element_located((By.ID, "otp-code"))).send_keys(user_otp)
            WebDriverWait(self.driver, 20).until(EC.element_to_be_clickable((By.ID, "signin-button"))).click()
            self.log("Đã xác nhận OTP, đang chờ hoàn tất đăng nhập...")
            self.handle_optional_button()
            self.log(f"-> URL: {self.driver.current_url}")

            session = requests.Session()
            mount_retry(session)
            user_agent = self.driver.execute_script("return navigator.userAgent;")
            session.headers.update({"User-Agent": user_agent, "Referer": "https://www.idaten.ne.jp/"})
            self.session = session
            cookies = self.sync_cookies()
            self.speed_up_driver()

            def ok():
                self.append_line(self.txt_log, f"ĐĂNG NHẬP THÀNH CÔNG · cookie: {cookies} · có thể sử dụng tool.")
                self.btn_send_otp.configure(text="Đã xác nhận OTP")
                self.entry_otp.configure(state="disabled")
                self.btn_send_credentials.configure(state="normal", text="Đăng nhập lại")
                self.set_login_state("in")
                self.update_buttons()
            self.post(ok)

        except Exception as e:
            err = f"{type(e).__name__}: {e}"

            def fail():
                self.append_line(self.txt_log, f"Lỗi Xác nhận OTP: {err}")
                self.btn_send_otp.configure(state="normal", text="2. Xác nhận OTP")
                messagebox.showerror("Lỗi OTP", f"Xác nhận OTP thất bại:\n{err}")
            self.post(fail)

    def handle_optional_button(self):
        try:
            WebDriverWait(self.driver, 3).until(
                EC.element_to_be_clickable((By.CSS_SELECTOR, ".ok-cancel-button .btn-info"))).click()
        except TimeoutException:
            pass
        except Exception as e:
            self.log(f"Lỗi Trust Device: {e}")

    def sync_cookies(self):
        """Chép cookie hiện tại của trình duyệt sang session tải ảnh (phiên có thể đổi cookie khi đang chạy)."""
        cookies = self.driver.get_cookies()
        for cookie in cookies:
            self.session.cookies.set(cookie["name"], cookie["value"], domain=cookie.get("domain"), path=cookie.get("path", "/"))
        return len(cookies)

    # ------------------------------------------------------------------
    # Đọc trang bằng driver
    # ------------------------------------------------------------------
    @staticmethod
    def create_url(shohin_code):
        return (
            "https://www.idaten.ne.jp/portal/pub/prod/"
            "EOCCXX005_2detail.html/"
            "?findDataExecute-method=method"
            "&eOCCXX005E01I01.yobidasimotoKbn=1"
            f"&eOCCXX005E01I01.shohinCd={quote(shohin_code, safe='')}"
        )

    def force_login_link(self):
        """Link của nút tiếp tục trên trang forcelogin (cùng tên miền với trang sản phẩm)."""
        parts = urlparse(self.create_url("X"))
        return f"{parts.scheme}://{parts.netloc}{FORCE_LOGIN_PATH}"

    def session_lost_here(self):
        """
        Mở trang sản phẩm nhưng không tới được trang đó: trang forcelogin, form đăng nhập,
        hoặc bị đưa về portal ở ".../EOCCAK001_login.html/..." (= cần mở lại link tiếp tục phiên).
        """
        try:
            current = self.driver.current_url
            return bool(FORCE_LOGIN_RE.search(current) or LOGIN_URL_RE.search(urlparse(current).path + "/")
                        or self.on_login_page())
        except Exception:
            return False

    def say(self, text):
        (self.log_stock if self.running == "stock" else self.log)(text)

    def wait_settled(self, timeout=10):
        """Chờ trang tải xong (form đăng nhập có thể do JavaScript vẽ ra)."""
        try:
            WebDriverWait(self.driver, timeout).until(
                lambda d: d.execute_script("return document.readyState") == "complete")
        except Exception:
            pass
        time.sleep(0.5)

    def on_login_page(self):
        """
        Có form đăng nhập trên trang (ô ID / mật khẩu / OTP / nút đăng nhập). Không dựa vào URL: sau khi
        time out, IDATEN hiển thị trang ĐÃ đăng nhập ở ".../EOCCAK001_login.html/?UnifyId=1&UIUserId=…".
        """
        try:
            return bool(self.driver.find_elements(
                By.CSS_SELECTOR, 'input[type="password"], input[name="userName"], #otp-code, #signin-button'))
        except Exception:
            return False

    def recover_session(self):
        """
        Hết phiên (IDATEN time out sau vài trăm mã):
          1) trang forcelogin → mở link nút tiếp tục (…/EOCCCC704_forcelogin.html/?forcelogin=1)
          2) IDATEN chuyển sang trang đăng nhập (EOCCAK001_login.html/?UIUserId=…) → tự đăng nhập lại
             bằng ID/Password đã nhập ở trên (OTP: hỏi người dùng), rồi chạy tiếp mã đang dở.
        Khôi phục FORCE_LOGIN_TRIES lần liên tiếp mà vẫn không đọc được trang nào → SessionExpiredError.
        """
        if self.recover_streak >= FORCE_LOGIN_TRIES:
            raise SessionExpiredError(
                f"Đã khôi phục phiên {self.recover_streak} lần nhưng IDATEN vẫn hết phiên. Hãy đăng nhập lại.")
        self.recover_streak += 1
        if not self.on_login_page():
            self.say("↻ Hết phiên IDATEN → mở link tiếp tục phiên (forcelogin=1)...")
            self.driver.get(self.force_login_link())
            self.wait_settled()
            # Thường link đưa tới ".../EOCCAK001_login.html/?UnifyId=1&UIUserId=…" = trang ĐÃ đăng nhập → xong.
            # Vẫn còn trang có nút (link cần bấm từ trang) → bấm nút như người dùng
            buttons = self.driver.find_elements(By.CSS_SELECTOR, FORCE_LOGIN_BUTTON)
            if buttons:
                try:
                    buttons[0].click()
                except Exception:
                    self.driver.execute_script("arguments[0].click();", buttons[0])
                try:
                    WebDriverWait(self.driver, 20).until(
                        lambda d: not d.find_elements(By.CSS_SELECTOR, FORCE_LOGIN_BUTTON))
                except TimeoutException:
                    pass
                self.wait_settled()
        if self.on_login_page():                   # trang có form đăng nhập thật → tự đăng nhập lại
            self.relogin()
        if self.on_login_page():
            raise SessionExpiredError("Không đăng nhập lại được IDATEN. Hãy đăng nhập lại.")
        if self.session is not None:
            self.sync_cookies()
        self.probe_fetch = True           # phiên mới: fetch thường đọc lại được → thử trước khi render
        self.say("✓ Đã tiếp tục phiên IDATEN, chạy tiếp.")

    def visible(self, by, value):
        try:
            return next((e for e in self.driver.find_elements(by, value) if e.is_displayed()), None)
        except Exception:
            return None

    def click_signin(self):
        button = self.visible(By.ID, "signin-button")
        if button is not None:
            try:
                button.click()
            except Exception:
                self.driver.execute_script("arguments[0].click();", button)

    def relogin(self):
        """Đang ở trang đăng nhập IDATEN: điền lại ID → Password (→ OTP do người dùng nhập) như lúc đăng nhập."""
        user_id, password = self.credentials
        if not user_id or not password:
            raise SessionExpiredError("IDATEN yêu cầu đăng nhập lại nhưng chưa có ID/Password. Hãy đăng nhập lại.")
        self.say("↻ IDATEN yêu cầu đăng nhập lại → tự nhập ID & Password...")
        sent = {"id": 0, "password": 0, "otp": 0}
        deadline = time.time() + 60
        while time.time() < deadline:
            if self.stop_event.is_set():
                raise SessionExpiredError("Đã dừng trong lúc đăng nhập lại.")
            # Trang "tin cậy thiết bị" chỉ có nút (không có form) nhưng CHƯA xong đăng nhập: bấm trước
            trust = self.visible(By.CSS_SELECTOR, ".ok-cancel-button .btn-info")
            if trust is not None:
                try:
                    trust.click()
                except Exception:
                    self.driver.execute_script("arguments[0].click();", trust)
                self.wait_settled()
                continue
            if not self.on_login_page():
                return                                       # đã vào lại được
            otp_box = self.visible(By.ID, "otp-code")
            pass_box = self.visible(By.NAME, "password")
            user_box = self.visible(By.NAME, "userName")
            if otp_box is not None and sent["otp"] < 2:
                code = self.ask_otp()
                otp_box.clear()
                otp_box.send_keys(code)
                self.click_signin()
                sent["otp"] += 1
                deadline = time.time() + 60
            elif pass_box is not None and not pass_box.get_attribute("value"):
                if sent["password"] >= 1:                    # tránh nhập sai nhiều lần làm khoá tài khoản
                    raise SessionExpiredError("IDATEN không nhận mật khẩu khi đăng nhập lại. Hãy đăng nhập lại.")
                if user_box is not None and not user_box.get_attribute("value"):
                    user_box.send_keys(user_id)              # form có cả ô ID lẫn mật khẩu
                pass_box.send_keys(password)
                self.click_signin()
                sent["password"] += 1
            elif user_box is not None and pass_box is None:
                if sent["id"] >= 2:
                    raise SessionExpiredError("IDATEN không nhận ID khi đăng nhập lại. Hãy đăng nhập lại.")
                user_box.clear()
                user_box.send_keys(user_id)
                self.click_signin()
                sent["id"] += 1
            self.wait_settled(5)
        raise SessionExpiredError("Không đăng nhập lại được IDATEN trong thời gian chờ. Hãy đăng nhập lại.")

    def ask_otp(self):
        """Chờ người dùng nhập OTP mới vào ô Mã OTP (tối đa 10 phút), trong lúc đó tác vụ tạm dừng."""
        event = threading.Event()
        self.otp_request = {"event": event, "code": ""}

        def prompt():
            self.entry_otp.configure(state="normal")
            self.entry_otp.delete(0, "end")
            self.btn_send_otp.configure(state="normal", text="2. OTP & chạy tiếp")
            self.set_login_state("otp")
            self.bell()
            messagebox.showinfo("IDATEN cần OTP",
                                "Phiên IDATEN hết hạn, tool đã tự nhập ID/Password.\n"
                                "Hãy nhập mã OTP mới vào ô 'Mã OTP' rồi bấm '2. Xác nhận OTP' để chạy tiếp.")
        self.post(prompt)
        self.say("⏸ Chờ nhập mã OTP mới để đăng nhập lại...")
        deadline = time.time() + 600
        try:
            while not event.wait(0.5):
                if self.stop_event.is_set():
                    raise SessionExpiredError("Đã dừng trong lúc chờ OTP.")
                if time.time() > deadline:
                    raise SessionExpiredError("Hết 10 phút chờ mã OTP. Hãy đăng nhập lại.")
            return self.otp_request["code"]
        finally:
            self.otp_request = None

            def done():
                self.entry_otp.configure(state="disabled")
                self.btn_send_otp.configure(state="disabled", text="Đã xác nhận OTP")
                self.set_login_state("in")
            self.post(done)

    def get_page(self, url):
        """driver.get; hết phiên thì mở link tiếp tục phiên rồi mở lại đúng trang cần đọc."""
        for _ in range(FORCE_LOGIN_TRIES + 1):
            self.driver.get(url)
            if not self.session_lost_here():
                self.recover_streak = 0
                return
            self.recover_session()
        raise SessionExpiredError("IDATEN vẫn hết phiên sau khi mở link tiếp tục phiên. Hãy đăng nhập lại.")

    def page_fetch(self, url, what, code="", jan=""):
        """Trình duyệt tự fetch trang (cookie đăng nhập của chính nó) rồi đọc bằng DOMParser — không render."""
        for _ in range(FORCE_LOGIN_TRIES + 1):
            try:
                if urlparse(self.driver.current_url).netloc != urlparse(url).netloc:
                    self.get_page(url)     # fetch phải chạy từ trang cùng tên miền IDATEN
                res = self.driver.execute_async_script(JS_FETCH, url, code, jan, what, RESTOCK_HEADING, PAGE_TIMEOUT * 1000)
            except SessionExpiredError:
                raise
            except TimeoutException:
                return {"status": "timeout", "message": "Timeout khi tải trang IDATEN.", "url": url}
            except Exception as e:
                return {"status": "fetch_error", "message": f"{type(e).__name__}: {str(e)[:150]}", "url": url}
            if not res:
                return {"status": "fetch_error", "message": "Trình duyệt không trả kết quả.", "url": url}
            lost = res.get("status") in ("force_login", "login_required") or (res.get("data") or {}).get("login")
            if not lost:
                self.recover_streak = 0
                return res
            self.recover_session()         # hết phiên: mở link forcelogin=1 rồi đọc lại
        raise SessionExpiredError("IDATEN vẫn hết phiên sau khi mở link tiếp tục phiên. Hãy đăng nhập lại.")

    def open_product_page(self, shohin_code, retries=2):
        """driver.get trang và xác minh URL đúng mã. Trả về (True, "") / (False, lý do); hết phiên → SessionExpiredError."""
        expected = shohin_code.strip().upper()
        last_err = ""
        for _ in range(retries + 1):
            try:
                self.get_page(self.create_url(shohin_code))
                current = self.driver.current_url
                if self.on_login_page():
                    raise SessionExpiredError("Phiên đăng nhập đã hết hạn (bị chuyển về trang đăng nhập). Hãy đăng nhập lại.")
                got = (parse_qs(urlparse(current).query).get("eOCCXX005E01I01.shohinCd") or [""])[0].strip().upper()
                if got != expected:
                    last_err = f"URL không khớp mã (có thể bị chuyển hướng): {current}"
                    continue
                return True, ""
            except SessionExpiredError:
                raise
            except Exception as e:
                last_err = f"{type(e).__name__}: {e}"
        return False, last_err

    def stable_read(self, script, *args, timeout=10, ready=None):
        """
        Đọc trang đang hiển thị bằng JS cho tới khi 2 lần đọc liên tiếp GIỐNG HỆT nhau trên CÙNG một tài liệu
        (marker trong window phát hiện trang bị tải lại giữa chừng). Trả về (dữ liệu, ổn_định).
        """
        ready = ready or (lambda d: bool(d))
        wrapped = "return {m: window.__idatenMarker, d: (function(){" + script + "}).apply(null, arguments)};"
        token = f"{time.time()}"

        def set_marker():
            try:
                self.driver.execute_script("window.__idatenMarker = arguments[0];", token)
            except Exception:
                pass

        set_marker()
        deadline = time.time() + timeout
        prev, last = None, None
        while time.time() < deadline:
            try:
                res = self.driver.execute_script(wrapped, *args)
            except Exception:
                prev = None
                time.sleep(STABLE_INTERVAL)
                continue
            if not isinstance(res, dict) or res.get("m") != token:
                set_marker()
                prev = None
                time.sleep(STABLE_INTERVAL)
                continue
            data = res.get("d")
            last = data
            if ready(data):
                key = json.dumps(data, sort_keys=True, ensure_ascii=False)
                if key == prev:
                    return data, True
                prev = key
            else:
                prev = None
            time.sleep(STABLE_INTERVAL)
        return last, False

    def render_product(self, code, jan, want):
        """Cách chậm: driver.get + chờ render ổn định. Trả về (ảnh chụp, ổn_định, lỗi)."""
        ok, err = self.open_product_page(code)
        if not ok:
            return None, False, err
        snap, stable = self.stable_read(JS_PRODUCT, code, jan, timeout=PAGE_TIMEOUT,
                                        ready=lambda d: bool(d and (d.get("name") or d.get("login"))))
        if snap and snap.get("login"):
            raise SessionExpiredError("Trang trả về màn hình đăng nhập. Hãy đăng nhập lại.")
        if not snap or not snap.get("name"):
            return None, False, "trang không có tên sản phẩm (chưa render hoặc không tìm thấy sản phẩm)"
        # Giá / ảnh có thể render trễ: chờ thêm tối đa EXTRA_WAIT giây cho phần còn thiếu
        def complete(d):
            return snap_complete(d, want, spec_table=False)
        if not complete(snap):
            snap2, _ = self.stable_read(JS_PRODUCT, code, jan, timeout=EXTRA_WAIT, ready=complete)
            if complete(snap2) and snap2.get("name") == snap.get("name"):
                snap = snap2
        return snap, stable, ""

    def read_product(self, code, jan, want):
        """Đọc 1 lần theo cách nhanh nhất còn đúng (xem self.product_mode). Trả về (ảnh chụp, ổn_định, lỗi)."""
        fetched = None
        if self.product_mode != "frame":
            r = self.page_fetch(self.create_url(code), "product", code, jan)
            if r["status"] == "login_required" or (r.get("data") or {}).get("login"):
                raise SessionExpiredError("Phiên đăng nhập đã hết hạn (bị chuyển về trang đăng nhập). Hãy đăng nhập lại.")
            if r["status"] == "ok":
                fetched = r["data"]
                if snap_complete(fetched, want):
                    self.product_mode = "fetch"
                    return fetched, True, ""
                if self.product_mode == "fetch":
                    # HTML vốn đủ dữ liệu: phần thiếu là trang thật sự không có, không cần render lại
                    if fetched.get("name"):
                        return fetched, True, ""
                    return None, False, "trang không có tên sản phẩm (mã không tồn tại?)"
        snap, stable, err = self.render_product(code, jan, want)
        if snap:
            if self.product_mode == "unknown" and snap_complete(snap, want) and not snap_complete(fetched, want):
                self.product_mode = "frame"    # dữ liệu chỉ có sau khi JavaScript render
            return snap, stable, ""
        if fetched and fetched.get("name"):
            return fetched, True, ""
        return None, False, err

    def _scrape_once(self, code, jan, want):
        """1 lần đọc: tên, giá, spec, URL ảnh cùng từ 1 ảnh chụp trang + xác minh mã/JAN trên trang."""
        res = {"name": None, "maker": None, "price": None, "spec": None, "url": None, "image_urls": [],
               "check": "", "spec_table_missing": False, "price_label": "", "verified": "", "fingerprint": None}
        snap, stable, err = self.read_product(code, jan, want)
        if not snap:
            res["check"] = f"LỖI: {err}"
            return res

        verified_by = [k for k, flag in (("mã", snap.get("code_in_page")), ("JAN", snap.get("jan_in_page"))) if flag]
        res["verified"] = "+".join(verified_by)

        notes = []
        if not stable:
            notes.append("dữ liệu trang chưa ổn định")
        if snap.get("price_rows", 0) > 1 and not snap.get("price_exact"):
            notes.append(f"nhiều dòng 仕切価格 nhưng không có dòng 税抜, lấy dòng đầu: {snap.get('price_label')}")

        res["price"] = parse_price(snap.get("price_text"))
        res["price_label"] = snap.get("price_label") or ""

        spec_rows = snap.get("spec")
        res["spec_table_missing"] = spec_rows is None
        spec_list = []
        for th_text, td_text in (spec_rows or []):
            th_norm = unicodedata.normalize("NFKC", th_text)
            if th_text and td_text and not any(k in th_norm for k in IGNORE_NORM):
                spec_list.append(f"{th_text}: {td_text}")
        res["spec"] = clean_excel_text("\n".join(spec_list)) if spec_list else None

        res["name"] = clean_excel_text(snap.get("name"))
        res["maker"] = clean_excel_text(snap.get("maker"))
        res["url"] = snap.get("url")
        res["image_urls"] = list(snap.get("image_urls") or [])
        res["fingerprint"] = json.dumps([snap.get("name"), spec_rows], ensure_ascii=False)
        res["check"] = "OK" if not notes else "CHECK: " + "; ".join(notes)
        return res

    @staticmethod
    def add_note(res, note):
        if res["check"] == "OK":
            res["check"] = "CHECK: " + note
        elif res["check"].startswith("CHECK"):
            res["check"] += "; " + note

    def reset_page(self, level):
        """Nghỉ trước khi đọc lại; khi đang render thì bỏ trang hiện tại để lần sau tải mới hoàn toàn."""
        if self.product_mode == "fetch":
            time.sleep(0.3 * level)        # fetch luôn lấy bản mới (cache: no-store)
            return
        try:
            self.driver.get("about:blank")
        except Exception:
            pass
        time.sleep(1.0 * level)

    def confirm_by_reload(self, code, jan, want, first):
        """Trang không hiện mã lẫn JAN: đọc lại độc lập, nội dung phải giống nhau mới chấp nhận."""
        self.reset_page(1)
        second = self._scrape_once(code, jan, want)
        if second["check"].startswith("LỖI"):
            return None
        if second["verified"]:
            return second
        if second["fingerprint"] == first["fingerprint"]:
            second["verified"] = "tải lại 2 lần"
            return second
        self.reset_page(2)
        third = self._scrape_once(code, jan, want)
        if third["check"].startswith("LỖI"):
            return None
        if third["verified"]:
            return third
        if third["fingerprint"] == second["fingerprint"]:
            third["verified"] = "tải lại 2 lần"
            self.add_note(third, "lần tải đầu đọc khác, đã dùng kết quả ổn định ở lần sau")
            return third
        return None

    def scrape_product(self, code, jan, want, prev_fingerprint=None):
        """
        1) Trang hiện mã 発注番号 HOẶC JAN → chấp nhận.
        2) Không hiện cả hai → đọc lại độc lập, các lần đọc phải giống nhau.
        3) Nội dung thay đổi giữa các lần đọc → để TRỐNG dữ liệu và báo LỖI (tránh gán nhầm mã).
        """
        res = None
        for attempt in range(IDENTITY_RETRIES + 1):
            if attempt > 0:
                self.reset_page(attempt)
            res = self._scrape_once(code, jan, want)
            if not res["check"].startswith("LỖI"):
                break
        else:
            return res

        if not res["verified"]:
            confirmed = self.confirm_by_reload(code, jan, want, res)
            if confirmed is None:
                res.update({"name": None, "maker": None, "price": None, "spec": None, "image_urls": [],
                            "check": "LỖI: nội dung trang thay đổi giữa các lần tải, không xác minh được trang đúng sản phẩm"})
                return res
            res = confirmed

        if res["fingerprint"] is not None and res["fingerprint"] == prev_fingerprint:
            self.add_note(res, "nội dung trùng hệt sản phẩm dòng trước")
        return res

    # ------------------------------------------------------------------
    # Tab 1: Ảnh & thông số
    # ------------------------------------------------------------------
    def reset_crawl(self):
        if self.running:
            return
        if self.crawl_job and not messagebox.askyesno("Làm mới", "Xoá kết quả đang giữ để chạy lại danh sách từ đầu?"):
            return
        self.crawl_job = None
        self.product_mode = "unknown"
        self.txt_log.clear()
        self.crawl_tiles.clear()
        self.bar_crawl.set(0)
        self.lbl_crawl.configure(text="Đã xoá kết quả. Bấm Bắt đầu để đọc lại danh sách mã.")

    def start_crawl(self):
        output_dir = self.check_ready()
        if not output_dir:
            return
        options = {"naming": IMAGE_NAMING[self.seg_naming.get()], "images": bool(self.var_images.get()), "spec": bool(self.var_spec.get())}
        if not options["images"] and not options["spec"]:
            messagebox.showerror("Lỗi", "Hãy chọn ít nhất Lấy ảnh hoặc Lấy thông số.")
            return
        text = self.txt_crawl_input.get("1.0", "end")
        key = (text, os.path.abspath(output_dir), options["naming"], options["images"], options["spec"])
        if self.crawl_job is None or self.crawl_job["key"] != key:
            job = self.build_crawl_job(text, key, options)
            if not job["items"]:
                messagebox.showerror("Lỗi", "Hãy nhập ít nhất một 発注番号 (mỗi dòng một mã).")
                return
            self.crawl_job = job
            self.append_line(self.txt_log, f"Danh sách mới: {len(job['items'])} dòng.")
        self.stop_event.clear()
        self.set_running("crawl")
        threading.Thread(target=self.run_crawl, args=(self.crawl_job, output_dir), daemon=True).start()

    def build_crawl_job(self, text, key, options):
        items, first_by_key, owner_by_name = [], {}, {}
        for pos, row in enumerate(parse_crawl_list(text)):
            jan, code = row["jan"], row["code"]
            item = {"pos": pos, "line": row["line"], "jan": jan, "code": code,
                    "status": "pending", "result": None, "error": ""}
            items.append(item)
            if not code:
                item.update(status="invalid", error="LỖI: thiếu 発注番号")
                continue
            if not CODE_RE.match(code):
                item.update(status="invalid", error="発注番号 có ký tự không được hỗ trợ (chỉ chữ, số, . _ - / \\)")
                continue
            dup = first_by_key.get((jan, code))
            if dup is not None:
                item.update(status="duplicate", dup_of=dup, error=f"Trùng dòng {items[dup]['line']}")
                continue
            first_by_key[(jan, code)] = pos
            if options["images"]:
                base = self.image_base(code, jan, options["naming"])
                owner = owner_by_name.get(base.lower())
                if owner is not None:
                    item.update(status="invalid",
                                error=f"Trùng tên file ảnh '{base}' với mã {owner} → không tải để tránh ghi đè")
                    continue
                owner_by_name[base.lower()] = code
                item["base"] = base
        return {"key": key, "options": options, "items": items}

    @staticmethod
    def image_base(code, jan, naming):
        code_base = re.sub(r"[-/\\]", "", unicodedata.normalize("NFKC", code))
        return sanitize_filename(code_base if naming == "shohin_code" else (jan or code_base)) or "IDATEN"

    @staticmethod
    def crawl_needs_work(item):
        return item["status"] in ("pending", "running", "failed", "partial")

    def crawl_progress(self, job, current=""):
        items = job["items"]
        total = len(items)
        done = sum(it["status"] in ("done", "duplicate") for it in items)
        partial = sum(it["status"] == "partial" for it in items)
        failed = sum(it["status"] in ("failed", "invalid") for it in items)
        left = sum(it["status"] in ("pending", "running") for it in items)
        mode = {"fetch": "đọc nhanh (fetch)", "frame": "render trang"}.get(self.product_mode, "")
        text = " · ".join(x for x in (f"{total:,} mã", current, f"cách đọc: {mode}" if mode else "") if x)
        self.post(lambda: self.lbl_crawl.configure(text=text))
        self.post(lambda: self.crawl_tiles.set(done=done, partial=partial, failed=failed, left=left))
        self.post(self.bar_crawl.set, (total - left) / total if total else 0)

    def run_crawl(self, job, output_dir):
        aborted = None
        saved = None
        self.recover_streak = 0           # lượt chạy mới (vd. sau khi đăng nhập lại) bắt đầu đếm lại
        try:
            todo = [it for it in job["items"] if self.crawl_needs_work(it)]
            if not todo:
                self.log("Danh sách đã chạy xong. Bấm Làm mới để chạy lại từ đầu.")
                return
            options = job["options"]
            self.log(f"Bắt đầu: {len(todo)} mã cần xử lý"
                     f" ({' + '.join(x for x, on in (('ảnh', options['images']), ('thông số', options['spec'])) if on)}).")
            image_dir = os.path.join(output_dir, "image")
            if options["images"]:
                os.makedirs(image_dir, exist_ok=True)
            want = {"images": options["images"], "spec": options["spec"]}
            consecutive = 0
            prev_fp = None
            total = len(todo)
            started = time.time()
            for n, item in enumerate(todo, start=1):
                if self.stop_event.is_set():
                    break
                speed = f" · ~{(n - 1) * 60 / max(1.0, time.time() - started):.0f} mã/phút" if n > 1 else ""
                self.crawl_progress(job, f"đang chạy {n}/{total}: {item['code']}{speed}")
                self.log(f"\n[{n}/{total}] dòng {item['line']} · JAN: {item['jan']} | 発注番号: {item['code']}")
                try:
                    ok = self.process_crawl_item(item, want, image_dir, prev_fp)
                except SessionExpiredError as e:
                    if item["status"] == "running":
                        item["status"] = "pending" if item["result"] is None else "partial"
                    aborted = str(e)
                    break
                except Exception as e:
                    item.update(status="failed", error=f"LỖI: {type(e).__name__}: {e}")
                    ok = False
                    self.log(f"✗ {item['error']}")
                if ok:
                    consecutive = 0
                    prev_fp = (item["result"] or {}).get("fingerprint") or prev_fp
                else:
                    consecutive += 1
                    if consecutive >= MAX_CONSECUTIVE_ERRORS:
                        aborted = f"Dừng vì {MAX_CONSECUTIVE_ERRORS} lỗi liên tiếp. Kiểm tra mạng/trình duyệt/đăng nhập."
                        break
                if n % AUTOSAVE_EVERY == 0:
                    try:
                        self.export_crawl(job, output_dir, os.path.join(output_dir, "idaten_result_partial.xlsx"))
                    except Exception:
                        pass
                if n % CACHE_CLEAR_EVERY == 0:
                    try:
                        self.driver.execute_cdp_cmd("Network.clearBrowserCache", {})
                    except Exception:
                        pass
                time.sleep(REQUEST_DELAY)
        except Exception as e:
            aborted = f"{type(e).__name__}: {e}"
        finally:
            try:
                saved = self.export_crawl(job, output_dir, os.path.join(output_dir, "idaten_result.xlsx"))
                self.crawl_progress(job)
            except Exception as e:
                aborted = (aborted + " · " if aborted else "") + f"Không lưu được file kết quả: {e}"
            stopped = self.stop_event.is_set()

            def finish():
                self.set_running(None)
                self.append_line(self.txt_log, "\n================ KẾT THÚC ================")
                if saved:
                    self.append_line(self.txt_log, f"Đã lưu: {saved}")
                if aborted:
                    self.append_line(self.txt_log, f"⚠ ĐÃ DỪNG: {aborted}")
                    messagebox.showwarning("Đã dừng", f"{aborted}\n\nBấm Bắt đầu / Tiếp tục để chạy tiếp các mã còn lại.")
                elif stopped:
                    self.append_line(self.txt_log, "Đã dừng theo yêu cầu. Bấm Bắt đầu / Tiếp tục để chạy tiếp.")
            self.post(finish)

    def process_crawl_item(self, item, want, image_dir, prev_fp):
        """Xử lý 1 mã. Trả về True nếu đọc được trang sản phẩm."""
        code, jan = item["code"], item["jan"]
        previous = item["result"]
        failed_images = [x for x in (previous or {}).get("images") or [] if not x["ok"]]

        # Lần trước đã đọc được trang, chỉ còn ảnh lỗi → chỉ tải lại các ảnh đó
        if item["status"] == "partial" and previous and failed_images:
            self.log(f"Tải lại {len(failed_images)} ảnh lỗi (không đọc lại trang)...")
            retry = self.download_images([(x["index"], x["url"]) for x in failed_images],
                                         item["base"], image_dir, previous["url"])
            merged = {x["index"]: x for x in previous["images"]}
            merged.update({x["index"]: x for x in retry})
            previous["images"] = [merged[i] for i in sorted(merged)]
            item["status"] = "partial" if any(not x["ok"] for x in previous["images"]) else "done"
            self.log_item_result(item)
            return True

        item["status"] = "running"
        res = self.scrape_product(code, jan, want, prev_fp)
        if res["check"].startswith("LỖI"):
            item.update(status="failed", result=None, error=res["check"])
            self.log(f"✗ {res['check']}")
            return False

        res["images"] = []
        item["result"], item["error"] = res, ""
        if want["images"]:
            urls = res["image_urls"]
            if urls:
                self.log(f"Tìm thấy {len(urls)} ảnh")
                res["images"] = self.download_images(list(enumerate(urls)), item["base"], image_dir, res["url"])
            item["status"] = "done" if urls and all(x["ok"] for x in res["images"]) else "partial"
            if not urls:
                item["error"] = "Không tìm thấy ảnh sản phẩm thật (chỉ có NO IMAGE hoặc không có ảnh)"
        else:
            item["status"] = "done"
        self.log_item_result(item)
        return True

    def log_item_result(self, item):
        r = item["result"] or {}
        lines = [f"Tên SP: {r.get('name')}", f"Xác minh bằng: {r.get('verified') or 'KHÔNG'}"]
        if self.crawl_job and self.crawl_job["options"]["spec"]:
            lines.append(f"仕切価格(税抜): {r['price']:,}" if r.get("price") is not None else "Không tìm thấy giá 仕切価格(税抜)")
            if r.get("spec_table_missing"):
                lines.append("Không tìm thấy bảng スペック情報")
        images = r.get("images") or []
        if images:
            ok_n = sum(x["ok"] for x in images)
            lines.append(f"Ảnh: {ok_n}/{len(images)} đã lưu")
            lines += [f"  ✗ {x['filename']}: {x['reason']}" for x in images if not x["ok"]]
        if item["error"]:
            lines.append(f"⚠ {item['error']}")
        if r.get("check") and r["check"] != "OK":
            lines.append(f"⚠ {r['check']}")
        lines.append("✓ hoàn tất" if item["status"] == "done" else "△ còn thiếu ảnh" if item["status"] == "partial" else "")
        self.log("\n".join(x for x in lines if x))

    def download_images(self, pairs, base, image_dir, referer):
        """Tải lần lượt; ảnh gốc số 0 → base.jpg, ảnh i → base_i.jpg (ảnh lỗi để trống đúng số của nó)."""
        self.sync_cookies()
        results = []
        for index, url in pairs:
            filename = f"{base}.jpg" if index == 0 else f"{base}_{index}.jpg"
            try:
                ok, reason = self.download_and_process_image(url, os.path.join(image_dir, filename), referer)
            except Exception as e:
                ok, reason = False, f"{type(e).__name__}: {e}"
            results.append({"index": index, "url": url, "filename": filename, "ok": ok, "reason": reason})
            time.sleep(IMAGE_DELAY)
        return results

    def fetch_image_bytes(self, image_url, referer):
        """Tải ảnh có thử lại (mất kết nối / timeout / 429-5xx / thiếu byte). Trả về (bytes, "") / (None, lý do)."""
        last_reason = ""
        forced = False
        for attempt in range(1, IMAGE_DOWNLOAD_ATTEMPTS + 1):
            try:
                response = self.session.get(image_url, timeout=(10, 30), headers={"Referer": referer})
                final = response.url or ""
                if not forced and (FORCE_LOGIN_RE.search(final) or LOGIN_URL_RE.search(urlparse(final).path + "/")):
                    forced = True                       # hết phiên: mở link tiếp tục phiên rồi tải lại ảnh
                    self.recover_session()
                    response = self.session.get(image_url, timeout=(10, 30), headers={"Referer": referer})
                    if not FORCE_LOGIN_RE.search(response.url or ""):
                        self.recover_streak = 0
                if response.status_code in (429, 500, 502, 503, 504):
                    last_reason = f"HTTP {response.status_code}"
                elif response.status_code != 200:
                    return None, f"HTTP {response.status_code}"
                else:
                    content_type = response.headers.get("Content-Type", "").lower()
                    if content_type and "image" not in content_type and "octet-stream" not in content_type:
                        return None, f"Phản hồi không phải ảnh (Content-Type: {content_type}). Có thể phiên đã hết hạn."
                    if not response.content:
                        last_reason = "Dữ liệu ảnh rỗng"
                    elif len(response.content) > IMAGE_MAX_BYTES:
                        return None, "Ảnh quá lớn (vượt 25 MB)"
                    else:
                        expected = response.headers.get("Content-Length")
                        if (expected and expected.isdigit() and not response.headers.get("Content-Encoding")
                                and len(response.content) != int(expected)):
                            last_reason = f"Tải thiếu dữ liệu ({len(response.content)}/{expected} byte)"
                        else:
                            return response.content, ""
            except requests.exceptions.RequestException as e:
                last_reason = f"{type(e).__name__}: {str(e)[:150]}"
                self.session.close()
            if attempt < IMAGE_DOWNLOAD_ATTEMPTS:
                time.sleep(IMAGE_RETRY_BACKOFF * (2 ** (attempt - 1)))
        return None, f"Hết {IMAGE_DOWNLOAD_ATTEMPTS} lần thử: {last_reason}"

    def download_and_process_image(self, image_url, filepath, referer):
        """Chuyển sRGB, thu nhỏ vừa 598x598 trên nền trắng, JPEG quality 100 kèm ICC sRGB."""
        data, reason = self.fetch_image_bytes(image_url, referer)
        if data is None:
            return False, reason
        try:
            img = Image.open(io.BytesIO(data))
            icc_bytes = img.info.get("icc_profile")
            if icc_bytes:
                try:
                    source_profile = ImageCms.ImageCmsProfile(io.BytesIO(icc_bytes))
                    img = ImageCms.profileToProfile(img, source_profile, self.SRGB_PROFILE, outputMode="RGB")
                except Exception:
                    img = img.convert("RGB")
            else:
                img = img.convert("RGB")

            if img.width > IMAGE_SIZE or img.height > IMAGE_SIZE:
                ratio = min(IMAGE_SIZE / img.width, IMAGE_SIZE / img.height)
                img = img.resize((max(1, int(img.width * ratio)), max(1, int(img.height * ratio))), Image.LANCZOS)

            background = Image.new("RGB", (IMAGE_SIZE, IMAGE_SIZE), (255, 255, 255))
            background.paste(img, ((IMAGE_SIZE - img.width) // 2, (IMAGE_SIZE - img.height) // 2))
            # Ghi ra file tạm rồi đổi tên: không bao giờ để lại file ảnh ghi dở
            tmp_path = filepath + ".part"
            background.save(tmp_path, format="JPEG", quality=100, icc_profile=self.SRGB_ICC)
            os.replace(tmp_path, filepath)
            return True, ""
        except Exception as e:
            return False, f"Lỗi xử lý ảnh: {type(e).__name__}: {e}"

    def export_crawl(self, job, output_dir, path):
        """1 file kết quả (mỗi dòng nhập 1 hàng) + file riêng cho ảnh lỗi."""
        rows, failed_rows = [], []
        items = job["items"]
        with_images, with_spec = job["options"]["images"], job["options"]["spec"]
        for item in items:
            src = items[item["dup_of"]] if item["status"] == "duplicate" else item
            r = src["result"] or {}
            images = r.get("images") or []
            failed = [x for x in images if not x["ok"]]
            status = {"pending": "CHƯA XỬ LÝ", "running": "CHƯA XỬ LÝ"}.get(src["status"], src["status"])
            if item["status"] == "duplicate":
                status = f"duplicate ({status})"
            row = {"dòng": item["line"], "jan": item["jan"], "発注番号": item["code"],
                   "product_name": r.get("name"), "maker": r.get("maker")}
            if with_spec:
                row.update(price=r.get("price"), spec=r.get("spec"))
            row.update({
                "page_url": r.get("url"),
                "verified_by": r.get("verified") or None,
                "check": r.get("check") or (src["error"] if src["status"] in ("failed", "invalid") else None),
                "status": status,
            })
            if with_images:
                row.update(image_total=len(images) if r else None,
                           image_succeeded=len(images) - len(failed) if r else None,
                           image_failed=len(failed) if r else None)
            row["error"] = item["error"] or src["error"] or "; ".join(x["reason"] for x in failed) or None
            rows.append(row)
            if item is src:
                failed_rows += [{"jan": item["jan"], "発注番号": item["code"], "Tên file thiếu": x["filename"],
                                 "URL": x["url"], "Lý do": x["reason"]} for x in failed]
        saved = save_excel_safe(pd.DataFrame(rows), path)
        failed_path = os.path.join(output_dir, "failed_images.xlsx")
        if failed_rows:
            save_excel_safe(pd.DataFrame(failed_rows), failed_path)
        elif os.path.basename(path) == "idaten_result.xlsx" and os.path.exists(failed_path):
            try:
                os.remove(failed_path)    # không còn ảnh lỗi → bỏ danh sách cũ để khỏi nhầm
            except OSError:
                pass
        return saved

    # ------------------------------------------------------------------
    # Tab 2: Kiểm tra hết hàng (bảng エリア別次回入荷予定)
    # ------------------------------------------------------------------
    def reset_stock(self):
        if self.running:
            return
        if self.stock_job and not messagebox.askyesno("Làm mới", "Xoá toàn bộ kết quả kiểm tra đang giữ để đọc lại danh sách mã?"):
            return
        self.stock_job = None
        self.restock_mode = "unknown"
        self.txt_stock_log.clear()
        self.bar_stock.set(0)
        self.lbl_stock.configure(text="Đã xoá kết quả. Bấm Bắt đầu để đọc lại danh sách.")
        self.stock_tiles.clear()

    def start_stock(self):
        output_dir = self.check_ready()
        if not output_dir:
            return
        self.launch_stock(self.txt_stock_input.get("1.0", "end"), output_dir)

    def launch_stock(self, text, output_dir):
        """Chạy danh sách mã (mỗi dòng 1 mã); cùng danh sách với lần trước → chạy tiếp phần còn lại."""
        if self.stock_job is None or self.stock_job["source"] != text:
            items, duplicates = parse_stock_list(text)
            if not items:
                messagebox.showerror("Lỗi", "Hãy nhập ít nhất một 発注番号 hoặc JAN (mỗi dòng một mã).")
                return
            self.stock_job = {"source": text, "items": items}
            self.append_line(self.txt_stock_log, f"Danh sách mới: {len(items)} mã"
                                                 f"{f', đã bỏ {duplicates} mã trùng' if duplicates else ''}.")
        self.stop_event.clear()
        self.set_running("stock")
        threading.Thread(target=self.run_stock, args=(self.stock_job, output_dir), daemon=True).start()
        self.after(500, self.stock_tick)

    @staticmethod
    def stock_needs_work(item):
        return item["status"] not in ("done", "invalid")

    def stock_tick(self):
        job = self.stock_job
        if job is None:
            return
        items = job["items"]
        total = len(items)
        finished = sum(it["status"] in ("done", "failed", "invalid") for it in items)
        out = soon = err = 0
        for it in items:
            if it["status"] in ("failed", "invalid"):
                err += 1
            elif it["status"] == "done":
                if is_keppin(it):
                    out += 1
                else:
                    soon += 1
        self.stock_tiles.set(out=out, soon=soon, err=err)
        self.bar_stock.set(finished / total if total else 0)
        speed = ""
        done = self.stock_stats["done"]
        if self.running == "stock" and done:
            per_min = done * 60 / max(1.0, time.time() - self.stock_stats["start"])
            left = (total - finished) / per_min
            speed = f" · ~{per_min:.0f} mã/phút, còn ~" + (f"{int(left // 60)} giờ {round(left % 60)} phút" if left >= 60
                                                            else f"{max(1, round(left))} phút")
        mode = {"fetch": "đọc nhanh (fetch)", "frame": "render trang"}.get(self.restock_mode, "")
        self.lbl_stock.configure(text=f"{'Đang chạy · ' if self.running == 'stock' else ''}đã kiểm tra {finished:,} / {total:,} mã"
                                      f"{speed}{f' · cách đọc: {mode}' if mode else ''}")
        if self.running == "stock":
            self.after(500, self.stock_tick)

    def run_stock(self, job, output_dir):
        self.recover_streak = 0           # lượt chạy mới (vd. sau khi đăng nhập lại) bắt đầu đếm lại
        # Mã lỗi thử lại sau cùng: nhiều mã không tồn tại liền nhau không chặn các mã chưa kiểm tra
        todo = sorted((it for it in job["items"] if self.stock_needs_work(it)), key=lambda it: it["status"] == "failed")
        total = len(job["items"])
        position = {id(it): i for i, it in enumerate(job["items"], start=1)}
        self.stock_stats = {"start": time.time(), "done": 0}
        consecutive = 0
        reason = ""
        if todo:
            self.log_stock(f"Đang kiểm tra {len(todo)} mã...")
        try:
            for item in todo:
                if self.stop_event.is_set():
                    break
                item["status"] = "running"
                res = None
                for _ in range(2):
                    try:
                        res = self.fetch_restock(item["input"])
                    except SessionExpiredError as e:
                        res = {"status": "login_required", "message": str(e)}
                    except Exception as e:
                        res = {"status": "fetch_error", "message": f"{type(e).__name__}: {e}"}
                    # Chỉ thử lại lỗi tạm thời (timeout, mạng...), không thử lại khi hết phiên / mã không tồn tại
                    if res["status"] in ("product_page", "login_required", "not_found"):
                        break
                    time.sleep(0.5)
                item["checked_at"] = datetime.now()
                tag = f"[{position[id(item)]}/{total}] {item['input']}"
                if res["status"] == "product_page":
                    item["status"] = "done"
                    item["result"] = build_stock_result(res, date.today())
                    consecutive = 0
                    self.log_stock(f"{tag} → {item['result']['verdict']} · {item['result']['reason']}")
                elif res["status"] == "login_required":
                    item["status"] = "pending"          # không phải lỗi của mã: giữ lại để chạy tiếp
                    message = (res.get("message") or "Phiên IDATEN đã hết hạn.").replace(" Hãy đăng nhập lại.", "")
                    reason = f"{message} Hãy đăng nhập lại rồi bấm Bắt đầu / Tiếp tục."
                    break
                else:
                    item["status"] = "failed"
                    item["result"] = {"url": res.get("url", ""), "name": "",
                                      "error": res.get("message") or "Không đọc được trang."}
                    consecutive += 1
                    self.log_stock(f"{tag} → LỖI · {item['result']['error']}")
                    if consecutive >= MAX_CONSECUTIVE_ERRORS:
                        reason = (f"Đã tự dừng do {MAX_CONSECUTIVE_ERRORS} lỗi liên tiếp. "
                                  f"Kiểm tra mạng/phiên đăng nhập rồi bấm Bắt đầu / Tiếp tục.")
                        self.stock_stats["done"] += 1
                        break
                self.stock_stats["done"] += 1
        except Exception as e:
            reason = f"{type(e).__name__}: {e}"
        for it in todo:
            if it["status"] == "running":
                it["status"] = "pending"

        saved, error = [], ""
        try:
            saved = self.export_stock(job, output_dir)
        except Exception as e:
            error = f"Không lưu được file kết quả: {type(e).__name__}: {e}"
        left = sum(self.stock_needs_work(it) for it in job["items"])
        stopped = self.stop_event.is_set()

        def finish():
            self.set_running(None)
            self.stock_tick()
            box = self.txt_stock_log
            self.append_line(box, "================ KẾT THÚC ================")
            for line in saved:
                self.append_line(box, f"Đã lưu: {line}")
            if error:
                self.append_line(box, f"⚠ {error}")
            if reason:
                self.append_line(box, f"⚠ {reason}")
                messagebox.showwarning("Đã dừng", reason)
            elif stopped:
                self.append_line(box, f"Đã dừng. Còn {left} mã, bấm Bắt đầu / Tiếp tục để chạy tiếp.")
            elif left:
                self.append_line(box, f"Còn {left} mã lỗi, bấm Bắt đầu / Tiếp tục để thử lại.")
            else:
                self.append_line(box, "Đã kiểm tra xong toàn bộ danh sách.")
            self.on_stock_finished(job)
        self.post(finish)

    def on_stock_finished(self, job):
        """Gọi trên luồng giao diện sau mỗi lượt kiểm tra (xong / dừng / lỗi). Tab 662 - Daiwabo dùng để xuất EDI."""

    def fetch_restock(self, code):
        """
        Cách đọc tự học từ bảng đầu tiên gặp được:
          "fetch"   – bảng có sẵn trong HTML: trình duyệt fetch + DOMParser, không render (nhanh)
          "frame"   – bảng cần JavaScript: mở trang bằng driver.get và chờ render
          "unknown" – chưa gặp bảng: fetch trước, không thấy bảng thì xác nhận bằng render
        Đang render thì vẫn thử fetch lại ngay sau khi khôi phục phiên và cứ RESTOCK_PROBE_EVERY mã 1 lần:
        fetch đọc được bảng → quay về fetch.
        """
        url = self.create_url(code)

        def final(r):
            return r["status"] in ("product_page", "login_required", "not_found")

        def has_table(r):
            return r["status"] == "product_page" and r["tableFound"]

        if self.restock_mode == "frame":
            self.frame_reads += 1
            if self.probe_fetch or self.frame_reads % RESTOCK_PROBE_EVERY == 0:
                why = "sau khi khôi phục phiên" if self.probe_fetch else f"thử lại sau {self.frame_reads} mã"
                self.probe_fetch = False
                fetched = self.restock_via_fetch(url)
                if has_table(fetched):
                    self.set_restock_mode("fetch", f"fetch đọc lại được bảng, {why}")
                    return fetched
                if fetched["status"] == "login_required":
                    return fetched
            framed = self.restock_via_driver(url)
            return framed if final(framed) else self.restock_via_fetch(url)
        fetched = self.restock_via_fetch(url)
        if has_table(fetched):
            self.set_restock_mode("fetch", "bảng có sẵn trong HTML")
            return fetched
        if fetched["status"] == "login_required":
            return fetched
        if self.restock_mode == "fetch" and final(fetched):
            return fetched              # bảng vốn có trong HTML: "không có bảng" là kết quả thật
        framed = self.restock_via_driver(url)
        # Chỉ chuyển sang render khi fetch ĐỌC ĐƯỢC trang mà thiếu bảng, còn render thì có bảng.
        # Fetch lỗi tạm thời (timeout, mạng, phiên vừa hết) thì chỉ render mã này, giữ nguyên cách đọc
        if has_table(framed) and fetched["status"] == "product_page":
            self.set_restock_mode("frame", "fetch không thấy bảng nhưng render có")
        if final(framed):
            return framed
        return fetched if final(fetched) else framed

    def set_restock_mode(self, mode, why):
        if mode == self.restock_mode:
            return
        self.restock_mode = mode
        self.frame_reads = 0
        label = {"fetch": "đọc nhanh (fetch)", "frame": "render trang"}[mode]
        self.log_stock(f"↻ Cách đọc → {label} ({why}).")

    def restock_via_fetch(self, url):
        r = self.page_fetch(url, "restock")
        if r["status"] != "ok":
            return r
        data = r["data"]
        if data.get("login"):
            return {"status": "login_required", "message": "Trang trả về màn hình đăng nhập.", "url": r["url"]}
        if not data.get("name") and not data.get("tableFound"):
            return {"status": "not_found", "message": "Trang không có tên sản phẩm lẫn bảng 入荷予定 (mã không tồn tại?).",
                    "url": r["url"]}
        return {"status": "product_page", **data}

    def restock_via_driver(self, url):
        try:
            self.get_page(url)
        except SessionExpiredError:
            raise
        except Exception as e:
            return {"status": "fetch_error", "message": f"{type(e).__name__}: {str(e)[:150]}", "url": url}
        loaded = time.time()
        deadline = loaded + PAGE_TIMEOUT
        previous, stable, seen, last = None, 0, 0.0, None
        while time.time() < deadline:
            try:
                snap = self.driver.execute_script(JS_RESTOCK, RESTOCK_HEADING)
            except Exception:
                snap = None
            if snap:
                if snap.get("login"):
                    return {"status": "login_required", "message": "Bị chuyển về trang đăng nhập.", "url": snap.get("url")}
                if snap.get("name") or snap.get("tableFound"):
                    seen = seen or time.time()
                    last = snap
                    fp = json.dumps([snap.get("name"), snap.get("tableFound"), snap.get("rows")], ensure_ascii=False)
                    stable = stable + 1 if fp == previous else 1
                    previous = fp
                    if snap.get("tableFound") and stable >= 2:
                        return {"status": "product_page", **snap}
                    if not snap.get("tableFound") and time.time() - seen >= RESTOCK_NO_TABLE_GRACE:
                        return {"status": "product_page", **snap}
                elif time.time() - loaded >= RESTOCK_EMPTY_PAGE:
                    return {"status": "not_found", "url": snap.get("url") or url,
                            "message": "Trang không có tên sản phẩm lẫn bảng 入荷予定 (mã không tồn tại?)."}
            time.sleep(STABLE_INTERVAL)
        if last:
            return {"status": "product_page", **last}
        return {"status": "timeout", "message": f"Timeout: IDATEN không render trang trong {PAGE_TIMEOUT} giây.", "url": url}

    def export_stock(self, job, output_dir):
        headers = ["入力値(発注番号/JAN)", "商品名", "No.", "物流エリア名称", "次回入荷予定", "判定", "理由", "確認日時", "URL"]
        out_rows, soon_rows, error_rows = [], [], []
        for item in job["items"]:
            r = item["result"]
            if not r:
                continue
            checked = item["checked_at"].strftime("%Y/%m/%d %H:%M") if item["checked_at"] else ""
            if item["status"] == "done":
                cols = stock_joined_columns(r)
                line = [item["input"], r["name"], cols["no"], cols["area"], cols["values"],
                        r["verdict"], r["reason"], checked, r["url"]]
                (out_rows if is_keppin(item) else soon_rows).append(line)
            else:
                error_rows.append([item["input"], r.get("name", ""), "", "", "", "エラー",
                                   r.get("error") or "Không đọc được", checked, r.get("url", "")])
        folder = os.path.join(output_dir, STOCK_FOLDER)
        os.makedirs(folder, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        saved = []
        for name, rows in ((f"欠品_{stamp}.xlsx", out_rows),
                           (f"入荷予定_1ヶ月以内_{stamp}.xlsx", soon_rows),
                           (f"エラー_{stamp}.xlsx", error_rows)):
            if rows:
                path = write_table_xlsx(os.path.join(folder, name), headers, rows)
                saved.append(f"{path} ({len(rows)} dòng)")
        return saved
