import os, csv, re, subprocess, shutil
from pathlib import Path
from datetime import datetime
import customtkinter as ctk
from tkinter import filedialog, messagebox
import pandas as pd
from tabs.authority import Authority


class KeppinHanbaiTab(ctk.CTkFrame):
    SUPPLIER_CONFIG = {
        "428": {
            "jp_code_column": "JANコード", 
            "edi_code_column": "JANコード",
            "operations": {
                "欠品": {
                    "mode": "stock",
                    "stock_column": "在庫数",
                    "condition": "zero",
                    "target_status": "欠品",
                    "output_prefix": "keppin",
                },
                "販売": {
                    "mode": "stock",
                    "stock_column": "在庫数",
                    "condition": "nonzero",
                    "target_status": "販売",
                    "output_prefix": "hanbai",
                },
            },
        },
        
        "240": {
            "jp_code_column": "自社コード",
            "edi_code_column": "JANコード",
            "operations": {
                "欠品": {
                    "mode": "stock",
                    "stock_column": "在庫数",
                    "condition": "zero",
                    "target_status": "欠品",
                    "output_prefix": "keppin",
                },
                "販売": {
                    "mode": "stock",
                    "stock_column": "在庫数",
                    "condition": "nonzero",
                    "target_status": "販売",
                    "output_prefix": "hanbai",
                },
            },
        },

        "662": {
            "jp_code_column": "JAN",
            "edi_code_column": "JANコード",
            "operations": {
                "欠品": {
                    "mode": "stock",
                    "stock_column": "在庫数",
                    "condition": "zero",
                    "target_status": "欠品",
                    "output_prefix": "keppin",
                },
                "販売": {
                    "mode": "stock",
                    "stock_column": "在庫数",
                    "condition": "nonzero",
                    "target_status": "販売",
                    "output_prefix": "hanbai",
                },
            },
        },

        "498": {
            "jp_code_column": "大都様コード",
            "edi_code_column": "商品コード",
            "operations": {
                "販売":{
                    "mode": "code_list_transition",
                    "from_status": "販売",
                    "target_status": "欠品",
                    "update_date" : True,
                    "output_prefix": "keppin",
                },
            },
        },
    }

    def __init__(self, master, **kwargs):
        super().__init__(master, fg_color="transparent", **kwargs)
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)
        self.config_card = ctk.CTkFrame(self, corner_radius=12)
        self.config_card.grid(row=0, column=0, padx=20, pady=(20, 10), sticky="ew")
        self.config_card.grid_columnconfigure((1, 3), weight=1)
        ctk.CTkLabel(self.config_card,  text="Nhà cung cấp:",  font=ctk.CTkFont(weight="bold")  ).grid(row=0, column=0, padx=(15, 5), pady=15, sticky="w")
        self.combo_supplier = ctk.CTkComboBox(self.config_card,  values=list(self.SUPPLIER_CONFIG.keys()),  height=36,  corner_radius=8, command=self.on_supplier_change)
        self.combo_supplier.set("428")
        self.combo_supplier.grid(row=0, column=1, padx=(5, 20), pady=15, sticky="ew")
        ctk.CTkLabel(self.config_card,  text="Loại xử lý:",  font=ctk.CTkFont(weight="bold")  ).grid(row=0, column=2, padx=(15, 5), pady=15, sticky="w")
        self.combo_type = ctk.CTkComboBox(self.config_card, values=list(self.SUPPLIER_CONFIG["428"]["operations"].keys()), height=36, corner_radius=8)
        self.combo_type.set("欠品")
        self.combo_type.grid(row=0, column=3, padx=(5, 15), pady=15, sticky="ew")
        self.on_supplier_change(self.combo_supplier.get())
        self.io_card = ctk.CTkFrame(self, corner_radius=12)
        self.io_card.grid(row=1, column=0, padx=20, pady=5, sticky="ew")
        self.io_card.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(self.io_card,  text="File JP:",  font=ctk.CTkFont(weight="bold")  ).grid(row=0, column=0, padx=15, pady=(15, 8), sticky="w")
        self.entry_jp = ctk.CTkEntry(self.io_card,  placeholder_text="Chọn đường dẫn file JP (.csv, .xlsx, .xls)...",  height=36,  corner_radius=8)
        self.entry_jp.grid(row=0, column=1, padx=(0, 10), pady=(15, 8), sticky="ew")
        self.btn_jp = ctk.CTkButton(self.io_card,  text="Duyệt...",  width=90,  height=36,  corner_radius=8,  command=self.browse_jp)
        self.btn_jp.grid(row=0, column=2, padx=(0, 15), pady=(15, 8))
        ctk.CTkLabel(self.io_card,  text="File EDI:",  font=ctk.CTkFont(weight="bold")  ).grid(row=1, column=0, padx=15, pady=(8, 15), sticky="w")
        self.entry_edi = ctk.CTkEntry(self.io_card,  placeholder_text="Chọn đường dẫn file EDI (.csv, .xlsx, .xls)...",  height=36,  corner_radius=8)
        self.entry_edi.grid(row=1, column=1, padx=(0, 10), pady=(8, 15), sticky="ew")
        self.btn_edi = ctk.CTkButton(self.io_card,  text="Duyệt...",  width=90,  height=36,  corner_radius=8,  command=self.browse_edi)
        self.btn_edi.grid(row=1, column=2, padx=(0, 15), pady=(8, 15))
        self.action_card = ctk.CTkFrame(self, corner_radius=12)
        self.action_card.grid(row=2, column=0, padx=20, pady=(10, 20), sticky="nsew")
        self.action_card.grid_columnconfigure(0, weight=1)
        self.action_card.grid_rowconfigure(1, weight=1)
        self.btn_start = ctk.CTkButton(self.action_card,  text="Bắt Đầu Xử Lý",  font=ctk.CTkFont(size=14, weight="bold"),  height=42,  corner_radius=8,  fg_color="#1f6aa5",  hover_color="#144870",  command=self.start_processing)
        self.btn_start.grid(row=0, column=0, padx=15, pady=15, sticky="ew")
        self.txt_log = ctk.CTkTextbox(self.action_card,  corner_radius=8,  border_width=1,  border_color="gray30")
        self.txt_log.grid(row=1, column=0, padx=15, pady=(0, 15), sticky="nsew")
        Authority.add(self, 3, "Tyler")

    def log(self, text):
        self.txt_log.insert("end", text + "\n")
        self.txt_log.see("end")

    def on_supplier_change(self, selected_supplier):
        supplier = (selected_supplier or self.combo_supplier.get() ).strip()
        config = self.SUPPLIER_CONFIG.get(supplier, {})
        operations = config.get("operations", {})
        options = list(operations.keys())
        self.combo_type.configure(values=options)
        if options and self.combo_type.get() not in options:
            self.combo_type.set(options[0])

    def browse_jp(self):
        path = filedialog.askopenfilename(
            title="Chọn file JP",
            filetypes=[("All files", "*.*"), ("CSV files", "*.csv"), ("Excel files", "*.xlsx *.xls")]
        )
        if path:
            self.entry_jp.delete(0, "end")
            self.entry_jp.insert(0, path)
            self.txt_log.delete("1.0", "end")

    def browse_edi(self):
        path = filedialog.askopenfilename(
            title="Chọn file EDI",
            filetypes=[("All files", "*.*"), ("CSV files", "*.csv"), ("Excel files", "*.xlsx *.xls")]
        )

        if path:
            self.entry_edi.delete(0, "end")
            self.entry_edi.insert(0, path)
            self.txt_log.delete("1.0", "end")

    def normalize_jan(self, value):
        return re.sub(r"\s+", "", "" if value is None else str(value)).strip()

    def detect_encoding(self, path):
        with open(path, "r", encoding="cp932", newline="") as f:
            rows = list(csv.reader(f))

    def detect_dialect(self, path, encoding):
        with open(path, "r", encoding=encoding, errors="replace", newline="") as f:
            sample = f.read(10000)
        try:
            return csv.Sniffer().sniff(sample, delimiters=",\t;")
        except Exception:
            return csv.excel

    def normalize_header(self, value):
        if value is None:
            return ""
        return re.sub(r"\s+", "", str(value).replace("\ufeff", "").strip())

    def read_source_file(self, path):
        ext = Path(path).suffix.lower()
        if ext == ".csv":
            encoding = "cp932"
            with open(path, "r", encoding=encoding, newline="") as f:
                sample = f.read(4096)
                f.seek(0)
                try:
                    dialect = csv.Sniffer().sniff(sample, delimiters=",\t;")
                except csv.Error:
                    dialect = csv.excel
                    dialect.delimiter = ","
                rows = list(csv.reader(f, dialect))
            if not rows:
                raise ValueError(f"File CSV rỗng: {path}")
            headers = [self.normalize_header(x) for x in rows[0]]
            data = [{headers[i]: r[i].strip() if i < len(r) else "" for i in range(len(headers))} for r in rows[1:]]
            return headers, data, dialect, encoding
        elif ext in (".xlsx", ".xls"):
            df = pd.read_excel(path, dtype=str, keep_default_na=False)
            headers = [self.normalize_header(x) for x in df.columns]
            data = [{headers[i]: str(row.iloc[i]).strip() for i in range(len(headers))} for _, row in df.iterrows()]
            return headers, data, None, None
        else:
            raise ValueError(f"Định dạng file không được hỗ trợ: {path}")

    def write_csv_safe(self, path, headers, rows, dialect=None, encoding="utf-8-sig"):
        if dialect is None:
            dialect = csv.excel
        with open(path, "w", encoding=encoding, newline="") as f:
            writer = csv.writer(f, dialect=dialect, lineterminator="\r\n")
            writer.writerow(headers)
            for row in rows:
                writer.writerow([row.get(h, "") for h in headers])

    def start_processing(self):
        jp_path = self.entry_jp.get().strip()
        edi_path = self.entry_edi.get().strip()
        if not os.path.isfile(jp_path):
            messagebox.showerror("Lỗi", "Vui lòng chọn đúng file JP!")
            return

        if not os.path.isfile(edi_path):
            messagebox.showerror("Lỗi", "Vui lòng chọn đúng file EDI!")
            return

        allowed = (".csv", ".xlsx", ".xls")

        if not jp_path.lower().endswith(allowed):
            messagebox.showerror("Lỗi", "File JP chỉ hỗ trợ CSV, XLSX hoặc XLS!")
            return

        if not edi_path.lower().endswith(allowed):
            messagebox.showerror("Lỗi", "File EDI chỉ hỗ trợ CSV, XLSX hoặc XLS!")
            return

        self.txt_log.delete("1.0", "end")
        self.btn_start.configure(state="disabled", text="Đang xử lý...")
        try:
            self.process_files(jp_path, edi_path)
        except Exception as e:
            self.log(f"Lỗi: {type(e).__name__}: {e}")
            messagebox.showerror("Lỗi", f"Xử lý thất bại:\n{e}")

        finally:
            self.btn_start.configure(state="normal", text="Bắt Đầu Xử Lý")

    def process_files(self, jp_path, edi_path):
        supplier = self.combo_supplier.get().strip()
        process_type = self.combo_type.get().strip()

        # Đọc file
        jp_headers, jp_rows, _, _ = self.read_source_file(jp_path)
        edi_headers, edi_rows, edi_dialect, edi_encoding = (
            self.read_source_file(edi_path)
        )
        self.log(f"EDI encoding: {edi_encoding}")
        self.log(f"EDI headers: {edi_headers}")

        supplier_config = self.SUPPLIER_CONFIG.get(supplier)

        if supplier_config is None:
            supported = ", ".join(self.SUPPLIER_CONFIG.keys())
            raise ValueError(
                f"NCC {supplier} chưa được cấu hình. "
                f"Các NCC hiện hỗ trợ: {supported}."
            )

        operation_config = supplier_config.get(
            "operations", {}
        ).get(process_type)

        if operation_config is None:
            raise ValueError(
                f"NCC {supplier} chưa có cấu hình "
                f"cho thao tác '{process_type}'."
            )

        jp_code_name = operation_config.get(
            "jp_code_column",
            supplier_config.get("jp_code_column"),
        )

        edi_code_name = operation_config.get(
            "edi_code_column",
            supplier_config.get("edi_code_column"),
        )

        if not jp_code_name or not edi_code_name:
            raise ValueError(
                f"NCC {supplier} chưa cấu hình đầy đủ cột mã."
            )

        jp_headers_clean = {
            self.normalize_header(h): h
            for h in jp_headers
        }

        edi_headers_clean = {
            self.normalize_header(h): h
            for h in edi_headers
        }

        jp_code_key = self.normalize_header(jp_code_name)
        edi_code_key = self.normalize_header(edi_code_name)

        if jp_code_key not in jp_headers_clean:
            raise ValueError(
                f"File JP của NCC {supplier} không có "
                f"cột mã '{jp_code_name}'."
            )

        if edi_code_key not in edi_headers_clean:
            raise ValueError(
                f"File EDI không có cột mã '{edi_code_name}'."
            )
        
        if "ステータス" not in edi_headers_clean:
            raise ValueError("File EDI không có cột ステータス.")

        jp_code_col = jp_headers_clean[jp_code_key]
        edi_code_col = edi_headers_clean[edi_code_key]
        status_col = edi_headers_clean["ステータス"]

        update_date = operation_config.get("update_date", True)
        date_col = None

        if update_date:
            if "期日指定" not in edi_headers_clean:
                raise ValueError(
                    "File EDI không có cột 期日指定."
                )

            date_col = edi_headers_clean["期日指定"]

        mode = operation_config.get("mode")
        target_status = operation_config["target_status"]

        today = datetime.now().strftime("%Y-%m-%d")

        target_codes = set()
        stock_col = None

        if mode == "stock":
            stock_column_name = operation_config.get("stock_column")

            if not stock_column_name:
                raise ValueError(
                    f"NCC {supplier}, thao tác {process_type}: "
                    "chưa cấu hình stock_column."
                )

            stock_key = self.normalize_header(stock_column_name)

            if stock_key not in jp_headers_clean:
                raise ValueError(
                    f"File JP của NCC {supplier} không có "
                    f"cột tồn kho '{stock_column_name}'."
                )

            stock_col = jp_headers_clean[stock_key]
            condition = operation_config.get("condition")

            if condition not in ("zero", "nonzero"):
                raise ValueError(
                    f"Điều kiện tồn kho không hợp lệ: {condition}"
                )

            for row in jp_rows:
                code = self.normalize_jan(row.get(jp_code_col, ""))
                stock_raw = self.normalize_jan(row.get(stock_col, ""))

                if not code or not stock_raw:
                    continue

                try:
                    stock = float(stock_raw.replace(",", ""))
                except (ValueError, TypeError):
                    continue

                if condition == "zero" and stock == 0:
                    target_codes.add(code)

                elif condition == "nonzero" and stock != 0:
                    target_codes.add(code)

        elif mode == "code_list_transition":
            for row in jp_rows:
                code = self.normalize_jan(row.get(jp_code_col, ""))

                if code:
                    target_codes.add(code)

        else:
            raise ValueError(
                f"Mode xử lý chưa được hỗ trợ: {mode}"
            )

        if mode == "stock":
            same_status_codes = []

            for row in edi_rows:
                edi_code = self.normalize_jan(
                    row.get(edi_code_col, "")
                )
                edi_status = str(
                    row.get(status_col, "")
                ).strip()

                if (
                    edi_code in target_codes
                    and edi_status == target_status
                ):
                    same_status_codes.append(edi_code)

            if same_status_codes:
                same_status_codes = list(
                    dict.fromkeys(same_status_codes)
                )

                messagebox.showwarning(
                    "Không thể xử lý",
                    f"Đã chọn xử lý: {process_type}\n\n"
                    f"File EDI đã có {len(same_status_codes)} mã "
                    f"đang ở trạng thái 「{target_status}」.\n\n"
                    "Vui lòng kiểm tra lại file và loại xử lý."
                )

                self.log(
                    f"KHÔNG XỬ LÝ: Có {len(same_status_codes)} mã "
                    f"đã có ステータス = {target_status}."
                )

                for code in same_status_codes[:20]:
                    self.log(f"  - {code}")

                if len(same_status_codes) > 20:
                    self.log(
                        f"  ... và còn "
                        f"{len(same_status_codes) - 20} mã khác."
                    )

                return
            
        matched_rows = []
        matched_count = 0

        already_target_count = 0
        skipped_status_count = 0

        from_status = operation_config.get("from_status")

        for row in edi_rows:
            edi_code = self.normalize_jan(
                row.get(edi_code_col, "")
            )

            if not edi_code or edi_code not in target_codes:
                continue

            current_status = str(
                row.get(status_col, "")
            ).strip()

            if mode == "code_list_transition":
                if current_status == target_status:
                    already_target_count += 1
                    continue

                if current_status != from_status:
                    skipped_status_count += 1
                    continue

            row[status_col] = target_status

            if date_col is not None:
                row[date_col] = today

            matched_rows.append(row)
            matched_count += 1

        date_name = datetime.now().strftime("%d%m%Y")

        output_suffix = operation_config.get(
            "output_suffix",
            process_type,
        )

        output_name = (
            f"{supplier}_{output_suffix}_{date_name}.csv"
        )

        output_path = str(
            Path(edi_path).parent / output_name
        )

        self.write_csv_safe(
            output_path,
            edi_headers,
            matched_rows,
            edi_dialect,
            edi_encoding or "utf-8-sig",
        )

        self.log(f"Nhà cung cấp: {supplier}")
        self.log(f"Loại xử lý: {process_type}")
        self.log(f"Cột mã JP: {jp_code_name}")
        self.log(f"Cột mã EDI: {edi_code_name}")
        self.log(f"JP: {jp_path}")
        self.log(f"EDI: {edi_path}")
        self.log(f"Ngày chạy: {today}")
        self.log(f"Số mã đủ điều kiện từ JP: {len(target_codes)}")

        if mode == "stock":
            self.log(f"Cột tồn kho: {stock_col}")
            self.log(
                f"Điều kiện tồn kho: "
                f"{'bằng 0' if condition == 'zero' else 'khác 0'}"
            )

        elif mode == "code_list_transition":
            self.log(
                f"Chuyển trạng thái: {from_status} -> {target_status}"
            )
            self.log(
                f"Số dòng đã ở {target_status}, bỏ qua: "
                f"{already_target_count}"
            )
            self.log(
                f"Số dòng có mã trùng nhưng trạng thái khác "
                f"{from_status}, bỏ qua: {skipped_status_count}"
            )

        self.log(f"Số dòng EDI đưa vào kết quả: {matched_count}")
        self.log(
            f"Số dòng EDI không đưa vào kết quả: "
            f"{len(edi_rows) - matched_count}"
        )
        self.log(f"File kết quả: {output_path}")

        messagebox.showinfo(
            "Hoàn tất",
            f"Đã xử lý {matched_count} dòng EDI.\n\n"
            f"File:\n{output_path}"
        )
