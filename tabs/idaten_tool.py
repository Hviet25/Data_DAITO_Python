from operator import index
import os
import re
import io
import threading
from time import time
from httpx import TimeoutException
import requests
import pandas as pd
import customtkinter as ctk
from tkinter import filedialog, messagebox
from PIL import Image, ImageCms
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service
from webdriver_manager.chrome import ChromeDriverManager
from tabs.authority import Authority
import sys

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

            print("Driver path:", driver_path)
            print("Driver exists:", os.path.exists(driver_path))

            if not os.path.exists(driver_path):
                raise FileNotFoundError(f"Không tìm thấy ChromeDriver: {driver_path}")

            service = Service(driver_path)
            self.driver = webdriver.Chrome(service=service, options=options)

            # self.after(0, lambda: self.log("Đang mở URL đăng nhập Idaten..."))
            # self.driver.get("https://www.idaten.ne.jp/portal/pub/prod/EOCCXX001_list.html/?UnifyId=1&UIUserId=418340106")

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
            self.after(0, lambda: self.log(f"Lỗi Bước 1: {e}"))
            self.after(0, lambda: messagebox.showerror("Lỗi", f"Không thể hoàn tất bước nhập ID/Pass: {e}"))
            self.after(0, lambda: self.btn_send_credentials.configure(state="normal", text="1. Gửi ID & Pass"))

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
            self.after(0, lambda: self.log(f"-> URL: {self.driver.current_url}"))

            self.session = requests.Session()
            for cookie in self.driver.get_cookies():
                self.session.cookies.set(cookie["name"], cookie["value"], domain=cookie.get("domain"), path=cookie.get("path", "/"))

            user_agent = self.driver.execute_script("return navigator.userAgent;")
            self.session.headers.update({"User-Agent": user_agent, "Referer": "https://www.idaten.ne.jp/"})

            def update_step2_success():
                self.log("ĐĂNG NHẬP THÀNH CÔNG")
                self.log(f"Session đã đồng bộ. Cookie: {len(self.driver.get_cookies())}")
                self.log("Đăng nhập Idaten thành công! Có thể sử dụng tool.")
                self.btn_start.configure(state="normal")
                self.btn_comment_start.configure(state="normal")
                self.btn_send_otp.configure(text="Đã xác nhận OTP")

            self.after(0, update_step2_success)

        except Exception as e:
            self.after(0, lambda: self.log(f"Lỗi Xác nhận OTP: {e}"))
            self.after(0, lambda: messagebox.showerror("Lỗi OTP", f"Xác nhận OTP thất bại:\n{e}"))
            self.after(0, lambda: self.btn_send_otp.configure(state="normal", text="2. Xác nhận OTP"))

    def handle_optional_button(self):
        try:
            btn_info = WebDriverWait(self.driver, 3).until(EC.element_to_be_clickable((By.CSS_SELECTOR, ".ok-cancel-button .btn-info")))
            btn_info.click()
        except TimeoutException:
            pass
        except Exception as e:
            self.after(0, lambda: self.log(f"Lỗi Trust Device: {e}"))

    def start_crawling_thread(self):
        excel_path = self.entry_excel.get().strip()
        output_dir = self.entry_out.get().strip()

        if not os.path.isfile(excel_path) or not os.path.exists(output_dir):
            messagebox.showerror("Lỗi", "Vui lòng chọn đúng file Excel và thư mục lưu kết quả!")
            return

        self.btn_start.configure(state="disabled", text="Đang Crawl...")
        threading.Thread(target=self.run_crawl, args=(excel_path, output_dir), daemon=True).start()

    def create_url(self, shohin_code):
        return (
            "https://www.idaten.ne.jp/portal/pub/prod/"
            "EOCCXX005_2detail.html/"
            "?findDataExecute-method=method"
            "&eOCCXX005E01I01.yobidasimotoKbn=1"
            f"&eOCCXX005E01I01.shohinCd={shohin_code}"
        )

    def run_crawl(self, excel_path, output_dir):
        try:
            image_dir = os.path.join(output_dir, "image")
            os.makedirs(image_dir, exist_ok=True)

            naming_mode = self.combo_mode.get()
            df = pd.read_excel(excel_path)

            total = len(df)
            success_products, failed_products, total_images = 0, 0, 0
            success_list, failed_list = [], []

            for index, row in df.iterrows():
                jan = str(row["jan"]).strip()
                shohin_code = str(row["発注番号"]).strip()
                base_name = jan if naming_mode == "jan" else re.sub(r'[\\/*?:"<>|-]', "", shohin_code)
                product_downloaded = 0

                self.after(0, lambda idx=index, j=jan, s=shohin_code: self.log(f"\n[{idx + 1}/{total}] JAN: {j} | Mã: {s}"))
                current_url = self.driver.current_url
                self.after(0, lambda url_curr=current_url: self.log(f"URL hiện tại: {url_curr}"))
                url = self.create_url(shohin_code)
                self.driver.get(url)

                try:
                    WebDriverWait(self.driver, 15).until(EC.presence_of_all_elements_located( (By.CSS_SELECTOR, "#jcarouselH li img.itemImgMaxWH111")))
                    raw_urls = self.driver.execute_script(""" return Array.from( document.querySelectorAll('#jcarouselH li img.itemImgMaxWH111') ).map(img => img.currentSrc || img.src || img.getAttribute('data-src') || img.getAttribute('data-original') || '' ); """)
                except Exception as e:
                    self.after(0, lambda s=shohin_code: self.log(f"Không tìm thấy ảnh: {s}"))
                    self.after(0, lambda err=e: self.log(f"Lỗi: {type(err).__name__}: {err}"))
                    failed_products += 1
                    failed_list.append({"jan": jan, "発注番号": shohin_code})
                    continue
                image_urls = []
                for u in raw_urls:
                    if u and u not in image_urls:
                        image_urls.append(u)
                self.after(0, lambda count=len(image_urls): self.log(f"Tìm thấy {count} ảnh"))

                for i, image_url in enumerate(image_urls):
                    try:
                        if "noimage.jpg" in image_url.lower():
                            self.after(0, lambda: self.log("  - Bỏ qua NO IMAGE"))
                            continue

                        filename = (
                            f"{base_name}.jpg"
                            if i == 0
                            else f"{base_name}_{i}.jpg"
                        )

                        filepath = os.path.join(image_dir, filename)
                        success = self.download_and_process_image(image_url, filepath)

                        if success:
                            self.after(0, lambda fn=filename: self.log(f"Đã lưu: {fn}"))
                            product_downloaded += 1
                            total_images += 1
                        else:
                            self.after(0, lambda fn=filename: self.log(f"Tải thất bại: {fn}"))

                    except Exception as e:
                        self.after(0, lambda idx_i=i, err=e: self.log(f"Lỗi ảnh {idx_i}: {err}"))

                if product_downloaded > 0:
                    success_products += 1
                    success_list.append({"jan": jan, "発注番号": shohin_code, "Số ảnh tải được": product_downloaded})
                else:
                    failed_products += 1
                    failed_list.append({"jan": jan, "発注番号": shohin_code, "Lý do": "Tải thất bại hoặc toàn NO IMAGE"})

            if success_list:
                pd.DataFrame(success_list).to_excel(os.path.join(output_dir, "success_products.xlsx"), index=False)
            if failed_list:
                pd.DataFrame(failed_list).to_excel(os.path.join(output_dir, "failed_products.xlsx"), index=False)

            def log_finish():
                self.log("\n================ HOÀN TẤT ================")
                self.log(f"Tổng SP: {total} | Thành công: {success_products} | Lỗi: {failed_products} | Ảnh: {total_images}")

            self.after(0, log_finish)

        except Exception as e:
            self.after(0, lambda err=e: self.log(f"Lỗi trong quá trình crawl: {err}"))
        finally:
            self.after(0, lambda: self.btn_start.configure(state="normal", text="Lấy Ảnh"))

    def download_and_process_image(self, image_url, filepath):
        try:
            response = self.session.get(
                image_url,
                timeout=30,
                headers={
                    "Referer": self.driver.current_url,
                    "User-Agent": self.driver.execute_script("return navigator.userAgent;")
                }
            )

            if response.status_code != 200:
                self.after(0, lambda status=response.status_code: self.log(f"HTTP ERROR: {status}"))
                return False

            content_type = response.headers.get("Content-Type", "")
            self.after(0, lambda ct=content_type: self.log(f"Content-Type: {ct}"))
            if "image" not in content_type.lower():
                self.after(0, lambda: self.log("Response không phải image"))
                return False

            img = Image.open(io.BytesIO(response.content))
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

            background.save(filepath, format="JPEG", quality=100, icc_profile=ImageCms.ImageCmsProfile(self.SRGB_PROFILE).tobytes())
            return True
        except Exception as e:
            self.after(0, lambda err=e: self.log(f"ERROR xử lý ảnh: {type(err).__name__}: {err}"))
            return False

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
        threading.Thread(target=self.run_comment_crawl, args=(excel_path, output_dir), daemon=True).start()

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

        try:
            df = pd.read_excel(excel_path)
            df["spec"] = None
            df["price"] = None
            total = len(df)
            for index, row in df.iterrows():
                jan = str(row["jan"]).strip()
                shohin_code = str(row["発注番号"]).strip()

                def log_item_info(idx=index, j=jan, s=shohin_code):
                    self.log_comment(f"\n[{idx + 1}/{total}]")
                    self.log_comment(f"JAN: {j}")
                    self.log_comment(f"発注番号: {s}")

                self.after(0, log_item_info)
                url = self.create_url(shohin_code)

                try:
                    self.driver.get(url)
                except Exception as e:
                    self.after(0, lambda err=e: self.log_comment(f"Lỗi khi mở URL: {err}"))
                    df.at[index, "spec"] = None
                    continue

                JS_PRICE = """
                    const xp = "//div[contains(@class,'explanationSec01')]"
                             + "//tr[.//th[contains(normalize-space(.), '仕切価格')]]/td[1]";
                    const el = document.evaluate(
                        xp, document, null,
                        XPathResult.FIRST_ORDERED_NODE_TYPE, null
                    ).singleNodeValue;
                    return el ? el.textContent.trim() : '';
                """
                try:
                    price_text = WebDriverWait(self.driver, 3).until(
                        lambda d: (
                            lambda t: t if re.search(r"\d", t or "") else False
                        )(d.execute_script(JS_PRICE))
                    )

                    match = re.search(r"\d[\d,]*", price_text)
                    price = int(match.group(0).replace(",", ""))
                    df.at[index, "price"] = price
                    self.after(0, lambda p=price: self.log_comment(f"仕切価格(税抜): {p:,}"))

                except TimeoutException:
                    df.at[index, "price"] = None
                    self.after(0, lambda: self.log_comment("Không tìm thấy giá 仕切価格(税抜)"))
                except Exception as e:
                    df.at[index, "price"] = None
                    self.after(
                        0,
                        lambda err=e: self.log_comment(
                            f"Lỗi khi xử lý giá: {type(err).__name__}: {err}"
                        )
                    )

                JS_SPEC = """
                    const xp = "//h3[contains(., 'スペック情報')]"
                             + "/following-sibling::div[contains(@class,'divTableSpec01')][1]";
                    const table = document.evaluate(
                        xp, document, null,
                        XPathResult.FIRST_ORDERED_NODE_TYPE, null
                    ).singleNodeValue;
                    if (!table) return null;
                    return Array.from(table.querySelectorAll('tr')).map(tr => {
                        const th = tr.querySelector('th');
                        const td = tr.querySelector('td');
                        return [
                            th ? th.innerText.trim() : '',
                            td ? td.innerText.trim() : ''
                        ];
                    });
                """

                spec_list = []
                try:
                    rows = WebDriverWait(self.driver, 3).until(
                        lambda d: d.execute_script(JS_SPEC)
                    )
                    for th_text, td_text in rows:
                        if any(keyword in th_text for keyword in IGNORE_KEYWORDS):
                            continue
                        if th_text and td_text:
                            spec_list.append(f"{th_text}: {td_text}")
                except TimeoutException:
                    self.after(0, lambda: self.log_comment("Không tìm thấy bảng スペック情報"))
                except Exception as e:
                    self.after(
                        0,
                        lambda err=e: self.log_comment(
                            f"Lỗi khi xử lý thông số: {type(err).__name__}: {err}"
                        )
                    )

                if spec_list:
                    df.at[index, "spec"] = "\n".join(spec_list)
                else:
                    df.at[index, "spec"] = None

                def log_spec_info(idx=index):
                    self.log_comment("SPEC:")
                    self.log_comment(str(df.at[idx, "spec"]))
                    self.log_comment("-" * 50)

                self.after(0, log_spec_info)

            output_path = os.path.join(output_dir, "idaten_spec.xlsx")
            df.to_excel(output_path, index=False)

            def log_finish_comment():
                self.log_comment("\n================ HOÀN TẤT ================")
                self.log_comment(f"Đã lưu file: {output_path}")
                messagebox.showinfo(
                    "Hoàn tất",
                    f"Crawl SPEC hoàn tất!\n\n"
                    f"Đã xử lý: {total} sản phẩm\n"
                    f"File: {output_path}"
                )

            self.after(0, log_finish_comment)

        except Exception as e:
            err_text = f"{type(e).__name__}: {e}"
            self.after(0, lambda err=err_text: self.log_comment(f"Lỗi trong quá trình crawl SPEC: {err}"))
            self.after(0, lambda err=e: messagebox.showerror("Lỗi", f"Crawl SPEC thất bại:\n{err}"))
        finally:
            self.after(0, lambda: self.btn_comment_start.configure(state="normal", text="Lấy Comment"))