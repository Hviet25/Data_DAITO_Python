import customtkinter as ctk
from tabs.png_to_jpg import PngToJpgTab
from tabs.image_resize import ImageResizeTab
from tabs.idaten_tool import IdatenTab
from tabs.count_and_missing_image import CountMissingImageTab

ctk.set_appearance_mode("System")
ctk.set_default_color_theme("blue")

class App(ctk.CTk):
    def __init__(self):
        super().__init__()

        self.title("Tool Box Xử Lý Ảnh & Crawl Data")
        self.geometry("1000x650")

        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        self.sidebar = ctk.CTkFrame(self, width=220, corner_radius=0)

        self.sidebar.grid(row=0, column=0, sticky="nsew")

        self.sidebar.grid_rowconfigure(5, weight=1)

        self.btn_tool1 = ctk.CTkButton(self.sidebar, text="1. PNG->JPG", font=("Segoe UI", 13, "bold"), command=lambda: self.show_tab("png"))
        self.btn_tool1.grid(row=0, column=0, padx=20, pady=(30, 10))

        self.btn_tool2 = ctk.CTkButton(self.sidebar, text="2. 598x598", font=("Segoe UI", 13, "bold"), command=lambda: self.show_tab("resize"))
        self.btn_tool2.grid(row=1, column=0, padx=20, pady=10)

        self.btn_tool3 = ctk.CTkButton(self.sidebar, text="3. Idaten Tool", font=("Segoe UI", 13, "bold"), fg_color="#008080", hover_color="#004d4d", command=lambda: self.show_tab("idaten"))
        self.btn_tool3.grid(row=2, column=0, padx=20, pady=10)

        self.btn_tool4 = ctk.CTkButton(self.sidebar, text="4. Count & Missing Images", font=("Segoe UI", 13, "bold"), command=lambda: self.show_tab("missing"))
        self.btn_tool4.grid(row=3, column=0, padx=20, pady=10)

        self.switch_theme = ctk.CTkSwitch(self.sidebar, text="Chế độ tối", command=self.toggle_theme)
        self.switch_theme.grid(row=6, column=0, padx=20, pady=20, sticky="s")

        if ctk.get_appearance_mode() == "Dark":
            self.switch_theme.select()

        self.main_container = ctk.CTkFrame(self, corner_radius=10)
        self.main_container.grid(row=0, column=1, padx=15, pady=15, sticky="nsew")
        self.main_container.grid_rowconfigure(0, weight=1)
        self.main_container.grid_columnconfigure(0, weight=1)

        self.tabs = {}

        self.tabs["png"] = PngToJpgTab(master=self.main_container)
        self.tabs["resize"] = ImageResizeTab(master=self.main_container)
        self.tabs["idaten"] = IdatenTab(master=self.main_container)
        self.tabs["missing"] = CountMissingImageTab(master=self.main_container)

        for tab in self.tabs.values():
            tab.grid_forget()

        # self.show_tab("idaten")

    def show_tab(self, tab_name):
        for tab in self.tabs.values():
            tab.grid_forget()

        tab = self.tabs[tab_name]
        tab.grid(row=0, column=0, sticky="nsew")

    def toggle_theme(self):
        if self.switch_theme.get() == 1:
            ctk.set_appearance_mode("Dark")
        else:
            ctk.set_appearance_mode("Light")

if __name__ == "__main__":
    app = App()
    app.mainloop()