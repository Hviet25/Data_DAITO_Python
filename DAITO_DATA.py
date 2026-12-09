import customtkinter as ctk
from layout.main_layout import create_main_layout
from layout.sidebar import create_sidebar
from layout.theme import animate, apply_theme, style_title_bar
from layout.general_tool import GENERAL_TOOLS
from layout.task_tool import TASK_TOOLS
from layout.unei_tool import UNEI_TOOLS
from layout.sc_tool import SC_TOOLS

ctk.set_appearance_mode("Dark")  # dark only (no light/dark switch)
ctk.set_default_color_theme("blue")  # base values, the app's own look is in layout/theme.py

class App(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.attributes("-alpha", 0)  # hidden while the tools are being built, see fade_in
        apply_theme(self)

        self.title("DATA DAITO")
        self.geometry("1100x700")
        self.minsize(1000, 650)

        # tool shown first when a group is opened; later the last one used
        self.current_tool = {"general": "png", "task": "keppin_hanbai", "unei": "no6", "sc": "order_supplier"}
        self.shown_tool = None

        create_main_layout(self)
        create_sidebar(self)

        self.tools = {}
        for group, tools in (("general", GENERAL_TOOLS), ("task", TASK_TOOLS), ("unei", UNEI_TOOLS), ("sc", SC_TOOLS)):
            self.tools[group] = {name: tool(master=self.main_container) for name, tool in tools.items()}

        self.toggle_group("general")
        style_title_bar(self)
        self.after(50, self.fade_in)

    def fade_in(self):
        animate(self, lambda t: self.attributes("-alpha", t), ms=200)

    def show_tool(self, group, name):
        tool = self.tools[group][name]
        self.current_tool[group] = name
        if tool is not self.shown_tool:
            if self.shown_tool:
                self.shown_tool.grid_remove()
            tool.grid(row=0, column=0, sticky="nsew")
            self.shown_tool = tool
        for key, nav in self.nav_groups.items():
            nav.set_active(name if key == group else None)

    def toggle_group(self, group):
        """Open a group (closing the others) and show its tool, or close it if it is open."""
        opening = not self.nav_groups[group].is_open
        if opening:
            self.show_tool(group, self.current_tool[group])
        for key, nav in self.nav_groups.items():
            nav.set_open(opening and key == group)

if __name__ == "__main__":
    app = App()
    app.mainloop()
