import os
import threading
import customtkinter as ctk
from layout.widgets import ERROR_TEXT, OK_TEXT, PreviewBox, TileRow, action_buttons, path_field, progress_log, tool_page
from tkinter import filedialog, messagebox
from PIL import Image, ImageOps


class PngToJpgTab(ctk.CTkFrame):
    def __init__(self, master, **kwargs):
        super().__init__(master, fg_color="transparent", **kwargs)

        left, right = tool_page(self, "Image → JPG", "Chuyển mọi định dạng ảnh sang JPG, nền trong suốt thành nền trắng.")
        left.grid_rowconfigure(2, weight=1)
        self.input_entry = path_field(left, 0, "Thư mục nguồn", self.browse_input, "Thư mục chứa ảnh", first=True)
        self.output_entry = path_field(left, 1, "Thư mục đích", self.browse_output, "Nơi lưu ảnh JPG")
        self.preview = PreviewBox(left, "Ảnh vừa xử lý sẽ hiện ở đây")
        self.preview.grid(row=2, column=0, padx=14, pady=(4, 4), sticky="nsew")
        self.btn_run, = action_buttons(left, 3, "Bắt đầu chuyển đổi", self.start_conversion_thread)

        self.tiles = TileRow(right, [("total", "Tổng ảnh", None, ""), ("ok", "Thành công", OK_TEXT, ""), ("error", "Lỗi", ERROR_TEXT, "")])
        self.tiles.grid(row=0, column=0, padx=14, pady=(14, 10), sticky="ew")
        self.lbl_status, self.progress_bar, self.log_box = progress_log(right, 1, "Chọn thư mục nguồn và thư mục đích để bắt đầu.")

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
        self.after(0, self.log_box.add, message)

    def show_progress(self, done, total, ok, error):
        self.progress_bar.set(done / total if total else 0)
        self.tiles.set(total=total, ok=ok, error=error)
        self.lbl_status.configure(text=f"{done:,} / {total:,} ảnh")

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
        self.after(0, self.show_progress, 0, 0, 0, 0)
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
                self.log_message(f"Thành công [{index}/{total_files}]: {file_name} → {jpg_name}")
                self.after(0, self.preview.show, output_path)
            except Exception as e:
                error_count += 1
                self.log_message(f"Lỗi [{index}/{total_files}] {file_name}: {e}")
            self.after(0, self.show_progress, index, total_files, success_count, error_count)

        self.log_message(f"Hoàn tất! Thành công: {success_count}/{total_files}, Lỗi: {error_count}")
        self.after(0, lambda: messagebox.showinfo("Hoàn tất", f"Đã chuyển đổi thành công {success_count} file.\nLỗi: {error_count} file."))
        self.after(0, lambda: self.btn_run.configure(state="normal"))