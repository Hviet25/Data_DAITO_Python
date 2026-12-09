import os
import re
import shutil
import threading
import tkinter as tk
import customtkinter as ctk
from layout.widgets import action_buttons, caption, code_input, ghost_button, page_header, path_field, section
from tkinter import filedialog, messagebox

class StringAndCopyTab(ctk.CTkFrame):
    def __init__(self, master, **kwargs):
        super().__init__(master, fg_color="transparent", **kwargs)

        self.generated_names = []
        self.grid_columnconfigure((0, 1), weight=1, uniform="step")
        self.grid_rowconfigure(1, weight=1)
        page_header(self, "Copy Image", "Tạo danh sách tên từ mã, rồi nhân bản một ảnh thành nhiều file theo danh sách đó.").grid(row=0, column=0, columnspan=2, padx=20, pady=(16, 10), sticky="ew")
        self.create_sort_join_ui()
        self.create_copy_image_ui()

    def create_sort_join_ui(self):
        card = ctk.CTkFrame(self, corner_radius=12)
        card.grid(row=1, column=0, padx=(20, 6), pady=(0, 16), sticky="nsew")
        card.grid_columnconfigure(0, weight=1)
        card.grid_rowconfigure(6, weight=1)
        self.input_text = code_input(card, "1. Tạo danh sách tên", "Dán mã gốc, mỗi dòng 1 mã.",
                                     lambda text: f"{sum(bool(line.strip()) for line in text.splitlines()):,} mã")

        options = ctk.CTkFrame(card, fg_color="transparent")
        options.grid(row=4, column=0, padx=14, pady=(0, 10), sticky="ew")
        options.grid_columnconfigure((0, 1), weight=1, uniform="option")
        caption(options, "Hậu tố").grid(row=0, column=0, sticky="w")
        self.suffix_entry = ctk.CTkEntry(options, height=34, width=80)
        self.suffix_entry.insert(0, "_1")
        self.suffix_entry.grid(row=1, column=0, padx=(0, 4), sticky="ew")
        caption(options, "Ký tự phân cách").grid(row=0, column=1, padx=(4, 0), sticky="w")
        self.delimiter_var = tk.StringVar(value="|")
        self.delimiter_menu = ctk.CTkComboBox(options, variable=self.delimiter_var, values=["|", ","], height=34, width=80)
        self.delimiter_menu.grid(row=1, column=1, padx=(4, 0), sticky="ew")

        head = ctk.CTkFrame(card, fg_color="transparent")
        head.grid(row=5, column=0, padx=14, pady=(0, 4), sticky="ew")
        head.grid_columnconfigure(0, weight=1)
        caption(head, "Chuỗi kết quả").grid(row=0, column=0, sticky="w")
        ghost_button(head, "Copy", self.copy_result, width=60, height=26).grid(row=0, column=1)
        self.output_text = ctk.CTkTextbox(card, height=60)
        self.output_text.grid(row=6, column=0, padx=14, sticky="nsew")
        self.process_button, = action_buttons(card, 7, "Sắp xếp & Nối chuỗi", self.sort_and_join)

    def copy_result(self):
        text = self.output_text.get("1.0", "end").strip()
        if text:
            self.clipboard_clear()
            self.clipboard_append(text)

    def sort_and_join(self):
        raw_input = self.input_text.get("1.0", "end").strip()
        lines = [line.strip() for line in raw_input.splitlines() if line.strip()]

        if not lines:
            messagebox.showwarning("Cảnh báo", "Vui lòng nhập danh sách mã vào ô trống.")
            return
        
        lines.sort()
        suffix = self.suffix_entry.get().strip()
        new_lines = []
        for line in lines:
            name, ext = os.path.splitext(line)
            if ext:
                new_lines.append(f"{name}{suffix}{ext}")
            else:
                new_lines.append(f"{line}{suffix}")

        delimiter = self.delimiter_var.get()
        result = delimiter.join(new_lines)
        
        self.output_text.delete("1.0", "end")
        self.output_text.insert("end", result)

        self.generated_names = new_lines
        self.preview_text.configure(state="normal")
        self.preview_text.delete("1.0", "end")
        self.preview_text.insert("end", "\n".join(new_lines))
        self.lbl_names.configure(text=f"File sẽ tạo: {len(new_lines):,}")
        self.preview_text.configure(state="disabled")

    def create_copy_image_ui(self):
        card = ctk.CTkFrame(self, corner_radius=12)
        card.grid(row=1, column=1, padx=(6, 20), pady=(0, 16), sticky="nsew")
        card.grid_columnconfigure(0, weight=1)
        card.grid_rowconfigure(4, weight=1)
        section(card, "2. Nhân bản ảnh").grid(row=0, column=0, padx=14, pady=(12, 4), sticky="ew")
        self.source_entry = path_field(card, 1, "Ảnh gốc", self.browse_source, "File ảnh cần nhân bản")
        self.dest_entry = path_field(card, 2, "Thư mục đích", self.browse_destination, "Nơi lưu các ảnh được nhân bản")
        self.lbl_names = caption(card, "File sẽ tạo")
        self.lbl_names.grid(row=3, column=0, padx=14, pady=(0, 2), sticky="ew")
        self.preview_text = ctk.CTkTextbox(card, height=60, wrap="none", font=("Consolas", 12), state="disabled")
        self.preview_text.grid(row=4, column=0, padx=14, sticky="nsew")
        self.copy_button, = action_buttons(card, 5, "Tiến hành nhân bản", self.start_copy_thread)

    def browse_source(self):
        path = filedialog.askopenfilename(
            title="Chọn ảnh gốc",
            filetypes=[("Image files", "*.jpg *.jpeg *.png *.bmp")]
        )
        if path:
            self.source_entry.delete(0, "end")
            self.source_entry.insert(0, path)

    def browse_destination(self):
        path = filedialog.askdirectory(title="Chọn thư mục lưu ảnh")
        if path:
            self.dest_entry.delete(0, "end")
            self.dest_entry.insert(0, path)

    def ensure_jpg(self, name):
        # file name only: a pasted "..\x" or "sub/x" must never write outside the chosen folder
        name = re.sub(r'[\\/:*?"<>|\x00-\x1f]', "_", name.strip()).strip(" .")
        if not name:
            return ""
        if not os.path.splitext(name)[1]:
            return name + ".jpg"
        return name

    def start_copy_thread(self):
        if not self.generated_names:
            messagebox.showwarning("Cảnh báo", "Chưa có danh sách tên. Hãy bấm 'Sắp xếp & Nối chuỗi' trước.")
            return
        names = list(self.generated_names)
        threading.Thread(target=self.copy_images, args=(names,), daemon=True).start()

    def copy_images(self, names):
        source = self.source_entry.get().strip()
        dest_folder = self.dest_entry.get().strip()

        if not source or not os.path.isfile(source):
            messagebox.showerror("Lỗi", "Vui lòng chọn ảnh gốc hợp lệ.")
            return

        if not dest_folder or not os.path.isdir(dest_folder):
            messagebox.showerror("Lỗi", "Vui lòng chọn thư mục đích hợp lệ.")
            return

        new_names = [n for n in map(self.ensure_jpg, names) if n]

        if not new_names:
            messagebox.showwarning("Cảnh báo", "Không tìm thấy tên file nào để nhân bản.")
            return

        self.copy_button.configure(state="disabled", text="Đang xử lý...")

        success_count = 0
        failed_count = 0

        for name in new_names:
            try:
                dest_path = os.path.join(dest_folder, name)
                shutil.copy(source, dest_path)
                success_count += 1
            except Exception as e:
                failed_count += 1
                print(f"Lỗi copy {name}: {e}")

        self.after(0, lambda: messagebox.showinfo(
            "Hoàn tất",
            f"Đã xử lý xong tiến trình!\n\n• Thành công: {success_count} ảnh\n• Thất bại: {failed_count} ảnh"
        ))
        self.after(0, lambda: self.copy_button.configure(state="normal", text="Tiến hành nhân bản"))