import os
import customtkinter as ctk
from tkinter import filedialog, messagebox
from tabs.macaron_tool import MacaronTab
from layout.main_layout import *
from layout.sidebar import create_sidebar
from layout.general_tool import *
from layout.task_tool import *
from layout.macaron_tool import *

ctk.set_appearance_mode("System")
ctk.set_default_color_theme("blue")

class App(ctk.CTk):
    def __init__(self):
        super().__init__()

        self.title("DATA DAITO")
        self.geometry("1100x700")
        self.minsize(1000, 650)
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        self.current_page = "document"
        self.current_general_tool = "png"
        self.current_task_tool = "idaten"
        self.current_macaron_tool = "macaron"

        self.general_tools_open = False
        self.task_tools_open = False
        self.macaron_tools_open = False

        self.pages = {}
        self.general_tools = {}
        self.task_tools = {}
        self.macaron_tools = {}

        self.general_tool_buttons = {}
        self.task_tool_buttons = {}
        self.macaron_tool_buttons = {}

        create_main_layout(self)
        create_pages(self)
        create_sidebar(self)
        self.create_document_page()
        create_general_tools(self)
        create_task_tools(self)
        create_macaron_tools(self)

        self.show_page("document")



    def create_document_page(self):
        self.document_page.grid_columnconfigure( 0, weight=1 )
        self.document_page.grid_rowconfigure( 2, weight=1 )

        header = ctk.CTkFrame( self.document_page, fg_color="transparent" )
        header.grid( row=0, column=0, padx=30, pady=(30, 10), sticky="ew" )

        ctk.CTkLabel( header, text="DOCUMENT", font=("Segoe UI", 26, "bold") ).pack(anchor="w")
        ctk.CTkLabel( header, text="Quản lý tài liệu, file cá nhân và ghi chú công việc", font=("Segoe UI", 12), text_color=("gray45", "gray60")).pack( anchor="w", pady=(3, 0) )
        cards = ctk.CTkFrame( self.document_page, fg_color="transparent" )
        cards.grid( row=1, column=0, padx=30, pady=20, sticky="ew" )
        cards.grid_columnconfigure( (0, 1), weight=1 )
        
        note_card = ctk.CTkFrame( cards, corner_radius=12, fg_color=("#F4F6F8", "#24272C") )
        note_card.grid( row=0, column=1, padx=(8, 0), sticky="nsew" )
        ctk.CTkLabel( note_card, text="📝  GHI CHÚ", font=("Segoe UI", 15, "bold") ).pack( anchor="w", padx=20, pady=(18, 5) )
        ctk.CTkLabel( note_card, text="Lưu các chú thích, quy tắc xử lý\nhoặc thông tin cần nhớ.", justify="left", text_color=("gray45", "gray65") ).pack( anchor="w", padx=20, pady=5 )
        ctk.CTkButton( note_card, text="Mở ghi chú", width=120, command=self.show_notes ).pack( anchor="w", padx=20, pady=(10, 18) )


    def show_page(self, page_name):
        hide_all_pages(self)
        if page_name == "document":
            self.document_page.grid( row=0, column=0, sticky="nsew" )
            self.current_page = "document"
        elif page_name == "general":
            self.general_page.grid( row=0, column=0, sticky="nsew" )
            self.current_page = "general"
            self.show_general_tool( self.current_general_tool )
        elif page_name == "task":
            self.task_page.grid( row=0, column=0, sticky="nsew" )
            self.current_page = "task"
            self.show_task_tool( self.current_task_tool )
        elif page_name == "macaron":
            self.macaron_page.grid(row=0, column=0, sticky="nsew")
            self.current_page = "macaron"
            self.show_macaron_tool(self.current_macaron_tool)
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

    def show_macaron_tool(self, tool_name):
        if tool_name not in self.macaron_tools:
            return
        self.current_macaron_tool = tool_name
        hide_macaron_tools(self)
        self.macaron_tools[tool_name].grid(row=0, column=0, sticky="nsew")
        if self.current_page != "macaron":
            self.show_page("macaron")
            return
        set_active_macaron_tool(self, tool_name)

    def toggle_general_tools(self):
        if self.general_tools_open:
            self.general_tools_frame.grid_remove()
            self.general_tools_open = False
            return

        self.task_tools_frame.grid_remove()
        self.task_tools_open = False

        self.macaron_tools_frame.grid_remove()
        self.macaron_tools_open = False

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

        self.macaron_tools_frame.grid_remove()
        self.macaron_tools_open = False

        self.task_tools_frame.grid()
        self.task_tools_open = True

        self.show_page("task")
        set_active_task_tool(self, self.current_task_tool )

    def toggle_macaron_tools(self):
        if self.macaron_tools_open:
            self.macaron_tools_frame.grid_remove()
            self.macaron_tools_open = False
            return

        self.task_tools_frame.grid_remove()
        self.task_tools_open = False

        self.general_tools_frame.grid_remove()
        self.general_tools_open = False

        self.macaron_tools_frame.grid()
        self.macaron_tools_open = True

        self.show_page("macaron")
        set_active_macaron_tool(self, self.current_macaron_tool)

    def update_sidebar_buttons(self, active):
        buttons = {
            "document": self.btn_document,
            "general": self.btn_general,
            "task": self.btn_task,
            "macaron": self.btn_macaron
        }

        for name, button in buttons.items():
            if name == active:
                button.configure( fg_color=("#3B82F6", "#1D4ED8") )
            else:
                button.configure( fg_color="transparent" )

    def open_document_folder(self):
        folder = filedialog.askdirectory(title="Chọn thư mục Document")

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

        self.notes_window = ctk.CTkToplevel( self )

        self.notes_window.title( "DATA DAITO - Ghi chú" )
        self.notes_window.geometry( "700x500" )

        self.notes_window.grid_columnconfigure( 0, weight=1 )
        self.notes_window.grid_rowconfigure( 1, weight=1 )

        ctk.CTkLabel( self.notes_window, text="Ghi chú", font=("Segoe UI", 22, "bold") ).grid( row=0, column=0, padx=20, pady=(20, 10), sticky="w" )

        self.notes_text = ctk.CTkTextbox( self.notes_window, font=("Segoe UI", 13) )
        self.notes_text.grid( row=1, column=0, padx=20, pady=10, sticky="nsew" )

        ctk.CTkButton( self.notes_window, text="Lưu ghi chú", command=self.save_notes ).grid( row=2, column=0, padx=20, pady=15, sticky="e" )

        self.load_notes()

    def load_notes(self):
        path = os.path.join( os.path.expanduser("~"), "DATA_DAITO", "notes.txt" )
        if not os.path.isfile(path):
            return
        try:
            with open(
                path,
                "r",
                encoding="utf-8"
            ) as f:
                content = f.read()

            self.notes_text.insert( "1.0", content ) 
        except Exception:
            pass

    def save_notes(self):
        folder = os.path.join( os.path.expanduser("~"), "DATA_DAITO" )
        os.makedirs( folder, exist_ok=True )
        path = os.path.join( folder, "notes.txt" )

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
        messagebox.showinfo( "Thành công", "Đã lưu ghi chú." )

    def toggle_theme(self):
        if self.switch_theme.get() == 1:
            ctk.set_appearance_mode("Dark")
        else:
            ctk.set_appearance_mode("Light")

if __name__ == "__main__":
    app = App()
    app.mainloop()