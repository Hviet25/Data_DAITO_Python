"""TASK - Rakuten URL (logic from Rakuten_JAN_URL_Checker.ipynb).

Input file (.xlsx / .xls / .csv) with a 'product_jan' column. Each JAN -> Rakuten product page URL
https://product.rakuten.co.jp/product/-/<md5("1001000" + JAN)>/ ; the page is opened and the URL counts as
valid only when its <title> holds a product name. Adds 'productUrlPC' + 'productName' and saves the output.
The notebook used aiohttp; here 20 requests threads do the same work (no extra compiled package to install).
"""
import hashlib
import random
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

import requests
import pandas as pd
import customtkinter as ctk
from tkinter import filedialog, messagebox

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
                  "Chrome/120.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "ja,en-US;q=0.9,en;q=0.8",
    "Accept-Encoding": "gzip, deflate",   # no "br": requests cannot decode brotli without an extra package
    "Connection": "keep-alive",
}
CONCURRENCY = 20          # 15-25 is stable; higher gets blocked
TIMEOUT = (6, 25)         # connect, read - Rakuten takes ~10s to answer each product page
MAX_RETRIES = 2
READ_BYTES = 32768        # the <title> is in the first 32KB
NOT_FOUND_TEXT = "お探しのページは見つかりませんでした"
EMPTY_TITLES = ("価格比較 - 商品価格ナビ", "商品価格ナビ")

_local = threading.local()


def _session():
    s = getattr(_local, "session", None)
    if s is None:
        s = _local.session = requests.Session()
        s.headers.update(HEADERS)
    return s


def clean_jan(value):
    jan = str(value).strip()
    if not jan or jan.lower() in ("nan", "none"):
        return ""
    if re.fullmatch(r"\d+\.0", jan):   # 4901234567890.0 (number cell)
        jan = jan[:-2]
    return jan


def jan_to_url(jan):
    jan = clean_jan(jan)
    if not jan:
        return ""
    md5 = hashlib.md5(("1001000" + jan).encode("utf-8")).hexdigest()
    return f"https://product.rakuten.co.jp/product/-/{md5}/"


def extract_title(text):
    """Clean <title>, without the 【楽天市場】 prefix; "" when the page has no product name."""
    if "<title>" not in text:
        return ""
    try:
        name = text.split("<title>", 1)[1].split("</title>", 1)[0]
        name = name.split("|")[0].strip()
        if name.startswith("【楽天市場】"):
            name = name[len("【楽天市場】"):].strip()
        if not name or name in EMPTY_TITLES:
            return ""
        return name
    except Exception:
        return ""


def _read_head(resp):
    buf = b""
    for chunk in resp.iter_content(8192):
        buf += chunk
        if len(buf) >= READ_BYTES or b"</title>" in buf:
            break
    return buf.decode("utf-8", errors="ignore")


def check_jan(jan, stop=lambda: False):
    """-> (status, url, name). status: OK / NOT_FOUND / ERROR / STOPPED."""
    url = jan_to_url(jan)
    if not url:
        return "NOT_FOUND", "", ""
    error = ""
    for attempt in range(MAX_RETRIES + 1):
        if stop():
            return "STOPPED", "", ""
        try:
            with _session().get(url, timeout=TIMEOUT, allow_redirects=True, stream=True) as resp:
                if resp.status_code == 404:
                    return "NOT_FOUND", "", ""
                if resp.status_code != 200:
                    raise RuntimeError(f"HTTP {resp.status_code}")
                text = _read_head(resp)
            if NOT_FOUND_TEXT in text:
                return "NOT_FOUND", "", ""
            name = extract_title(text)
            return ("OK", url, name) if name else ("NOT_FOUND", "", "")
        except Exception as e:
            error = str(e)
            if attempt < MAX_RETRIES:
                time.sleep(0.8 + random.random())
    return "ERROR", "", error


