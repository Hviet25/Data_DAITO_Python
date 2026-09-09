import os
import customtkinter as ctk
from tkinter import filedialog, messagebox
from PIL import Image

class PngToJpgTab(ctk.CTkFrame):
    def __init__(self, master, **kwargs):
        super().__init__(master, **kwargs)

        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(7, weight=1)

        # Tiêu đề Tool
        self.title_label = ctk.CTkLabel(self, text="Công cụ chuyển đổi PNG sang JPG", font=("Segoe UI", 20, "bold"))
        self.title_label.grid(row=0, column=0, columnspan=3, padx=20, pady=(20, 30), sticky="w")

        # --- Input ---
        self.lbl_input = ctk.CTkLabel(self, text="Thư mục chứa PNG:")
        self.lbl_input.grid(row=1, column=0, padx=20, pady=10, sticky="e")
        
        self.input_entry = ctk.CTkEntry(self, width=400)
        self.input_entry.grid(row=1, column=1, padx=10, pady=10)
        
        self.btn_input = ctk.CTkButton(self, text="Chọn...", width=80, command=self.browse_input)
        self.btn_input.grid(row=1, column=2, padx=10, pady=10)

        # --- Output ---
        self.lbl_output = ctk.CTkLabel(self, text="Thư mục lưu JPG:")
        self.lbl_output.grid(row=2, column=0, padx=20, pady=10, sticky="e")
        
        self.output_entry = ctk.CTkEntry(self, width=400)
        self.output_entry.grid(row=2, column=1, padx=10, pady=10)
        
        self.btn_output = ctk.CTkButton(self, text="Chọn...", width=80, command=self.browse_output)
        self.btn_output.grid(row=2, column=2, padx=10, pady=10)

        # --- Nút Chạy ---
        self.btn_run = ctk.CTkButton(self, text="Bắt đầu chuyển đổi", fg_color="green", hover_color="darkgreen", font=("Segoe UI", 14, "bold"), command=self.start_conversion)
        self.btn_run.grid(row=3, column=1, pady=30)

    # --- Các hàm logic ---
    def browse_input(self):
        folder = filedialog.askdirectory()
        if folder:
            self.input_entry.delete(0, 'end')
            self.input_entry.insert(0, folder)

    def browse_output(self):
        folder = filedialog.askdirectory()
        if folder:
            self.output_entry.delete(0, 'end')
            self.output_entry.insert(0, folder)

    def start_conversion(self):
        input_folder = self.input_entry.get()
        output_folder = self.output_entry.get()
        
        if not os.path.isdir(input_folder) or not os.path.isdir(output_folder):
            messagebox.showerror("Lỗi", "Vui lòng chọn đúng thư mục đầu vào và đầu ra.")
            return

        count = 0
        for file in os.listdir(input_folder):
            if file.lower().endswith(".png"):
                png_path = os.path.join(input_folder, file)
                jpg_name = os.path.splitext(file)[0] + ".jpg"
                jpg_path = os.path.join(output_folder, jpg_name)

                try:
                    img = Image.open(png_path).convert("RGBA")
                    background = Image.new("RGB", img.size, (255, 255, 255))
                    background.paste(img, mask=img.split()[3])  # copy alpha
                    background.save(jpg_path, "JPEG")
                    count += 1
                except Exception as e:
                    print(f"Error converting {file}: {e}")
        
        messagebox.showinfo("Hoàn tất", f"Đã chuyển đổi {count} file PNG sang JPG.")