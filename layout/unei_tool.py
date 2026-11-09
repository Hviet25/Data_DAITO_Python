import customtkinter as ctk
from tabs.unei_no6 import No6UneiTab
from tabs.unei_no19 import No19UneiTab

def create_unei_tool_button(app, name, text, row):
        button = ctk.CTkButton(app.unei_tools_frame, text=text, anchor="w", height=34, corner_radius=7, fg_color="transparent", hover_color=("#E8ECF1", "#282C31"), text_color=("gray25", "gray80"), font=("Segoe UI", 12), command=lambda n=name: app.show_unei_tool(n))
        button.grid(row=row, column=0, padx=0, pady=2, sticky="ew" )
        app.unei_tool_buttons[name] = button

def create_unei_tools(app):
        app.unei_page.grid_columnconfigure(0, weight=1 )
        app.unei_page.grid_rowconfigure(0, weight=1 )

        app.unei_container = ctk.CTkFrame(app.unei_page, fg_color="transparent" )
        app.unei_container.grid(row=0, column=0, sticky="nsew" )
        app.unei_container.grid_rowconfigure( 0, weight=1 )
        app.unei_container.grid_columnconfigure( 0, weight=1 )

        app.unei_tools["no6"] = No6UneiTab(master=app.unei_container)
        app.unei_tools["no19"] = No19UneiTab(master=app.unei_container)

        for tool in app.unei_tools.values():
            tool.grid(row=0, column=0, sticky="nsew" )
            tool.grid_remove()

def hide_unei_tools(app):
        for tool in app.unei_tools.values():
            tool.grid_remove()

def set_active_unei_tool(app, tool_name):
        for button in app.unei_tool_buttons.values():
            button.configure( fg_color="transparent" )

        if tool_name in app.unei_tool_buttons:
            app.unei_tool_buttons[ tool_name ].configure( fg_color=("#DCEBFA", "#123B57") )
