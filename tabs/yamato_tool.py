"""TASK - Yamato Tool (logic from yamato_tool.py).

Nhap ma san pham (+ JAN neu muon) -> tim tren yamato-a.net -> tai anh, dua ve khung 598x598 (anh to -> thu nho,
anh nho -> giu nguyen + bu nen trang), lay 商品コード / 商品名 / 商品説明 (+ gia, link) ghi vao info.csv
Co JAN -> anh dat ten theo JAN (VD 4940995575885.jpg), khong co -> dat theo ma.
"""
import csv
import io
import os
import re
import sys
import time
from urllib.parse import urljoin, quote, urlparse

import requests
from bs4 import BeautifulSoup
from PIL import Image

BASE = "https://www.yamato-a.net"
SEARCH_URL = BASE + "/Category?id=&q={q}&origin="
SIZE = 598
DELAY = 1.0  # giay nghi giua cac request, tranh spam server
CSV_COLUMNS = ["ma_nhap", "JAN", "商品コード", "商品名", "商品説明", "標準価格",
               "link_chi_tiet", "file_anh", "trang_thai"]

session = requests.Session()
session.headers.update({
    "User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                   "(KHTML, like Gecko) Chrome/120.0 Safari/537.36"),
    "Accept-Language": "ja,en;q=0.8",
})


# ----------------------------------------------------------------- parsing
def clean(text):
    return re.sub(r"\s+", " ", text or "").strip()


def norm(code):
    return re.sub(r"\s+", "", code or "").upper()


def parse_rows(html):
    """Doc table#item_list -> list dict cac san pham tren trang ket qua."""
    soup = BeautifulSoup(html, "html.parser")
    table = soup.select_one("table#item_list")
    rows = []
    if not table:
        return rows
    for tr in table.select("tr"):
        tds = tr.find_all("td", recursive=False)
        if len(tds) < 2:
            continue
        img = tds[0].find("img")
        link = tds[1].find("a") or tds[0].find("a")
        if not link:
            continue
        info = tds[1]
        # 商品名 = doan text nam truc tiep trong td (giua the <br>)
        name = clean(" ".join(info.find_all(string=True, recursive=False)))
        desc_tag = info.select_one("p.description")
        rows.append({
            "code": clean(link.get_text()),
            "name": name,
            "desc": clean(desc_tag.get_text(" ")) if desc_tag else "",
            "price": clean(tds[2].get_text()) if len(tds) > 2 else "",
            "detail_url": urljoin(BASE, link.get("href", "")),
            "thumb": urljoin(BASE, img["src"]) if img and img.get("src") else "",
        })
    return rows


def find_detail_images(detail_html):
    """Lay cac anh san pham trong trang chi tiet (khung #goods_detail).
    Anh lon nam o /images/file.../ , con thumbnail o trang ket qua la /images/icon.../"""
    soup = BeautifulSoup(detail_html, "html.parser")
    scope = soup.select_one("#goods_detail") or soup
    urls = []
    for tag, attr in (("img", "src"), ("img", "data-src"), ("a", "href")):
        for el in scope.find_all(tag):
            src = el.get(attr)
            if not src or "/images/" not in src:
                continue
            if not re.search(r"\.(jpe?g|png|gif|webp)(\?|$)", src, re.I):
                continue
            full = urljoin(BASE, src)
            if full not in urls:
                urls.append(full)
    return urls


def parse_line(line):
    """'GOD-H086 4940995575885' | 'GOD-H086<TAB>4940995575885' | 'GOD-H086,4940...' -> (ma, jan).
    JAN co the bo trong."""
    tokens = [t for t in re.split(r"[\t,;:]+|\s+", line.strip()) if t]
    if not tokens:
        return None
    return tokens[0], (tokens[1] if len(tokens) > 1 else "")


# ----------------------------------------------------------------- network
def get(url, **kw):
    r = session.get(url, timeout=30, **kw)
    r.raise_for_status()
    return r


def download_image(url):
    try:
        return Image.open(io.BytesIO(get(url).content))
    except Exception:
        return None


