import os
import threading
import customtkinter as ctk
from tkinter import filedialog, messagebox
from PIL import Image, ImageOps


class PngToJpgTab(ctk.CTkFrame):
    def __init__(self, master, **kwargs):
        super().__init__(master, fg_color="transparent", **kwargs)

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)
        self.preview_image_obj = None

        self.header_frame = ctk.CTkFrame(self, fg_color="transparent")
        self.header_frame.grid(row=0, column=0, sticky="ew", padx=24, pady=(20, 10))

        self.title_label = ctk.CTkLabel(
            self.header_frame, text="Image ➔ JPG Converter",
            font=ctk.CTkFont(family="Segoe UI", size=22, weight="bold")
        )
        self.title_label.pack(anchor="w")

        self.subtitle_label = ctk.CTkLabel(
            self.header_frame, text="Chuyển đổi tất cả định dạng ảnh được hỗ trợ sang JPG với nền trắng tự động.",
            font=ctk.CTkFont(family="Segoe UI", size=13), text_color="gray60"
        )
        self.subtitle_label.pack(anchor="w", pady=(2, 0))

        self.card_frame = ctk.CTkFrame(self, corner_radius=12)
        self.card_frame.grid(row=1, column=0, sticky="ew", padx=24, pady=10)
        self.card_frame.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(
            self.card_frame, text="Thư mục nguồn:", font=ctk.CTkFont(size=13, weight="bold")
        ).grid(row=0, column=0, padx=(20, 10), pady=(20, 10), sticky="w")

        self.input_entry = ctk.CTkEntry(self.card_frame, placeholder_text="Chọn thư mục chứa ảnh...", height=38, corner_radius=8)
        self.input_entry.grid(row=0, column=1, padx=10, pady=(20, 10), sticky="ew")

        ctk.CTkButton(
            self.card_frame, text="Duyệt...", width=90, height=38, corner_radius=8, command=self.browse_input
        ).grid(row=0, column=2, padx=(10, 20), pady=(20, 10))

        ctk.CTkLabel(
            self.card_frame, text="Thư mục đích:", font=ctk.CTkFont(size=13, weight="bold")
        ).grid(row=1, column=0, padx=(20, 10), pady=(10, 20), sticky="w")

        self.output_entry = ctk.CTkEntry(self.card_frame, placeholder_text="Chọn nơi lưu ảnh JPG...", height=38, corner_radius=8)
        self.output_entry.grid(row=1, column=1, padx=10, pady=(10, 20), sticky="ew")

        ctk.CTkButton(
            self.card_frame, text="Duyệt...", width=90, height=38, corner_radius=8, command=self.browse_output
        ).grid(row=1, column=2, padx=(10, 20), pady=(10, 20))

        self.action_frame = ctk.CTkFrame(self.card_frame, fg_color="transparent")
        self.action_frame.grid(row=2, column=0, columnspan=3, sticky="ew", padx=20, pady=(0, 20))
        self.action_frame.grid_columnconfigure(0, weight=1)

        self.progress_bar = ctk.CTkProgressBar(self.action_frame, height=10, corner_radius=5)
        self.progress_bar.set(0)
        self.progress_bar.grid(row=0, column=0, sticky="ew", padx=(0, 15))

        self.btn_run = ctk.CTkButton(
            self.action_frame, text="Bắt đầu chuyển đổi",
            font=ctk.CTkFont(family="Segoe UI", size=14, weight="bold"),
            height=42, width=180, corner_radius=8,
            fg_color="#10b981", hover_color="#059669",
            command=self.start_conversion_thread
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

        ctk.CTkLabel(
            self.log_frame, text="Nhật ký xử lý (Console Log)", font=ctk.CTkFont(size=12, weight="bold")
        ).grid(row=0, column=0, sticky="w", padx=15, pady=(10, 5))

        self.log_box = ctk.CTkTextbox(self.log_frame, font=ctk.CTkFont(family="Consolas", size=12), corner_radius=8)
        self.log_box.grid(row=1, column=0, sticky="nsew", padx=15, pady=(0, 15))

        self.preview_frame = ctk.CTkFrame(self.bottom_frame, corner_radius=12)
        self.preview_frame.grid(row=0, column=1, sticky="nsew", padx=(10, 0))
        self.preview_frame.grid_rowconfigure(1, weight=1)
        self.preview_frame.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            self.preview_frame, text="Xem trước ảnh gần nhất", font=ctk.CTkFont(size=12, weight="bold")
        ).grid(row=0, column=0, sticky="w", padx=15, pady=(10, 5))

        self.preview_canvas = ctk.CTkLabel(self.preview_frame, text="Chưa có ảnh xem trước", text_color="gray50")
        self.preview_canvas.grid(row=1, column=0, sticky="nsew", padx=15, pady=(0, 15))

    def browse_input(self):
        folder = filedialog.askdirectory()
        if folder:
            self.input_entry.delete(0, "end")
            self.input_entry.insert(0, folder)
            self.log_message(f"Đã chọn thư mục đầu vào: {folder}")

    def browse_output(self):
        folder = filedialog.askdirectory()
        if folder:
            self.output_entry.delete(0, "end")
            self.output_entry.insert(0, folder)
            self.log_message(f"Đã chọn thư mục đầu ra: {folder}")

    def log_message(self, message):
        self.after(0, lambda: (self.log_box.insert("end", f"> {message}\n"), self.log_box.see("end")))

    def update_preview(self, image_path):
        try:
            pil_img = Image.open(image_path).convert("RGB")
            pil_img.thumbnail((180, 180))
            self.preview_image_obj = ctk.CTkImage(light_image=pil_img, dark_image=pil_img, size=pil_img.size)
            self.preview_canvas.configure(image=self.preview_image_obj, text="")
        except Exception:
            pass

    def start_conversion_thread(self):
        threading.Thread(target=self.run_conversion, daemon=True).start()

    def get_image_files(self, folder):
        image_files = []
        for file_name in os.listdir(folder):
            file_path = os.path.join(folder, file_name)
            if not os.path.isfile(file_path):
                continue
            try:
                with Image.open(file_path) as img:
                    img.verify()
                image_files.append(file_name)
            except Exception:
                continue
        return image_files

    def convert_to_jpg(self, source_path, output_path):
        with Image.open(source_path) as img:
            img.load()
            img = ImageOps.exif_transpose(img)
            if getattr(img, "is_animated", False):
                img.seek(0)
            img = img.convert("RGBA")

            background = Image.new("RGB", img.size, (255, 255, 255))
            background.paste(img, mask=img.getchannel("A"))

        background.save(output_path, "JPEG", quality=95, optimize=True)
        background.close()

    def run_conversion(self):
        input_folder = self.input_entry.get().strip()
        output_folder = self.output_entry.get().strip()

        if not os.path.isdir(input_folder):
            self.after(0, lambda: messagebox.showerror("Lỗi", "Thư mục đầu vào không tồn tại."))
            return

        if not os.path.isdir(output_folder):
            self.after(0, lambda: messagebox.showerror("Lỗi", "Thư mục đầu ra không tồn tại."))
            return

        self.after(0, lambda: self.btn_run.configure(state="disabled"))
        self.after(0, lambda: self.progress_bar.set(0))
        self.log_message("Bắt đầu tiến trình chuyển đổi...")

        image_files = self.get_image_files(input_folder)
        total_files = len(image_files)

        if total_files == 0:
            self.log_message("Không tìm thấy file ảnh nào.")
            self.after(0, lambda: messagebox.showwarning("Cảnh báo", "Không tìm thấy file ảnh nào trong thư mục đầu vào."))
            self.after(0, lambda: self.btn_run.configure(state="normal"))
            return

        self.log_message(f"Tìm thấy {total_files} file ảnh.")
        success_count, error_count = 0, 0

        for index, file_name in enumerate(image_files, start=1):
            source_path = os.path.join(input_folder, file_name)
            jpg_name = os.path.splitext(file_name)[0] + ".jpg"
            output_path = os.path.join(output_folder, jpg_name)

            try:
                self.convert_to_jpg(source_path, output_path)
                success_count += 1
                self.log_message(f"Thành công [{index}/{total_files}]: {file_name} ➔ {jpg_name}")
                
                self.after(0, self.update_preview, output_path)
                self.after(0, self.progress_bar.set, index / total_files)
            except Exception as e:
                error_count += 1
                self.log_message(f"Lỗi [{index}/{total_files}] {file_name}: {e}")

        self.log_message(f"Hoàn tất! Thành công: {success_count}/{total_files}, Lỗi: {error_count}")
        self.after(0, lambda: messagebox.showinfo("Hoàn tất", f"Đã chuyển đổi thành công {success_count} file.\nLỗi: {error_count} file."))
        self.after(0, lambda: self.btn_run.configure(state="normal"))