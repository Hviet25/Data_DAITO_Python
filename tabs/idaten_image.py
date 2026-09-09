import os
import re
import io
import threading
from httpx import TimeoutException
import requests
import pandas as pd
import customtkinter as ctk
from tkinter import filedialog, messagebox
from PIL import Image, ImageCms

# Selenium imports
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service
from webdriver_manager.chrome import ChromeDriverManager


class IdatenImageTab(ctk.CTkFrame):
    def __init__(self, master, **kwargs):
        super().__init__(master, **kwargs)

        self.SRGB_PROFILE = ImageCms.createProfile("sRGB")
        self.width = 598
        self.height = 598
        
        # Biến toàn cục lưu Selenium Driver và Session
        self.driver = None
        self.session = None

        # --- TIÊU ĐỀ ---
        self.lbl_title = ctk.CTkLabel(self, text="Tool Crawl & Xử Lý Ảnh Idaten", font=("Segoe UI", 20, "bold"))
        self.lbl_title.grid(row=0, column=0, columnspan=3, padx=20, pady=(15, 10), sticky="w")

        # --- KHUNG ĐĂNG NHẬP 2 BƯỚC ---
        self.login_frame = ctk.CTkFrame(self)
        self.login_frame.grid(row=1, column=0, columnspan=3, padx=20, pady=5, sticky="ew")

        # BƯỚC 1: ID & Password
        self.lbl_id = ctk.CTkLabel(self.login_frame, text="IDATEN ID:")
        self.lbl_id.grid(row=0, column=0, padx=10, pady=5, sticky="e")
        self.entry_id = ctk.CTkEntry(self.login_frame, width=140)
        self.entry_id.grid(row=0, column=1, padx=5, pady=5)

        self.lbl_pass = ctk.CTkLabel(self.login_frame, text="Password:")
        self.lbl_pass.grid(row=0, column=2, padx=10, pady=5, sticky="e")
        self.entry_pass = ctk.CTkEntry(self.login_frame, width=140, show="*")
        self.entry_pass.grid(row=0, column=3, padx=5, pady=5)

        self.btn_send_credentials = ctk.CTkButton(
            self.login_frame, text="1. Gửi ID & Pass", fg_color="#1f6aa5",
            command=self.start_step1_thread
        )
        self.btn_send_credentials.grid(row=0, column=4, padx=10, pady=5)

        # BƯỚC 2: OTP
        self.lbl_otp = ctk.CTkLabel(self.login_frame, text="Mã OTP:")
        self.lbl_otp.grid(row=1, column=0, padx=10, pady=5, sticky="e")
        self.entry_otp = ctk.CTkEntry(self.login_frame, width=140, state="disabled")
        self.entry_otp.grid(row=1, column=1, padx=5, pady=5)

        self.btn_send_otp = ctk.CTkButton(
            self.login_frame, text="2. Xác nhận OTP", fg_color="#2b8a3e", hover_color="#1b5e20",
            state="disabled", command=self.start_step2_thread
        )
        self.btn_send_otp.grid(row=1, column=2, columnspan=3, padx=10, pady=5, sticky="w")

        # --- CHỌN FILE EXCEL & OUTPUT ---
        self.lbl_excel = ctk.CTkLabel(self, text="File Excel danh sách:")
        self.lbl_excel.grid(row=2, column=0, padx=20, pady=5, sticky="e")
        self.entry_excel = ctk.CTkEntry(self, width=380)
        self.entry_excel.grid(row=2, column=1, padx=10, pady=5)
        self.btn_excel = ctk.CTkButton(self, text="Chọn File", width=90, command=self.browse_excel)
        self.btn_excel.grid(row=2, column=2, padx=10, pady=5)

        self.lbl_out = ctk.CTkLabel(self, text="Thư mục lưu kết quả:")
        self.lbl_out.grid(row=3, column=0, padx=20, pady=5, sticky="e")
        self.entry_out = ctk.CTkEntry(self, width=380)
        self.entry_out.grid(row=3, column=1, padx=10, pady=5)
        self.btn_out = ctk.CTkButton(self, text="Chọn Thư Mục", width=90, command=self.browse_output)
        self.btn_out.grid(row=3, column=2, padx=10, pady=5)

        # Naming mode
        self.lbl_mode = ctk.CTkLabel(self, text="Đặt tên file theo:")
        self.lbl_mode.grid(row=4, column=0, padx=20, pady=5, sticky="e")
        self.combo_mode = ctk.CTkComboBox(self, values=["jan", "shohin_code"], width=150)
        self.combo_mode.set("jan")
        self.combo_mode.grid(row=4, column=1, padx=10, pady=5, sticky="w")

        # --- NÚT BẮT ĐẦU CRAWL ---
        self.btn_start = ctk.CTkButton(
            self, text="Bắt Đầu Crawl Ảnh", fg_color="#1f6aa5", hover_color="#144870",
            font=("Segoe UI", 14, "bold"), state="disabled", command=self.start_crawling_thread
        )
        self.btn_start.grid(row=5, column=1, pady=10)

        # --- LOG BOX ---
        self.txt_log = ctk.CTkTextbox(self, width=600, height=150)
        self.txt_log.grid(row=6, column=0, columnspan=3, padx=20, pady=10)

    # ================= LOGIC GIAO DIỆN =================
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

    # ================= QUY TRÌNH ĐĂNG NHẬP 3 BƯỚC =================

    # --- BƯỚC 1: KHỞI TẠO, ĐIỀN ID & PASS ---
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
            self.log("Đang khởi tạo Selenium + Chromium...")
            options = Options()
            options.page_load_strategy = "eager"
            options.add_experimental_option("prefs", {"profile.managed_default_content_settings.images": 2})
            options.add_argument("--headless=new")
            options.add_argument("--no-sandbox")
            options.add_argument("--disable-dev-shm-usage")
            options.add_argument("--disable-gpu")
            options.add_argument("--window-size=1920,1080")

            service = Service(ChromeDriverManager().install())
            self.driver = webdriver.Chrome(service=service, options=options)

            self.log("Đang mở URL đăng nhập Idaten...")
            self.driver.get("https://www.idaten.ne.jp/portal/pub/prod/EOCCXX001_list.html/?UnifyId=1&UIUserId=418340106")

            # 1. Nhập ID và Click
            self.log("-> Đang nhập ID...")
            WebDriverWait(self.driver, 20).until(EC.presence_of_element_located((By.NAME, "userName"))).send_keys(user_id)
            self.driver.find_element(By.ID, "signin-button").click()

            # 2. Nhập Mật khẩu và Click
            self.log("-> Đang nhập Password...")
            WebDriverWait(self.driver, 20).until(EC.presence_of_element_located((By.NAME, "password"))).send_keys(user_pass)
            self.driver.find_element(By.ID, "signin-button").click()

            # Mở khóa ô nhập OTP trên GUI
            self.log("--> Đã gửi ID & Password thành công. Vui lòng nhập mã OTP vừa nhận!")
            self.entry_otp.configure(state="normal")
            self.btn_send_otp.configure(state="normal")
            self.btn_send_credentials.configure(text="Đã gửi ID & Pass")

        except Exception as e:
            self.log(f"Lỗi Bước 1: {e}")
            messagebox.showerror("Lỗi", f"Không thể hoàn tất bước nhập ID/Pass: {e}")
            self.btn_send_credentials.configure(state="normal", text="1. Gửi ID & Pass")

    # --- BƯỚC 2: NHẬP OTP VÀ KẾT NỐI SESSION ---
    def start_step2_thread(self):
        user_otp = self.entry_otp.get().strip()
        if not user_otp:
            messagebox.showerror("Lỗi", "Vui lòng nhập mã OTP!")
            return

        self.btn_send_otp.configure(state="disabled", text="Đang xác thực...")
        threading.Thread(target=self.run_step2, args=(user_otp,), daemon=True).start()

    def run_step2(self, user_otp):
        try:
            # 3. Nhập OTP và Click
            self.log("-> Đang xác thực mã OTP...")
            WebDriverWait(self.driver, 20).until(EC.presence_of_element_located((By.ID, "otp-code"))).send_keys(user_otp)
            WebDriverWait(self.driver, 20).until(EC.element_to_be_clickable((By.ID, "signin-button"))).click()

            # Đồng bộ Session Cookies
            self.session = requests.Session()
            for cookie in self.driver.get_cookies():
                self.session.cookies.set(cookie["name"], cookie["value"], domain=cookie.get("domain"), path=cookie.get("path", "/"))

            self.log("===> ĐĂNG NHẬP THÀNH CÔNG VÀ ĐÃ ĐỒNG BỘ SESSION!")
            messagebox.showinfo("Thành công", "Đăng nhập Idaten thành công! Bạn có thể bắt đầu Crawl ảnh.")

            # Mở khóa nút Crawl
            self.btn_start.configure(state="normal")
            self.btn_send_otp.configure(text="Đã xác nhận OTP")

        except Exception as e:
            self.log(f"Lỗi Xác nhận OTP: {e}")
            messagebox.showerror("Lỗi OTP", f"Xác nhận OTP thất bại: {e}")
            self.btn_send_otp.configure(state="normal", text="2. Xác nhận OTP")

    def handle_optional_button(self):
        try:
            btn_info = WebDriverWait(self.driver, 3).until(
                EC.element_to_be_clickable((By.CSS_SELECTOR, ".ok-cancel-button .btn-info"))
            )
            btn_info.click()
            self.log("Đã click nút OK/Cancel thành công.")
        except TimeoutException:
            # Nút không xuất hiện -> Bỏ qua và chạy tiếp
            pass
        except Exception as e:
            self.log(f"Lỗi khi xử lý nút tùy chọn: {e}")

    # ================= BƯỚC 3: CRAWL ẢNH =================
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

                self.log(f"\n[{index + 1}/{total}] JAN: {jan} | Mã: {shohin_code}")
                url = self.create_url(shohin_code)
                self.driver.get(url)

                try:
                    images = WebDriverWait(self.driver, 10).until(
                        EC.presence_of_all_elements_located((By.CSS_SELECTOR, "#jcarouselH li img.itemImgMaxWH111"))
                    )
                except Exception:
                    self.log(f"-> Không tìm thấy ảnh: {shohin_code}")
                    failed_products += 1
                    failed_list.append({"jan": jan, "発注番号": shohin_code})
                    continue

                for i, img in enumerate(images):
                    try:
                        image_url = img.get_attribute("src")
                        if not image_url or "noimage.jpg" in image_url:
                            continue

                        filename = f"{base_name}.jpg" if i == 0 else f"{base_name}_{i}.jpg"
                        filepath = os.path.join(image_dir, filename)

                        if self.download_and_process_image(image_url, filepath):
                            self.log(f"  + Đã lưu: {filename}")
                            product_downloaded += 1
                            total_images += 1
                    except Exception as e:
                        self.log(f"  - Lỗi ảnh {i}: {e}")

                if product_downloaded > 0:
                    success_products += 1
                    success_list.append({"jan": jan, "発注番号": shohin_code, "Số ảnh tải được": product_downloaded})
                else:
                    failed_products += 1
                    failed_list.append({"jan": jan, "発注番号": shohin_code, "Lý do": "Tải thất bại hoặc toàn NO IMAGE"})

            # Xuất kết quả
            if success_list:
                pd.DataFrame(success_list).to_excel(os.path.join(output_dir, "success_products.xlsx"), index=False)
            if failed_list:
                pd.DataFrame(failed_list).to_excel(os.path.join(output_dir, "failed_products.xlsx"), index=False)

            self.log(f"\n================ DONE ================")
            self.log(f"Tổng SP: {total} | Thành công: {success_products} | Lỗi: {failed_products} | Ảnh: {total_images}")
            messagebox.showinfo("Hoàn tất", f"Đã xử lý xong {total_images} ảnh!")

        except Exception as e:
            self.log(f"Lỗi trong quá trình crawl: {e}")
        finally:
            self.btn_start.configure(state="normal", text="Bắt Đầu Crawl Ảnh")

    def download_and_process_image(self, image_url, filepath):
        try:
            response = self.session.get(image_url, timeout=30)
            if response.status_code != 200:
                return False

            img = Image.open(io.BytesIO(response.content))
            icc_bytes = img.info.get("icc_profile")

            if icc_bytes:
                try:
                    source_profile = ImageCms.ImageCmsProfile(io.BytesIO(icc_bytes))
                    img = ImageCms.profileToProfile(img, source_profile, self.SRGB_PROFILE, outputMode="RGB")
                except Exception:
                    img = img.convert("RGB")
            else:
                img = img.convert("RGB")

            orig_w, orig_h = img.size
            if orig_w > self.width or orig_h > self.height:
                ratio = min(self.width / orig_w, self.height / orig_h)
                img = img.resize((int(orig_w * ratio), int(orig_h * ratio)), Image.LANCZOS)

            background = Image.new("RGB", (self.width, self.height), (255, 255, 255))
            x = (self.width - img.width) // 2
            y = (self.height - img.height) // 2
            background.paste(img, (x, y))
            background.save(filepath, format="JPEG", quality=100, icc_profile=ImageCms.ImageCmsProfile(self.SRGB_PROFILE).tobytes())
            return True
        except Exception:
            return False