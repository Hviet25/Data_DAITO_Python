import customtkinter as ctk

class Authority:
    @staticmethod
    def add(parent, row, developer):
        footer = ctk.CTkFrame(parent, fg_color="transparent")
        footer.grid(row=row, column=0, padx=20, pady=(0, 10), sticky="ew")
        ctk.CTkLabel(footer, text=f"Developed by: {developer}", font=("Segoe UI", 12), text_color=("gray50", "gray60")).pack(side="left", padx=(2, 15))
        return footer