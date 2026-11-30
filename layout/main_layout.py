import customtkinter as ctk

def create_main_layout(app):
        app.sidebar = ctk.CTkFrame(app, width=240, corner_radius=0, fg_color=("#F5F7FA", "#15171A") )
        app.sidebar.grid( row=0, column=0, sticky="nsew" )
        app.sidebar.grid_propagate(False)
        app.sidebar.grid_columnconfigure(0, weight=1)
        app.sidebar.grid_rowconfigure(10, weight=1)

        app.main_container = ctk.CTkFrame(app, corner_radius=14, fg_color=("#FFFFFF", "#1B1D21"))
        app.main_container.grid( row=0, column=1, padx=(8, 15), pady=15, sticky="nsew" )
        app.main_container.grid_rowconfigure(0, weight=1)
        app.main_container.grid_columnconfigure(0, weight=1)

def create_pages(app):
        app.general_page = ctk.CTkFrame(app.main_container, fg_color="transparent" )
        app.task_page = ctk.CTkFrame(app.main_container, fg_color="transparent" ) 
        app.unei_page = ctk.CTkFrame(app.main_container, fg_color="transparent")

        app.pages["general"] = app.general_page
        app.pages["task"] = app.task_page
        app.pages["unei"] = app.unei_page
        app.sc_page = ctk.CTkFrame(app.main_container, fg_color="transparent")
        app.pages["sc"] = app.sc_page

        for page in app.pages.values():
            page.grid( row=0, column=0, sticky="nsew")
        
        hide_all_pages(app)

def hide_all_pages(app):
        if hasattr(app, "general_page"):
            app.general_page.grid_remove()

        if hasattr(app, "task_page"):
            app.task_page.grid_remove()

        if hasattr(app, "unei_page"):
            app.unei_page.grid_remove()

        if hasattr(app, "sc_page"):
            app.sc_page.grid_remove()

