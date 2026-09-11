import os
import threading
import customtkinter as ctk
from tkinter import filedialog, messagebox
from PIL import Image, ImageCms, UnidentifiedImageError

class ImageResizeTab(ctk.CTkFrame):
    def __init__(self, master, **kwargs):
        super().__init__(master, fg_color="transparent", **kwargs)

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)

        self.NEW_WIDTH = 598
        self.NEW_HEIGHT = 598
        self.SRGB_PROFILE = ImageCms.createProfile("sRGB")
        self.SUPPORTED_EXT = tuple(Image.registered_extensions().keys())
        self.preview_image_obj = None

        self.header_frame = ctk.CTkFrame(self, fg_color="transparent")
        self.header_frame.grid(row=0, column=0, sticky="ew", padx=24, pady=(20, 10))

        self.title_label = ctk.CTkLabel(
            self.header_frame, 
            text="598x598", 
            font=ctk.CTkFont(family="Segoe UI", size=22, weight="bold")
        )
        self.title_label.pack(side="left")

        self.subtitle_label = ctk.CTkLabel(
            self.header_frame, 
            text="Thêm nền trắng 598x598px và ép không gian màu sRGB hàng loạt", 
            font=ctk.CTkFont(family="Segoe UI", size=13),
            text_color="gray60"
        )
        self.subtitle_label.pack(side="left", padx=15, pady=(5, 0))

        self.card_frame = ctk.CTkFrame(self, corner_radius=12)
        self.card_frame.grid(row=1, column=0, sticky="ew", padx=24, pady=10)
        self.card_frame.grid_columnconfigure(1, weight=1)

        self.lbl_input = ctk.CTkLabel(self.card_frame, text="Thư mục nguồn:", font=ctk.CTkFont(size=13, weight="bold"))
        self.lbl_input.grid(row=0, column=0, padx=(20, 10), pady=(20, 10), sticky="w")

        self.input_entry = ctk.CTkEntry(self.card_frame, placeholder_text="Chọn thư mục chứa ảnh gốc...", height=38, corner_radius=8)
        self.input_entry.grid(row=0, column=1, padx=10, pady=(20, 10), sticky="ew")

        self.btn_input = ctk.CTkButton(self.card_frame, text="Duyệt...", width=90, height=38, corner_radius=8, command=self.browse_input)
        self.btn_input.grid(row=0, column=2, padx=(10, 20), pady=(20, 10))

        self.lbl_output = ctk.CTkLabel(self.card_frame, text="Thư mục đích:", font=ctk.CTkFont(size=13, weight="bold"))
        self.lbl_output.grid(row=1, column=0, padx=(20, 10), pady=(10, 20), sticky="w")

        self.output_entry = ctk.CTkEntry(self.card_frame, placeholder_text="Chọn nơi lưu ảnh kết quả...", height=38, corner_radius=8)
        self.output_entry.grid(row=1, column=1, padx=10, pady=(10, 20), sticky="ew")

        self.btn_output = ctk.CTkButton(self.card_frame, text="Duyệt...", width=90, height=38, corner_radius=8, command=self.browse_output)
        self.btn_output.grid(row=1, column=2, padx=(10, 20), pady=(10, 20))

        self.action_frame = ctk.CTkFrame(self.card_frame, fg_color="transparent")
        self.action_frame.grid(row=2, column=0, columnspan=3, sticky="ew", padx=20, pady=(0, 20))
        self.action_frame.grid_columnconfigure(0, weight=1)

        self.progress_bar = ctk.CTkProgressBar(self.action_frame, height=10, corner_radius=5)
        self.progress_bar.set(0)
        self.progress_bar.grid(row=0, column=0, sticky="ew", padx=(0, 15))

        self.btn_run = ctk.CTkButton(
            self.action_frame, 
            text="Bắt đầu xử lý", 
            font=ctk.CTkFont(family="Segoe UI", size=14, weight="bold"),
            height=42, 
            width=180,
            corner_radius=8,
            fg_color="#b35900", 
            hover_color="#804000",
            command=self.start_thread
        )
        self.btn_run.grid(row=0, column=1)

        self.bottom_frame = ctk.CTkFrame(self, fg_color="transparent")
        self.bottom_frame.grid(row=2, column=0, sticky="nsew", padx=24, pady=(10, 20))
        self.bottom_frame.grid_columnconfigure(0, weight=3)
        self.bottom_frame.grid_columnconfigure(1, weight=2)
        self.bottom_frame.grid_rowconfigure(0, weight=1)

        self.log_frame = ctk.CTkFrame(self.bottom_frame, corner_radius=12)
        self.log_frame.grid(row=0, column=0, sticky="nsew", padx=(0, 10))
        self.log_frame.grid_rowconfigure(1, weight=1)
        self.log_frame.grid_columnconfigure(0, weight=1)

        self.lbl_log = ctk.CTkLabel(self.log_frame, text="Nhật ký hệ thống", font=ctk.CTkFont(size=12, weight="bold"))
        self.lbl_log.grid(row=0, column=0, sticky="w", padx=15, pady=(10, 5))

        self.log_box = ctk.CTkTextbox(self.log_frame, font=ctk.CTkFont(family="Consolas", size=12), corner_radius=8)
        self.log_box.grid(row=1, column=0, sticky="nsew", padx=15, pady=(0, 15))

        self.preview_frame = ctk.CTkFrame(self.bottom_frame, corner_radius=12)
        self.preview_frame.grid(row=0, column=1, sticky="nsew", padx=(10, 0))
        self.preview_frame.grid_rowconfigure(1, weight=1)
        self.preview_frame.grid_columnconfigure(0, weight=1)

        self.lbl_preview_title = ctk.CTkLabel(self.preview_frame, text="Hình ảnh vừa xử lý", font=ctk.CTkFont(size=12, weight="bold"))
        self.lbl_preview_title.grid(row=0, column=0, sticky="w", padx=15, pady=(10, 5))

        self.preview_canvas = ctk.CTkLabel(self.preview_frame, text="Đang chờ dữ liệu...", text_color="gray50")
        self.preview_canvas.grid(row=1, column=0, sticky="nsew", padx=15, pady=(0, 15))

    def browse_input(self):
        folder = filedialog.askdirectory()
        if folder:
            self.input_entry.delete(0, 'end')
            self.input_entry.insert(0, folder)
            self.log_message(f"Đã chọn nguồn: {folder}")

    def browse_output(self):
        folder = filedialog.askdirectory()
        if folder:
            self.output_entry.delete(0, 'end')
            self.output_entry.insert(0, folder)
            self.log_message(f"Đã chọn đích: {folder}")

    def log_message(self, message):
        self.log_box.insert("end", f"> {message}\n")
        self.log_box.see("end")

    def update_preview(self, image_path):
        try:
            pil_img = Image.open(image_path)
            pil_img.thumbnail((180, 180))
            self.preview_image_obj = ctk.CTkImage(light_image=pil_img, dark_image=pil_img, size=pil_img.size)
            self.preview_canvas.configure(image=self.preview_image_obj, text="")
        except Exception:
            pass

    def start_thread(self):
        threading.Thread(target=self.run_process, daemon=True).start()

    def run_process(self):
        input_folder = self.input_entry.get().strip()
        output_folder = self.output_entry.get().strip()

        if not input_folder or not output_folder:
            messagebox.showerror("Lỗi", "Vui lòng chỉ định cả thư mục nguồn và thư mục đích.")
            return

        self.btn_run.configure(state="disabled")
        self.progress_bar.set(0)
        self.log_message("Hệ thống đang khởi động quá trình xử lý...")

        all_files = []
        for root_dir, _, files in os.walk(input_folder):
            for filename in files:
                if filename.lower().endswith(self.SUPPORTED_EXT):
                    all_files.append((root_dir, filename))

        total_files = len(all_files)
        if total_files == 0:
            self.log_message("Không tìm thấy hình ảnh nào hỗ trợ trong thư mục này.")
            messagebox.showwarning("Cảnh báo", "Không tìm thấy dữ liệu hợp lệ.")
            self.btn_run.configure(state="normal")
            return

        count = 0
        for index, (root_dir, filename) in enumerate(all_files, start=1):
            try:
                img_path = os.path.join(root_dir, filename)
                img = Image.open(img_path)

                icc_bytes = img.info.get('icc_profile')
                if icc_bytes:
                    try:
                        src_profile_path = os.path.join(output_folder, "_temp_icc.icc")
                        with open(src_profile_path, "wb") as f:
                            f.write(icc_bytes)
                        img = ImageCms.profileToProfile(img, src_profile_path, self.SRGB_PROFILE, outputMode='RGB')
                        os.remove(src_profile_path)
                    except Exception:
                        img = img.convert("RGB")
                else:
                    img = img.convert("RGB")

                if img.width > self.NEW_WIDTH or img.height > self.NEW_HEIGHT:
                    ratio = min(self.NEW_WIDTH / img.width, self.NEW_HEIGHT / img.height)
                    img = img.resize((int(img.width * ratio), int(img.height * ratio)), Image.LANCZOS)

                background = Image.new("RGB", (self.NEW_WIDTH, self.NEW_HEIGHT), (255, 255, 255))
                x = (self.NEW_WIDTH - img.width) // 2
                y = (self.NEW_HEIGHT - img.height) // 2
                background.paste(img, (x, y))

                relative_path = os.path.relpath(root_dir, input_folder)
                save_dir = os.path.join(output_folder, relative_path)
                os.makedirs(save_dir, exist_ok=True)

                output_path = os.path.join(save_dir, filename)
                background.save(output_path, quality=100, icc_profile=ImageCms.ImageCmsProfile(self.SRGB_PROFILE).tobytes())
                
                count += 1
                self.log_message(f"Thành công [{index}/{total_files}]: {filename}")
                self.after(0, self.update_preview, output_path)
                self.after(0, self.progress_bar.set, index / total_files)

            except UnidentifiedImageError:
                self.log_message(f"Đã bỏ qua (Định dạng không xác định): {filename}")
            except Exception as e:
                self.log_message(f"Gặp sự cố với {filename}: {e}")

        self.log_message(f"Nhiệm vụ kết thúc. Đã xử lý {count}/{total_files} tập tin.")
        messagebox.showinfo("Hoàn thành", f"Tiến trình kết thúc tốt đẹp!\nĐã xử lý {count} ảnh và lưu tại:\n{output_folder}")
        self.btn_run.configure(state="normal")