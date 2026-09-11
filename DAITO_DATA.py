import os
import customtkinter as ctk
from tkinter import filedialog, messagebox

from tabs.keppinhanbai import KeppinHanbaiTab
from tabs.png_to_jpg import PngToJpgTab
from tabs.image_resize import ImageResizeTab
from tabs.idaten_tool import IdatenTab
from tabs.count_and_missing_image import CountMissingImageTab
from tabs.copy_image import StringAndCopyTab
from tabs.rakuten_url import RakutenTab

ctk.set_appearance_mode("System")
ctk.set_default_color_theme("blue")


class App(ctk.CTk):

    def __init__(self):
        super().__init__()

        self.title("DATA DAITO")
        self.geometry("1100x700")
        self.minsize(950, 600)

        self.grid_columnconfigure(0, weight=0)
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        self.current_page = "document"
        self.current_general_tool = "png"
        self.current_task_tool = "idaten"

        self.general_tools_open = False
        self.task_tools_open = False

        self.pages = {}
        self.general_tools = {}
        self.task_tools = {}
        self.general_tool_buttons = {}
        self.task_tool_buttons = {}

        self.create_main_layout()
        self.create_pages()
        self.create_sidebar()
        self.create_document_page()
        self.create_general_tools()
        self.create_task_tools()

        self.show_page("document")

    def create_main_layout(self):
        self.sidebar = ctk.CTkFrame(
            self,
            width=240,
            corner_radius=0,
            fg_color=("#F5F7FA", "#15171A")
        )
        self.sidebar.grid(
            row=0,
            column=0,
            sticky="nsew"
        )
        self.sidebar.grid_propagate(False)
        self.sidebar.grid_columnconfigure(0, weight=1)
        self.sidebar.grid_rowconfigure(9, weight=1)

        self.main_container = ctk.CTkFrame(
            self,
            corner_radius=14,
            fg_color=("#FFFFFF", "#1B1D21")
        )
        self.main_container.grid(
            row=0,
            column=1,
            padx=(8, 15),
            pady=15,
            sticky="nsew"
        )
        self.main_container.grid_rowconfigure(0, weight=1)
        self.main_container.grid_columnconfigure(0, weight=1)

    def create_pages(self):
        self.document_page = ctk.CTkFrame(
            self.main_container,
            fg_color="transparent"
        )
        self.general_page = ctk.CTkFrame(
            self.main_container,
            fg_color="transparent"
        )
        self.task_page = ctk.CTkFrame(
            self.main_container,
            fg_color="transparent"
        )

        self.pages["document"] = self.document_page
        self.pages["general"] = self.general_page
        self.pages["task"] = self.task_page

        for page in self.pages.values():
            page.grid(
                row=0,
                column=0,
                sticky="nsew"
            )

        self.hide_all_pages()

    def create_sidebar(self):
        self.logo_frame = ctk.CTkFrame(
            self.sidebar,
            fg_color="transparent"
        )
        self.logo_frame.grid(
            row=0,
            column=0,
            padx=20,
            pady=(25, 20),
            sticky="ew"
        )

        ctk.CTkLabel(
            self.logo_frame,
            text="TOOLS",
            font=("Segoe UI", 24, "bold")
        ).pack(anchor="w")

        ctk.CTkLabel(
            self.logo_frame,
            text="DATA TEAM",
            font=("Segoe UI", 11),
            text_color=("gray40", "gray60")
        ).pack(anchor="w")

        self.btn_document = ctk.CTkButton(
            self.sidebar,
            text="▣  DOCUMENT",
            anchor="w",
            height=42,
            corner_radius=8,
            fg_color="transparent",
            hover_color=("#E4E8ED", "#25282D"),
            text_color=("gray15", "gray90"),
            font=("Segoe UI", 13, "bold"),
            command=lambda: self.show_page("document")
        )
        self.btn_document.grid(
            row=1,
            column=0,
            padx=12,
            pady=3,
            sticky="ew"
        )

        self.btn_general = ctk.CTkButton(
            self.sidebar,
            text="⚙  GENERAL TOOLS",
            anchor="w",
            height=42,
            corner_radius=8,
            fg_color="transparent",
            hover_color=("#E4E8ED", "#25282D"),
            text_color=("gray15", "gray90"),
            font=("Segoe UI", 13, "bold"),
            command=self.toggle_general_tools
        )
        self.btn_general.grid(
            row=2,
            column=0,
            padx=12,
            pady=3,
            sticky="ew"
        )

        self.general_tools_frame = ctk.CTkFrame(
            self.sidebar,
            fg_color="transparent"
        )
        self.general_tools_frame.grid(
            row=3,
            column=0,
            padx=22,
            sticky="ew"
        )
        self.general_tools_frame.grid_columnconfigure(
            0,
            weight=1
        )

        self.btn_task = ctk.CTkButton(
            self.sidebar,
            text="◆  TASK TOOLS",
            anchor="w",
            height=42,
            corner_radius=8,
            fg_color="transparent",
            hover_color=("#E4E8ED", "#25282D"),
            text_color=("gray15", "gray90"),
            font=("Segoe UI", 13, "bold"),
            command=self.toggle_task_tools
        )
        self.btn_task.grid(
            row=4,
            column=0,
            padx=12,
            pady=3,
            sticky="ew"
        )

        self.task_tools_frame = ctk.CTkFrame(
            self.sidebar,
            fg_color="transparent"
        )
        self.task_tools_frame.grid(
            row=5,
            column=0,
            padx=22,
            sticky="ew"
        )
        self.task_tools_frame.grid_columnconfigure(
            0,
            weight=1
        )

        self.create_general_tool_button(
            "png",
            "1.  PNG → JPG",
            0
        )
        self.create_general_tool_button(
            "resize",
            "2.  598 × 598",
            1
        )
        self.create_general_tool_button(
            "missing",
            "3.  Count & Missing Images",
            2
        )
        self.create_general_tool_button(
            "copy",
            "4.  Copy Image",
            3
        )

        self.create_task_tool_button(
            "idaten",
            "1.  Idaten Tool",
            0
        )
        self.create_task_tool_button(
            "keppin_hanbai",
            "2.  欠品・販売",
            1
        )
        self.create_task_tool_button("rakuten", "3.  Rakuten URL", 2)

        self.general_tools_frame.grid_remove()
        self.task_tools_frame.grid_remove()

        self.bottom_frame = ctk.CTkFrame(
            self.sidebar,
            fg_color="transparent"
        )
        self.bottom_frame.grid(
            row=10,
            column=0,
            padx=15,
            pady=15,
            sticky="sew"
        )
        self.bottom_frame.grid_columnconfigure(
            0,
            weight=1
        )

        self.version_label = ctk.CTkLabel(
            self.bottom_frame,
            text="DATA DAITO • v1.0 by Tyler",
            font=("Segoe UI", 10),
            text_color=("gray50", "gray60")
        )
        self.version_label.grid(
            row=0,
            column=0,
            pady=(0, 10)
        )

        self.switch_theme = ctk.CTkSwitch(
            self.bottom_frame,
            text="Chế độ tối",
            command=self.toggle_theme
        )
        self.switch_theme.grid(
            row=1,
            column=0
        )

        if ctk.get_appearance_mode() == "Dark":
            self.switch_theme.select()

    def create_general_tool_button(self, name, text, row):
        button = ctk.CTkButton(
            self.general_tools_frame,
            text=text,
            anchor="w",
            height=34,
            corner_radius=7,
            fg_color="transparent",
            hover_color=("#E8ECF1", "#282C31"),
            text_color=("gray25", "gray80"),
            font=("Segoe UI", 12),
            command=lambda n=name: self.show_general_tool(n)
        )
        button.grid(
            row=row,
            column=0,
            padx=0,
            pady=2,
            sticky="ew"
        )
        self.general_tool_buttons[name] = button

    def create_task_tool_button(self, name, text, row):
        button = ctk.CTkButton(
            self.task_tools_frame,
            text=text,
            anchor="w",
            height=34,
            corner_radius=7,
            fg_color="transparent",
            hover_color=("#E8ECF1", "#282C31"),
            text_color=("gray25", "gray80"),
            font=("Segoe UI", 12),
            command=lambda n=name: self.show_task_tool(n)
        )
        button.grid(
            row=row,
            column=0,
            padx=0,
            pady=2,
            sticky="ew"
        )
        self.task_tool_buttons[name] = button

    def create_document_page(self):
        self.document_page.grid_columnconfigure(
            0,
            weight=1
        )
        self.document_page.grid_rowconfigure(
            2,
            weight=1
        )

        header = ctk.CTkFrame(
            self.document_page,
            fg_color="transparent"
        )
        header.grid(
            row=0,
            column=0,
            padx=30,
            pady=(30, 10),
            sticky="ew"
        )

        ctk.CTkLabel(
            header,
            text="DOCUMENT",
            font=("Segoe UI", 26, "bold")
        ).pack(anchor="w")

        ctk.CTkLabel(
            header,
            text="Quản lý tài liệu, file cá nhân và ghi chú công việc",
            font=("Segoe UI", 12),
            text_color=("gray45", "gray60")
        ).pack(
            anchor="w",
            pady=(3, 0)
        )

        cards = ctk.CTkFrame(
            self.document_page,
            fg_color="transparent"
        )
        cards.grid(
            row=1,
            column=0,
            padx=30,
            pady=20,
            sticky="ew"
        )
        cards.grid_columnconfigure(
            (0, 1),
            weight=1
        )

        file_card = ctk.CTkFrame(
            cards,
            corner_radius=12,
            fg_color=("#F4F6F8", "#24272C")
        )
        file_card.grid(
            row=0,
            column=0,
            padx=(0, 8),
            sticky="nsew"
        )

        # ctk.CTkLabel(
        #     file_card,
        #     text="📁  FILE CÁ NHÂN",
        #     font=("Segoe UI", 15, "bold")
        # ).pack(
        #     anchor="w",
        #     padx=20,
        #     pady=(18, 5)
        # )

        # ctk.CTkLabel(
        #     file_card,
        #     text="Nơi lưu các file Excel, CSV,\ntài liệu và dữ liệu thường sử dụng.",
        #     justify="left",
        #     text_color=("gray45", "gray65")
        # ).pack(
        #     anchor="w",
        #     padx=20,
        #     pady=5
        # )

        # ctk.CTkButton(
        #     file_card,
        #     text="Mở thư mục",
        #     width=120,
        #     command=self.open_document_folder
        # ).pack(
        #     anchor="w",
        #     padx=20,
        #     pady=(10, 18)
        # )

        note_card = ctk.CTkFrame(
            cards,
            corner_radius=12,
            fg_color=("#F4F6F8", "#24272C")
        )
        note_card.grid(
            row=0,
            column=1,
            padx=(8, 0),
            sticky="nsew"
        )

        ctk.CTkLabel(
            note_card,
            text="📝  GHI CHÚ",
            font=("Segoe UI", 15, "bold")
        ).pack(
            anchor="w",
            padx=20,
            pady=(18, 5)
        )

        ctk.CTkLabel(
            note_card,
            text="Lưu các chú thích, quy tắc xử lý\nhoặc thông tin cần nhớ.",
            justify="left",
            text_color=("gray45", "gray65")
        ).pack(
            anchor="w",
            padx=20,
            pady=5
        )

        ctk.CTkButton(
            note_card,
            text="Mở ghi chú",
            width=120,
            command=self.show_notes
        ).pack(
            anchor="w",
            padx=20,
            pady=(10, 18)
        )

        # info_frame = ctk.CTkFrame(
        #     self.document_page,
        #     corner_radius=12,
        #     fg_color=("#F8F9FA", "#202328")
        # )
        # info_frame.grid(
        #     row=2,
        #     column=0,
        #     padx=30,
        #     pady=(5, 20),
        #     sticky="nsew"
        # )

        # ctk.CTkLabel(
        #     info_frame,
        #     text="Document Center",
        #     font=("Segoe UI", 15, "bold")
        # ).pack(
        #     anchor="w",
        #     padx=20,
        #     pady=(20, 5)
        # )

        # ctk.CTkLabel(
        #     info_frame,
        #     text="Khu vực này dành cho các file cá nhân và ghi chú thường sử dụng.",
        #     text_color=("gray45", "gray60")
        # ).pack(
        #     anchor="w",
        #     padx=20,
        #     pady=(0, 15)
        # )

    def create_general_tools(self):
        self.general_page.grid_columnconfigure(
            0,
            weight=1
        )
        self.general_page.grid_rowconfigure(
            0,
            weight=1
        )

        self.general_container = ctk.CTkFrame(
            self.general_page,
            fg_color="transparent"
        )
        self.general_container.grid(
            row=0,
            column=0,
            sticky="nsew"
        )
        self.general_container.grid_rowconfigure(
            0,
            weight=1
        )
        self.general_container.grid_columnconfigure(
            0,
            weight=1
        )

        self.general_tools["png"] = PngToJpgTab(
            master=self.general_container
        )
        self.general_tools["resize"] = ImageResizeTab(
            master=self.general_container
        )
        self.general_tools["missing"] = CountMissingImageTab(
            master=self.general_container
        )
        self.general_tools["copy"] = StringAndCopyTab(
            master=self.general_container
        )

        for tool in self.general_tools.values():
            tool.grid(
                row=0,
                column=0,
                sticky="nsew"
            )
            tool.grid_remove()

    def create_task_tools(self):
        self.task_page.grid_columnconfigure(
            0,
            weight=1
        )
        self.task_page.grid_rowconfigure(
            0,
            weight=1
        )

        self.task_container = ctk.CTkFrame(
            self.task_page,
            fg_color="transparent"
        )
        self.task_container.grid(
            row=0,
            column=0,
            sticky="nsew"
        )
        self.task_container.grid_rowconfigure(
            0,
            weight=1
        )
        self.task_container.grid_columnconfigure(
            0,
            weight=1
        )

        self.task_tools["idaten"] = IdatenTab(
            master=self.task_container
        )
        self.task_tools["keppin_hanbai"] = KeppinHanbaiTab(
            master=self.task_container
        )
        self.task_tools["rakuten"] = RakutenTab(master=self.task_container)

        for tool in self.task_tools.values():
            tool.grid(
                row=0,
                column=0,
                sticky="nsew"
            )
            tool.grid_remove()

    def hide_all_pages(self):
        if hasattr(self, "document_page"):
            self.document_page.grid_remove()

        if hasattr(self, "general_page"):
            self.general_page.grid_remove()

        if hasattr(self, "task_page"):
            self.task_page.grid_remove()

    def hide_general_tools(self):
        for tool in self.general_tools.values():
            tool.grid_remove()

    def hide_task_tools(self):
        for tool in self.task_tools.values():
            tool.grid_remove()

    def show_page(self, page_name):
        self.hide_all_pages()

        if page_name == "document":
            self.document_page.grid(
                row=0,
                column=0,
                sticky="nsew"
            )
            self.current_page = "document"

        elif page_name == "general":
            self.general_page.grid(
                row=0,
                column=0,
                sticky="nsew"
            )
            self.current_page = "general"
            self.show_general_tool(
                self.current_general_tool
            )

        elif page_name == "task":
            self.task_page.grid(
                row=0,
                column=0,
                sticky="nsew"
            )
            self.current_page = "task"
            self.show_task_tool(
                self.current_task_tool
            )

        else:
            return

        self.update_sidebar_buttons(page_name)

    def show_general_tool(self, tool_name):
        if tool_name not in self.general_tools:
            return

        self.current_general_tool = tool_name

        self.hide_general_tools()

        self.general_tools[tool_name].grid(
            row=0,
            column=0,
            sticky="nsew"
        )

        if self.current_page != "general":
            self.show_page("general")
            return

        self.set_active_general_tool(
            tool_name
        )

    def show_task_tool(self, tool_name):
        if tool_name not in self.task_tools:
            return

        self.current_task_tool = tool_name

        self.hide_task_tools()

        self.task_tools[tool_name].grid(
            row=0,
            column=0,
            sticky="nsew"
        )

        if self.current_page != "task":
            self.show_page("task")
            return

        self.set_active_task_tool(
            tool_name
        )

    def toggle_general_tools(self):
        if self.general_tools_open:
            self.general_tools_frame.grid_remove()
            self.general_tools_open = False
            return

        self.task_tools_frame.grid_remove()
        self.task_tools_open = False

        self.general_tools_frame.grid()
        self.general_tools_open = True

        self.show_page("general")
        self.set_active_general_tool(
            self.current_general_tool
        )

    def toggle_task_tools(self):
        if self.task_tools_open:
            self.task_tools_frame.grid_remove()
            self.task_tools_open = False
            return

        self.general_tools_frame.grid_remove()
        self.general_tools_open = False

        self.task_tools_frame.grid()
        self.task_tools_open = True

        self.show_page("task")
        self.set_active_task_tool(
            self.current_task_tool
        )

    def set_active_general_tool(self, tool_name):
        for button in self.general_tool_buttons.values():
            button.configure(
                fg_color="transparent"
            )

        if tool_name in self.general_tool_buttons:
            self.general_tool_buttons[
                tool_name
            ].configure(
                fg_color=("#DCEBFA", "#123B57")
            )

    def set_active_task_tool(self, tool_name):
        for button in self.task_tool_buttons.values():
            button.configure(
                fg_color="transparent"
            )

        if tool_name in self.task_tool_buttons:
            self.task_tool_buttons[
                tool_name
            ].configure(
                fg_color=("#DCEBFA", "#123B57")
            )

    def update_sidebar_buttons(self, active):
        buttons = {
            "document": self.btn_document,
            "general": self.btn_general,
            "task": self.btn_task
        }

        for name, button in buttons.items():
            if name == active:
                button.configure(
                    fg_color=("#3B82F6", "#1D4ED8")
                )
            else:
                button.configure(
                    fg_color="transparent"
                )

    def open_document_folder(self):
        folder = filedialog.askdirectory(
            title="Chọn thư mục Document"
        )

        if folder:
            os.startfile(folder)

    def show_notes(self):
        if hasattr(self, "notes_window"):
            try:
                if self.notes_window.winfo_exists():
                    self.notes_window.focus()
                    return
            except Exception:
                pass

        self.notes_window = ctk.CTkToplevel(
            self
        )

        self.notes_window.title(
            "DATA DAITO - Ghi chú"
        )
        self.notes_window.geometry(
            "700x500"
        )

        self.notes_window.grid_columnconfigure(
            0,
            weight=1
        )
        self.notes_window.grid_rowconfigure(
            1,
            weight=1
        )

        ctk.CTkLabel(
            self.notes_window,
            text="Ghi chú",
            font=("Segoe UI", 22, "bold")
        ).grid(
            row=0,
            column=0,
            padx=20,
            pady=(20, 10),
            sticky="w"
        )

        self.notes_text = ctk.CTkTextbox(
            self.notes_window,
            font=("Segoe UI", 13)
        )
        self.notes_text.grid(
            row=1,
            column=0,
            padx=20,
            pady=10,
            sticky="nsew"
        )

        ctk.CTkButton(
            self.notes_window,
            text="Lưu ghi chú",
            command=self.save_notes
        ).grid(
            row=2,
            column=0,
            padx=20,
            pady=15,
            sticky="e"
        )

        self.load_notes()

    def load_notes(self):
        path = os.path.join(
            os.path.expanduser("~"),
            "DATA_DAITO",
            "notes.txt"
        )

        if not os.path.isfile(path):
            return

        try:
            with open(
                path,
                "r",
                encoding="utf-8"
            ) as f:
                content = f.read()

            self.notes_text.insert(
                "1.0",
                content
            )

        except Exception:
            pass

    def save_notes(self):
        folder = os.path.join(
            os.path.expanduser("~"),
            "DATA_DAITO"
        )

        os.makedirs(
            folder,
            exist_ok=True
        )

        path = os.path.join(
            folder,
            "notes.txt"
        )

        with open(
            path,
            "w",
            encoding="utf-8"
        ) as f:
            f.write(
                self.notes_text.get(
                    "1.0",
                    "end-1c"
                )
            )

        messagebox.showinfo(
            "Thành công",
            "Đã lưu ghi chú."
        )

    def toggle_theme(self):
        if self.switch_theme.get() == 1:
            ctk.set_appearance_mode("Dark")
        else:
            ctk.set_appearance_mode("Light")


if __name__ == "__main__":
    app = App()
    app.mainloop()