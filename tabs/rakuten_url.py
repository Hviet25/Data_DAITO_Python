import json
import re
import time
import threading
import requests
import pandas as pd
import customtkinter as ctk
from tkinter import filedialog, messagebox
from tabs.authority import Authority

APPLICATION_ID = "ec65ace1-9e87-4d23-83e4-b54103335b56"
ACCESS_KEY = "pk_thp8WuFagFNOQh9VnsoWHJ8mAQhhRsHt4NWvW4wUA4q"
PROXY = "https://webservice.rakuten.co.jp/explorer/proxy"

HEADERS = {
    "User-Agent": "Mozilla/5.0",
    "Referer": "https://webservice.rakuten.co.jp/explorer/api/Product/Search",
    "Accept": "application/json"
}


class RakutenTab(ctk.CTkFrame):
    def __init__(self, master, **kwargs):
        super().__init__(master, fg_color="transparent", **kwargs)

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        self.io_card = ctk.CTkFrame(self, corner_radius=12)
        self.io_card.grid(row=0, column=0, padx=20, pady=(20, 10), sticky="ew")
        self.io_card.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(
            self.io_card, 
            text="File Input:", 
            font=ctk.CTkFont(weight="bold")
        ).grid(row=0, column=0, padx=15, pady=(15, 8), sticky="w")

        self.entry_input = ctk.CTkEntry(
            self.io_card, 
            placeholder_text="Chọn đường dẫn file dữ liệu đầu vào (.xlsx, .xls, .csv)...", 
            height=36, 
            corner_radius=8
        )
        self.entry_input.grid(row=0, column=1, padx=(0, 10), pady=(15, 8), sticky="ew")

        self.btn_browse_input = ctk.CTkButton(
            self.io_card, 
            text="Duyệt...", 
            width=90, 
            height=36, 
            corner_radius=8, 
            command=self.browse_input
        )
        self.btn_browse_input.grid(row=0, column=2, padx=(0, 15), pady=(15, 8))

        ctk.CTkLabel(
            self.io_card, 
            text="File Output:", 
            font=ctk.CTkFont(weight="bold")
        ).grid(row=1, column=0, padx=15, pady=(8, 15), sticky="w")

        self.entry_output = ctk.CTkEntry(
            self.io_card, 
            placeholder_text="Chọn đường dẫn và vị trí lưu file kết quả...", 
            height=36, 
            corner_radius=8
        )
        self.entry_output.grid(row=1, column=1, padx=(0, 10), pady=(8, 15), sticky="ew")

        self.btn_browse_output = ctk.CTkButton(
            self.io_card, 
            text="Duyệt...", 
            width=90, 
            height=36, 
            corner_radius=8, 
            command=self.browse_output
        )
        self.btn_browse_output.grid(row=1, column=2, padx=(0, 15), pady=(8, 15))

        self.action_card = ctk.CTkFrame(self, corner_radius=12)
        self.action_card.grid(row=1, column=0, padx=20, pady=(10, 20), sticky="nsew")
        self.action_card.grid_columnconfigure(0, weight=1)
        self.action_card.grid_rowconfigure(1, weight=1)

        self.btn_start = ctk.CTkButton(
            self.action_card,
            text="Bắt Đầu Xử Lý",
            font=ctk.CTkFont(size=14, weight="bold"),
            height=42,
            corner_radius=8,
            fg_color="#2b8a3e",
            hover_color="#1b5e20",
            command=self.start_thread
        )
        self.btn_start.grid(row=0, column=0, padx=15, pady=15, sticky="ew")

        self.log_box = ctk.CTkTextbox(
            self.action_card, 
            corner_radius=8, 
            border_width=1, 
            border_color="gray30"
        )
        self.log_box.grid(row=1, column=0, padx=15, pady=(0, 15), sticky="nsew")

        Authority.add(self, 3, "Risa")

    def browse_input(self):
        filename = filedialog.askopenfilename(
            title="Chọn file dữ liệu đầu vào", 
            filetypes=[("Excel Files", "*.xlsx *.xls"), ("CSV Files", "*.csv"), ("All Files", "*.*")]
        )
        if filename:
            self.entry_input.delete(0, "end")
            self.entry_input.insert(0, filename)
            self.log_box.delete("1.0", "end")

    def browse_output(self):
        filename = filedialog.asksaveasfilename(
            title="Chọn vị trí lưu file kết quả", 
            defaultextension=".xlsx", 
            filetypes=[("Excel Files", "*.xlsx"), ("CSV Files", "*.csv")]
        )
        if filename:
            self.entry_output.delete(0, "end")
            self.entry_output.insert(0, filename)

    def log(self, message):
        self.log_box.insert("end", message + "\n")
        self.log_box.see("end")

    def start_thread(self):
        input_path = self.entry_input.get().strip()
        output_path = self.entry_output.get().strip()

        if not input_path or not output_path:
            messagebox.showwarning("Cảnh báo", "Vui lòng chọn đầy đủ file Input và nơi lưu Output!")
            return

        self.btn_start.configure(state="disabled", text="Đang xử lý...")
        self.log_box.delete("1.0", "end")
        threading.Thread(target=self.process_data, daemon=True).start()

    def process_data(self):
        input_path = self.entry_input.get().strip()
        output_path = self.entry_output.get().strip()
        
        self.after(0, lambda: self.log(">>> Đang đọc file input..."))

        try:
            if input_path.lower().endswith(".csv"):
                df = pd.read_csv(input_path, dtype=str)
            else:
                df = pd.read_excel(input_path, dtype=str)

            if "product_jan" not in df.columns:
                self.after(0, lambda: self.log("[LỖI] File không chứa cột 'product_jan'!"))
                self.after(0, lambda: messagebox.showerror("Lỗi", "Cột 'product_jan' không tồn tại trong file!"))
                return

            df["productUrlPC"] = ""
            df["productName"] = ""
            session = requests.Session()

            for index, row in df.iterrows():
                jan = str(row["product_jan"]).strip()
                if not jan or jan.lower() == "nan":
                    continue

                api = f"https://openapi.rakuten.co.jp/ichibaproduct/api/Product/Search/20250801?format=json&productCode={jan}&applicationId={APPLICATION_ID}&accessKey={ACCESS_KEY}"
                params = {"url": api, "applicationId": APPLICATION_ID, "accessKey": ACCESS_KEY}

                try:
                    r = session.get(PROXY, params=params, headers=HEADERS, timeout=30)
                    if r.status_code != 200:
                        self.after(0, lambda j=jan, status=r.status_code: self.log(f"{j} -> HTTP {status}"))
                        continue

                    proxy_data = r.json()
                    if proxy_data.get("status") != 200:
                        self.after(0, lambda j=jan: self.log(f"{j} -> Proxy Error"))
                        continue

                    data = json.loads(proxy_data["content"])
                    if data.get("count", 0) == 0:
                        self.after(0, lambda j=jan: self.log(f"{j} -> Not Found"))
                        continue

                    product = data["Products"][0]["Product"]
                    if product.get("salesItemCount", 0) == 0:
                        self.after(0, lambda j=jan: self.log(f"{j} -> No Sales Item"))
                        continue

                    url = product.get("productUrlPC")
                    if url:
                        url = url.split("?")[0]
                    else:
                        product_id = product.get("productId")
                        if product_id:
                            url = f"https://product.rakuten.co.jp/product/-/{product_id}/"
                        else:
                            url = ""
                            self.after(0, lambda j=jan: self.log(f"{j} -> No URL"))

                    df.loc[index, "productUrlPC"] = url
                    df.loc[index, "productName"] = product.get("productName", "")
                    self.after(0, lambda j=jan: self.log(f"{j} -> OK"))

                except Exception as e:
                    self.after(0, lambda j=jan, err=e: self.log(f"{j} -> Lỗi: {err}"))

                time.sleep(0.2)

            self.after(0, lambda: self.log(">>> Đang ghi dữ liệu xuất file..."))
            if output_path.lower().endswith(".csv"):
                df.to_csv(output_path, index=False)
            else:
                df.to_excel(output_path, index=False)

            self.after(0, lambda: self.log(f"Hoàn thành! File đã lưu tại: {output_path}"))
            self.after(0, lambda: messagebox.showinfo("Thành công", "Đã lấy và lưu dữ liệu thành công!"))

        except Exception as e:
            self.after(0, lambda err=e: self.log(f"[LỖI HỆ THỐNG] {err}"))
            self.after(0, lambda err=e: messagebox.showerror("Lỗi hệ thống", str(err)))

        finally:
            self.after(0, lambda: self.btn_start.configure(state="normal", text="Bắt Đầu Xử Lý"))