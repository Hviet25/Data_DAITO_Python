from tabs.macaron_register import MacaronRegister
import customtkinter as ctk

def create_macaron_tool_button(app, name, text, row):
        button = ctk.CTkButton( app.macaron_tools_frame, text=text, anchor="w", height=34, corner_radius=7, fg_color="transparent", hover_color=("#E8ECF1", "#282C31"), text_color=("gray25", "gray80"), font=("Segoe UI", 12), command=lambda n=name: app.show_macaron_tool(n))
        button.grid(row=row, column=0, padx=0, pady=2, sticky="ew" )
        app.macaron_tool_buttons[name] = button

def create_macaron_tools(app):
        app.macaron_page.grid_columnconfigure(0, weight=1)
        app.macaron_page.grid_rowconfigure(0, weight=1)

        app.macaron_container = ctk.CTkFrame(app.macaron_page, fg_color="transparent")
        app.macaron_container.grid(row=0, column=0, sticky="nsew")
        app.macaron_container.grid_rowconfigure(0, weight=1)
        app.macaron_container.grid_columnconfigure(0, weight=1)

        app.macaron_tools["register"] = MacaronRegister(master=app.macaron_container)

        for tool in app.macaron_tools.values():
            tool.grid(row=0, column=0, sticky="nsew")
            tool.grid_remove()

def hide_macaron_tools(app):
        for tool in app.macaron_tools.values():
            tool.grid_remove()

def set_active_macaron_tool(app, tool_name):
        for button in app.macaron_tool_buttons.values():
            button.configure(fg_color="transparent")

        if tool_name in app.macaron_tool_buttons:
            app.macaron_tool_buttons[tool_name].configure(fg_color=("#DCEBFA", "#123B57"))