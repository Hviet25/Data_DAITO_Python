import os
import shutil
import threading
import tkinter as tk
import customtkinter as ctk
from tkinter import filedialog, messagebox

class StringAndCopyTab(ctk.CTkFrame):
    def __init__(self, master, **kwargs):
        super().__init__(master, fg_color="transparent", **kwargs)

        self.grid_columnconfigure(0, weight=1)
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        self.left_card = ctk.CTkFrame(self, corner_radius=12)
        self.left_card.grid(row=0, column=0, padx=(20, 10), pady=20, sticky="nsew")
        self.left_card.grid_columnconfigure(0, weight=1)
        self.left_card.grid_rowconfigure(2, weight=1)
        self.left_card.grid_rowconfigure(6, weight=1)
        self.create_sort_join_ui()

        self.right_card = ctk.CTkFrame(self, corner_radius=12)
        self.right_card.grid(row=0, column=1, padx=(10, 20), pady=20, sticky="nsew")
        self.right_card.grid_columnconfigure(0, weight=1)
        self.create_copy_image_ui()

    def create_sort_join_ui(self):
        header_frame = ctk.CTkFrame(self.left_card, fg_color="transparent")
        header_frame.grid(row=0, column=0, sticky="ew", padx=20, pady=(20, 10))
        
        ctk.CTkLabel(header_frame, text="Xử lý tên ảnh", font=ctk.CTkFont(size=20, weight="bold")).pack(anchor="w")
        ctk.CTkLabel(header_frame, text="Sắp xếp, thêm hậu tố và gộp danh sách mã", text_color="gray60", font=ctk.CTkFont(size=12)).pack(anchor="w")

        ctk.CTkLabel(self.left_card, text="Danh sách mã gốc:", font=ctk.CTkFont(weight="bold")).grid(row=1, column=0, padx=20, pady=(10, 5), sticky="w")
        self.input_text = ctk.CTkTextbox(self.left_card, corner_radius=8, border_width=1, border_color="gray30")
        self.input_text.grid(row=2, column=0, padx=20, pady=(0, 15), sticky="nsew")

        options_frame = ctk.CTkFrame(self.left_card, fg_color="transparent")
        options_frame.grid(row=3, column=0, sticky="ew", padx=20)
        options_frame.grid_columnconfigure(0, weight=1)
        options_frame.grid_columnconfigure(1, weight=1)

        suffix_inner = ctk.CTkFrame(options_frame, fg_color="transparent")
        suffix_inner.grid(row=0, column=0, sticky="ew", padx=(0, 10))
        ctk.CTkLabel(suffix_inner, text="Hậu tố:").pack(side="left", padx=(0, 10))
        self.suffix_entry = ctk.CTkEntry(suffix_inner, height=32, corner_radius=6)
        self.suffix_entry.pack(side="left", fill="x", expand=True)
        self.suffix_entry.insert(0, "_1")

        delimiter_inner = ctk.CTkFrame(options_frame, fg_color="transparent")
        delimiter_inner.grid(row=0, column=1, sticky="ew", padx=(10, 0))
        ctk.CTkLabel(delimiter_inner, text="Phân cách:").pack(side="left", padx=(0, 10))
        self.delimiter_var = tk.StringVar(value="|")
        self.delimiter_menu = ctk.CTkComboBox(delimiter_inner, variable=self.delimiter_var, values=["|", ","], height=32, corner_radius=6)
        self.delimiter_menu.pack(side="left", fill="x", expand=True)

        self.process_button = ctk.CTkButton(
            self.left_card, 
            text="Sắp xếp & Nối chuỗi", 
            font=ctk.CTkFont(size=14, weight="bold"),
            height=40,
            corner_radius=8,
            command=self.sort_and_join
        )
        self.process_button.grid(row=4, column=0, padx=20, pady=20, sticky="ew")

        ctk.CTkLabel(self.left_card, text="Kết quả đầu ra:", font=ctk.CTkFont(weight="bold")).grid(row=5, column=0, padx=20, pady=(0, 5), sticky="w")
        self.output_text = ctk.CTkTextbox(self.left_card, corner_radius=8, border_width=1, border_color="gray30", fg_color=("gray90", "gray16"))
        self.output_text.grid(row=6, column=0, padx=20, pady=(0, 20), sticky="nsew")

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

    def create_copy_image_ui(self):
        header_frame = ctk.CTkFrame(self.right_card, fg_color="transparent")
        header_frame.grid(row=0, column=0, sticky="ew", padx=20, pady=(20, 10))
        
        ctk.CTkLabel(header_frame, text="Nhân Bản Ảnh Hàng Loạt", font=ctk.CTkFont(size=20, weight="bold")).pack(anchor="w")
        ctk.CTkLabel(header_frame, text="Sao chép một ảnh thành nhiều bản với tên tuỳ chỉnh", text_color="gray60", font=ctk.CTkFont(size=12)).pack(anchor="w")

        ctk.CTkLabel(self.right_card, text="Tệp ảnh gốc:", font=ctk.CTkFont(weight="bold")).grid(row=1, column=0, padx=20, pady=(10, 5), sticky="w")
        source_frame = ctk.CTkFrame(self.right_card, fg_color="transparent")
        source_frame.grid(row=2, column=0, padx=20, sticky="ew")
        source_frame.grid_columnconfigure(0, weight=1)
        
        self.source_entry = ctk.CTkEntry(source_frame, placeholder_text="Đường dẫn ảnh gốc...", height=36, corner_radius=8)
        self.source_entry.grid(row=0, column=0, sticky="ew", padx=(0, 10))
        ctk.CTkButton(source_frame, text="Duyệt...", width=90, height=36, corner_radius=8, command=self.browse_source).grid(row=0, column=1)

        ctk.CTkLabel(self.right_card, text="Thư mục đích:", font=ctk.CTkFont(weight="bold")).grid(row=3, column=0, padx=20, pady=(15, 5), sticky="w")
        dest_frame = ctk.CTkFrame(self.right_card, fg_color="transparent")
        dest_frame.grid(row=4, column=0, padx=20, sticky="ew")
        dest_frame.grid_columnconfigure(0, weight=1)
        
        self.dest_entry = ctk.CTkEntry(dest_frame, placeholder_text="Nơi lưu các ảnh được nhân bản...", height=36, corner_radius=8)
        self.dest_entry.grid(row=0, column=0, sticky="ew", padx=(0, 10))
        ctk.CTkButton(dest_frame, text="Duyệt...", width=90, height=36, corner_radius=8, command=self.browse_destination).grid(row=0, column=1)

        ctk.CTkLabel(self.right_card, text="Nguồn tên file:", font=ctk.CTkFont(weight="bold")).grid(row=5, column=0, padx=20, pady=(15, 5), sticky="w")
        self.copy_method = ctk.CTkComboBox(
            self.right_card, 
            values=["Nhập tay", "Dùng file TXT"], 
            height=36, 
            corner_radius=8,
            command=self.on_copy_method_change
        )
        self.copy_method.set("Nhập tay")
        self.copy_method.grid(row=6, column=0, padx=20, sticky="ew")

        self.dynamic_frame = ctk.CTkFrame(self.right_card, fg_color="transparent")
        self.dynamic_frame.grid(row=7, column=0, padx=20, pady=15, sticky="nsew")
        self.dynamic_frame.grid_columnconfigure(0, weight=1)
        self.dynamic_frame.grid_rowconfigure(1, weight=1)
        self.right_card.grid_rowconfigure(7, weight=1)

        self.manual_label = ctk.CTkLabel(self.dynamic_frame, text="Tên file mới (cách nhau bởi dấu phẩy hoặc xuống dòng):", text_color="gray60", font=ctk.CTkFont(size=12))
        self.manual_entry = ctk.CTkTextbox(self.dynamic_frame, corner_radius=8, border_width=1, border_color="gray30")

        self.txt_frame = ctk.CTkFrame(self.dynamic_frame, fg_color="transparent")
        self.txt_frame.grid_columnconfigure(0, weight=1)
        self.txt_entry = ctk.CTkEntry(self.txt_frame, placeholder_text="Đường dẫn file TXT...", height=36, corner_radius=8)
        self.btn_txt = ctk.CTkButton(self.txt_frame, text="Chọn TXT", width=90, height=36, corner_radius=8, command=self.browse_txt)

        self.on_copy_method_change("Nhập tay")

        self.copy_button = ctk.CTkButton(
            self.right_card, 
            text="Tiến hành nhân bản", 
            font=ctk.CTkFont(size=14, weight="bold"),
            fg_color="#10b981", 
            hover_color="#059669",
            height=42,
            corner_radius=8,
            command=self.start_copy_thread
        )
        self.copy_button.grid(row=8, column=0, padx=20, pady=(0, 20), sticky="ew")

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

    def browse_txt(self):
        path = filedialog.askopenfilename(
            title="Chọn file TXT",
            filetypes=[("Text files", "*.txt")]
        )
        if path:
            self.txt_entry.delete(0, "end")
            self.txt_entry.insert(0, path)

    def on_copy_method_change(self, choice):
        for widget in self.dynamic_frame.winfo_children():
            widget.grid_forget()

        if choice == "Nhập tay":
            self.manual_label.grid(row=0, column=0, sticky="w", pady=(0, 5))
            self.manual_entry.grid(row=1, column=0, sticky="nsew")
        else:
            self.txt_frame.grid(row=0, column=0, sticky="ew")
            self.txt_entry.grid(row=0, column=0, sticky="ew", padx=(0, 10))
            self.btn_txt.grid(row=0, column=1)

    def ensure_jpg(self, name):
        name = name.strip()
        if not os.path.splitext(name)[1]:
            return name + ".jpg"
        return name

    def start_copy_thread(self):
        threading.Thread(target=self.copy_images, daemon=True).start()

    def copy_images(self):
        source = self.source_entry.get().strip()
        dest_folder = self.dest_entry.get().strip()

        if not source or not os.path.isfile(source):
            messagebox.showerror("Lỗi", "Vui lòng chọn ảnh gốc hợp lệ.")
            return

        if not dest_folder or not os.path.isdir(dest_folder):
            messagebox.showerror("Lỗi", "Vui lòng chọn thư mục đích hợp lệ.")
            return

        method = self.copy_method.get()
        new_names = []

        if method == "Nhập tay":
            raw = self.manual_entry.get("1.0", "end").strip()
            if not raw:
                messagebox.showerror("Lỗi", "Vui lòng nhập danh sách tên ảnh.")
                return

            raw = raw.replace("\n", ",")
            names = [x.strip() for x in raw.split(",") if x.strip()]
            new_names = [self.ensure_jpg(name) for name in names]

        elif method == "Dùng file TXT":
            txt_path = self.txt_entry.get().strip()
            if not txt_path or not os.path.isfile(txt_path):
                messagebox.showerror("Lỗi", "Vui lòng chọn file TXT hợp lệ.")
                return

            with open(txt_path, "r", encoding="utf-8") as f:
                new_names = [self.ensure_jpg(line.strip()) for line in f if line.strip()]

        else:
            messagebox.showerror("Lỗi", "Phương thức nhập không hợp lệ.")
            return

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