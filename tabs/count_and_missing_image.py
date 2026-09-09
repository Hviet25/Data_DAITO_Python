import os
import re
import pandas as pd
import customtkinter as ctk

from pathlib import Path
from tkinter import filedialog, messagebox


class CountMissingImageTab(ctk.CTkFrame):

    def __init__(self, master, **kwargs):
        super().__init__(master, **kwargs)

        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(7, weight=1)

        self.lbl_excel = ctk.CTkLabel(self, text="File Excel danh sách:")
        self.lbl_excel.grid(row=0, column=0, padx=20, pady=8, sticky="e")

        self.entry_excel = ctk.CTkEntry(self, width=380)
        self.entry_excel.grid(row=0, column=1, padx=10, pady=8, sticky="ew")

        self.btn_excel = ctk.CTkButton(self, text="Chọn File", width=100, command=self.browse_excel)
        self.btn_excel.grid(row=0, column=2, padx=10, pady=8)

        self.lbl_folder = ctk.CTkLabel(self, text="Thư mục hình ảnh:")
        self.lbl_folder.grid(row=1, column=0, padx=20, pady=8, sticky="e")

        self.entry_folder = ctk.CTkEntry(self, width=380)
        self.entry_folder.grid( row=1, column=1, padx=10, pady=8, sticky="ew")

        self.btn_folder = ctk.CTkButton(self, text="Chọn Thư Mục", width=100, command=self.browse_folder)
        self.btn_folder.grid(row=1, column=2, padx=10, pady=8)

        self.lbl_naming = ctk.CTkLabel(self, text="Đối chiếu tên hình theo:")
        self.lbl_naming.grid(row=2, column=0, padx=20, pady=8, sticky="e")

        self.combo_naming = ctk.CTkComboBox(self,values=["jan", "shohin_code"],width=180)

        self.combo_naming.set("jan")

        self.combo_naming.grid(row=2, column=1, padx=10, pady=8, sticky="w")

        self.btn_check = ctk.CTkButton(self, text="Kiểm Tra", width=160, fg_color="#1f6aa5", hover_color="#144870", font=("Segoe UI", 14, "bold"), command=self.start_check)
        self.btn_check.grid(row=3, column=0, columnspan=3, pady=(8, 15))

        self.lbl_total_excel = ctk.CTkLabel(self, text="Tổng mã Excel: 0", anchor="w")
        self.lbl_total_excel.grid(row=4, column=0, columnspan=3, padx=20, pady=3, sticky="w")

        self.lbl_total_have = ctk.CTkLabel(self, text="Tổng mã có hình: 0", anchor="w")
        self.lbl_total_have.grid(row=5, column=0, columnspan=3, padx=20, pady=3, sticky="w")

        self.lbl_total_missing = ctk.CTkLabel(self, text="Tổng mã thiếu hình: 0", anchor="w")
        self.lbl_total_missing.grid(row=6, column=0, columnspan=3, padx=20, pady=3, sticky="w")

        self.lbl_total_images = ctk.CTkLabel(self, text="Tổng hình trong thư mục: 0", anchor="w")
        self.lbl_total_images.grid(row=7, column=0, columnspan=3, padx=20, pady=3, sticky="w")

        self.lbl_total_extra = ctk.CTkLabel(self, text="Tổng hình phụ: 0", anchor="w")
        self.lbl_total_extra.grid(row=8, column=0, columnspan=3, padx=20, pady=3,sticky="w")

        self.txt_log = ctk.CTkTextbox(self, width=700, height=300)
        self.txt_log.grid(row=9, column=0, columnspan=3, padx=20, pady=(10, 20), sticky="nsew")

        self.grid_rowconfigure(9, weight=1)

    def reset_display(self):
        self.txt_log.delete("1.0", "end")

        self.lbl_total_excel.configure(text="Tổng mã Excel: 0")

        self.lbl_total_have.configure(text="Tổng mã có hình: 0")

        self.lbl_total_missing.configure(text="Tổng mã thiếu hình: 0")

        self.lbl_total_images.configure(text="Tổng hình trong thư mục: 0")

        self.lbl_total_extra.configure(text="Tổng hình phụ: 0")

    def browse_excel(self):
        file_path = filedialog.askopenfilename(
            filetypes=[("Excel Files", "*.xlsx *.xls")])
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

    def start_check(self):
        excel_path = self.entry_excel.get().strip()
        folder = self.entry_folder.get().strip()
        if not os.path.isfile(excel_path):
            messagebox.showerror("Lỗi", "Vui lòng chọn đúng file Excel!")
            return

        if not os.path.isdir(folder):
            messagebox.showerror("Lỗi", "Vui lòng chọn đúng thư mục hình ảnh!")
            return

        self.reset_display()

        self.btn_check.configure(state="disabled", text="Đang kiểm tra...")

        try:
            self.check_images(excel_path, folder)

        finally:
            self.btn_check.configure(state="normal", text="Kiểm Tra")

    def check_images(self, excel_path, folder):
        try:
            df = pd.read_excel(excel_path, dtype=str)
            if "jan" not in df.columns:
                raise ValueError("File Excel không có cột 'jan'.")

            if "発注番号" not in df.columns:
                raise ValueError("File Excel không có cột '発注番号'.")

            naming_mode = self.combo_naming.get()

            if naming_mode not in ["jan", "shohin_code"]:
                raise ValueError("Cách đối chiếu tên hình không hợp lệ.")

            self.log(f"-> Đối chiếu tên hình theo: {naming_mode}")
            products = []
            for _, row in df.iterrows():
                jan = str(row["jan"] if not pd.isna(row["jan"]) else "").strip()
                shohin_code = str(row["発注番号"] if not pd.isna(row["発注番号"]) else "").strip()
                if jan.endswith(".0"):
                    jan = jan[:-2]
                if shohin_code.endswith(".0"):
                    shohin_code = shohin_code[:-2]
                if not jan and not shohin_code:
                    continue
                if naming_mode == "jan":
                    image_code = jan
                else:
                    image_code = re.sub(r'[\\/*?:"<>|-]', "", shohin_code)
                if not image_code:
                    continue
                products.append({
                    "jan": jan,
                    "shohin_code": shohin_code,
                    "image_code": image_code
                })

            image_extensions = {".jpg", ".jpeg", ".png", ".webp"}
            image_files = [
                file
                for file in Path(folder).iterdir()
                if (
                    file.is_file()
                    and file.suffix.lower()
                    in image_extensions
                )
            ]

            total_images = len(image_files)
            image_map = {
                product["image_code"]: []
                for product in products
            }

            for file in image_files:
                stem = file.stem
                if stem in image_map:
                    image_map[stem].append({"file": file.name, "type": "main", "index": 0})
                    continue

                match = re.fullmatch(r"(.+)_(\d+)", stem)

                if match:
                    base_code = match.group(1)
                    image_index = int(match.group(2))

                    if base_code in image_map:
                        image_map[base_code].append({"file": file.name, "type": "sub", "index": image_index})

            missing = []
            total_have = 0
            total_sub_images = 0
            detail_list = []

            for product in products:
                jan = product["jan"]
                shohin_code = product["shohin_code"]
                image_code = product["image_code"]
                images = image_map.get(image_code, [])
                main_images = [
                    item
                    for item in images
                    if item["type"] == "main"
                ]

                sub_images = [
                    item
                    for item in images
                    if item["type"] == "sub"
                ]
                main_count = len(main_images)
                sub_count = len(sub_images)
                if main_count > 0:
                    total_have += 1
                else:
                    missing.append({"jan": jan, "発注番号": shohin_code})

                total_sub_images += (sub_count)

                detail_list.append({"mã": image_code, "số lượng hình chính": main_count, "số lượng hình phụ": sub_count})

            self.lbl_total_excel.configure(text=(f"Tổng mã Excel: " f"{len(products)}"))
            self.lbl_total_have.configure(text=(f"Tổng mã có hình: " f"{total_have}"))

            self.lbl_total_missing.configure(text=(f"Tổng mã thiếu hình: " f"{len(missing)}"))
            self.lbl_total_images.configure(text=(f"Tổng hình trong thư mục: "f"{total_images}"))

            self.lbl_total_extra.configure(text=(f"Tổng hình phụ: "f"{total_sub_images}"))

            self.log("========================================")
            self.log("KẾT QUẢ KIỂM TRA HÌNH")
            self.log("========================================")
            self.log(f"Cách đối chiếu: {naming_mode}")
            self.log(f"Tổng mã Excel: {len(products)}")
            self.log(f"Tổng mã có hình: {total_have}")
            self.log(f"Tổng mã thiếu hình: {len(missing)}")
            self.log(f"Tổng hình trong thư mục: {total_images}")
            self.log(f"Tổng hình phụ: {total_sub_images}")
            self.log("\n===== MÃ THIẾU HÌNH =====")

            if missing:
                for item in missing:
                    if naming_mode == "jan":
                        self.log(item["jan"])
                    else:
                        self.log(item["発注番号"])
            else:
                self.log("Không có mã nào thiếu hình.")

            detail_df = pd.DataFrame(detail_list, columns=["mã", "số lượng hình chính", "số lượng hình phụ"])
            detail_path = (Path(folder) / "image_details.xlsx")
            detail_df.to_excel(detail_path,index=False)

            missing_codes = []
            for item in missing:
                if naming_mode == "jan":
                    missing_codes.append(item["jan"])
                else:
                    missing_codes.append(item["発注番号"])
            missing_df = pd.DataFrame({"mã": missing_codes})
            missing_path = (Path(folder) / "missing_images.xlsx")
            missing_df.to_excel(missing_path,index=False)

            self.log("\n========================================")
            self.log(f"Đã lưu chi tiết hình:")
            self.log(str(detail_path))
            self.log(f"\nĐã lưu danh sách mã thiếu:")
            self.log(str(missing_path))
        except PermissionError:
            messagebox.showerror(
                "Lỗi",
                "Không thể ghi file Excel.\n"
                "Hãy đóng các file kết quả đang mở."
            )
        except Exception as e:
            self.log(f"Lỗi: {type(e).__name__}: {e}")
            messagebox.showerror("Lỗi", f"Không thể kiểm tra:\n{e}")