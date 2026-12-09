import os
import re
import threading
import pandas as pd
import customtkinter as ctk
from layout.widgets import ERROR_TEXT, OK_TEXT, LogBox, TileRow, action_buttons, code_input, path_field, tool_page
from pathlib import Path
from tkinter import filedialog, messagebox


class CountMissingImageTab(ctk.CTkFrame):

    def __init__(self, master, **kwargs):
        super().__init__(master, fg_color="transparent", **kwargs)

        left, right = tool_page(self, "Count & Missing Images", "Đếm hình chính, hình phụ và tìm mã thiếu hình. Kết quả lưu vào 2 file Excel trong thư mục hình.")
        self.txt_codes = code_input(left, "Danh sách mã", "Dán từ Excel, mỗi dòng 1 mã.",
                                    lambda text: f"{len(self.parse_pasted_codes(text)):,} mã")
        self.entry_folder = path_field(left, 4, "Thư mục hình ảnh", self.browse_folder, "Thư mục chứa ảnh")
        self.btn_check, self.btn_clear_codes = action_buttons(left, 5, "Kiểm tra", self.start_check_thread, ("Xóa danh sách", self.clear_codes))

        right.grid_rowconfigure(1, weight=1)
        self.tiles = TileRow(right, [("codes", "Tổng mã", None, ""), ("have", "Có hình", OK_TEXT, ""), ("missing", "Thiếu", ERROR_TEXT, ""),
                                     ("images", "Tổng ảnh", None, ""), ("extra", "Ảnh phụ", None, "")])
        self.tiles.grid(row=0, column=0, padx=14, pady=(14, 10), sticky="ew")
        self.txt_log = LogBox(right)
        self.txt_log.grid(row=1, column=0, padx=14, pady=(0, 14), sticky="nsew")

    def reset_display(self):
        self.txt_log.clear()
        self.tiles.clear()

    def clear_codes(self):
        self.txt_codes.delete("1.0", "end")
        self.txt_codes.recount()
        self.reset_display()

    def browse_folder(self):
        folder_path = filedialog.askdirectory()

        if folder_path:
            self.entry_folder.delete(0, "end")
            self.entry_folder.insert(0, folder_path)
            self.reset_display()

    def log(self, text):
        self.txt_log.add(text)

    def normalize_code(self, value):
        if value is None:
            return ""

        value = str(value).strip()

        if value.endswith(".0"):
            value = value[:-2]

        return re.sub(r'[\\/*?:"<>|-]', "", value)

    def parse_pasted_codes(self, text):
        # Paste từ Excel: mỗi dòng 1 mã, nhiều cột cách nhau bằng Tab.
        # Cũng chấp nhận dấu phẩy / chấm phẩy làm dấu phân cách.
        codes = []
        seen = set()

        for raw in re.split(r"[\r\n\t,;]+", text):
            code = self.normalize_code(raw)

            if not code or code in seen:
                continue

            seen.add(code)
            codes.append(code)

        return codes

    def start_check_thread(self):
        codes = self.parse_pasted_codes(self.txt_codes.get("1.0", "end"))
        folder = self.entry_folder.get().strip()

        if not codes:
            messagebox.showerror(
                "Lỗi",
                "Vui lòng paste danh sách mã vào ô bên trái!"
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
            args=(codes, folder),
            daemon=True
        ).start()

    def check_images(self, codes, folder):
        try:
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

            # Hình chính: <mã>.jpg  |  Hình phụ: <mã>_1.jpg, <mã>_2.jpg, ...
            for file in image_files:
                stem = file.stem
                image_code = self.normalize_code(stem)

                # Ưu tiên khớp nguyên tên (kể cả mã có dạng "ABC_1")
                if image_code in image_map:
                    image_map[image_code]["main"] += 1
                    continue

                match = re.fullmatch(r"(.+)_(\d+)", stem)

                if match:
                    base_code = self.normalize_code(match.group(1))
                    if base_code in image_map:
                        image_map[base_code]["sub"] += 1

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

            self.after(0, lambda: self.tiles.set(codes=total_codes, have=total_have, missing=total_missing,
                                                 images=total_images, extra=total_sub_images))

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
                    text="Kiểm tra"
                )
            )