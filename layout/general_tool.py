import customtkinter as ctk
from tabs.png_to_jpg import PngToJpgTab
from tabs.image_resize import ImageResizeTab
from tabs.count_and_missing_image import CountMissingImageTab
from tabs.copy_image import StringAndCopyTab
from tabs.ocr_converter import OcrConverterTab
from tabs.image_name_fixer import ImageNameFixerTab

def create_general_tool_button(app, name, text, row):
        button = ctk.CTkButton(app.general_tools_frame, text=text, anchor="w", height=34, corner_radius=7, fg_color="transparent", hover_color=("#E8ECF1", "#282C31"), text_color=("gray25", "gray80"), font=("Segoe UI", 12), command=lambda n=name: app.show_general_tool(n))
        button.grid(row=row, column=0, padx=0, pady=2, sticky="ew" )
        app.general_tool_buttons[name] = button

def create_general_tools(app):
        app.general_page.grid_columnconfigure( 0, weight=1 )
        app.general_page.grid_rowconfigure( 0, weight=1 )

        app.general_container = ctk.CTkFrame( app.general_page, fg_color="transparent" )
        app.general_container.grid( row=0, column=0, sticky="nsew" )
        app.general_container.grid_rowconfigure(0, weight=1 )
        app.general_container.grid_columnconfigure(0, weight=1 )

        app.general_tools["png"] = PngToJpgTab(master=app.general_container)
        app.general_tools["resize"] = ImageResizeTab(master=app.general_container)
        app.general_tools["missing"] = CountMissingImageTab(master=app.general_container)
        app.general_tools["copy"] = StringAndCopyTab(master=app.general_container)
        app.general_tools["ocr"] = OcrConverterTab(master=app.general_container)
        app.general_tools["name_fixer"] = ImageNameFixerTab(master=app.general_container)

        for tool in app.general_tools.values():
            tool.grid( row=0, column=0, sticky="nsew" ) 
            tool.grid_remove()

def hide_general_tools(app):
        for tool in app.general_tools.values():
            tool.grid_remove()

def set_active_general_tool(app, tool_name):
        for button in app.general_tool_buttons.values():
            button.configure( fg_color="transparent" )

        if tool_name in app.general_tool_buttons:
            app.general_tool_buttons[ tool_name ].configure( fg_color=("#DCEBFA", "#123B57") )
