import customtkinter as ctk
from tabs.sc_order_search import ScOrderSearchTab
from tabs.sc_supplier_count import ScSupplierCountTab

def create_sc_tool_button(app, name, text, row):
        button = ctk.CTkButton(app.sc_tools_frame, text=text, anchor="w", height=34, corner_radius=7, fg_color="transparent", hover_color=("#E8ECF1", "#282C31"), text_color=("gray25", "gray80"), font=("Segoe UI", 12), command=lambda n=name: app.show_sc_tool(n))
        button.grid(row=row, column=0, padx=0, pady=2, sticky="ew" )
        app.sc_tool_buttons[name] = button

def create_sc_tools(app):
        app.sc_page.grid_columnconfigure(0, weight=1 )
        app.sc_page.grid_rowconfigure(0, weight=1 )

        app.sc_container = ctk.CTkFrame(app.sc_page, fg_color="transparent" )
        app.sc_container.grid(row=0, column=0, sticky="nsew" )
        app.sc_container.grid_rowconfigure( 0, weight=1 )
        app.sc_container.grid_columnconfigure( 0, weight=1 )

        app.sc_tools["order_supplier"] = ScOrderSearchTab(master=app.sc_container)
        app.sc_tools["supplier_count"] = ScSupplierCountTab(master=app.sc_container)

        for tool in app.sc_tools.values():
            tool.grid(row=0, column=0, sticky="nsew" )
            tool.grid_remove()

def hide_sc_tools(app):
        for tool in app.sc_tools.values():
            tool.grid_remove()

def set_active_sc_tool(app, tool_name):
        for button in app.sc_tool_buttons.values():
            button.configure( fg_color="transparent" )

        if tool_name in app.sc_tool_buttons:
            app.sc_tool_buttons[ tool_name ].configure( fg_color=("#DCEBFA", "#123B57") )
