import os
import threading
import customtkinter as ctk
from layout.widgets import ERROR_TEXT, OK_TEXT, PreviewBox, TileRow, action_buttons, path_field, progress_log, tool_page
from tkinter import filedialog, messagebox
from PIL import Image, ImageCms, UnidentifiedImageError

class ImageResizeTab(ctk.CTkFrame):
    def __init__(self, master, **kwargs):
        super().__init__(master, fg_color="transparent", **kwargs)

        self.NEW_WIDTH = 598
        self.NEW_HEIGHT = 598
        self.SRGB_PROFILE = ImageCms.createProfile("sRGB")
        self.SUPPORTED_EXT = tuple(Image.registered_extensions().keys())

        left, right = tool_page(self, "598 × 598", "Đưa ảnh về khung 598 × 598 nền trắng, không gian màu sRGB. Gồm cả thư mục con.")
        left.grid_rowconfigure(2, weight=1)
        self.input_entry = path_field(left, 0, "Thư mục nguồn", self.browse_input, "Thư mục chứa ảnh gốc", first=True)
        self.output_entry = path_field(left, 1, "Thư mục đích", self.browse_output, "Nơi lưu ảnh kết quả")
        self.preview = PreviewBox(left, "Ảnh vừa xử lý sẽ hiện ở đây")
        self.preview.grid(row=2, column=0, padx=14, pady=(4, 4), sticky="nsew")
        self.btn_run, = action_buttons(left, 3, "Bắt đầu xử lý", self.start_thread)

        self.tiles = TileRow(right, [("total", "Tổng ảnh", None, ""), ("ok", "Thành công", OK_TEXT, ""), ("error", "Lỗi / bỏ qua", ERROR_TEXT, "")])
        self.tiles.grid(row=0, column=0, padx=14, pady=(14, 10), sticky="ew")
        self.lbl_status, self.progress_bar, self.log_box = progress_log(right, 1, "Chọn thư mục nguồn và thư mục đích để bắt đầu.")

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
        self.after(0, self.log_box.add, message)

    def show_progress(self, done, total, ok):
        self.progress_bar.set(done / total if total else 0)
        self.tiles.set(total=total, ok=ok, error=done - ok)
        self.lbl_status.configure(text=f"{done:,} / {total:,} ảnh")

    def start_thread(self):
        threading.Thread(target=self.run_process, daemon=True).start()

    def run_process(self):
        input_folder = self.input_entry.get().strip()
        output_folder = self.output_entry.get().strip()

        if not input_folder or not output_folder:
            messagebox.showerror("Lỗi", "Vui lòng chỉ định cả thư mục nguồn và thư mục đích.")
            return

        self.btn_run.configure(state="disabled")
        self.after(0, self.show_progress, 0, 0, 0)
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
                self.after(0, self.preview.show, output_path)

            except UnidentifiedImageError:
                self.log_message(f"Đã bỏ qua (Định dạng không xác định): {filename}")
            except Exception as e:
                self.log_message(f"Gặp sự cố với {filename}: {e}")
            self.after(0, self.show_progress, index, total_files, count)

        self.log_message(f"Hoàn tất! Đã xử lý {count}/{total_files} tập tin.")
        messagebox.showinfo("Hoàn thành", f"Tiến trình kết thúc tốt đẹp!\nĐã xử lý {count} ảnh và lưu tại:\n{output_folder}")
        self.btn_run.configure(state="normal")