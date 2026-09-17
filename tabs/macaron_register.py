import customtkinter as ctk
import webbrowser

class MacaronRegister(ctk.CTkFrame):
    def __init__(self, master, **kwargs):
        super().__init__(master, fg_color="transparent", **kwargs)

    def open_colab(self):
        webbrowser.open("https://colab.research.google.com/drive/13eXhRuDvoZafcL3UETTvLMVBByWgOFsP?usp=drive_link")