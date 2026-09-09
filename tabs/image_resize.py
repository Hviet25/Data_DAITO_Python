import os
import customtkinter as ctk
from tkinter import filedialog, messagebox
from PIL import Image, ImageCms, UnidentifiedImageError

class ImageResizeTab(ctk.CTkFrame):
    def __init__(self, master, **kwargs):
        super().__init__(master, **kwargs)

        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(7, weight=1)

        self.NEW_WIDTH = 598
        self.NEW_HEIGHT = 598
        self.SRGB_PROFILE = ImageCms.createProfile("sRGB")
        self.SUPPORTED_EXT = tuple(Image.registered_extensions().keys())

        self.title_label = ctk.CTkLabel(self, text="Thêm nền trắng 598x598px & Ép sRGB", font=("Segoe UI", 20, "bold"))
        self.title_label.grid(row=0, column=0, columnspan=3, padx=20, pady=(20, 30), sticky="w")

        self.lbl_input = ctk.CTkLabel(self, text="Thư mục Input:")
        self.lbl_input.grid(row=1, column=0, padx=20, pady=10, sticky="e")
        
        self.input_entry = ctk.CTkEntry(self, width=400)
        self.input_entry.grid(row=1, column=1, padx=10, pady=10)
        
        self.btn_input = ctk.CTkButton(self, text="Chọn...", width=80, command=self.browse_input)
        self.btn_input.grid(row=1, column=2, padx=10, pady=10)

        self.lbl_output = ctk.CTkLabel(self, text="Thư mục Output:")
        self.lbl_output.grid(row=2, column=0, padx=20, pady=10, sticky="e")
        
        self.output_entry = ctk.CTkEntry(self, width=400)
        self.output_entry.grid(row=2, column=1, padx=10, pady=10)
        
        self.btn_output = ctk.CTkButton(self, text="Chọn...", width=80, command=self.browse_output)
        self.btn_output.grid(row=2, column=2, padx=10, pady=10)

        self.btn_run = ctk.CTkButton(self, text="Bắt đầu xử lý", fg_color="#b35900", hover_color="#804000", font=("Segoe UI", 14, "bold"), command=self.run_process)
        self.btn_run.grid(row=3, column=1, pady=30)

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

    def run_process(self):
        input_folder = self.input_entry.get()
        output_folder = self.output_entry.get()
        
        if not input_folder or not output_folder:
            messagebox.showerror("Lỗi", "Vui lòng chọn đủ thư mục Input và Output!")
            return
            
        count = 0
        for root_dir, _, files in os.walk(input_folder):
            for filename in files:
                if filename.lower().endswith(self.SUPPORTED_EXT):
                    try:
                        img_path = os.path.join(root_dir, filename)
                        img = Image.open(img_path)

                        # Ép về sRGB
                        icc_bytes = img.info.get('icc_profile')
                        if icc_bytes:
                            try:
                                src_profile_path = os.path.join(output_folder, "_temp_icc.icc")
                                with open(src_profile_path, "wb") as f:
                                    f.write(icc_bytes)
                                img = ImageCms.profileToProfile(img, src_profile_path, self.SRGB_PROFILE, outputMode='RGB')
                                os.remove(src_profile_path)
                            except Exception:
                                img = img.convert("RGB")
                        else:
                            img = img.convert("RGB")

                        # Resize nếu cần
                        if img.width > self.NEW_WIDTH or img.height > self.NEW_HEIGHT:
                            ratio = min(self.NEW_WIDTH / img.width, self.NEW_HEIGHT / img.height)
                            img = img.resize((int(img.width * ratio), int(img.height * ratio)), Image.LANCZOS)

                        # Thêm nền trắng
                        background = Image.new("RGB", (self.NEW_WIDTH, self.NEW_HEIGHT), (255, 255, 255))
                        x = (self.NEW_WIDTH - img.width) // 2
                        y = (self.NEW_HEIGHT - img.height) // 2
                        background.paste(img, (x, y))

                        relative_path = os.path.relpath(root_dir, input_folder)
                        save_dir = os.path.join(output_folder, relative_path)
                        os.makedirs(save_dir, exist_ok=True)

                        output_path = os.path.join(save_dir, filename)

                        background.save(output_path, quality=100, icc_profile=ImageCms.ImageCmsProfile(self.SRGB_PROFILE).tobytes())
                        count += 1

                    except UnidentifiedImageError:
                        print(f"Bỏ qua file không phải ảnh: {filename}")
                    except Exception as e:
                        print(f"Lỗi xử lý {filename}: {e}")

        messagebox.showinfo("Hoàn thành", f"Đã xử lý {count} ảnh!\nKết quả nằm trong:\n{output_folder}")