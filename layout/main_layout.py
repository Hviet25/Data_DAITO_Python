import customtkinter as ctk
from layout.theme import SEPARATOR, SIDEBAR, WINDOW

def create_main_layout(app):
        app.grid_columnconfigure(2, weight=1)
        app.grid_rowconfigure(0, weight=1)

        app.sidebar = ctk.CTkFrame(app, width=240, corner_radius=0, fg_color=SIDEBAR)
        app.sidebar.grid( row=0, column=0, sticky="nsew" )
        app.sidebar.grid_propagate(False)
        app.sidebar.grid_columnconfigure(0, weight=1)

        ctk.CTkFrame(app, width=1, corner_radius=0, fg_color=SEPARATOR).grid(row=0, column=1, sticky="ns")

        app.main_container = ctk.CTkFrame(app, corner_radius=0, fg_color=WINDOW)
        app.main_container.grid( row=0, column=2, sticky="nsew" )
        app.main_container.grid_rowconfigure(0, weight=1)
        app.main_container.grid_columnconfigure(0, weight=1)