def best_image(thumb_url, detail_url):
    """Uu tien anh lon o trang chi tiet; chi dung thumbnail neu khong con cach nao khac."""
    candidates = []
    # 1) doan truoc: doi /icon.../ -> /file.../ (cung ten file)
    if thumb_url:
        guess = re.sub(r"/icon(\d+)/", r"/file\1/", thumb_url)
        if guess != thumb_url:
            candidates.append(guess)
    # 2) anh that su tren trang chi tiet
    try:
        time.sleep(DELAY)
        for u in find_detail_images(get(detail_url).text):
            if u not in candidates:
                candidates.append(u)
    except Exception:
        pass
    # 3) thumbnail (phuong an cuoi)
    if thumb_url and thumb_url not in candidates:
        candidates.append(thumb_url)

    # Chi so sanh cac anh cung tam hinh voi thumbnail (cung ten file) de khong lay nham goc chup khac
    stem = os.path.splitext(os.path.basename(urlparse(thumb_url).path))[0] if thumb_url else ""
    same = [u for u in candidates if stem and stem in u]
    pool = same or candidates[:2]

    best = None
    for u in pool:
        im = download_image(u)
        if im and (best is None or im.width * im.height > best.width * best.height):
            best = im
    return best


# ----------------------------------------------------------------- image
def to_square(img, size=SIZE):
    """Anh lon hon size -> thu nho (giu ty le) cho vua khung.
    Anh nho hon size  -> GIU NGUYEN anh goc, bu nen trang xung quanh.
    Ket qua luon la size x size."""
    if img.mode in ("RGBA", "LA", "P"):
        img = img.convert("RGBA")
        bg = Image.new("RGB", img.size, "white")
        bg.paste(img, mask=img.split()[-1])
        img = bg
    else:
        img = img.convert("RGB")
    if img.width > size or img.height > size:
        scale = min(size / img.width, size / img.height)
        img = img.resize((max(1, round(img.width * scale)),
                          max(1, round(img.height * scale))), Image.LANCZOS)
    canvas = Image.new("RGB", (size, size), "white")
    canvas.paste(img, ((size - img.width) // 2, (size - img.height) // 2))
    return canvas


# ----------------------------------------------------------------- main logic
def process_code(code, jan, out_dir, log=print):
    result = {c: "" for c in CSV_COLUMNS}
    result["ma_nhap"] = code
    result["JAN"] = jan
    try:
        html = get(SEARCH_URL.format(q=quote(code))).text
        rows = parse_rows(html)
        if not rows:
            result["trang_thai"] = "KHONG TIM THAY"
            log(f"[{code}] khong tim thay")
            return result

        exact = [r for r in rows if norm(r["code"]) == norm(code)]
        row = exact[0] if exact else rows[0]
        status = "OK" if exact else f"GAN DUNG (co {len(rows)} ket qua, lay dong dau)"

        result.update({
            "商品コード": row["code"], "商品名": row["name"], "商品説明": row["desc"],
            "標準価格": row["price"], "link_chi_tiet": row["detail_url"],
        })

        img = best_image(row["thumb"], row["detail_url"])
        if img is None:
            status += " | KHONG TAI DUOC ANH"
        else:
            os.makedirs(out_dir, exist_ok=True)
            base = jan or row["code"] or code   # co JAN -> dat ten theo JAN
            fname = re.sub(r'[\\/:*?"<>|]', "_", base) + ".jpg"
            to_square(img).save(os.path.join(out_dir, fname), "JPEG", quality=95)
            result["file_anh"] = fname
            action = "thu nho" if max(img.width, img.height) > SIZE else "giu nguyen + bu trang"
            status += f" | anh goc {img.width}x{img.height} -> {action}"
        if jan and not jan.isdigit():
            status += " | CANH BAO: JAN co ky tu la (Excel doi sang dang 4.9E+12?)"
        result["trang_thai"] = status
        log(f"[{code}] {status}")
    except Exception as e:
        result["trang_thai"] = f"LOI: {e}"
        log(f"[{code}] LOI: {e}")
    return result


def run_batch(items, out_dir, log=print, stop=lambda: False):
    """items: list (ma, jan). jan co the la chuoi rong."""
    os.makedirs(out_dir, exist_ok=True)
    csv_path = os.path.join(out_dir, "info.csv")
    # File cu khac cot (phien ban truoc) -> doi ten de khong lech cot
    if os.path.exists(csv_path):
        with open(csv_path, encoding="utf-8-sig") as f:
            header = f.readline().strip().split(",")
        if header != CSV_COLUMNS:
            backup = os.path.join(out_dir, f"info_old_{time.strftime('%Y%m%d_%H%M%S')}.csv")
            os.rename(csv_path, backup)
            log(f"info.csv cu khac cot, da doi ten thanh {os.path.basename(backup)}")
    new_file = not os.path.exists(csv_path)
    with open(csv_path, "a", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=CSV_COLUMNS)
        if new_file:
            w.writeheader()
        for i, (code, jan) in enumerate(items, 1):
            if stop():
                log("Da dung.")
                break
            w.writerow(process_code(code, jan, out_dir, log))
            f.flush()
            if i < len(items):
                time.sleep(DELAY)
    log(f"Xong. Thong tin luu tai: {csv_path}")



# ----------------------------------------------------------------- UI
import threading
import customtkinter as ctk
from layout.widgets import action_buttons, code_input, path_field, progress_log, tool_page
from tkinter import filedialog, messagebox


class YamatoTab(ctk.CTkFrame):
    def __init__(self, master, **kwargs):
        super().__init__(master, fg_color="transparent", **kwargs)
        self.stop_flag = False
        left, right = tool_page(self, "Yamato Tool", "Tìm mã trên yamato-a.net, tải ảnh 598 × 598 và lưu 商品コード / 商品名 / 商品説明 / 標準価格 vào info.csv.")
        self.txt_input = code_input(left, "Danh sách mã", "Mỗi dòng: MÃ SẢN PHẨM, cách, JAN (có thể bỏ trống). Ví dụ: GOD-H086  4940995575885. "
                                                          "Có JAN thì ảnh đặt tên theo JAN, không có thì theo mã.",
                                    lambda text: f"{sum(bool(parse_line(line)) for line in text.splitlines()):,} mã")
        self.entry_dir = path_field(left, 4, "Thư mục lưu", self.browse_dir, value=os.path.join(os.path.expanduser("~"), "yamato_output"))
        self.btn_start, self.btn_stop, _ = action_buttons(left, 5, "Bắt đầu", self.start, ("Dừng", self.stop), ("Mở thư mục", self.open_dir))
        self.btn_stop.configure(state="disabled")

        self.lbl_progress, self.progress, self.txt_log = progress_log(right, 0, "Dán mã vào ô bên trái để bắt đầu.", font=("Consolas", 12))

    # ------------------------------------------------------------ helpers
    def ui(self, fn, *args):
        self.after(0, lambda: fn(*args))

    def log(self, text):
        self.ui(self._log, text)

    def _log(self, text):
        self.txt_log.add(text)

    def set_progress(self, i, n):
        self.progress.set(i / n if n else 0)
        self.lbl_progress.configure(text=f"{i:,} / {n:,} mã")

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
            messagebox.showinfo("Thông báo", "Thư mục lưu chưa tồn tại (chưa chạy lần nào).")

    def stop(self):
        self.stop_flag = True
        self.btn_stop.configure(state="disabled")
        self.log("Đang dừng sau mã hiện tại...")

    # ------------------------------------------------------------ run
    def start(self):
        items = [parse_line(l) for l in self.txt_input.get("1.0", "end").splitlines()]
        items = [it for it in items if it]
        if not items:
            messagebox.showwarning("Cảnh báo", "Vui lòng nhập ít nhất 1 mã!")
            return
        out_dir = self.entry_dir.get().strip()
        if not out_dir:
            messagebox.showwarning("Cảnh báo", "Vui lòng chọn thư mục lưu!")
            return
        self.stop_flag = False
        self.btn_start.configure(state="disabled", text="Đang chạy...")
        self.btn_stop.configure(state="normal")
        self.txt_log.clear()
        self.set_progress(0, len(items))
        self.log(f"===== Bắt đầu {len(items)} mã → {out_dir} =====")

        done = {"n": 0}

        def log(msg):
            if msg.startswith("["):        # 1 line per finished code
                done["n"] += 1
                self.ui(self.set_progress, done["n"], len(items))
            self.log(msg)

        def work():
            try:
                run_batch(items, out_dir, log, lambda: self.stop_flag)
            except Exception as e:
                err = f"{type(e).__name__}: {e}"
                self.log(f"LỖI: {err}")
                if isinstance(e, PermissionError):
                    err += "\n\nHãy đóng info.csv nếu đang mở trong Excel."
                self.ui(messagebox.showerror, "Lỗi", err)
            finally:
                self.after(0, lambda: (self.btn_start.configure(state="normal", text="Bắt đầu"),
                                       self.btn_stop.configure(state="disabled")))

        threading.Thread(target=work, daemon=True).start()
