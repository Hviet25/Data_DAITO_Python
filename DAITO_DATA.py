import os
import customtkinter as ctk
from tkinter import filedialog, messagebox
from layout.main_layout import *
from layout.sidebar import create_sidebar
from layout.general_tool import *
from layout.task_tool import *
from layout.unei_tool import *
from layout.sc_tool import *

ctk.set_appearance_mode("System")
ctk.set_default_color_theme("blue")

class App(ctk.CTk):
    def __init__(self):
        super().__init__()

        self.title("DATA DAITO")
        # open large (about 90% of the screen, at most 1680x1020), centred; ctk scales geometry by the
        # Windows display scaling, so the screen size is divided by it first
        try:
            scale = ctk.ScalingTracker.get_window_scaling(self)
        except Exception:
            scale = 1.0
        screen_w, screen_h = self.winfo_screenwidth() / scale, self.winfo_screenheight() / scale
        width = int(min(1680, max(1100, screen_w * 0.9)))
        height = int(min(1020, max(700, screen_h * 0.88)))
        self.geometry(f"{width}x{height}+{max(0, int((screen_w - width) / 2))}+{max(0, int((screen_h - height) / 2 - 20))}")
        self.minsize(1000, 650)
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        self.current_page = "general"
        self.current_general_tool = "png"
        self.current_task_tool = "keppin_hanbai"
        self.current_unei_tool = "no6"
        self.current_sc_tool = "order_supplier"

        self.general_tools_open = False
        self.task_tools_open = False
        self.unei_tools_open = False
        self.sc_tools_open = False

        self.pages = {}
        self.general_tools = {}
        self.task_tools = {}
        self.unei_tools = {}
        self.sc_tools = {}

        self.general_tool_buttons = {}
        self.task_tool_buttons = {}
        self.unei_tool_buttons = {}
        self.sc_tool_buttons = {}

        create_main_layout(self)
        create_pages(self)
        create_sidebar(self)

        create_general_tools(self)
        create_task_tools(self)
        create_unei_tools(self)
        create_sc_tools(self)

        self.toggle_general_tools()

    def show_page(self, page_name):
        hide_all_pages(self)
        if page_name == "general":
            self.general_page.grid( row=0, column=0, sticky="nsew" )
            self.current_page = "general"
            self.show_general_tool( self.current_general_tool )
        elif page_name == "task":
            self.task_page.grid( row=0, column=0, sticky="nsew" )
            self.current_page = "task"
            self.show_task_tool( self.current_task_tool )
        elif page_name == "unei":
            self.unei_page.grid(row=0, column=0, sticky="nsew")
            self.current_page = "unei"
            self.show_unei_tool(self.current_unei_tool)
        elif page_name == "sc":
            self.sc_page.grid(row=0, column=0, sticky="nsew")
            self.current_page = "sc"
            self.show_sc_tool(self.current_sc_tool)
        else:
            return
        self.update_sidebar_buttons(page_name)

    def show_general_tool(self, tool_name):
        if tool_name not in self.general_tools:
            return
        self.current_general_tool = tool_name
        hide_general_tools(self)
        self.general_tools[tool_name].grid(row=0, column=0, sticky="nsew" )
        if self.current_page != "general":
            self.show_page("general")
            return
        set_active_general_tool(self, tool_name)

    def show_task_tool(self, tool_name):
        if tool_name not in self.task_tools:
            return
        self.current_task_tool = tool_name
        hide_task_tools(self)
        self.task_tools[tool_name].grid(row=0, column=0, sticky="nsew" )
        if self.current_page != "task":
            self.show_page("task")
            return
        set_active_task_tool(self, tool_name )

    def show_unei_tool(self, tool_name):
        if tool_name not in self.unei_tools:
            return
        self.current_unei_tool = tool_name
        hide_unei_tools(self)
        self.unei_tools[tool_name].grid(row=0, column=0, sticky="nsew" )
        if self.current_page != "unei":
            self.show_page("unei")
            return
        set_active_unei_tool(self, tool_name)

    def show_sc_tool(self, tool_name):
        if tool_name not in self.sc_tools:
            return
        self.current_sc_tool = tool_name
        hide_sc_tools(self)
        self.sc_tools[tool_name].grid(row=0, column=0, sticky="nsew" )
        if self.current_page != "sc":
            self.show_page("sc")
            return
        set_active_sc_tool(self, tool_name)

    def toggle_general_tools(self):
        if self.general_tools_open:
            self.general_tools_frame.grid_remove()
            self.general_tools_open = False
            return

        self.task_tools_frame.grid_remove()
        self.task_tools_open = False

        self.unei_tools_frame.grid_remove()
        self.unei_tools_open = False

        self.sc_tools_frame.grid_remove()
        self.sc_tools_open = False

        self.general_tools_frame.grid()
        self.general_tools_open = True

        self.show_page("general")
        set_active_general_tool(self, self.current_general_tool)

    def toggle_task_tools(self):
        if self.task_tools_open:
            self.task_tools_frame.grid_remove()
            self.task_tools_open = False
            return

        self.general_tools_frame.grid_remove()
        self.general_tools_open = False

        self.unei_tools_frame.grid_remove()
        self.unei_tools_open = False

        self.sc_tools_frame.grid_remove()
        self.sc_tools_open = False

        self.task_tools_frame.grid()
        self.task_tools_open = True

        self.show_page("task")
        set_active_task_tool(self, self.current_task_tool )

    def toggle_unei_tools(self):
        if self.unei_tools_open:
            self.unei_tools_frame.grid_remove()
            self.unei_tools_open = False
            return

        self.general_tools_frame.grid_remove()
        self.general_tools_open = False

        self.task_tools_frame.grid_remove()
        self.task_tools_open = False

        self.sc_tools_frame.grid_remove()
        self.sc_tools_open = False

        self.unei_tools_frame.grid()
        self.unei_tools_open = True

        self.show_page("unei")
        set_active_unei_tool(self, self.current_unei_tool)

    def toggle_sc_tools(self):
        if self.sc_tools_open:
            self.sc_tools_frame.grid_remove()
            self.sc_tools_open = False
            return

        self.general_tools_frame.grid_remove()
        self.general_tools_open = False

        self.task_tools_frame.grid_remove()
        self.task_tools_open = False

        self.unei_tools_frame.grid_remove()
        self.unei_tools_open = False

        self.sc_tools_frame.grid()
        self.sc_tools_open = True

        self.show_page("sc")
        set_active_sc_tool(self, self.current_sc_tool)

    def update_sidebar_buttons(self, active):
        buttons = {
            "general": self.btn_general,
            "task": self.btn_task,
            "unei": self.btn_unei,
            "sc": self.btn_sc
        }

        for name, button in buttons.items():
            if name == active:
                button.configure( fg_color=("#3B82F6", "#1D4ED8") )
            else:
                button.configure( fg_color="transparent" )

    def toggle_theme(self):
        if self.switch_theme.get() == 1:
            ctk.set_appearance_mode("Dark")
        else:
            ctk.set_appearance_mode("Light")

if __name__ == "__main__":
    app = App()
    app.mainloop()