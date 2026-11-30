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
from tkinter import filedialog, messagebox

MUTED = ("gray45", "gray60")


class YamatoTab(ctk.CTkFrame):
    def __init__(self, master, **kwargs):
        super().__init__(master, fg_color="transparent", **kwargs)
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)
        self.stop_flag = False

        header = ctk.CTkFrame(self, fg_color="transparent")
        header.grid(row=0, column=0, sticky="ew", padx=24, pady=(18, 4))
        ctk.CTkLabel(header, text="Yamato Tool",
                     font=ctk.CTkFont(family="Segoe UI", size=22, weight="bold")).pack(anchor="w")
        ctk.CTkLabel(header, text="Tìm mã trên yamato-a.net → tải ảnh 598×598 + lấy 商品コード / 商品名 / 商品説明 / "
                                  "標準価格 vào info.csv (trong thư mục lưu).  Có JAN → ảnh đặt tên theo JAN, "
                                  "không có → theo mã.",
                     font=ctk.CTkFont(family="Segoe UI", size=13), text_color=MUTED,
                     wraplength=1000, justify="left").pack(anchor="w", pady=(2, 0))

        card = ctk.CTkFrame(self, corner_radius=12)
        card.grid(row=1, column=0, sticky="ew", padx=24, pady=6)
        card.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(card, text="Mỗi dòng:  MÃ SẢN PHẨM  [dấu cách / Tab]  JAN      VD:  GOD-H086  4940995575885"
                                "      (JAN có thể bỏ trống; dán 2 cột từ Excel được)",
                     font=ctk.CTkFont(size=12, weight="bold")
                     ).grid(row=0, column=0, columnspan=3, padx=16, pady=(12, 4), sticky="w")
        self.txt_input = ctk.CTkTextbox(card, height=150, wrap="none", undo=True, border_width=1,
                                        border_color="gray40", font=ctk.CTkFont(family="Consolas", size=12))
        self.txt_input.grid(row=1, column=0, columnspan=3, padx=16, pady=(0, 8), sticky="ew")

        ctk.CTkLabel(card, text="Thư mục lưu:", font=ctk.CTkFont(size=13, weight="bold")
                     ).grid(row=2, column=0, padx=(16, 8), pady=4, sticky="w")
        self.entry_dir = ctk.CTkEntry(card, height=36, corner_radius=8)
        self.entry_dir.insert(0, os.path.join(os.path.expanduser("~"), "yamato_output"))
        self.entry_dir.grid(row=2, column=1, padx=0, pady=4, sticky="ew")
        ctk.CTkButton(card, text="Duyệt...", width=90, height=36, corner_radius=8,
                      command=self.browse_dir).grid(row=2, column=2, padx=(8, 16), pady=4)

        bar = ctk.CTkFrame(card, fg_color="transparent")
        bar.grid(row=3, column=0, columnspan=3, sticky="ew", padx=16, pady=(6, 12))
        bar.grid_columnconfigure(4, weight=1)
        bold = ctk.CTkFont(family="Segoe UI", size=13, weight="bold")
        self.btn_start = ctk.CTkButton(bar, text="▶ Bắt đầu", width=130, height=38, corner_radius=8, font=bold,
                                       fg_color="#2b8a3e", hover_color="#1b5e20", command=self.start)
        self.btn_start.grid(row=0, column=0, padx=(0, 8))
        self.btn_stop = ctk.CTkButton(bar, text="■ Dừng", width=90, height=38, corner_radius=8, font=bold,
                                      fg_color="gray45", hover_color="gray35", state="disabled",
                                      command=self.stop)
        self.btn_stop.grid(row=0, column=1, padx=(0, 8))
        ctk.CTkButton(bar, text="Mở thư mục", width=110, height=38, corner_radius=8,
                      command=self.open_dir).grid(row=0, column=2, padx=(0, 8))
        ctk.CTkButton(bar, text="Xóa log", width=90, height=38, corner_radius=8, fg_color="gray45",
                      hover_color="gray35", command=lambda: self.txt_log.delete("1.0", "end")
                      ).grid(row=0, column=3, padx=(0, 8))
        self.progress = ctk.CTkProgressBar(bar, height=10)
        self.progress.set(0)
        self.progress.grid(row=0, column=4, padx=(8, 8), sticky="ew")
        self.lbl_progress = ctk.CTkLabel(bar, text="0/0", text_color=MUTED, width=60)
        self.lbl_progress.grid(row=0, column=5)

        log_card = ctk.CTkFrame(self, corner_radius=12)
        log_card.grid(row=2, column=0, sticky="nsew", padx=24, pady=(6, 10))
        log_card.grid_columnconfigure(0, weight=1)
        log_card.grid_rowconfigure(1, weight=1)
        ctk.CTkLabel(log_card, text="Nhật ký:", font=ctk.CTkFont(weight="bold")
                     ).grid(row=0, column=0, padx=15, pady=(10, 5), sticky="w")
        self.txt_log = ctk.CTkTextbox(log_card, corner_radius=8, border_width=1, border_color="gray30",
                                      font=ctk.CTkFont(family="Consolas", size=12))
        self.txt_log.grid(row=1, column=0, padx=15, pady=(0, 15), sticky="nsew")


    # ------------------------------------------------------------ helpers
    def ui(self, fn, *args):
        self.after(0, lambda: fn(*args))

    def log(self, text):
        self.ui(self._log, text)

    def _log(self, text):
        self.txt_log.insert("end", text + "\n")
        self.txt_log.see("end")

    def set_progress(self, i, n):
        self.progress.set(i / n if n else 0)
        self.lbl_progress.configure(text=f"{i}/{n}")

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
                self.after(0, lambda: (self.btn_start.configure(state="normal", text="▶ Bắt đầu"),
                                       self.btn_stop.configure(state="disabled")))

        threading.Thread(target=work, daemon=True).start()
