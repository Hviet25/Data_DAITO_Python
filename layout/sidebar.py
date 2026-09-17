import customtkinter as ctk
from layout.general_tool import *
from layout.task_tool import *
from layout.macaron_tool import *

def create_sidebar(app):
        app.logo_frame = ctk.CTkFrame(app.sidebar, fg_color="transparent" )
        app.logo_frame.grid(row=0, column=0, padx=20, pady=(25, 20), sticky="ew" )
        ctk.CTkLabel(app.logo_frame, text="TOOLS", font=("Segoe UI", 24, "bold") ).pack(anchor="w")
        ctk.CTkLabel(app.logo_frame, text="DATA TEAM", font=("Segoe UI", 11), text_color=("gray40", "gray60") ).pack(anchor="w")

        app.btn_document = ctk.CTkButton(app.sidebar, text="▣  DASHBOARD", anchor="w", height=42, corner_radius=8, fg_color="transparent", hover_color=("#E4E8ED", "#25282D"), text_color=("gray15", "gray90"), font=("Segoe UI", 13, "bold"), command=lambda: app.show_page("document"))
        app.btn_document.grid(row=1, column=0, padx=12, pady=3, sticky="ew" )

        app.btn_general = ctk.CTkButton(app.sidebar, text="⚙  GENERAL TOOLS", anchor="w", height=42, corner_radius=8, fg_color="transparent", hover_color=("#E4E8ED", "#25282D"), text_color=("gray15", "gray90"), font=("Segoe UI", 13, "bold"), command=app.toggle_general_tools)
        app.btn_general.grid(row=2, column=0, padx=12, pady=3, sticky="ew" )
        app.general_tools_frame = ctk.CTkFrame(app.sidebar, fg_color="transparent" )
        app.general_tools_frame.grid(row=3, column=0, padx=22, sticky="ew" )
        app.general_tools_frame.grid_columnconfigure( 0, weight=1 )

        app.btn_task = ctk.CTkButton( app.sidebar, text="◆  TASK TOOLS", anchor="w", height=42, corner_radius=8, fg_color="transparent", hover_color=("#E4E8ED", "#25282D"), text_color=("gray15", "gray90"), font=("Segoe UI", 13, "bold"), command=app.toggle_task_tools)
        app.btn_task.grid(row=4, column=0, padx=12, pady=3, sticky="ew" )
        app.task_tools_frame = ctk.CTkFrame( app.sidebar, fg_color="transparent" )
        app.task_tools_frame.grid(row=5, column=0, padx=22, sticky="ew" )
        app.task_tools_frame.grid_columnconfigure(0, weight=1 )

        app.btn_macaron = ctk.CTkButton(app.sidebar, text="◆  MACARON TOOLS", anchor="w", height=42, corner_radius=8, fg_color="transparent", hover_color=("#E4E8ED", "#25282D"), text_color=("gray15", "gray90"), font=("Segoe UI", 13, "bold"), command=app.toggle_macaron_tools)
        app.btn_macaron.grid(row=6, column=0, padx=12, pady=3, sticky="ew")
        app.macaron_tools_frame = ctk.CTkFrame(app.sidebar, fg_color="transparent")
        app.macaron_tools_frame.grid(row=7, column=0, padx=22, sticky="ew")
        app.macaron_tools_frame.grid_columnconfigure(0, weight=1)
        
        create_general_tool_button(app, "png", "1.  PNG → JPG", 0 )
        create_general_tool_button(app, "resize", "2.  598 × 598", 1 )
        create_general_tool_button(app, "missing", "3.  Count & Missing Images", 2 )
        create_general_tool_button(app, "copy", "4.  Copy Image", 3 )

        create_task_tool_button(app, "idaten", "1.  Idaten Tool", 0 )
        create_task_tool_button(app, "keppin_hanbai", "2.  欠品・販売", 1 )
        create_task_tool_button(app, "rakuten", "3.  Rakuten URL", 2)

        create_macaron_tool_button(app, "register", "1.  Filling Template", 0)

        app.general_tools_frame.grid_remove()
        app.task_tools_frame.grid_remove()
        app.macaron_tools_frame.grid_remove()

        app.bottom_frame = ctk.CTkFrame(app.sidebar, fg_color="transparent" )
        app.bottom_frame.grid(row=10, column=0, padx=15, pady=15, sticky="sew" )
        app.bottom_frame.grid_columnconfigure(0, weight=1 )

        app.version_label = ctk.CTkLabel( app.bottom_frame, text="DATA DAITO • v1.0 by Tyler", font=("Segoe UI", 10), text_color=("gray50", "gray60") )
        app.version_label.grid( row=0, column=0, pady=(0, 10) )

        app.switch_theme = ctk.CTkSwitch( app.bottom_frame, text="Chế độ tối", command=app.toggle_theme )
        app.switch_theme.grid( row=1, column=0 )
        if ctk.get_appearance_mode() == "Dark":
            app.switch_theme.select()

