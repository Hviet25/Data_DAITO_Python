import customtkinter as ctk
from layout.theme import ACCENT, FONT, MUTED, NAV_HOVER, SIDEBAR, TEXT, animate, mix

# group: (title, [(tool, name in the sidebar)])
GROUPS = {
    "general": ("GENERAL TOOLS", [
        ("png", "PNG → JPG"),
        ("resize", "598 × 598"),
        ("missing", "Count & Missing Images"),
        ("copy", "Copy Image"),
        ("ocr", "TIFF → PDF & Word"),
        ("name_fixer", "Image Name Fixer"),
    ]),
    "task": ("TASK TOOLS", [
        ("idaten", "Idaten Tool"),
        ("keppin_hanbai", "欠品・販売"),
        ("rakuten", "Rakuten URL"),
        ("rinrei", "Rinrei Check"),
        ("yamato", "Yamato Tool"),
    ]),
    "unei": ("UNEI", [
        ("no6", "No6.Unei"),
        ("no19", "No19.Unei"),
    ]),
    "sc": ("SC", [
        ("order_supplier", "Order to Supplier"),
        ("supplier_count", "仕入先別"),
    ]),
}


class NavButton(ctk.CTkButton):
    """Sidebar row: the background fades on hover, and turns blue while its tool is on show."""

    def __init__(self, master, **kwargs):
        options = dict(anchor="w", corner_radius=7, border_spacing=4, fg_color=SIDEBAR, hover=False)
        super().__init__(master, **{**options, **kwargs})
        self.active = self.hovered = False
        self.bind("<Enter>", lambda e: self.set_hover(True))
        self.bind("<Leave>", lambda e: self.set_hover(False))

    def set_hover(self, hovered):
        self.hovered = hovered
        if not self.active:
            self.fade_to(NAV_HOVER if hovered else SIDEBAR)

    def set_active(self, active):
        if active != self.active:
            self.active = active
            self.fade_to(ACCENT if active else NAV_HOVER if self.hovered else SIDEBAR)

    def fade_to(self, color):
        start = self.cget("fg_color")   # always animate, even from the same colour: it stops a fade still running
        animate(self, lambda t: self.configure(fg_color=mix(start, color, t)), ms=130)


class NavGroup:
    """Group title (white while open), and its tools that slide open below."""
    ROW = 34

    def __init__(self, app, row, name):
        title, tools = GROUPS[name]
        self.is_open = False
        self.full = self.ROW * len(tools) + 6

        self.header = NavButton(app.sidebar, text=title, height=30, text_color=MUTED,
                                font=(FONT, 11, "bold"), command=lambda: app.toggle_group(name))
        self.header.grid(row=row, column=0, padx=10, pady=(6, 2), sticky="ew")

        # The rows keep their size inside "body"; only the height of "body" changes while sliding
        self.body = ctk.CTkFrame(app.sidebar, fg_color="transparent", corner_radius=0, height=0)
        self.body.grid(row=row + 1, column=0, padx=10, sticky="ew")
        self.body.grid_propagate(False)
        self.body.grid_columnconfigure(0, weight=1)
        self.body.grid_remove()

        self.buttons = {}
        for i, (tool, text) in enumerate(tools):
            button = NavButton(self.body, text=f"  {text}", height=self.ROW - 2, text_color=TEXT,
                               font=(FONT, 13), command=lambda t=tool: app.show_tool(name, t))
            button.grid(row=i, column=0, pady=1, sticky="ew")
            self.buttons[tool] = button

    def set_open(self, is_open):
        if is_open == self.is_open:
            return
        self.is_open = is_open
        self.header.configure(text_color=TEXT if is_open else MUTED)
        start, end = self.body.cget("height"), self.full if is_open else 0
        self.body.grid()

        def step(t):
            self.body.configure(height=round(start + (end - start) * t))
            if t == 1 and not is_open:
                self.body.grid_remove()
        animate(self.body, step, ms=200)

    def set_active(self, tool):
        for name, button in self.buttons.items():
            button.set_active(name == tool)


def create_sidebar(app):
        app.logo_frame = ctk.CTkFrame(app.sidebar, fg_color="transparent" )
        app.logo_frame.grid(row=0, column=0, padx=20, pady=(18, 12), sticky="ew" )
        ctk.CTkLabel(app.logo_frame, text="TOOLS", font=(FONT, 22, "bold"), height=28).pack(anchor="w")
        ctk.CTkLabel(app.logo_frame, text="DATA TEAM", font=(FONT, 11), text_color=MUTED, height=16).pack(anchor="w")

        app.nav_groups = {name: NavGroup(app, 2 + 2 * i, name) for i, name in enumerate(GROUPS)}

        # Free space goes below the last group
        bottom = 2 + 2 * len(GROUPS)
        app.sidebar.grid_rowconfigure(bottom, weight=1)
        app.version_label = ctk.CTkLabel(app.sidebar, text="Data Team VN", font=(FONT, 10), text_color=MUTED)
        app.version_label.grid(row=bottom + 1, column=0, pady=12)
