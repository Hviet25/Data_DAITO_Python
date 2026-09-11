import os
import re
import threading
import pandas as pd
import customtkinter as ctk
from pathlib import Path
from tkinter import filedialog, messagebox
from tabs.authority import Authority


class CountMissingImageTab(ctk.CTkFrame):

    def __init__(self, master, **kwargs):
        super().__init__(master, fg_color="transparent", **kwargs)

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        self.config_card = ctk.CTkFrame(self, corner_radius=12)
        self.config_card.grid(row=0, column=0, padx=20, pady=(20, 10), sticky="ew")
        self.config_card.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(
            self.config_card,
            text="File Excel danh sách:",
            font=ctk.CTkFont(weight="bold")
        ).grid(row=0, column=0, padx=15, pady=(15, 8), sticky="w")

        self.entry_excel = ctk.CTkEntry(
            self.config_card,
            placeholder_text="Chọn file Excel chứa danh sách mã...",
            height=36,
            corner_radius=8
        )
        self.entry_excel.grid(row=0, column=1, padx=(0, 10), pady=(15, 8), sticky="ew")

        self.btn_excel = ctk.CTkButton(
            self.config_card,
            text="Duyệt...",
            width=90,
            height=36,
            corner_radius=8,
            command=self.browse_excel
        )
        self.btn_excel.grid(row=0, column=2, padx=(0, 15), pady=(15, 8))

        ctk.CTkLabel(
            self.config_card,
            text="Thư mục hình ảnh:",
            font=ctk.CTkFont(weight="bold")
        ).grid(row=1, column=0, padx=15, pady=8, sticky="w")

        self.entry_folder = ctk.CTkEntry(
            self.config_card,
            placeholder_text="Chọn thư mục chứa ảnh...",
            height=36,
            corner_radius=8
        )
        self.entry_folder.grid(row=1, column=1, padx=(0, 10), pady=8, sticky="ew")

        self.btn_folder = ctk.CTkButton(
            self.config_card,
            text="Duyệt...",
            width=90,
            height=36,
            corner_radius=8,
            command=self.browse_folder
        )
        self.btn_folder.grid(row=1, column=2, padx=(0, 15), pady=8)

        self.btn_check = ctk.CTkButton(
            self.config_card,
            text="Kiểm Tra Ngay",
            font=ctk.CTkFont(size=14, weight="bold"),
            height=38,
            corner_radius=8,
            command=self.start_check_thread
        )
        self.btn_check.grid(row=2, column=2, padx=(0, 15), pady=(8, 15), sticky="ew")

        self.stats_card = ctk.CTkFrame(self, corner_radius=12)
        self.stats_card.grid(row=1, column=0, padx=20, pady=5, sticky="ew")

        for i in range(5):
            self.stats_card.grid_columnconfigure(i, weight=1)

        self.lbl_total_excel = self.create_stat_box(
            self.stats_card, "Tổng Mã", "0", 0
        )

        self.lbl_total_have = self.create_stat_box(
            self.stats_card, "Mã Có Hình", "0", 1
        )

        self.lbl_total_missing = self.create_stat_box(
            self.stats_card, "Mã Thiếu", "0", 2
        )

        self.lbl_total_images = self.create_stat_box(
            self.stats_card, "Tổng Ảnh Folder", "0", 3
        )

        self.lbl_total_extra = self.create_stat_box(
            self.stats_card, "Tổng Ảnh Phụ", "0", 4
        )

        self.log_card = ctk.CTkFrame(self, corner_radius=12)
        self.log_card.grid(row=2, column=0, padx=20, pady=(10, 20), sticky="nsew")

        self.log_card.grid_columnconfigure(0, weight=1)
        self.log_card.grid_rowconfigure(1, weight=1)

        ctk.CTkLabel(
            self.log_card,
            text="Nhật ký chi tiết:",
            font=ctk.CTkFont(weight="bold")
        ).grid(row=0, column=0, padx=15, pady=(10, 5), sticky="w")

        self.txt_log = ctk.CTkTextbox(
            self.log_card,
            corner_radius=8,
            border_width=1,
            border_color="gray30"
        )
        self.txt_log.grid(
            row=1,
            column=0,
            padx=15,
            pady=(0, 15),
            sticky="nsew"
        )

        Authority.add(self, 3, "Tyler")

    def create_stat_box(self, parent, title, initial_val, col):
        frame = ctk.CTkFrame(
            parent,
            fg_color=("gray85", "gray20"),
            corner_radius=8
        )
        frame.grid(
            row=0,
            column=col,
            padx=8,
            pady=10,
            sticky="ew"
        )

        ctk.CTkLabel(
            frame,
            text=title,
            text_color="gray60",
            font=ctk.CTkFont(size=11)
        ).pack(pady=(6, 0))

        val_lbl = ctk.CTkLabel(
            frame,
            text=initial_val,
            font=ctk.CTkFont(size=16, weight="bold")
        )
        val_lbl.pack(pady=(0, 6))

        return val_lbl

    def reset_display(self):
        self.txt_log.delete("1.0", "end")
        self.lbl_total_excel.configure(text="0")
        self.lbl_total_have.configure(text="0")
        self.lbl_total_missing.configure(text="0")
        self.lbl_total_images.configure(text="0")
        self.lbl_total_extra.configure(text="0")

    def browse_excel(self):
        file_path = filedialog.askopenfilename(
            filetypes=[
                ("Excel Files", "*.xlsx *.xls"),
                ("All Files", "*.*")
            ]
        )

        if file_path:
            self.entry_excel.delete(0, "end")
            self.entry_excel.insert(0, file_path)
            self.reset_display()

    def browse_folder(self):
        folder_path = filedialog.askdirectory()

        if folder_path:
            self.entry_folder.delete(0, "end")
            self.entry_folder.insert(0, folder_path)
            self.reset_display()

    def log(self, text):
        self.txt_log.insert("end", text + "\n")
        self.txt_log.see("end")

    def normalize_code(self, value):
        if value is None:
            return ""

        if pd.isna(value):
            return ""

        value = str(value).strip()

        if value.endswith(".0"):
            value = value[:-2]

        return re.sub(r'[\\/*?:"<>|-]', "", value)

    def start_check_thread(self):
        excel_path = self.entry_excel.get().strip()
        folder = self.entry_folder.get().strip()

        if not os.path.isfile(excel_path):
            messagebox.showerror(
                "Lỗi",
                "Vui lòng chọn đúng file danh sách!"
            )
            return

        if not os.path.isdir(folder):
            messagebox.showerror(
                "Lỗi",
                "Vui lòng chọn đúng thư mục hình ảnh!"
            )
            return

        self.reset_display()

        self.btn_check.configure(
            state="disabled",
            text="Đang xử lý..."
        )

        threading.Thread(
            target=self.check_images,
            args=(excel_path, folder),
            daemon=True
        ).start()

    def read_codes_from_excel(self, excel_path):
        df = pd.read_excel(
            excel_path,
            header=None,
            dtype=str,
            keep_default_na=False
        )

        codes = []
        seen = set()

        for column in df.columns:
            for value in df[column]:
                code = self.normalize_code(value)

                if not code:
                    continue

                if code in seen:
                    continue

                seen.add(code)
                codes.append(code)

        return codes

    def check_images(self, excel_path, folder):
        try:
            self.after(
                0,
                lambda: self.log("-> Đang đọc toàn bộ mã trong file...")
            )

            codes = self.read_codes_from_excel(excel_path)

            if not codes:
                raise ValueError(
                    "Không tìm thấy mã nào trong file Excel."
                )

            self.after(
                0,
                lambda: self.log(
                    f"-> Đã tìm thấy {len(codes)} mã."
                )
            )

            image_extensions = {
                ".jpg",
                ".jpeg",
                ".png",
                ".webp"
            }

            image_files = [
                file
                for file in Path(folder).iterdir()
                if file.is_file()
                and file.suffix.lower() in image_extensions
            ]

            total_images = len(image_files)

            image_map = {
                code: {
                    "main": 0,
                    "sub": 0
                }
                for code in codes
            }

            for file in image_files:
                stem = file.stem

                match = re.fullmatch(r"(.+)_(\d+)", stem)

                if match:
                    base_code = self.normalize_code(match.group(1))
                    if base_code in image_map:
                        image_map[base_code]["sub"] += 1
                    continue

                image_code = self.normalize_code(stem)

                if image_code in image_map:
                    image_map[image_code]["main"] += 1

            missing = []
            total_have = 0
            total_sub_images = 0
            detail_list = []

            for code in codes:
                main_count = image_map[code]["main"]
                sub_count = image_map[code]["sub"]

                if main_count > 0:
                    total_have += 1
                else:
                    missing.append(code)

                total_sub_images += sub_count

                detail_list.append({
                    "mã": code,
                    "số lượng hình chính": main_count,
                    "số lượng hình phụ": sub_count
                })

            total_codes = len(codes)
            total_missing = len(missing)

            self.after(
                0,
                lambda: self.lbl_total_excel.configure(
                    text=str(total_codes)
                )
            )

            self.after(
                0,
                lambda: self.lbl_total_have.configure(
                    text=str(total_have)
                )
            )

            self.after(
                0,
                lambda: self.lbl_total_missing.configure(
                    text=str(total_missing)
                )
            )

            self.after(
                0,
                lambda: self.lbl_total_images.configure(
                    text=str(total_images)
                )
            )

            self.after(
                0,
                lambda: self.lbl_total_extra.configure(
                    text=str(total_sub_images)
                )
            )

            def write_logs():
                self.log("========================================")
                self.log("KẾT QUẢ KIỂM TRA HÌNH")
                self.log("========================================")
                self.log(
                    f"Tổng mã: {total_codes} | "
                    f"Có hình: {total_have} | "
                    f"Thiếu hình: {total_missing}"
                )
                self.log(
                    f"Tổng ảnh folder: {total_images} | "
                    f"Ảnh phụ: {total_sub_images}"
                )

                self.log("")
                self.log("===== MÃ THIẾU HÌNH =====")

                if missing:
                    for code in missing:
                        self.log(code)
                else:
                    self.log("Không có mã nào thiếu hình.")

            self.after(0, write_logs)

            detail_path = Path(folder) / "image_details.xlsx"

            pd.DataFrame(
                detail_list,
                columns=[
                    "mã",
                    "số lượng hình chính",
                    "số lượng hình phụ"
                ]
            ).to_excel(
                detail_path,
                index=False
            )

            missing_path = Path(folder) / "missing_images.xlsx"

            pd.DataFrame(
                {"mã": missing}
            ).to_excel(
                missing_path,
                index=False
            )

            def write_done():
                self.log("")
                self.log("========================================")
                self.log(
                    f"Đã lưu chi tiết hình: "
                    f"{detail_path.name}"
                )
                self.log(
                    f"Đã lưu danh sách mã thiếu: "
                    f"{missing_path.name}"
                )

                messagebox.showinfo(
                    "Thành công",
                    "Kiểm tra hoàn tất! Đã lưu kết quả xuất file Excel vào thư mục."
                )

            self.after(0, write_done)

        except PermissionError:
            self.after(
                0,
                lambda: messagebox.showerror(
                    "Lỗi",
                    "Không thể ghi file Excel.\n"
                    "Hãy đóng các file kết quả đang mở."
                )
            )

        except Exception as e:
            err_msg = f"{type(e).__name__}: {e}"

            self.after(
                0,
                lambda: self.log(
                    f"Lỗi: {err_msg}"
                )
            )

            self.after(
                0,
                lambda: messagebox.showerror(
                    "Lỗi",
                    f"Không thể kiểm tra:\n{err_msg}"
                )
            )

        finally:
            self.after(
                0,
                lambda: self.btn_check.configure(
                    state="normal",
                    text="Kiểm Tra Ngay"
                )
            )