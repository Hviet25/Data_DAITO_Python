import os, csv, re, subprocess, shutil
from pathlib import Path
from datetime import datetime
import customtkinter as ctk
from tkinter import filedialog, messagebox
import pandas as pd
from tabs.authority import Authority

class KeppinHanbaiTab(ctk.CTkFrame):
    def __init__(self, master, **kwargs):
        super().__init__(master, fg_color="transparent", **kwargs)

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)

        self.config_card = ctk.CTkFrame(self, corner_radius=12)
        self.config_card.grid(row=0, column=0, padx=20, pady=(20, 10), sticky="ew")
        self.config_card.grid_columnconfigure((1, 3), weight=1)

        ctk.CTkLabel(
            self.config_card, 
            text="Nhà cung cấp:", 
            font=ctk.CTkFont(weight="bold")
        ).grid(row=0, column=0, padx=(15, 5), pady=15, sticky="w")

        self.combo_supplier = ctk.CTkComboBox(
            self.config_card, 
            values=["428", "240"], 
            height=36, 
            corner_radius=8
        )
        self.combo_supplier.set("428")
        self.combo_supplier.grid(row=0, column=1, padx=(5, 20), pady=15, sticky="ew")

        ctk.CTkLabel(
            self.config_card, 
            text="Loại xử lý:", 
            font=ctk.CTkFont(weight="bold")
        ).grid(row=0, column=2, padx=(15, 5), pady=15, sticky="w")

        self.combo_type = ctk.CTkComboBox(
            self.config_card, 
            values=["欠品", "販売"], 
            height=36, 
            corner_radius=8
        )
        self.combo_type.set("欠品")
        self.combo_type.grid(row=0, column=3, padx=(5, 15), pady=15, sticky="ew")

        self.io_card = ctk.CTkFrame(self, corner_radius=12)
        self.io_card.grid(row=1, column=0, padx=20, pady=5, sticky="ew")
        self.io_card.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(
            self.io_card, 
            text="File JP:", 
            font=ctk.CTkFont(weight="bold")
        ).grid(row=0, column=0, padx=15, pady=(15, 8), sticky="w")

        self.entry_jp = ctk.CTkEntry(
            self.io_card, 
            placeholder_text="Chọn đường dẫn file JP (.csv, .xlsx, .xls)...", 
            height=36, 
            corner_radius=8
        )
        self.entry_jp.grid(row=0, column=1, padx=(0, 10), pady=(15, 8), sticky="ew")

        self.btn_jp = ctk.CTkButton(
            self.io_card, 
            text="Duyệt...", 
            width=90, 
            height=36, 
            corner_radius=8, 
            command=self.browse_jp
        )
        self.btn_jp.grid(row=0, column=2, padx=(0, 15), pady=(15, 8))

        ctk.CTkLabel(
            self.io_card, 
            text="File EDI:", 
            font=ctk.CTkFont(weight="bold")
        ).grid(row=1, column=0, padx=15, pady=(8, 15), sticky="w")

        self.entry_edi = ctk.CTkEntry(
            self.io_card, 
            placeholder_text="Chọn đường dẫn file EDI (.csv, .xlsx, .xls)...", 
            height=36, 
            corner_radius=8
        )
        self.entry_edi.grid(row=1, column=1, padx=(0, 10), pady=(8, 15), sticky="ew")

        self.btn_edi = ctk.CTkButton(
            self.io_card, 
            text="Duyệt...", 
            width=90, 
            height=36, 
            corner_radius=8, 
            command=self.browse_edi
        )
        self.btn_edi.grid(row=1, column=2, padx=(0, 15), pady=(8, 15))

        self.action_card = ctk.CTkFrame(self, corner_radius=12)
        self.action_card.grid(row=2, column=0, padx=20, pady=(10, 20), sticky="nsew")
        self.action_card.grid_columnconfigure(0, weight=1)
        self.action_card.grid_rowconfigure(1, weight=1)

        self.btn_start = ctk.CTkButton(
            self.action_card,
            text="Bắt Đầu Xử Lý",
            font=ctk.CTkFont(size=14, weight="bold"),
            height=42,
            corner_radius=8,
            fg_color="#1f6aa5",
            hover_color="#144870",
            command=self.start_processing
        )
        self.btn_start.grid(row=0, column=0, padx=15, pady=15, sticky="ew")

        self.txt_log = ctk.CTkTextbox(
            self.action_card, 
            corner_radius=8, 
            border_width=1, 
            border_color="gray30"
        )
        self.txt_log.grid(row=1, column=0, padx=15, pady=(0, 15), sticky="nsew")

        Authority.add(self, 3, "Tyler")

    def log(self, text):
        self.txt_log.insert("end", text + "\n")
        self.txt_log.see("end")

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
        jp_headers, jp_rows, _, _ = self.read_source_file(jp_path)
        edi_headers, edi_rows, edi_dialect, edi_encoding = self.read_source_file(edi_path)
        
        self.log(f"EDI encoding: {edi_encoding}")
        self.log(f"EDI headers: {edi_headers}")
        
        jp_headers_clean = {h.strip(): h for h in jp_headers}
        edi_headers_clean = {h.strip(): h for h in edi_headers}
        
        if "JANコード" not in jp_headers_clean and supplier == "428":
            raise ValueError("File JP của NCC 428 không có cột JANコード.")
        if "在庫数" not in jp_headers_clean and supplier == "428":
            raise ValueError("File JP của NCC 428 không có cột 在庫数.")
        if "自社コード" not in jp_headers_clean and supplier == "240":
            raise ValueError("File JP của NCC 240 không có cột 自社コード.")
        if "数量" not in jp_headers_clean and supplier == "240":
            raise ValueError("File JP của NCC 240 không có cột 数量.")
        if "JANコード" not in edi_headers_clean:
            raise ValueError("File EDI không có cột JANコード.")
        if "ステータス" not in edi_headers_clean:
            raise ValueError("File EDI không có cột ステータス.")
        if "期日指定" not in edi_headers_clean:
            raise ValueError("File EDI không có cột 期日指定.")
            
        jp_code_col = jp_headers_clean["JANコード"] if supplier == "428" else jp_headers_clean["自社コード"]
        stock_col = jp_headers_clean["在庫数"] if supplier == "428" else jp_headers_clean["数量"]
        
        target_status = "欠品" if process_type == "欠品" else "販売"
        today = datetime.now().strftime("%Y-%m-%d")
        target_jans = set()
        
        for row in jp_rows:
            code = self.normalize_jan(row.get(jp_code_col, ""))
            stock_raw = self.normalize_jan(row.get(stock_col, ""))
            if not code or not stock_raw:
                continue
            try:
                stock = float(stock_raw.replace(",", ""))
            except Exception:
                continue
            if (process_type == "欠品" and stock == 0) or (process_type == "販売" and stock != 0):
                target_jans.add(code)
                
        edi_jan_col = edi_headers_clean["JANコード"]
        status_col = edi_headers_clean["ステータス"]
        date_col = edi_headers_clean["期日指定"]

        same_status_rows = []

        for row in edi_rows:
            edi_jan = self.normalize_jan(row.get(edi_jan_col, ""))
            edi_status = str(row.get(status_col, "")).strip()

            if edi_jan in target_jans and edi_status == target_status:
                same_status_rows.append(edi_jan)

        if same_status_rows:
            same_status_jans = list(dict.fromkeys(same_status_rows))

            messagebox.showwarning(
                "Không thể xử lý",
                f"Đã chọn xử lý: {process_type}\n\n"
                f"File EDI đã có {len(same_status_jans)} JAN "
                f"đang ở trạng thái 「{target_status}」.\n\n"
                f"Vui lòng chọn lại loại xử lý."
            )

            self.log(
                f"KHÔNG XỬ LÝ: Có {len(same_status_jans)} JAN "
                f"đã có ステータス = {target_status}."
            )

            for jan in same_status_jans[:20]:
                self.log(f"  - {jan}")

            if len(same_status_jans) > 20:
                self.log(f"  ... và còn {len(same_status_jans) - 20} JAN khác.")

            return

        matched_rows = []
        matched_count = 0
        
        for row in edi_rows:
            edi_jan = self.normalize_jan(row.get(edi_jan_col, ""))
            if edi_jan in target_jans:
                row[edi_jan_col] = edi_jan
                row[status_col] = target_status
                row[date_col] = today
                matched_rows.append(row)
                matched_count += 1
                
        date_name = datetime.now().strftime("%d%m%Y")
        output_name = f"{supplier}_{'keppin' if process_type == '欠品' else 'hanbai'}_{date_name}.csv"
        output_path = str(Path(edi_path).parent / output_name)
        
        self.write_csv_safe(output_path, edi_headers, matched_rows, edi_dialect, edi_encoding)
        
        self.log(f"Nhà cung cấp: {supplier}")
        self.log(f"Xử lý: {process_type}")
        self.log(f"JP: {jp_path}")
        self.log(f"EDI: {edi_path}")
        self.log(f"Ngày xử lý: {today}")
        self.log(f"Số JAN đủ điều kiện từ JP: {len(target_jans)}")
        self.log(f"Số dòng EDI match: {matched_count}")
        self.log(f"Số dòng EDI bị xóa: {len(edi_rows) - matched_count}")
        self.log(f"File kết quả: {output_path}")
        
        messagebox.showinfo("Hoàn tất", f"Đã xử lý {matched_count} dòng EDI.\n\nFile:\n{output_path}")