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
from layout.widgets import OK_TEXT, TileRow, WrapLabel, action_buttons, path_field, progress_log, tool_page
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

        self.stop_flag = False
        left, right = tool_page(self, "Rakuten URL", "Tìm URL và tên sản phẩm Rakuten theo cột product_jan.")
        left.grid_rowconfigure(3, weight=1)
        self.entry_input = path_field(left, 0, "File input", self.browse_input, ".xlsx, .xls, .csv", first=True)
        self.entry_output = path_field(left, 1, "File output", self.browse_output, "Nơi lưu kết quả")
        WrapLabel(left, text="File input cần có cột product_jan. File output giữ nguyên các cột cũ và thêm productUrlPC, productName."
                  ).grid(row=2, column=0, padx=14, sticky="ew")
        self.btn_start, self.btn_stop = action_buttons(left, 4, "Bắt đầu xử lý", self.start_thread, ("Dừng", self.stop))
        self.btn_stop.configure(state="disabled")

        self.tiles = TileRow(right, [("total", "JAN cần kiểm tra", None, ""), ("done", "Đã kiểm tra", None, ""), ("ok", "Có URL", OK_TEXT, "")])
        self.tiles.grid(row=0, column=0, padx=14, pady=(14, 10), sticky="ew")
        self.lbl_progress, self.progress, self.log_box = progress_log(right, 1, "Chọn file input và nơi lưu output để bắt đầu.")

    def browse_input(self):
        filename = filedialog.askopenfilename(
            title="Chọn file dữ liệu đầu vào",
            filetypes=[("Excel Files", "*.xlsx *.xls"), ("CSV Files", "*.csv"), ("All Files", "*.*")])
        if filename:
            self.entry_input.delete(0, "end")
            self.entry_input.insert(0, filename)
            self.log_box.clear()

    def browse_output(self):
        filename = filedialog.asksaveasfilename(
            title="Chọn vị trí lưu file kết quả", defaultextension=".xlsx",
            filetypes=[("Excel Files", "*.xlsx"), ("CSV Files", "*.csv")])
        if filename:
            self.entry_output.delete(0, "end")
            self.entry_output.insert(0, filename)

    def log(self, message):
        self.after(0, self.log_box.add, message)

    def set_progress(self, done, total, ok):
        self.progress.set(done / total if total else 0)
        self.tiles.set(total=total, done=done, ok=ok)
        self.lbl_progress.configure(text=f"{done:,} / {total:,} JAN")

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
        self.log_box.clear()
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
            self.after(0, lambda: (self.btn_start.configure(state="normal", text="Bắt đầu xử lý"),
                                   self.btn_stop.configure(state="disabled")))
