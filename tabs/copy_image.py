import os
import shutil
import tkinter as tk
import customtkinter as ctk

from tkinter import filedialog, messagebox, simpledialog


class StringAndCopyTab(ctk.CTkFrame):

    def __init__(self, master, **kwargs):
        super().__init__(master, **kwargs)

        self.grid_columnconfigure(0, weight=1)
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        self.left_frame = ctk.CTkFrame(self, corner_radius=10)
        self.left_frame.grid(row=0, column=0, padx=(15, 7), pady=15, sticky="nsew")
        self.left_frame.grid_columnconfigure(0, weight=1)
        self.create_sort_join_ui()

        self.right_frame = ctk.CTkFrame(self, corner_radius=10)
        self.right_frame.grid(row=0, column=1, padx=(7, 15), pady=15, sticky="nsew")
        self.right_frame.grid_columnconfigure(0, weight=1)
        self.create_copy_image_ui()

    def create_sort_join_ui(self):
        title = ctk.CTkLabel(self.left_frame, text="Sắp xếp tên hình", font=("Segoe UI", 18, "bold"))
        title.grid(row=0, column=0, padx=15, pady=(15, 10), sticky="w")

        lbl_input = ctk.CTkLabel(self.left_frame, text="Nhập danh sách mã:")
        lbl_input.grid(row=1, column=0, padx=15, pady=(5, 3), sticky="w")

        self.input_text = ctk.CTkTextbox(self.left_frame, height=18)
        self.input_text.grid(row=2, column=0, padx=15, pady=5, sticky="ew")

        suffix_frame = ctk.CTkFrame(self.left_frame, fg_color="transparent")
        suffix_frame.grid(row=3, column=0, padx=15, pady=8, sticky="ew")
        suffix_frame.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(suffix_frame, text="Hậu tố:" ).grid(row=0, column=0, padx=(0, 8), sticky="w")
        self.suffix_entry = ctk.CTkEntry(suffix_frame, width=120)
        self.suffix_entry.grid(row=0, column=1, sticky="w")
        self.suffix_entry.insert(0, "_1")

        delimiter_frame = ctk.CTkFrame(self.left_frame, fg_color="transparent")
        delimiter_frame.grid(row=4, column=0, padx=15, pady=5, sticky="ew")

        ctk.CTkLabel(delimiter_frame, text="Dấu phân cách:").pack(side="left", padx=(0, 10))
        self.delimiter_var = tk.StringVar(value="|")
        self.delimiter_menu = ctk.CTkComboBox(delimiter_frame, variable=self.delimiter_var, values=["|", ","], width=120)
        self.delimiter_menu.pack(side="left")

        self.process_button = ctk.CTkButton(self.left_frame, text="Sắp xếp & Xuất kết quả", command=self.sort_and_join, font=("Segoe UI", 13, "bold"))
        self.process_button.grid(row=5, column=0, padx=15, pady=10)

        ctk.CTkLabel(self.left_frame, text="Kết quả:").grid(row=6, column=0, padx=15, pady=(5, 3), sticky="w")
        self.output_text = ctk.CTkTextbox(self.left_frame, height=120)
        self.output_text.grid(row=7, column=0, padx=15, pady=(5, 15), sticky="ew")

    def sort_and_join(self):
        raw_input = self.input_text.get("1.0", "end").strip()
        lines = [
            line.strip()
            for line in raw_input.splitlines()
            if line.strip()
        ]

        if not lines:
            messagebox.showwarning("Thông báo", "Vui lòng nhập danh sách mã.")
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
        self.output_text.insert( "end", result)

    def create_copy_image_ui(self):
        title = ctk.CTkLabel(self.right_frame, text="Copy Ảnh Hàng Loạt", font=("Segoe UI", 18, "bold"))
        title.grid(row=0, column=0, padx=15, pady=(15, 15), sticky="w")

        ctk.CTkLabel(self.right_frame, text="Ảnh gốc:").grid(row=1, column=0, padx=15, pady=(5, 3), sticky="w")
        source_frame = ctk.CTkFrame(self.right_frame, fg_color="transparent")
        source_frame.grid(row=2, column=0, padx=15, pady=5, sticky="ew")
        source_frame.grid_columnconfigure(0, weight=1)
        self.source_entry = ctk.CTkEntry(source_frame)
        self.source_entry.grid(row=0, column=0, sticky="ew", padx=(0, 8))

        ctk.CTkButton(source_frame, text="Chọn ảnh", width=100, command=self.browse_source).grid(row=0, column=1)

        ctk.CTkLabel(self.right_frame, text="Thư mục lưu ảnh:").grid(row=3, column=0, padx=15, pady=(10, 3), sticky="w")

        dest_frame = ctk.CTkFrame(self.right_frame, fg_color="transparent")
        dest_frame.grid(row=4, column=0, padx=15, pady=5, sticky="ew")
        dest_frame.grid_columnconfigure(0, weight=1)

        self.dest_entry = ctk.CTkEntry(dest_frame)
        self.dest_entry.grid(row=0, column=0, sticky="ew", padx=(0, 8))

        ctk.CTkButton(dest_frame, text="Chọn thư mục", width=100, command=self.browse_destination).grid(row=0, column=1)
        ctk.CTkLabel(self.right_frame, text="Cách nhập tên:").grid(row=5, column=0, padx=15, pady=(15, 5), sticky="w")

        self.copy_method = ctk.CTkComboBox(self.right_frame, values=["Nhập tay", "Dùng file TXT"], width=180, command=self.on_copy_method_change)
        self.copy_method.set("Nhập tay")
        self.copy_method.grid(row=6, column=0, padx=15, pady=5, sticky="w")

        self.manual_label = ctk.CTkLabel(self.right_frame, text="Tên file, cách nhau bằng dấu phẩy:")
        self.manual_label.grid(row=7, column=0, padx=15, pady=(10, 3), sticky="w")

        self.manual_entry = ctk.CTkTextbox(self.right_frame, height=90)
        self.manual_entry.grid(row=8, column=0, padx=15, pady=5, sticky="ew")

        self.txt_frame = ctk.CTkFrame(self.right_frame, fg_color="transparent")

        self.txt_entry = ctk.CTkEntry(self.txt_frame)
        self.txt_entry.pack(side="left", fill="x", expand=True, padx=(0, 8))

        ctk.CTkButton(self.txt_frame, text="Chọn TXT", width=100, command=self.browse_txt).pack(side="right")

        self.copy_button = ctk.CTkButton(self.right_frame, text="Copy Ảnh", fg_color="#2b8a3e", hover_color="#1b5e20", font=("Segoe UI", 13, "bold"), command=self.copy_images)
        self.copy_button.grid(row=10, column=0, padx=15, pady=15)

    def browse_source(self):
        path = filedialog.askopenfilename(
            title="Chọn ảnh gốc",
            filetypes=[
                (
                    "Image files",
                    "*.jpg *.jpeg *.png *.bmp"
                )
            ]
        )

        if path:
            self.source_entry.delete(0, "end")
            self.source_entry.insert(0, path)

    def browse_destination(self):
        path = filedialog.askdirectory(title="Chọn thư mục để lưu ảnh copy")
        if path:
            self.dest_entry.delete(0, "end")
            self.dest_entry.insert(0, path)

    def browse_txt(self):
        path = filedialog.askopenfilename(
            title="Chọn file TXT",
            filetypes=[
                ("Text files", "*.txt")
            ]
        )

        if path:
            self.txt_entry.delete(0, "end")
            self.txt_entry.insert(0,path)

    def on_copy_method_change(self, choice):
        if choice == "Nhập tay":
            self.txt_frame.grid_forget()

            self.manual_label.grid(row=7, column=0, padx=15,  pady=(10, 3), sticky="w")
            self.manual_entry.grid(row=8, column=0, padx=15, pady=5, sticky="ew")

            self.copy_button.grid(row=10, column=0, padx=15, pady=15)
        else:
            self.manual_label.grid_forget()
            self.manual_entry.grid_forget()

            self.txt_frame.grid(
                row=8,
                column=0,
                padx=15,
                pady=5,
                sticky="ew"
            )

            self.copy_button.grid(
                row=10,
                column=0,
                padx=15,
                pady=15
            )

    # =========================================================
    # ĐẢM BẢO .JPG
    # =========================================================

    def ensure_jpg(self, name):

        name = name.strip()

        if not os.path.splitext(name)[1]:

            return name + ".jpg"

        return name

    # =========================================================
    # COPY ẢNH
    # =========================================================

    def copy_images(self):

        source = self.source_entry.get().strip()
        dest_folder = self.dest_entry.get().strip()

        # -----------------------------------------------------
        # Kiểm tra ảnh
        # -----------------------------------------------------

        if not source or not os.path.isfile(source):

            messagebox.showerror(
                "Lỗi",
                "Vui lòng chọn ảnh gốc."
            )

            return

        # -----------------------------------------------------
        # Kiểm tra folder
        # -----------------------------------------------------

        if not dest_folder or not os.path.isdir(
            dest_folder
        ):

            messagebox.showerror(
                "Lỗi",
                "Vui lòng chọn thư mục lưu ảnh."
            )

            return

        # -----------------------------------------------------
        # Lấy danh sách tên
        # -----------------------------------------------------

        method = self.copy_method.get()

        new_names = []

        if method == "Nhập tay":

            raw = self.manual_entry.get(
                "1.0",
                "end"
            ).strip()

            if not raw:

                messagebox.showerror(
                    "Lỗi",
                    "Vui lòng nhập tên ảnh."
                )

                return

            # Hỗ trợ cả xuống dòng và dấu phẩy
            raw = raw.replace(
                "\n",
                ","
            )

            names = [
                x.strip()
                for x in raw.split(",")
                if x.strip()
            ]

            new_names = [
                self.ensure_jpg(name)
                for name in names
            ]

        elif method == "Dùng file TXT":

            txt_path = self.txt_entry.get().strip()

            if not txt_path or not os.path.isfile(
                txt_path
            ):

                messagebox.showerror(
                    "Lỗi",
                    "Vui lòng chọn file TXT."
                )

                return

            with open(
                txt_path,
                "r",
                encoding="utf-8"
            ) as f:

                new_names = [
                    self.ensure_jpg(line.strip())
                    for line in f
                    if line.strip()
                ]

        else:

            messagebox.showerror(
                "Lỗi",
                "Cách nhập tên không hợp lệ."
            )

            return

        if not new_names:

            messagebox.showwarning(
                "Thông báo",
                "Không có tên ảnh nào."
            )

            return

        # -----------------------------------------------------
        # COPY
        # -----------------------------------------------------

        success_count = 0
        failed_count = 0

        for name in new_names:

            try:

                dest_path = os.path.join(
                    dest_folder,
                    name
                )

                shutil.copy(
                    source,
                    dest_path
                )

                success_count += 1

            except Exception as e:

                failed_count += 1

                print(
                    f"Lỗi copy {name}: {e}"
                )

        # -----------------------------------------------------
        # Kết quả
        # -----------------------------------------------------

        messagebox.showinfo(
            "Hoàn tất",
            (
                f"Đã copy: {success_count} ảnh\n"
                f"Thất bại: {failed_count} ảnh"
            )
        )