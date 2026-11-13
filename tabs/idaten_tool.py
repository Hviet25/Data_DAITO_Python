import io
import json
import os
import re
import sys
import threading
import time
import unicodedata
import tkinter as tk
from tkinter import filedialog, messagebox
from urllib.parse import parse_qs, quote, urlparse
import customtkinter as ctk
import pandas as pd
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
from PIL import Image, ImageCms
from selenium import webdriver
from selenium.common.exceptions import TimeoutException
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait
from tabs.authority import Authority

# ----------------------------------------------------------------------
# Cấu hình độ an toàn dữ liệu
# ----------------------------------------------------------------------
STABLE_INTERVAL = 0.3        # giây giữa 2 lần đọc để xác nhận trang đã ổn định (tăng = chắc hơn, chậm hơn)
MAX_CONSECUTIVE_ERRORS = 15  # quá số lỗi liên tiếp này thì dừng, tránh chạy hết danh sách với trình duyệt hỏng
AUTOSAVE_EVERY = 200         # lưu file tạm sau mỗi N sản phẩm (crawl comment)
VERIFY_BY_RELOAD = True      # Trang không hiện mã/JAN: xác minh bằng tải lại độc lập, các lần đọc phải giống nhau
IDENTITY_RETRIES = 2         # số lần tải lại khi chưa xác minh được trang
REQUEST_DELAY = 0.2          # nghỉ giữa các sản phẩm (giây), tránh dồn request làm server trả nhầm trang
CACHE_CLEAR_EVERY = 200      # xoá cache trình duyệt (giữ nguyên đăng nhập) sau mỗi N sản phẩm
IMAGE_DOWNLOAD_ATTEMPTS = 4  # [MỚI] số lần thử tải 1 ảnh khi gặp lỗi mạng/máy chủ
IMAGE_RETRY_BACKOFF = 1.5    # [MỚI] chờ 1.5s, 3s, 6s... giữa các lần thử
IMAGE_DELAY = 0.15           # [MỚI] nghỉ giữa các ảnh để máy chủ ảnh không ngắt kết nối vì dồn request
ILLEGAL_EXCEL_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")


class SessionExpiredError(Exception):
    """Phiên đăng nhập hết hạn (bị chuyển về trang login)."""


# JS đọc TOÀN BỘ dữ liệu sản phẩm trong 1 lần chạy (1 ảnh chụp DOM duy nhất)
# nên tên / giá / spec luôn thuộc cùng một trạng thái trang.
JS_PRODUCT = r"""
const norm = s => (s || '').normalize('NFKC');
const flat = s => norm(s).replace(/\s+/g, ' ').trim();
const strip = s => norm(s).toUpperCase().replace(/[\s\u002D\u2010-\u2015\u2212]/g, '');

const nameEl = document.querySelector('.titSec01 p.tit02');
const makerEl = document.querySelector('.titSec01 p.tit01');

let best = null, first = null, count = 0;
document.querySelectorAll('[class*="explanationSec01"] tr').forEach(tr => {
    const th = tr.querySelector('th');
    const td = tr.querySelector('td');
    if (!th || !td) return;
    const label = norm(th.textContent).replace(/\s+/g, '');
    if (label.indexOf('仕切価格') === -1) return;
    count++;
    const cell = td.querySelector('div');
    let text = cell ? flat(cell.textContent) : '';
    if (!/\d/.test(text)) text = flat(td.textContent);
    const item = {label: label, text: text};
    if (!first) first = item;
    if (!best && label.indexOf('税抜') !== -1) best = item;
});
const pick = best || first;

let spec = null;
const h3 = Array.from(document.querySelectorAll('h3')).find(h => h.textContent.indexOf('スペック情報') !== -1);
if (h3) {
    let sib = h3.nextElementSibling;
    while (sib && !(sib.tagName === 'DIV' && sib.className.indexOf('divTableSpec01') !== -1)) {
        sib = sib.nextElementSibling;
    }
    if (sib) {
        spec = Array.from(sib.querySelectorAll('tr')).map(tr => {
            const th = tr.querySelector('th');
            const td = tr.querySelector('td');
            return [th ? th.innerText.trim() : '', td ? td.innerText.trim() : ''];
        });
    }
}

const code = arguments[0] || '';
const jan = String(arguments[1] || '').replace(/\D/g, '');
const bodyText = strip(document.body ? document.body.innerText : '');
return {
    url: location.href,
    name: nameEl ? nameEl.textContent.trim() : '',
    maker: makerEl ? makerEl.textContent.trim() : '',
    price_text: pick ? pick.text : '',
    price_label: pick ? pick.label : '',
    price_rows: count,
    price_exact: !!best,
    spec: spec,
    code_in_page: strip(code).length >= 6 && bodyText.indexOf(strip(code)) !== -1,
    jan_in_page: jan.length >= 8 && bodyText.indexOf(jan) !== -1
};
"""

JS_IMAGES = r"""
return Array.from(
    document.querySelectorAll('#jcarouselH li img.itemImgMaxWH111')
).map(img =>
    img.currentSrc || img.src ||
    img.getAttribute('data-src') ||
    img.getAttribute('data-original') || ''
);
"""


