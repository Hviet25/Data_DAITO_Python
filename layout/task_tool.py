import customtkinter as ctk
from tabs.keppinhanbai import KeppinHanbaiTab
from tabs.rakuten_url import RakutenTab
from tabs.idaten_tool import IdatenTab
from tabs.rinrei_check import RinreiCheckTab
from tabs.yamato_tool import YamatoTab

def create_task_tool_button(app, name, text, row):
        button = ctk.CTkButton(app.task_tools_frame, text=text, anchor="w", height=34, corner_radius=7, fg_color="transparent", hover_color=("#E8ECF1", "#282C31"), text_color=("gray25", "gray80"), font=("Segoe UI", 12), command=lambda n=name: app.show_task_tool(n))
        button.grid(row=row, column=0, padx=0, pady=2, sticky="ew" )
        app.task_tool_buttons[name] = button

def create_task_tools(app):
        app.task_page.grid_columnconfigure(0, weight=1 )
        app.task_page.grid_rowconfigure(0, weight=1 )

        app.task_container = ctk.CTkFrame(app.task_page, fg_color="transparent" )
        app.task_container.grid(row=0, column=0, sticky="nsew" )
        app.task_container.grid_rowconfigure( 0, weight=1 )
        app.task_container.grid_columnconfigure( 0, weight=1 )

        app.task_tools["idaten"] = IdatenTab( master=app.task_container )
        app.task_tools["keppin_hanbai"] = KeppinHanbaiTab( master=app.task_container )
        app.task_tools["rakuten"] = RakutenTab(master=app.task_container)
        app.task_tools["rinrei"] = RinreiCheckTab(master=app.task_container)
        app.task_tools["yamato"] = YamatoTab(master=app.task_container)

        for tool in app.task_tools.values():
            tool.grid(row=0, column=0, sticky="nsew" )
            tool.grid_remove()

def hide_task_tools(app):
        for tool in app.task_tools.values():
            tool.grid_remove()

def set_active_task_tool(app, tool_name):
        for button in app.task_tool_buttons.values():
            button.configure( fg_color="transparent" )

        if tool_name in app.task_tool_buttons:
            app.task_tool_buttons[ tool_name ].configure( fg_color=("#DCEBFA", "#123B57") )