import customtkinter as ctk
from layout.general_tool import *
from layout.task_tool import *
from layout.unei_tool import *
from layout.sc_tool import *

def create_sidebar(app):
        app.logo_frame = ctk.CTkFrame(app.sidebar, fg_color="transparent" )
        app.logo_frame.grid(row=0, column=0, padx=20, pady=(25, 20), sticky="ew" )
        ctk.CTkLabel(app.logo_frame, text="TOOLS", font=("Segoe UI", 24, "bold") ).pack(anchor="w")
        ctk.CTkLabel(app.logo_frame, text="DATA TEAM", font=("Segoe UI", 11), text_color=("gray40", "gray60") ).pack(anchor="w")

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

        app.btn_unei = ctk.CTkButton(app.sidebar, text="◆  UNEI", anchor="w", height=42, corner_radius=8, fg_color="transparent", hover_color=("#E4E8ED", "#25282D"), text_color=("gray15", "gray90"), font=("Segoe UI", 13, "bold"), command=app.toggle_unei_tools)
        app.btn_unei.grid(row=6, column=0, padx=12, pady=3, sticky="ew")
        app.unei_tools_frame = ctk.CTkFrame(app.sidebar, fg_color="transparent")
        app.unei_tools_frame.grid(row=7, column=0, padx=22, sticky="ew")
        app.unei_tools_frame.grid_columnconfigure(0, weight=1)

        app.btn_sc = ctk.CTkButton(app.sidebar, text="◆  SC", anchor="w", height=42, corner_radius=8, fg_color="transparent", hover_color=("#E4E8ED", "#25282D"), text_color=("gray15", "gray90"), font=("Segoe UI", 13, "bold"), command=app.toggle_sc_tools)
        app.btn_sc.grid(row=8, column=0, padx=12, pady=3, sticky="ew")
        app.sc_tools_frame = ctk.CTkFrame(app.sidebar, fg_color="transparent")
        app.sc_tools_frame.grid(row=9, column=0, padx=22, sticky="ew")
        app.sc_tools_frame.grid_columnconfigure(0, weight=1)


        create_general_tool_button(app, "png", "1.  PNG → JPG", 0 )
        create_general_tool_button(app, "resize", "2.  598 × 598", 1 )
        create_general_tool_button(app, "missing", "3.  Count & Missing Images", 2 )
        create_general_tool_button(app, "copy", "4.  Copy Image", 3 )
        create_general_tool_button(app, "ocr", "5.  TIFF → PDF & Word", 4 )
        create_general_tool_button(app, "name_fixer", "6.  Image Name Fixer", 5 )

        create_task_tool_button(app, "idaten", "1.  Idaten Tool", 0 )
        create_task_tool_button(app, "keppin_hanbai", "2.  欠品・販売", 1 )
        create_task_tool_button(app, "rakuten", "3.  Rakuten URL", 2)
        create_task_tool_button(app, "rinrei", "4.  Rinrei Check", 3)
        create_task_tool_button(app, "yamato", "5.  Yamato Tool", 4)

        create_unei_tool_button(app, "no6", "1.  No6.Unei", 0)
        create_unei_tool_button(app, "no19", "2.  No19.Unei", 1)

        create_sc_tool_button(app, "order_supplier", "1.  Order to Supplier", 0)
        create_sc_tool_button(app, "supplier_count", "2.  仕入先別", 1)

        app.general_tools_frame.grid_remove()
        app.task_tools_frame.grid_remove()
        app.unei_tools_frame.grid_remove()
        app.sc_tools_frame.grid_remove()

        app.bottom_frame = ctk.CTkFrame(app.sidebar, fg_color="transparent" )
        app.bottom_frame.grid(row=11, column=0, padx=15, pady=15, sticky="sew" )
        app.bottom_frame.grid_columnconfigure(0, weight=1 )

        app.version_label = ctk.CTkLabel( app.bottom_frame, text="Data Team VN", font=("Segoe UI", 10), text_color=("gray50", "gray60") )
        app.version_label.grid( row=0, column=0, pady=(0, 10) )

        app.switch_theme = ctk.CTkSwitch( app.bottom_frame, text="Chế độ tối", command=app.toggle_theme )
        app.switch_theme.grid( row=1, column=0 )
        if ctk.get_appearance_mode() == "Dark":
            app.switch_theme.select()