class RakutenTab(ctk.CTkFrame):
    def __init__(self, master, **kwargs):
        super().__init__(master, fg_color="transparent", **kwargs)

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)
        self.stop_flag = False

        self.io_card = ctk.CTkFrame(self, corner_radius=12)
        self.io_card.grid(row=0, column=0, padx=20, pady=(20, 10), sticky="ew")
        self.io_card.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(self.io_card, text="File Input:", font=ctk.CTkFont(weight="bold")
                     ).grid(row=0, column=0, padx=15, pady=(15, 8), sticky="w")
        self.entry_input = ctk.CTkEntry(
            self.io_card, placeholder_text="Chọn file dữ liệu đầu vào có cột 'product_jan' (.xlsx, .xls, .csv)...",
            height=36, corner_radius=8)
        self.entry_input.grid(row=0, column=1, padx=(0, 10), pady=(15, 8), sticky="ew")
        self.btn_browse_input = ctk.CTkButton(self.io_card, text="Duyệt...", width=90, height=36, corner_radius=8,
                                              command=self.browse_input)
        self.btn_browse_input.grid(row=0, column=2, padx=(0, 15), pady=(15, 8))

        ctk.CTkLabel(self.io_card, text="File Output:", font=ctk.CTkFont(weight="bold")
                     ).grid(row=1, column=0, padx=15, pady=(8, 15), sticky="w")
        self.entry_output = ctk.CTkEntry(self.io_card, placeholder_text="Chọn đường dẫn và vị trí lưu file kết quả...",
                                         height=36, corner_radius=8)
        self.entry_output.grid(row=1, column=1, padx=(0, 10), pady=(8, 15), sticky="ew")
        self.btn_browse_output = ctk.CTkButton(self.io_card, text="Duyệt...", width=90, height=36, corner_radius=8,
                                               command=self.browse_output)
        self.btn_browse_output.grid(row=1, column=2, padx=(0, 15), pady=(8, 15))

        self.action_card = ctk.CTkFrame(self, corner_radius=12)
        self.action_card.grid(row=1, column=0, padx=20, pady=(10, 20), sticky="nsew")
        self.action_card.grid_columnconfigure(0, weight=1)
        self.action_card.grid_rowconfigure(2, weight=1)

        bar = ctk.CTkFrame(self.action_card, fg_color="transparent")
        bar.grid(row=0, column=0, padx=15, pady=(15, 8), sticky="ew")
        bar.grid_columnconfigure(0, weight=1)
        self.btn_start = ctk.CTkButton(bar, text="Bắt Đầu Xử Lý", font=ctk.CTkFont(size=14, weight="bold"),
                                       height=42, corner_radius=8, fg_color="#2b8a3e", hover_color="#1b5e20",
                                       command=self.start_thread)
        self.btn_start.grid(row=0, column=0, sticky="ew")
        self.btn_stop = ctk.CTkButton(bar, text="■ Dừng", width=100, height=42, corner_radius=8,
                                      font=ctk.CTkFont(size=14, weight="bold"), fg_color="gray45",
                                      hover_color="gray35", state="disabled", command=self.stop)
        self.btn_stop.grid(row=0, column=1, padx=(10, 0))

        prog = ctk.CTkFrame(self.action_card, fg_color="transparent")
        prog.grid(row=1, column=0, padx=15, pady=(0, 8), sticky="ew")
        prog.grid_columnconfigure(0, weight=1)
        self.progress = ctk.CTkProgressBar(prog, height=10)
        self.progress.set(0)
        self.progress.grid(row=0, column=0, sticky="ew")
        self.lbl_progress = ctk.CTkLabel(prog, text="", text_color=("gray45", "gray60"), width=220, anchor="e")
        self.lbl_progress.grid(row=0, column=1, padx=(10, 0))

        self.log_box = ctk.CTkTextbox(self.action_card, corner_radius=8, border_width=1, border_color="gray30")
        self.log_box.grid(row=2, column=0, padx=15, pady=(0, 15), sticky="nsew")


    def browse_input(self):
        filename = filedialog.askopenfilename(
            title="Chọn file dữ liệu đầu vào",
            filetypes=[("Excel Files", "*.xlsx *.xls"), ("CSV Files", "*.csv"), ("All Files", "*.*")])
        if filename:
            self.entry_input.delete(0, "end")
            self.entry_input.insert(0, filename)
            self.log_box.delete("1.0", "end")

    def browse_output(self):
        filename = filedialog.asksaveasfilename(
            title="Chọn vị trí lưu file kết quả", defaultextension=".xlsx",
            filetypes=[("Excel Files", "*.xlsx"), ("CSV Files", "*.csv")])
        if filename:
            self.entry_output.delete(0, "end")
            self.entry_output.insert(0, filename)

    def log(self, message):
        self.after(0, lambda: (self.log_box.insert("end", message + "\n"), self.log_box.see("end")))

    def set_progress(self, done, total, ok):
        self.progress.set(done / total if total else 0)
        self.lbl_progress.configure(text=f"{done}/{total}  |  Có URL: {ok}")

    def stop(self):
        self.stop_flag = True
        self.btn_stop.configure(state="disabled")
        self.log(">>> Đang dừng... (kết quả đã kiểm tra vẫn được lưu)")

    def start_thread(self):
        input_path = self.entry_input.get().strip()
        output_path = self.entry_output.get().strip()
        if not input_path or not output_path:
            messagebox.showwarning("Cảnh báo", "Vui lòng chọn đầy đủ file Input và nơi lưu Output!")
            return
        self.stop_flag = False
        self.btn_start.configure(state="disabled", text="Đang xử lý...")
        self.btn_stop.configure(state="normal")
        self.log_box.delete("1.0", "end")
        self.set_progress(0, 0, 0)
        threading.Thread(target=self.process_data, args=(input_path, output_path), daemon=True).start()

    def process_data(self, input_path, output_path):
        self.log(">>> Đang đọc file input...")
        try:
            if input_path.lower().endswith(".csv"):
                df = pd.read_csv(input_path, dtype=str)
            else:
                df = pd.read_excel(input_path, dtype=str)

            if "product_jan" not in df.columns:
                self.log("[LỖI] File không chứa cột 'product_jan'!")
                self.after(0, lambda: messagebox.showerror("Lỗi", "Cột 'product_jan' không tồn tại trong file!"))
                return

            df["productUrlPC"] = ""
            df["productName"] = ""
            jans = {}                                  # JAN -> [row index]; each JAN is checked once
            for idx, value in df["product_jan"].items():
                jan = clean_jan(value)
                if jan:
                    jans.setdefault(jan, []).append(idx)

            total = len(jans)
            self.log(f"Số dòng: {len(df)}  |  JAN cần kiểm tra: {total}  |  Concurrency: {CONCURRENCY}")
            start = time.time()
            done = ok = 0
            errors = []
            stopped = lambda: self.stop_flag
            with ThreadPoolExecutor(max_workers=CONCURRENCY) as pool:
                futures = {pool.submit(check_jan, jan, stopped): jan for jan in jans}
                for fut in as_completed(futures):
                    jan = futures[fut]
                    status, url, name = fut.result()
                    done += 1
                    if status == "OK":
                        ok += 1
                        for idx in jans[jan]:
                            df.at[idx, "productUrlPC"] = url
                            df.at[idx, "productName"] = name
                    elif status == "ERROR":
                        errors.append((jan, name))
                    if done % 10 == 0 or done == total:
                        self.after(0, self.set_progress, done, total, ok)
                    if done % 50 == 0 or done == total:
                        self.log(f"  {done}/{total} | OK: {ok}")

            elapsed = time.time() - start
            checked = done - sum(1 for f in futures if f.result()[0] == "STOPPED")
            self.after(0, self.set_progress, done, total, ok)
            if self.stop_flag:
                self.log(f"\n>>> ĐÃ DỪNG sau {checked}/{total} JAN.")
            self.log(f"\nXong trong {elapsed:.1f}s")
            self.log(f"Có URL hợp lệ : {ok}")
            self.log(f"Không tồn tại : {checked - ok - len(errors)}")
            if errors:
                self.log(f"Lỗi mạng (không kiểm tra được, nên chạy lại): {len(errors)}")
                for jan, err in errors[:30]:
                    self.log(f"  {jan} -> {err}")
                if len(errors) > 30:
                    self.log(f"  ... và {len(errors) - 30} JAN khác")

            self.log(">>> Đang ghi dữ liệu xuất file...")
            if output_path.lower().endswith(".csv"):
                df.to_csv(output_path, index=False, encoding="utf-8-sig")
            else:
                df.to_excel(output_path, index=False)

            self.log(f"Hoàn thành! File đã lưu tại: {output_path}")
            self.after(0, lambda: messagebox.showinfo("Thành công", f"Đã lưu kết quả: {ok}/{total} JAN có URL."))

        except PermissionError:
            self.log("[LỖI] Không ghi được file output - hãy đóng file nếu đang mở trong Excel.")
            self.after(0, lambda: messagebox.showerror("Lỗi", "Không ghi được file output. Hãy đóng file nếu đang mở."))
        except Exception as e:
            self.log(f"[LỖI HỆ THỐNG] {e}")
            self.after(0, lambda err=e: messagebox.showerror("Lỗi hệ thống", str(err)))

        finally:
            self.after(0, lambda: (self.btn_start.configure(state="normal", text="Bắt Đầu Xử Lý"),
                                   self.btn_stop.configure(state="disabled")))
