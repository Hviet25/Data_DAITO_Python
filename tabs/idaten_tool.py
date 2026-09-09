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

class IdatenTab(ctk.CTkFrame):
    def __init__(self, master, **kwargs):
        super().__init__(master, **kwargs)

        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(7, weight=1)

        self.SRGB_PROFILE = ImageCms.createProfile("sRGB")
        self.width = 598
        self.height = 598
        self.driver = None
        self.session = None
        self.lbl_title = ctk.CTkLabel(self, text="Idaten Tools", font=("Segoe UI", 20, "bold"))
        self.lbl_title.grid(row=0, column=0, columnspan=3, padx=20, pady=(15, 10), sticky="w")

        self.login_frame = ctk.CTkFrame(self)
        self.login_frame.grid(row=1, column=0, columnspan=3, padx=20, pady=5, sticky="ew")
        self.lbl_id = ctk.CTkLabel(self.login_frame, text="IDATEN ID:")
        self.lbl_id.grid(row=0, column=0, padx=10, pady=5, sticky="e")
        self.entry_id = ctk.CTkEntry(self.login_frame, width=140)
        self.entry_id.grid(row=0, column=1, padx=5, pady=5)

        self.lbl_pass = ctk.CTkLabel(self.login_frame, text="Password:")
        self.lbl_pass.grid(row=0, column=2, padx=10, pady=5, sticky="e")
        self.entry_pass = ctk.CTkEntry(self.login_frame, width=140, show="*")
        self.entry_pass.grid(row=0, column=3, padx=5, pady=5)

        self.btn_send_credentials = ctk.CTkButton(self.login_frame, text="1. Gửi ID & Pass", fg_color="#1f6aa5",command=self.start_step1_thread)
        self.btn_send_credentials.grid(row=0, column=4, padx=10, pady=5)

        self.lbl_otp = ctk.CTkLabel(self.login_frame, text="Mã OTP:")
        self.lbl_otp.grid(row=1, column=0, padx=10, pady=5, sticky="e")
        self.entry_otp = ctk.CTkEntry(self.login_frame, width=140, state="disabled")
        self.entry_otp.grid(row=1, column=1, padx=5, pady=5)

        self.btn_send_otp = ctk.CTkButton(self.login_frame, text="2. Xác nhận OTP", fg_color="#2b8a3e", hover_color="#1b5e20",state="disabled", command=self.start_step2_thread)
        self.btn_send_otp.grid(row=1, column=2, columnspan=3, padx=10, pady=5, sticky="w")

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

        
        self.tabview = ctk.CTkTabview(self)
        self.tabview.grid(row=4, column=0, columnspan=3, padx=20, pady=(10, 10), sticky="w")
        self.tab_image = self.tabview.add("Lấy Ảnh")
        self.tab_comment = self.tabview.add("Lấy Comment")

        self.lbl_mode = ctk.CTkLabel(self.tab_image, text="Đặt tên file theo:")
        self.lbl_mode.grid(row=0, column=0, padx=20, pady=(15, 5), sticky="e")
        self.combo_mode = ctk.CTkComboBox(self.tab_image, values=["jan", "shohin_code"], width=150)
        self.combo_mode.set("jan")
        self.combo_mode.grid(row=0, column=1, padx=10, pady=(15, 5), sticky="w")
        self.btn_start = ctk.CTkButton(self.tab_image, text="Lấy Ảnh", fg_color="#1f6aa5", hover_color="#144870", font=("Segoe UI", 14, "bold"), state="disabled", command=self.start_crawling_thread)
        self.btn_start.grid(row=1, column=0, columnspan=2, pady=10)

        self.txt_log = ctk.CTkTextbox(self.tab_image, width=600, height=150)
        self.txt_log.grid(row=2, column=0, columnspan=2, padx=20, pady=10, sticky="nsew")
        self.btn_comment_start = ctk.CTkButton(self.tab_comment, text="Lấy Comment", fg_color="#2b8a3e", hover_color="#1b5e20", font=("Segoe UI", 14, "bold"), state="disabled", command=self.start_comment_crawling_thread)

        self.btn_comment_start.grid(row=0, column=0, pady=(15, 10))
        self.txt_comment_log = ctk.CTkTextbox(self.tab_comment, width=600, height=180)
        self.txt_comment_log.grid(row=1, column=0, padx=20, pady=10, sticky="nsew")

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

            service = Service(ChromeDriverManager().install())
            self.driver = webdriver.Chrome(service=service, options=options)

            self.log("Đang mở URL đăng nhập Idaten...")
            self.driver.get("https://www.idaten.ne.jp/portal/pub/prod/EOCCXX001_list.html/?UnifyId=1&UIUserId=418340106")

            self.log("Đang nhập ID...")
            WebDriverWait(self.driver, 20).until(EC.presence_of_element_located((By.NAME, "userName"))).send_keys(user_id)
            self.driver.find_element(By.ID, "signin-button").click()

            self.log("Đang nhập Password...")
            WebDriverWait(self.driver, 20).until(EC.presence_of_element_located((By.NAME, "password"))).send_keys(user_pass)
            self.driver.find_element(By.ID, "signin-button").click()

            self.log("Đã gửi ID & Password thành công. Vui lòng nhập mã OTP vừa nhận!")
            self.entry_otp.configure(state="normal")
            self.btn_send_otp.configure(state="normal")
            self.btn_send_credentials.configure(text="Đã gửi ID & Pass")

        except Exception as e:
            self.log(f"Lỗi Bước 1: {e}")
            messagebox.showerror("Lỗi", f"Không thể hoàn tất bước nhập ID/Pass: {e}")
            self.btn_send_credentials.configure(state="normal", text="1. Gửi ID & Pass")

    def start_step2_thread(self):
        user_otp = self.entry_otp.get().strip()
        if not user_otp:
            messagebox.showerror("Lỗi", "Vui lòng nhập mã OTP!")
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

            self.session = requests.Session()
            for cookie in self.driver.get_cookies():
                self.session.cookies.set(cookie["name"], cookie["value"], domain=cookie.get("domain"), path=cookie.get("path", "/"))

            user_agent = self.driver.execute_script("return navigator.userAgent;")
            self.session.headers.update({"User-Agent": user_agent, "Referer": "https://www.idaten.ne.jp/"})
            self.log("ĐĂNG NHẬP THÀNH CÔNG")
            self.log(f"Session đã đồng bộ. Cookie: "f"{len(self.driver.get_cookies())}")

            self.log("Đăng nhập Idaten thành công! Có thể sử dụng tool.")
            self.btn_start.configure(state="normal")
            self.btn_comment_start.configure(state="normal")
            self.btn_send_otp.configure(text="Đã xác nhận OTP")

        except Exception as e:
            self.log(f"Lỗi Xác nhận OTP: {e}")
            messagebox.showerror("Lỗi OTP", f"Xác nhận OTP thất bại:\n{e}")

            self.btn_send_otp.configure(state="normal", text="2. Xác nhận OTP")

    def handle_optional_button(self):
        try:
            btn_info = WebDriverWait(self.driver, 3).until(EC.element_to_be_clickable((By.CSS_SELECTOR, ".ok-cancel-button .btn-info")))
            btn_info.click()
        except TimeoutException:
            pass
        except Exception as e:
            self.log(f"Lỗi Trust Device: {e}")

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
                current_url = self.driver.current_url
                self.log(f"URL hiện tại: {current_url}")
                url = self.create_url(shohin_code)
                self.driver.get(url)

                try:
                    images = WebDriverWait(self.driver, 15).until(EC.presence_of_all_elements_located((By.CSS_SELECTOR, "#jcarouselH li img.itemImgMaxWH111")))
                except Exception as e:
                    self.log(f"Không tìm thấy ảnh: {shohin_code}")
                    self.log(f"Lỗi: {e}")
                    failed_products += 1
                    failed_list.append({
                        "jan": jan,
                        "発注番号": shohin_code
                    })
                    continue

                self.log(f"Tìm thấy {len(images)} ảnh")

                for i, img in enumerate(images):
                    try:
                        image_url = img.get_attribute("src")

                        if not image_url:
                            image_url = img.get_attribute("data-src")

                        if not image_url:
                            image_url = img.get_attribute("data-original")

                        if "noimage.jpg" in image_url.lower():
                            self.log(f"  - Bỏ qua NO IMAGE")
                            continue

                        filename = (
                            f"{base_name}.jpg"
                            if i == 0
                            else f"{base_name}_{i}.jpg"
                        )

                        filepath = os.path.join(image_dir, filename)
                        success = self.download_and_process_image(image_url, filepath)

                        if success:
                            self.log(f"Đã lưu: {filename}")
                            product_downloaded += 1
                            total_images += 1
                        else:
                            self.log(f"Tải thất bại: {filename}")

                    except Exception as e:
                        self.log(f"Lỗi ảnh {i}: {e}")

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
            self.log(f"\n================ HOÀN TẤT ================")
            self.log(f"Tổng SP: {total} | Thành công: {success_products} | Lỗi: {failed_products} | Ảnh: {total_images}")

        except Exception as e:
            self.log(f"Lỗi trong quá trình crawl: {e}")
        finally:
            self.btn_start.configure(state="normal", text="Bắt Đầu Crawl Ảnh")

    def download_and_process_image(self, image_url, filepath):
        try:
            response = self.session.get(image_url, timeout=30, headers={
                    "Referer": self.driver.current_url,
                    "User-Agent": self.driver.execute_script(
                        "return navigator.userAgent;"
                    )
                }
            )

            if response.status_code != 200:
                self.log(f"HTTP ERROR: {response.status_code}")
                return False

            content_type = response.headers.get("Content-Type", "")
            self.log(f"Content-Type: {content_type}")
            if "image" not in content_type.lower():
                self.log("Response không phải image")
                return False
            img = Image.open(io.BytesIO(response.content))
            icc_bytes = img.info.get("icc_profile")
            if icc_bytes:
                try:
                    source_profile = (ImageCms.ImageCmsProfile(io.BytesIO(icc_bytes)))
                    img = ImageCms.profileToProfile(img, source_profile, self.SRGB_PROFILE, outputMode="RGB")
                except Exception as e:
                    self.log(f"ICC lỗi: {e}")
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
            self.log(f"ERROR xử lý ảnh: {type(e).__name__}: {e}")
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
            total = len(df)
            for index, row in df.iterrows():
                jan = str(row["jan"]).strip()
                shohin_code = str(row["発注番号"]).strip()
                self.log_comment(f"\n[{index + 1}/{total}]")
                self.log_comment(f"JAN: {jan}" )
                self.log_comment(f"発注番号: {shohin_code}")
                url = self.create_url(shohin_code)
                try:
                    self.driver.get(url)
                except Exception as e:
                    self.log_comment(f"Lỗi khi mở URL: {e}")
                    df.at[index, "spec"] = None
                    continue
                spec_list = []
                try:
                    spec_tables = self.driver.find_elements(By.XPATH, "//h3[contains(., 'スペック情報')]/following-sibling::div[contains(@class, 'divTableSpec01')][1]")
                    if spec_tables:
                        target_table = spec_tables[0]
                        rows = target_table.find_elements(By.TAG_NAME, "tr")
                        for tr in rows:
                            try:
                                th = tr.find_element(By.TAG_NAME, "th")
                                td = tr.find_element(By.TAG_NAME, "td")
                            except Exception:
                                continue
                            th_text = th.text.strip()
                            td_text = td.text.strip()
                            if any(
                                keyword in th_text
                                for keyword in IGNORE_KEYWORDS
                            ):
                                continue
                            if th_text and td_text:
                                spec_list.append(f"{th_text}: {td_text}")
                    else:
                        self.log_comment("Không tìm thấy bảng スペック情報")
                except Exception as e:
                    self.log_comment(f"Lỗi khi xử lý thông số: {e}")
                if spec_list:
                    df.at[index, "spec"] = ("\n".join(spec_list))
                else:
                    df.at[index, "spec"] = None
                self.log_comment("SPEC:")
                self.log_comment(str(df.at[index, "spec"]))
                self.log_comment("-" * 50)

            output_path = os.path.join(output_dir, "idaten_spec.xlsx")
            df.to_excel(output_path, index=False)
            self.log_comment("\n================ HOÀN TẤT ================")
            self.log_comment(f"Đã lưu file: {output_path}")
            messagebox.showinfo(
                "Hoàn tất",
                f"Crawl SPEC hoàn tất!\n\n"
                f"Đã xử lý: {total} sản phẩm\n"
                f"File: {output_path}"
            )
        except Exception as e:
            self.log_comment(f"Lỗi trong quá trình crawl SPEC: " f"{type(e).__name__}: {e}")
            messagebox.showerror("Lỗi", f"Crawl SPEC thất bại:\n{e}")
        finally:
            self.btn_comment_start.configure(state="normal",text="Bắt Đầu Crawl Comment")