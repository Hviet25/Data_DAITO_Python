import customtkinter as ctk

# Import các Tab từ thư mục tabs
from tabs.png_to_jpg import PngToJpgTab
from tabs.image_resize import ImageResizeTab
from tabs.idaten_image import IdatenImageTab

ctk.set_appearance_mode("System")
ctk.set_default_color_theme("blue")

class App(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("Tool Box Xử Lý Ảnh & Crawl Data")
        self.geometry("1000x650")

        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        # ================= SIDEBAR =================
        self.sidebar = ctk.CTkFrame(self, width=220, corner_radius=0)
        self.sidebar.grid(row=0, column=0, sticky="nsew")
        self.sidebar.grid_rowconfigure(5, weight=1)

        # Nút Tool 1
        self.btn_tool1 = ctk.CTkButton(
            self.sidebar, text="1. Đổi PNG sang JPG", font=("Segoe UI", 13, "bold"),
            command=lambda: self.show_tab(PngToJpgTab)
        )
        self.btn_tool1.grid(row=0, column=0, padx=20, pady=(30, 10))

        # Nút Tool 2
        self.btn_tool2 = ctk.CTkButton(
            self.sidebar, text="2. Đóng khung sRGB", font=("Segoe UI", 13, "bold"),
            command=lambda: self.show_tab(ImageResizeTab)
        )
        self.btn_tool2.grid(row=1, column=0, padx=20, pady=10)

        # Nút Tool 3 (Idaten Crawl)
        self.btn_tool3 = ctk.CTkButton(
            self.sidebar, text="3. Crawl Ảnh Idaten", font=("Segoe UI", 13, "bold"),
            fg_color="#008080", hover_color="#004d4d",
            command=lambda: self.show_tab(IdatenImageTab)
        )
        self.btn_tool3.grid(row=2, column=0, padx=20, pady=10)

        # Switch giao diện
        self.switch_theme = ctk.CTkSwitch(self.sidebar, text="Chế độ tối", command=self.toggle_theme)
        self.switch_theme.grid(row=6, column=0, padx=20, pady=20, sticky="s")
        if ctk.get_appearance_mode() == "Dark":
            self.switch_theme.select()

        # ================= MAIN CONTAINER =================
        self.main_container = ctk.CTkFrame(self, corner_radius=10)
        self.main_container.grid(row=0, column=1, padx=15, pady=15, sticky="nsew")

        # Hiển thị mặc định Tool Crawl Ảnh Idaten khi mở app
        self.show_tab(IdatenImageTab)

    def toggle_theme(self):
        if self.switch_theme.get() == 1:
            ctk.set_appearance_mode("Dark")
        else:
            ctk.set_appearance_mode("Light")

    def show_tab(self, tab_class):
        for widget in self.main_container.winfo_children():
            widget.destroy()
            
        new_tab = tab_class(master=self.main_container)
        new_tab.pack(fill="both", expand=True)

if __name__ == "__main__":
    app = App()
    app.mainloop()