class IdatenTab(ctk.CTkFrame):
    def __init__(self, master, **kwargs):
        super().__init__(master, fg_color="transparent", **kwargs)

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)

        self.SRGB_PROFILE = ImageCms.createProfile("sRGB")
        self.width = 598
        self.height = 598
        self.driver = None
        self.session = None

        self.login_card = ctk.CTkFrame(self, corner_radius=12)
        self.login_card.grid(row=0, column=0, padx=20, pady=(20, 10), sticky="ew")
        self.login_card.grid_columnconfigure((1, 3), weight=1)

        ctk.CTkLabel(self.login_card, text="IDATEN ID:", font=ctk.CTkFont(weight="bold")).grid(row=0, column=0, padx=(15, 5), pady=(15, 8), sticky="w")
        self.entry_id = ctk.CTkEntry(self.login_card, placeholder_text="Nhập ID...", height=36, corner_radius=8)
        self.entry_id.grid(row=0, column=1, padx=5, pady=(15, 8), sticky="ew")

        ctk.CTkLabel(self.login_card, text="Password:", font=ctk.CTkFont(weight="bold")).grid(row=0, column=2, padx=(15, 5), pady=(15, 8), sticky="w")
        self.entry_pass = ctk.CTkEntry(self.login_card, placeholder_text="Nhập mật khẩu...", show="*", height=36, corner_radius=8)
        self.entry_pass.grid(row=0, column=3, padx=5, pady=(15, 8), sticky="ew")

        self.btn_send_credentials = ctk.CTkButton(
            self.login_card,
            text="1. Gửi ID & Pass",
            font=ctk.CTkFont(weight="bold"),
            height=36,
            corner_radius=8,
            fg_color="#1f6aa5",
            command=self.start_step1_thread
        )
        self.btn_send_credentials.grid(row=0, column=4, padx=(10, 15), pady=(15, 8))

        ctk.CTkLabel(self.login_card, text="Mã OTP:", font=ctk.CTkFont(weight="bold")).grid(row=1, column=0, padx=(15, 5), pady=(8, 15), sticky="w")
        self.entry_otp = ctk.CTkEntry(self.login_card, placeholder_text="Nhập mã OTP...", state="disabled", height=36, corner_radius=8)
        self.entry_otp.grid(row=1, column=1, padx=5, pady=(8, 15), sticky="ew")

        self.btn_send_otp = ctk.CTkButton(
            self.login_card,
            text="2. Xác nhận OTP",
            font=ctk.CTkFont(weight="bold"),
            height=36,
            corner_radius=8,
            fg_color="#2b8a3e",
            hover_color="#1b5e20",
            state="disabled",
            command=self.start_step2_thread
        )
        self.btn_send_otp.grid(row=1, column=2, columnspan=3, padx=(10, 15), pady=(8, 15), sticky="ew")

        self.io_card = ctk.CTkFrame(self, corner_radius=12)
        self.io_card.grid(row=1, column=0, padx=20, pady=5, sticky="ew")
        self.io_card.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(self.io_card, text="File Excel danh sách:", font=ctk.CTkFont(weight="bold")).grid(row=0, column=0, padx=15, pady=(15, 8), sticky="w")
        self.entry_excel = ctk.CTkEntry(self.io_card, placeholder_text="Chọn đường dẫn file .xlsx / .xls...", height=36, corner_radius=8)
        self.entry_excel.grid(row=0, column=1, padx=(0, 10), pady=(15, 8), sticky="ew")
        self.btn_excel = ctk.CTkButton(self.io_card, text="Duyệt...", width=90, height=36, corner_radius=8, command=self.browse_excel)
        self.btn_excel.grid(row=0, column=2, padx=(0, 15), pady=(15, 8))

        ctk.CTkLabel(self.io_card, text="Thư mục lưu kết quả:", font=ctk.CTkFont(weight="bold")).grid(row=1, column=0, padx=15, pady=(8, 15), sticky="w")
        self.entry_out = ctk.CTkEntry(self.io_card, placeholder_text="Chọn thư mục xuất dữ liệu...", height=36, corner_radius=8)
        self.entry_out.grid(row=1, column=1, padx=(0, 10), pady=(8, 15), sticky="ew")
        self.btn_out = ctk.CTkButton(self.io_card, text="Duyệt...", width=90, height=36, corner_radius=8, command=self.browse_output)
        self.btn_out.grid(row=1, column=2, padx=(0, 15), pady=(8, 15))

        self.tabview = ctk.CTkTabview(self, corner_radius=12)
        self.tabview.grid(row=2, column=0, padx=20, pady=(10, 20), sticky="nsew")

        self.tab_image = self.tabview.add("Lấy Ảnh")
        self.tab_comment = self.tabview.add("Lấy Comment")

        self.tab_image.grid_columnconfigure(1, weight=1)
        self.tab_image.grid_rowconfigure(1, weight=1)

        img_control_frame = ctk.CTkFrame(self.tab_image, fg_color="transparent")
        img_control_frame.grid(row=0, column=0, columnspan=2, padx=10, pady=(10, 5), sticky="ew")

        ctk.CTkLabel(img_control_frame, text="Đặt tên file theo:", font=ctk.CTkFont(weight="bold")).pack(side="left", padx=(5, 10))
        self.combo_mode = ctk.CTkComboBox(img_control_frame, values=["jan", "shohin_code"], height=36, width=160, corner_radius=8)
        self.combo_mode.set("jan")
        self.combo_mode.pack(side="left", padx=5)

        self.btn_start = ctk.CTkButton(
            img_control_frame,
            text="Lấy Ảnh",
            font=ctk.CTkFont(size=14, weight="bold"),
            height=36,
            corner_radius=8,
            fg_color="#1f6aa5",
            hover_color="#144870",
            state="disabled",
            command=self.start_crawling_thread
        )
        self.btn_start.pack(side="right", padx=5)

        self.txt_log = ctk.CTkTextbox(self.tab_image, corner_radius=8, border_width=1, border_color="gray30")
        self.txt_log.grid(row=1, column=0, columnspan=2, padx=10, pady=(5, 10), sticky="nsew")

        self.tab_comment.grid_columnconfigure(0, weight=1)
        self.tab_comment.grid_rowconfigure(1, weight=1)

        comment_control_frame = ctk.CTkFrame(self.tab_comment, fg_color="transparent")
        comment_control_frame.grid(row=0, column=0, padx=10, pady=(10, 5), sticky="ew")

        self.btn_comment_start = ctk.CTkButton(
            comment_control_frame,
            text="Lấy Comment",
            font=ctk.CTkFont(size=14, weight="bold"),
            height=36,
            corner_radius=8,
            fg_color="#2b8a3e",
            hover_color="#1b5e20",
            state="disabled",
            command=self.start_comment_crawling_thread
        )
        self.btn_comment_start.pack(side="left", padx=5)

        self.txt_comment_log = ctk.CTkTextbox(self.tab_comment, corner_radius=8, border_width=1, border_color="gray30")
        self.txt_comment_log.grid(row=1, column=0, padx=10, pady=(5, 10), sticky="nsew")

        Authority.add(self, 3, "Tyler")

    # ------------------------------------------------------------------
    # Tiện ích UI / dữ liệu
    # ------------------------------------------------------------------
    def browse_excel(self):
        file_path = filedialog.askopenfilename(filetypes=[("Excel Files", "*.xlsx *.xls")])
        if file_path:
            self.entry_excel.delete(0, "end")
            self.entry_excel.insert(0, file_path)

    def browse_output(self):
        folder_path = filedialog.askdirectory()
        if folder_path:
            self.entry_out.delete(0, "end")
            self.entry_out.insert(0, folder_path)

    def log(self, text):
        self.txt_log.insert("end", text + "\n")
        self.txt_log.see("end")

    def log_comment(self, text):
        self.txt_comment_log.insert("end", text + "\n")
        self.txt_comment_log.see("end")

    @staticmethod
    def cell(row, col):
        """Đọc ô Excel thành chuỗi sạch (không bao giờ trả về 'nan')."""
        value = row.get(col, "")
        if value is None:
            return ""
        text = str(value).strip()
        return "" if text.lower() == "nan" else text

    @staticmethod
    def require_columns(df, columns):
        missing = [c for c in columns if c not in df.columns]
        if missing:
            raise ValueError(f"File Excel thiếu cột: {', '.join(missing)}")

    @staticmethod
    def has_digit(text):
        return bool(re.search(r"\d", text or ""))

    @staticmethod
    def clean_excel_text(text):
        """Bỏ ký tự điều khiển mà Excel không cho phép (tránh lỗi khi lưu file)."""
        if text is None:
            return None
        return ILLEGAL_EXCEL_CHARS.sub("", text)

    @staticmethod
    def save_excel_safe(df, path):
        """Lưu Excel; nếu file đang mở trong Excel thì lưu sang tên khác thay vì mất dữ liệu."""
        try:
            df.to_excel(path, index=False)
            return path
        except PermissionError:
            alt = os.path.splitext(path)[0] + f"_{time.strftime('%Y%m%d_%H%M%S')}.xlsx"
            df.to_excel(alt, index=False)
            return alt

    # ------------------------------------------------------------------
    # Bước 1: gửi ID & Password
    # ------------------------------------------------------------------
    @staticmethod
    def mount_retry(session):
        """[MỚI] Tự thử lại ở tầng kết nối (bị reset, 429/5xx) và dùng lại kết nối có kiểm soát."""
        kwargs = dict(total=2, connect=2, read=2, status=2, backoff_factor=1.0,
                      status_forcelist=(429, 500, 502, 503, 504), respect_retry_after_header=True)
        try:
            retry = Retry(allowed_methods=frozenset(["GET"]), **kwargs)
        except TypeError:                      # urllib3 bản cũ
            retry = Retry(method_whitelist=frozenset(["GET"]), **kwargs)
        adapter = HTTPAdapter(max_retries=retry, pool_connections=4, pool_maxsize=4)
        session.mount("https://", adapter)
        session.mount("http://", adapter)

    def build_driver(self):
        """Tạo 1 trình duyệt Chrome headless."""
        options = Options()
        options.page_load_strategy = "eager"

        options.add_argument("--headless=new")
        options.add_argument("--no-sandbox")
        options.add_argument("--disable-dev-shm-usage")
        options.add_argument("--disable-gpu")
        options.add_argument("--window-size=1920,1080")

        def resource_path(relative_path):
            if getattr(sys, "frozen", False):
                base_path = sys._MEIPASS
            else:
                base_path = os.path.dirname(
                    os.path.dirname(os.path.abspath(__file__))
                )
            return os.path.join(base_path, relative_path)

        driver_path = resource_path(os.path.join("driver", "chromedriver.exe"))

        if os.path.exists(driver_path):
            driver = webdriver.Chrome(service=Service(driver_path), options=options)
        else:
            # No bundled driver: Selenium Manager finds/downloads the ChromeDriver that matches
            # the installed Chrome (needs internet the first time, then cached).
            driver = webdriver.Chrome(options=options)
        driver.set_page_load_timeout(60)
        return driver

    def start_step1_thread(self):
        user_id = self.entry_id.get().strip()
        user_pass = self.entry_pass.get().strip()

        if not user_id or not user_pass:
            messagebox.showerror("Lỗi", "Vui lòng nhập đầy đủ ID và Mật khẩu!")
            return

        self.btn_send_credentials.configure(state="disabled", text="Đang gửi...")
        threading.Thread(target=self.run_step1, args=(user_id, user_pass), daemon=True).start()

    def run_step1(self, user_id, user_pass):
        try:
            self.driver = self.build_driver()

            self.after(0, lambda: self.log("Đang mở URL đăng nhập Idaten..."))
            self.driver.get("https://www.idaten.ne.jp/portal/EOCCAK001_login.html?UnifyId=1")

            self.after(0, lambda: self.log("Đang nhập ID..."))
            WebDriverWait(self.driver, 20).until(EC.presence_of_element_located((By.NAME, "userName"))).send_keys(user_id)
            self.driver.find_element(By.ID, "signin-button").click()

            self.after(0, lambda: self.log("Đang nhập Password..."))
            WebDriverWait(self.driver, 20).until(EC.presence_of_element_located((By.NAME, "password"))).send_keys(user_pass)
            self.driver.find_element(By.ID, "signin-button").click()

            def update_step1_success():
                self.log("Đã gửi ID & Password thành công. Vui lòng nhập mã OTP vừa nhận!")
                self.entry_otp.configure(state="normal")
                self.btn_send_otp.configure(state="normal")
                self.btn_send_credentials.configure(text="Đã gửi ID & Pass")

            self.after(0, update_step1_success)

        except Exception as e:
            err_text = f"{type(e).__name__}: {e}"
            self.after(0, lambda err=err_text: self.log(f"Lỗi Bước 1: {err}"))
            self.after(0, lambda err=err_text: messagebox.showerror("Lỗi", f"Không thể hoàn tất bước nhập ID/Pass: {err}"))
            self.after(0, lambda: self.btn_send_credentials.configure(state="normal", text="1. Gửi ID & Pass"))

    # ------------------------------------------------------------------
    # Bước 2: xác nhận OTP
    # ------------------------------------------------------------------
    def start_step2_thread(self):
        user_otp = self.entry_otp.get().strip()
        if not user_otp:
            messagebox.showerror("Lỗi", "Vui lòng nhập mã OTP!")
            return

        self.btn_send_otp.configure(state="disabled", text="Đang xác thực...")
        threading.Thread(target=self.run_step2, args=(user_otp,), daemon=True).start()

    def run_step2(self, user_otp):
        try:
            self.after(0, lambda: self.log("Đang xác thực mã OTP..."))
            WebDriverWait(self.driver, 20).until(EC.presence_of_element_located((By.ID, "otp-code"))).send_keys(user_otp)
            WebDriverWait(self.driver, 20).until(EC.element_to_be_clickable((By.ID, "signin-button"))).click()
            self.after(0, lambda: self.log("Đã xác nhận OTP, đang chờ hoàn tất đăng nhập..."))
            self.handle_optional_button()
            current_url = self.driver.current_url
            self.after(0, lambda u=current_url: self.log(f"-> URL: {u}"))

            self.session = requests.Session()
            self.mount_retry(self.session)   # [MỚI]
            cookies = self.driver.get_cookies()
            for cookie in cookies:
                self.session.cookies.set(cookie["name"], cookie["value"], domain=cookie.get("domain"), path=cookie.get("path", "/"))

            user_agent = self.driver.execute_script("return navigator.userAgent;")
            self.session.headers.update({"User-Agent": user_agent, "Referer": "https://www.idaten.ne.jp/"})

            def update_step2_success():
                self.log("ĐĂNG NHẬP THÀNH CÔNG")
                self.log(f"Session đã đồng bộ. Cookie: {len(cookies)}")
                self.log("Đăng nhập Idaten thành công! Có thể sử dụng tool.")
                self.btn_start.configure(state="normal")
                self.btn_comment_start.configure(state="normal")
                self.btn_send_otp.configure(text="Đã xác nhận OTP")

            self.after(0, update_step2_success)

        except Exception as e:
            err_text = f"{type(e).__name__}: {e}"
            self.after(0, lambda err=err_text: self.log(f"Lỗi Xác nhận OTP: {err}"))
            self.after(0, lambda err=err_text: messagebox.showerror("Lỗi OTP", f"Xác nhận OTP thất bại:\n{err}"))
            self.after(0, lambda: self.btn_send_otp.configure(state="normal", text="2. Xác nhận OTP"))

    def handle_optional_button(self):
        try:
            btn_info = WebDriverWait(self.driver, 3).until(EC.element_to_be_clickable((By.CSS_SELECTOR, ".ok-cancel-button .btn-info")))
            btn_info.click()
        except TimeoutException:
            pass
        except Exception as e:
            self.after(0, lambda err=e: self.log(f"Lỗi Trust Device: {err}"))

    # ------------------------------------------------------------------
    # Lõi đọc trang an toàn (dùng chung cho Lấy Ảnh và Lấy Comment)
    # ------------------------------------------------------------------
    def create_url(self, shohin_code):
        return (
            "https://www.idaten.ne.jp/portal/pub/prod/"
            "EOCCXX005_2detail.html/"
            "?findDataExecute-method=method"
            "&eOCCXX005E01I01.yobidasimotoKbn=1"
            f"&eOCCXX005E01I01.shohinCd={quote(shohin_code, safe='')}"
        )

    def open_product_page(self, shohin_code, retries=2):
        """
        Mở trang sản phẩm và XÁC MINH đúng trang của mã này.
        Trả về (True, "") hoặc (False, lý do). Ném SessionExpiredError nếu bị đẩy về trang login.
        """
        expected = shohin_code.strip().upper()
        last_err = ""
        for _ in range(retries + 1):
            try:
                self.driver.get(self.create_url(shohin_code))
                current = self.driver.current_url

                if "login" in current.lower() or self.driver.find_elements(By.NAME, "userName"):
                    raise SessionExpiredError(
                        "Phiên đăng nhập đã hết hạn (bị chuyển về trang đăng nhập). Hãy đăng nhập lại."
                    )

                qs = parse_qs(urlparse(current).query)
                got = (qs.get("eOCCXX005E01I01.shohinCd") or [""])[0].strip().upper()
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
        Đọc dữ liệu bằng JS cho tới khi 2 lần đọc liên tiếp GIỐNG HỆT nhau trên CÙNG một tài liệu.
        - Không giữ WebElement nên không bao giờ bị stale.
        - Dùng marker trong window để phát hiện trang bị tải lại giữa chừng.
        Trả về (dữ liệu, ổn_định). Hết thời gian: (lần đọc cuối, False).
        """
        ready = ready or (lambda d: bool(d))
        wrapped = (
            "return {m: window.__idatenMarker, "
            "d: (function(){" + script + "}).apply(null, arguments)};"
        )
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
                # Tài liệu đã bị tải lại → đo lại từ đầu trên tài liệu mới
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

    # ------------------------------------------------------------------
    # Lấy ảnh
    # ------------------------------------------------------------------
    def start_crawling_thread(self):
        excel_path = self.entry_excel.get().strip()
        output_dir = self.entry_out.get().strip()

        if not os.path.isfile(excel_path) or not os.path.exists(output_dir):
            messagebox.showerror("Lỗi", "Vui lòng chọn đúng file Excel và thư mục lưu kết quả!")
            return

        # Hai chức năng dùng chung 1 trình duyệt → không cho chạy song song
        self.btn_start.configure(state="disabled", text="Đang Crawl...")
        self.btn_comment_start.configure(state="disabled")
        threading.Thread(target=self.run_crawl, args=(excel_path, output_dir), daemon=True).start()

    def run_crawl(self, excel_path, output_dir):
        aborted = None
        try:
            image_dir = os.path.join(output_dir, "image")
            os.makedirs(image_dir, exist_ok=True)

            naming_mode = self.combo_mode.get()
            # dtype=str: giữ nguyên JAN/mã (không mất số 0 đầu, không thành "123.0")
            df = pd.read_excel(excel_path, dtype=str, keep_default_na=False)
            self.require_columns(df, ["jan", "発注番号"])

            total = len(df)
            success_products, failed_products, total_images = 0, 0, 0
            success_list, failed_list = [], []
            failed_images = []   # [MỚI] từng ảnh lỗi (để biết chính xác ảnh nào cần tải lại)
            used_names = {}      # tên file (chữ thường) -> mã đã chiếm tên đó
            consecutive_fail = 0

            def fail(jan, code, reason):
                nonlocal failed_products
                failed_products += 1
                failed_list.append({"jan": jan, "発注番号": code, "Lý do": reason})
                self.after(0, lambda r=reason: self.log(f"✗ {r}"))

            try:
                for pos, (index, row) in enumerate(df.iterrows(), start=1):
                    jan = self.cell(row, "jan")
                    shohin_code = self.cell(row, "発注番号")
                    self.after(0, lambda p=pos, j=jan, s=shohin_code: self.log(f"\n[{p}/{total}] JAN: {j} | Mã: {s}"))

                    if not shohin_code:
                        fail(jan, shohin_code, "Thiếu 発注番号")
                        continue

                    base_name = jan if naming_mode == "jan" else re.sub(r'[\\/*?:"<>|-]', "", shohin_code)
                    if not base_name:
                        fail(jan, shohin_code, "Thiếu tên file (cột jan trống)")
                        continue

                    # Chống ghi đè: hai mã khác nhau không được dùng chung tên file
                    owner = used_names.get(base_name.lower())
                    if owner is not None:
                        if owner == shohin_code:
                            self.after(0, lambda: self.log("Mã trùng dòng trước, đã xử lý rồi → bỏ qua"))
                        else:
                            fail(jan, shohin_code, f"Trùng tên file '{base_name}' với mã {owner} → không tải để tránh ghi đè")
                        continue
                    used_names[base_name.lower()] = shohin_code

                    ok, err = self.open_product_page(shohin_code)
                    if not ok:
                        fail(jan, shohin_code, err)
                        consecutive_fail += 1
                        if consecutive_fail >= MAX_CONSECUTIVE_ERRORS:
                            aborted = f"Dừng vì {MAX_CONSECUTIVE_ERRORS} lỗi liên tiếp. Kiểm tra mạng/trình duyệt/đăng nhập."
                            break
                        continue

                    raw_urls, stable = self.stable_read(JS_IMAGES, timeout=15)
                    if not raw_urls:
                        fail(jan, shohin_code, "Không tìm thấy ảnh")
                        consecutive_fail += 1
                        if consecutive_fail >= MAX_CONSECUTIVE_ERRORS:
                            aborted = f"Dừng vì {MAX_CONSECUTIVE_ERRORS} lỗi liên tiếp. Kiểm tra mạng/trình duyệt/đăng nhập."
                            break
                        continue
                    consecutive_fail = 0

                    note = ""
                    if not stable:
                        note = "Danh sách ảnh chưa ổn định, cần kiểm tra lại"
                        self.after(0, lambda n=note: self.log(f"⚠ {n}"))

                    # Bỏ URL rỗng và trùng (carousel có thể nhân bản item), giữ nguyên thứ tự
                    image_urls = []
                    for u in raw_urls:
                        if u and u not in image_urls:
                            image_urls.append(u)

                    self.after(0, lambda count=len(image_urls): self.log(f"Tìm thấy {count} ảnh"))

                    referer = self.driver.current_url
                    saved_idx = 0
                    candidate_idx = 0      # [MỚI] vị trí thật của ảnh (không tính NO IMAGE), KHÔNG dồn số khi 1 ảnh lỗi
                    image_errors = []      # [MỚI] (tên file, url, lý do) của ảnh lỗi sau khi đã thử lại

                    for image_url in image_urls:
                        try:
                            if "noimage.jpg" in image_url.lower():
                                self.after(0, lambda: self.log("  - Bỏ qua NO IMAGE"))
                                continue

                            # Ảnh lỗi để TRỐNG đúng số của nó, các ảnh sau giữ nguyên số
                            filename = f"{base_name}.jpg" if candidate_idx == 0 else f"{base_name}_{candidate_idx}.jpg"
                            candidate_idx += 1
                            filepath = os.path.join(image_dir, filename)

                            ok_img, reason = self.download_and_process_image(image_url, filepath, referer)
                            if ok_img:
                                saved_idx += 1
                                self.after(0, lambda fn=filename: self.log(f"Đã lưu: {fn}"))
                            else:
                                image_errors.append((filename, image_url, reason))
                                self.after(0, lambda fn=filename, r=reason: self.log(f"✗ Tải thất bại {fn}: {r}"))

                        except Exception as e:
                            image_errors.append((f"{base_name} (ảnh #{candidate_idx})", image_url, f"{type(e).__name__}: {e}"))
                            self.after(0, lambda err=e: self.log(f"Lỗi ảnh: {type(err).__name__}: {err}"))

                        time.sleep(IMAGE_DELAY)

                    total_images += saved_idx
                    if image_errors:
                        names = ", ".join(n for n, _, _ in image_errors)
                        fail(jan, shohin_code, f"Thiếu {len(image_errors)}/{candidate_idx} ảnh ({names}); đã lưu {saved_idx}. Chạy lại bằng failed_products.xlsx")
                        for n, u, r in image_errors:
                            failed_images.append({"jan": jan, "発注番号": shohin_code, "Tên file thiếu": n, "URL": u, "Lý do": r})
                    elif saved_idx > 0:
                        success_products += 1
                        success_list.append({
                            "jan": jan, "発注番号": shohin_code,
                            "Số ảnh tải được": saved_idx, "Ghi chú": note
                        })
                    else:
                        fail(jan, shohin_code, "Tải thất bại hoặc toàn NO IMAGE")

            except SessionExpiredError as e:
                aborted = str(e)

            if success_list:
                self.save_excel_safe(pd.DataFrame(success_list), os.path.join(output_dir, "success_products.xlsx"))
            if failed_list:
                self.save_excel_safe(pd.DataFrame(failed_list), os.path.join(output_dir, "failed_products.xlsx"))
            if failed_images:
                self.save_excel_safe(pd.DataFrame(failed_images), os.path.join(output_dir, "failed_images.xlsx"))

            def log_finish():
                self.log("\n================ HOÀN TẤT ================")
                self.log(f"Tổng SP: {total} | Thành công: {success_products} | Lỗi: {failed_products} | Ảnh: {total_images}")
                if failed_images:
                    self.log(f"⚠ {len(failed_images)} ảnh tải lỗi sau khi đã thử lại → xem failed_images.xlsx, chạy lại bằng failed_products.xlsx")
                if aborted:
                    self.log(f"⚠ ĐÃ DỪNG GIỮA CHỪNG: {aborted}")
                    messagebox.showwarning("Đã dừng", aborted)

            self.after(0, log_finish)

        except Exception as e:
            err_text = f"{type(e).__name__}: {e}"
            self.after(0, lambda err=err_text: self.log(f"Lỗi trong quá trình crawl: {err}"))
        finally:
            self.after(0, lambda: self.btn_start.configure(state="normal", text="Lấy Ảnh"))
            self.after(0, lambda: self.btn_comment_start.configure(state="normal"))

    def fetch_image_bytes(self, image_url, referer):
        """
        [MỚI] Tải ảnh có thử lại. Trả về (bytes, "") hoặc (None, lý do).
        Thử lại khi: mất kết nối / timeout / HTTP 429-5xx / tải thiếu byte.
        Không thử lại khi: 403, 404... (lỗi cố định) hoặc phản hồi không phải ảnh.
        """
        last_reason = ""
        for attempt in range(1, IMAGE_DOWNLOAD_ATTEMPTS + 1):
            try:
                response = self.session.get(image_url, timeout=(10, 30), headers={"Referer": referer})

                if response.status_code in (429, 500, 502, 503, 504):
                    last_reason = f"HTTP {response.status_code}"
                elif response.status_code != 200:
                    return None, f"HTTP {response.status_code}"          # lỗi cố định → không thử lại
                else:
                    content_type = response.headers.get("Content-Type", "")
                    if "image" not in content_type.lower():
                        return None, f"Phản hồi không phải ảnh (Content-Type: {content_type or 'trống'})"
                    expected = response.headers.get("Content-Length")
                    if (expected and expected.isdigit() and not response.headers.get("Content-Encoding")
                            and len(response.content) != int(expected)):
                        last_reason = f"Tải thiếu dữ liệu ({len(response.content)}/{expected} byte)"
                    else:
                        return response.content, ""
            except requests.exceptions.RequestException as e:
                last_reason = f"{type(e).__name__}: {str(e)[:150]}"
                try:
                    self.session.close()      # bỏ các kết nối cũ có thể đã bị máy chủ ngắt, lần sau mở kết nối mới
                except Exception:
                    pass

            if attempt < IMAGE_DOWNLOAD_ATTEMPTS:
                wait = IMAGE_RETRY_BACKOFF * (2 ** (attempt - 1))
                self.after(0, lambda r=last_reason, a=attempt, w=wait: self.log(
                    f"  ⚠ {r} → thử lại lần {a + 1}/{IMAGE_DOWNLOAD_ATTEMPTS} sau {w:.1f}s"))
                time.sleep(wait)

        return None, f"Hết {IMAGE_DOWNLOAD_ATTEMPTS} lần thử: {last_reason}"

    def download_and_process_image(self, image_url, filepath, referer):
        """[MỚI] Trả về (True, "") hoặc (False, lý do)."""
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
                except Exception as e:
                    self.after(0, lambda err=e: self.log(f"ICC lỗi: {err}"))
                    img = img.convert("RGB")
            else:
                img = img.convert("RGB")

            orig_w, orig_h = img.size
            if orig_w > self.width or orig_h > self.height:
                ratio = min(self.width / orig_w, self.height / orig_h)
                resized_w = int(orig_w * ratio)
                resized_h = int(orig_h * ratio)

                img = img.resize((resized_w, resized_h), Image.LANCZOS)

            background = Image.new("RGB", (self.width, self.height), (255, 255, 255))
            x = (self.width - img.width) // 2
            y = (self.height - img.height) // 2
            background.paste(img, (x, y))

            # Ghi ra file tạm rồi đổi tên: không bao giờ để lại file ảnh ghi dở
            tmp_path = filepath + ".part"
            background.save(tmp_path, format="JPEG", quality=100, icc_profile=ImageCms.ImageCmsProfile(self.SRGB_PROFILE).tobytes())
            os.replace(tmp_path, filepath)
            return True, ""
        except Exception as e:
            return False, f"Lỗi xử lý ảnh: {type(e).__name__}: {e}"

    # ------------------------------------------------------------------
    # Lấy comment (tên SP + giá + spec)
    # ------------------------------------------------------------------
    def start_comment_crawling_thread(self):
        excel_path = self.entry_excel.get().strip()
        output_dir = self.entry_out.get().strip()

        if not os.path.isfile(excel_path):
            messagebox.showerror("Lỗi", "Vui lòng chọn đúng file Excel!")
            return

        if not os.path.exists(output_dir):
            messagebox.showerror("Lỗi", "Vui lòng chọn đúng thư mục lưu kết quả!")
            return

        if self.driver is None:
            messagebox.showerror("Lỗi", "Vui lòng đăng nhập Idaten và xác nhận OTP trước!")
            return

        self.btn_comment_start.configure(state="disabled", text="Đang Crawl Comment...")
        self.btn_start.configure(state="disabled")
        threading.Thread(target=self.run_comment_crawl, args=(excel_path, output_dir), daemon=True).start()

    def _scrape_once(self, shohin_code, jan, ignore_norm):
        """
        Đọc 1 lần: tên, giá, spec cùng đến từ một ảnh chụp ổn định của trang,
        kèm xác minh trang có đúng là sản phẩm này (qua mã 発注番号 hoặc JAN hiện trên trang).
        """
        res = {
            "name": None, "price": None, "spec": None, "url": None,
            "check": "", "spec_table_missing": False, "price_label": "",
            "verified": "", "fingerprint": None,
        }

        ok, err = self.open_product_page(shohin_code)
        if not ok:
            res["check"] = f"LỖI: {err}"
            return res

        snap, stable = self.stable_read(
            JS_PRODUCT, shohin_code, jan, timeout=10,
            ready=lambda d: bool(d and d.get("name"))
        )
        if not snap or not snap.get("name"):
            res["check"] = "LỖI: trang không có tên sản phẩm (chưa render hoặc không tìm thấy sản phẩm)"
            return res

        # Giá có thể được render trễ: nếu chưa có số thì chờ thêm tối đa 3 giây
        if not self.has_digit(snap.get("price_text")):
            snap2, _ = self.stable_read(
                JS_PRODUCT, shohin_code, jan, timeout=3,
                ready=lambda d: bool(d and d.get("name")) and self.has_digit(d.get("price_text"))
            )
            if snap2 and snap2.get("name") == snap.get("name") and self.has_digit(snap2.get("price_text")):
                snap = snap2

        verified_by = []
        if snap.get("code_in_page"):
            verified_by.append("mã")
        if snap.get("jan_in_page"):
            verified_by.append("JAN")
        res["verified"] = "+".join(verified_by)

        notes = []
        if not stable:
            notes.append("dữ liệu trang chưa ổn định")
        if snap.get("price_rows", 0) > 1 and not snap.get("price_exact"):
            notes.append(f"nhiều dòng 仕切価格 nhưng không có dòng 税抜, lấy dòng đầu: {snap.get('price_label')}")

        # Giá: ưu tiên số đứng sau ký hiệu ¥, nếu không có thì lấy số đầu tiên
        price_text = snap.get("price_text") or ""
        digits = None
        m = re.search(r"¥\s*(\d[\d,]*)", price_text)
        if m:
            digits = m.group(1)
        else:
            m = re.search(r"\d[\d,]*", price_text)
            if m:
                digits = m.group(0)
        if digits:
            res["price"] = int(digits.replace(",", ""))
        res["price_label"] = snap.get("price_label") or ""

        # Spec
        spec_rows = snap.get("spec")
        res["spec_table_missing"] = spec_rows is None
        spec_list = []
        for th_text, td_text in (spec_rows or []):
            th_norm = unicodedata.normalize("NFKC", th_text)
            if any(k in th_norm for k in ignore_norm):
                continue
            if th_text and td_text:
                spec_list.append(f"{th_text}: {td_text}")
        res["spec"] = self.clean_excel_text("\n".join(spec_list)) if spec_list else None

        res["name"] = self.clean_excel_text(snap.get("name"))
        res["url"] = snap.get("url")
        res["fingerprint"] = json.dumps([snap.get("name"), spec_rows], ensure_ascii=False)
        res["check"] = "OK" if not notes else "CHECK: " + "; ".join(notes)
        return res

    @staticmethod
    def add_note(res, note):
        """Gắn ghi chú vào cột check mà không làm mất ghi chú đã có."""
        if res["check"] == "OK":
            res["check"] = "CHECK: " + note
        elif res["check"].startswith("CHECK"):
            res["check"] += "; " + note

    def reset_page(self, level):
        """Bỏ trang hiện tại (về about:blank) rồi chờ, để lần tải sau là tải mới hoàn toàn."""
        try:
            self.driver.get("about:blank")
        except Exception:
            pass
        time.sleep(1.0 * level)

    def confirm_by_reload(self, shohin_code, jan, ignore_norm, first):
        """
        Dành cho trang KHÔNG hiện mã 発注番号 lẫn JAN: tải lại độc lập, nội dung phải giống lần đầu.
        Nếu lần đầu bị trả nhầm trang (trễ một nhịp) thì lần tải lại sẽ khác → phát hiện được.
        Trả về kết quả đã xác nhận, hoặc None nếu nội dung không ổn định.
        """
        self.reset_page(1)
        second = self._scrape_once(shohin_code, jan, ignore_norm)
        if second["check"].startswith("LỖI"):
            return None
        if second["verified"]:
            return second
        if second["fingerprint"] == first["fingerprint"]:
            second["verified"] = "tải lại 2 lần"
            return second

        # Hai lần khác nhau → đọc lần 3 để xem lần 2 có ổn định không
        self.reset_page(2)
        third = self._scrape_once(shohin_code, jan, ignore_norm)
        if third["check"].startswith("LỖI"):
            return None
        if third["verified"]:
            return third
        if third["fingerprint"] == second["fingerprint"]:
            third["verified"] = "tải lại 2 lần"
            self.add_note(third, "lần tải đầu đọc khác, đã dùng kết quả ổn định ở lần sau")
            return third
        return None

    def scrape_product(self, shohin_code, jan, ignore_norm, prev_fingerprint=None):
        """
        Xác minh đúng sản phẩm theo thứ tự:
          1) Trang hiện mã 発注番号 HOẶC JAN của dòng này (chỉ cần một trong hai) → chấp nhận ngay.
          2) Trang không hiện cả hai → tải lại độc lập, các lần đọc phải giống nhau mới chấp nhận.
          3) Nội dung thay đổi giữa các lần tải → để TRỐNG dữ liệu và báo LỖI.
        """
        res = None
        for attempt in range(IDENTITY_RETRIES + 1):
            if attempt > 0:
                self.reset_page(attempt)
            res = self._scrape_once(shohin_code, jan, ignore_norm)
            if not res["check"].startswith("LỖI"):
                break
        else:
            return res          # hết lượt vẫn lỗi tải/đọc trang

        if res["verified"]:
            return res

        if not VERIFY_BY_RELOAD:
            self.add_note(res, "trang không hiện mã/JAN nên không xác minh được")
        else:
            confirmed = self.confirm_by_reload(shohin_code, jan, ignore_norm, res)
            if confirmed is None:
                res.update({
                    "name": None, "price": None, "spec": None,
                    "check": "LỖI: nội dung trang thay đổi giữa các lần tải, không xác minh được trang đúng sản phẩm",
                })
                return res
            res = confirmed

        if res["fingerprint"] is not None and res["fingerprint"] == prev_fingerprint:
            self.add_note(res, "nội dung trùng hệt sản phẩm dòng trước")
        return res

    def run_comment_crawl(self, excel_path, output_dir):
        IGNORE_KEYWORDS = [
            "注意事項", "グリーン購入法", "VCCI",
            "PCリサイクル", "エコリーフ", "GPN(グリーン購入ネットワーク)",
            "国際エネルギースター", "PCグリーンラベル", "その他環境及び安全規格",
            "CO2排出量", "電波法備考", "電気通信事業法備考",
            "電気用品安全法(本体)", "RoHS", "J-Moss",
            "アスベスト", "環境", "電気用品安全法(付属品等)",
            "電気用品安全法(備考)", "法規関連確認日", "電波法",
            "電気通信事業法", "電気用品安全法", "法規", "エコマーク"
        ]
        ignore_norm = [unicodedata.normalize("NFKC", k) for k in IGNORE_KEYWORDS]

        output_path = os.path.join(output_dir, "idaten_spec.xlsx")
        partial_path = os.path.join(output_dir, "idaten_spec_partial.xlsx")
        df = None
        aborted = None

        try:
            df = pd.read_excel(excel_path, dtype=str, keep_default_na=False)
            self.require_columns(df, ["jan", "発注番号"])

            for col in ("spec", "price", "product_name", "page_url", "verified_by"):
                df[col] = None
            df["source_row"] = [i + 2 for i in range(len(df))]   # số dòng trong file Excel gốc (dòng 1 là tiêu đề)
            df["check"] = "CHƯA XỬ LÝ"   # dòng nào chưa chạy tới sẽ thấy rõ trong file

            total = len(df)
            consecutive_err = 0
            prev_fp = None

            try:
                for pos, (index, row) in enumerate(df.iterrows(), start=1):
                    jan = self.cell(row, "jan")
                    shohin_code = self.cell(row, "発注番号")

                    def log_item_info(p=pos, j=jan, s=shohin_code):
                        self.log_comment(f"\n[{p}/{total}]")
                        self.log_comment(f"JAN: {j}")
                        self.log_comment(f"発注番号: {s}")

                    self.after(0, log_item_info)

                    if not shohin_code:
                        df.at[index, "check"] = "LỖI: thiếu 発注番号"
                        self.after(0, lambda: self.log_comment("✗ Thiếu 発注番号"))
                        continue

                    try:
                        res = self.scrape_product(shohin_code, jan, ignore_norm, prev_fp)
                    except SessionExpiredError:
                        raise
                    except Exception as e:
                        res = {
                            "name": None, "price": None, "spec": None, "url": None,
                            "check": f"LỖI: {type(e).__name__}: {e}",
                            "spec_table_missing": False, "price_label": "",
                            "verified": "", "fingerprint": None,
                        }

                    df.at[index, "product_name"] = res["name"]
                    df.at[index, "price"] = res["price"]
                    df.at[index, "spec"] = res["spec"]
                    df.at[index, "page_url"] = res["url"]
                    df.at[index, "verified_by"] = res["verified"] or None
                    df.at[index, "check"] = res["check"]

                    def log_result(r=res):
                        if r["check"].startswith("LỖI"):
                            self.log_comment(f"✗ {r['check']}")
                        else:
                            self.log_comment(f"Tên SP: {r['name']}")
                            self.log_comment(f"Xác minh bằng: {r['verified'] or 'KHÔNG'}")
                            if r["price"] is not None:
                                self.log_comment(f"仕切価格(税抜): {r['price']:,}")
                            else:
                                self.log_comment("Không tìm thấy giá 仕切価格(税抜)")
                            if r["spec_table_missing"]:
                                self.log_comment("Không tìm thấy bảng スペック情報")
                            self.log_comment("SPEC:")
                            self.log_comment(str(r["spec"]))
                            if r["check"] != "OK":
                                self.log_comment(f"⚠ {r['check']}")
                        self.log_comment("-" * 50)

                    self.after(0, log_result)

                    if res["check"].startswith("LỖI"):
                        consecutive_err += 1
                        if consecutive_err >= MAX_CONSECUTIVE_ERRORS:
                            aborted = f"Dừng vì {MAX_CONSECUTIVE_ERRORS} lỗi liên tiếp. Kiểm tra mạng/trình duyệt/đăng nhập."
                            break
                    else:
                        consecutive_err = 0
                        prev_fp = res["fingerprint"]

                    if pos % AUTOSAVE_EVERY == 0:
                        try:
                            df.to_excel(partial_path, index=False)
                        except Exception:
                            pass

                    if pos % CACHE_CLEAR_EVERY == 0:
                        try:
                            self.driver.execute_cdp_cmd("Network.clearBrowserCache", {})
                        except Exception:
                            pass

                    time.sleep(REQUEST_DELAY)

            except SessionExpiredError as e:
                aborted = str(e)

            saved_path = self.save_excel_safe(df, output_path)

            ok_n = int((df["check"] == "OK").sum())
            chk_n = int(df["check"].str.startswith("CHECK").sum())
            err_n = int(df["check"].str.startswith("LỖI").sum())
            todo_n = int((df["check"] == "CHƯA XỬ LÝ").sum())

            def log_finish_comment():
                self.log_comment("\n================ HOÀN TẤT ================")
                self.log_comment(f"Đã lưu file: {saved_path}")
                self.log_comment(f"OK: {ok_n} | CHECK (cần xem lại): {chk_n} | LỖI: {err_n} | Chưa xử lý: {todo_n}")
                if aborted:
                    self.log_comment(f"⚠ ĐÃ DỪNG GIỮA CHỪNG: {aborted}")
                    messagebox.showwarning(
                        "Đã dừng giữa chừng",
                        f"{aborted}\n\nĐã lưu phần đã xử lý vào:\n{saved_path}\n"
                        f"Các dòng chưa chạy có cột check = 'CHƯA XỬ LÝ'."
                    )
                else:
                    messagebox.showinfo(
                        "Hoàn tất",
                        f"Crawl SPEC hoàn tất!\n\n"
                        f"Tổng: {total} | OK: {ok_n} | CHECK: {chk_n} | LỖI: {err_n}\n"
                        f"Hãy lọc cột 'check' khác OK để kiểm tra lại.\n"
                        f"File: {saved_path}"
                    )

            self.after(0, log_finish_comment)

        except Exception as e:
            err_text = f"{type(e).__name__}: {e}"
            # Có lỗi bất ngờ: vẫn cố lưu phần đã làm được
            if df is not None:
                try:
                    self.save_excel_safe(df, output_path)
                except Exception:
                    pass
            self.after(0, lambda err=err_text: self.log_comment(f"Lỗi trong quá trình crawl SPEC: {err}"))
            self.after(0, lambda err=err_text: messagebox.showerror("Lỗi", f"Crawl SPEC thất bại:\n{err}"))
        finally:
            self.after(0, lambda: self.btn_comment_start.configure(state="normal", text="Lấy Comment"))
            self.after(0, lambda: self.btn_start.configure(state="normal"))