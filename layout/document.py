import customtkinter as ctk
import os
import json
import webbrowser
from tkinter import messagebox

# File lưu trữ danh sách link
DATA_FILE = os.path.join(os.path.expanduser("~"), "DATA_DAITO", "bookmarks.json")

# Dữ liệu mẫu ban đầu nếu file chưa tồn tại
DEFAULT_BOOKMARKS = [
    {"title": "Notion Workspace", "category": "Workspace", "url": "https://notion.so", "desc": "Quản lý công việc & Project", "color": "#6366F1"},
    {"title": "Google Drive Data", "category": "Storage", "url": "https://drive.google.com", "desc": "Kho lưu trữ tài liệu chung", "color": "#06B6D4"},
    {"title": "Internal Guidelines", "category": "Quy trình", "url": "https://github.com", "desc": "Sổ tay quy trình & chuẩn xử lý", "color": "#10B981"}
]

def load_bookmarks():
    if not os.path.exists(DATA_FILE):
        os.makedirs(os.path.dirname(DATA_FILE), exist_ok=True)
        with open(DATA_FILE, "w", encoding="utf-8") as f:
            json.dump(DEFAULT_BOOKMARKS, f, ensure_ascii=False, indent=4)
        return DEFAULT_BOOKMARKS
    try:
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return DEFAULT_BOOKMARKS

def create_document_page(app):
    app.document_page.grid_columnconfigure(0, weight=1)
    app.document_page.grid_rowconfigure(2, weight=1)

    # Header Section
    header = ctk.CTkFrame(app.document_page, fg_color="transparent")
    header.grid(row=0, column=0, padx=30, pady=(25, 10), sticky="ew")

    ctk.CTkLabel(header, text="DOCUMENT & DASHBOARD", font=("Segoe UI", 24, "bold")).pack(anchor="w")
    ctk.CTkLabel(header, text="Trung tâm truy cập nhanh tài nguyên, Notion và ghi chú công việc", font=("Segoe UI", 12), text_color=("gray50", "gray60")).pack(anchor="w", pady=(2, 0))

    # Top Action Bar: Filter & Ghi chú
    top_bar = ctk.CTkFrame(app.document_page, fg_color="transparent")
    top_bar.grid(row=1, column=0, padx=30, pady=(10, 15), sticky="ew")
    top_bar.grid_columnconfigure(0, weight=1)

    ctk.CTkButton(top_bar, text="📝  Mở Ghi Chú Cục Bộ", fg_color=("#2563EB", "#1D4ED8"), hover_color=("#1D4ED8", "#1E40AF"), font=("Segoe UI", 12, "bold"), height=36, command=lambda: show_notes(app)).pack(side="right")

    # Bookmarks Scrollable Area (Grid Layout)
    scroll_frame = ctk.CTkScrollableFrame(app.document_page, fg_color="transparent")
    scroll_frame.grid(row=2, column=0, padx=30, pady=(0, 20), sticky="nsew")
    scroll_frame.grid_columnconfigure((0, 1, 2), weight=1, uniform="card")

    bookmarks = load_bookmarks()
    
    for index, item in enumerate(bookmarks):
        row = index // 3
        col = index % 3

        # Card Frame
        card = ctk.CTkFrame(scroll_frame, corner_radius=14, fg_color=("#F1F5F9", "#1E293B"), border_width=1, border_color=("#E2E8F0", "#334155"))
        card.grid(row=row, column=col, padx=8, pady=8, sticky="nsew")

        # Accent Bar (Đường màu công nghệ phía trên)
        accent = ctk.CTkFrame(card, height=4, corner_radius=2, fg_color=item.get("color", "#3B82F6"))
        accent.pack(fill="x", padx=12, pady=(12, 5))

        # Card Content
        ctk.CTkLabel(card, text=item["title"], font=("Segoe UI", 14, "bold")).pack(anchor="w", padx=15, pady=(5, 2))
        ctk.CTkLabel(card, text=item["desc"], font=("Segoe UI", 11), text_color=("gray40", "gray50"), justify="left", wraplength=200).pack(anchor="w", padx=15, pady=(0, 10))

        # Open Link Button
        btn_open = ctk.CTkButton(
            card, 
            text="Truy cập  ↗", 
            height=30, 
            font=("Segoe UI", 11, "bold"),
            fg_color="transparent", 
            border_width=1,
            border_color=item.get("color", "#3B82F6"),
            text_color=("#0F172A", "#F8FAFC"),
            hover_color=("#E2E8F0", "#334155"),
            command=lambda url=item["url"]: webbrowser.open(url)
        )
        btn_open.pack(anchor="e", padx=15, pady=(0, 12))

def show_notes(app):
    if hasattr(app, "notes_window"):
        try:
            if app.notes_window.winfo_exists():
                app.notes_window.focus()
                return
        except Exception:
            pass

    app.notes_window = ctk.CTkToplevel(app)
    app.notes_window.title("DATA DAITO - Ghi chú")
    app.notes_window.geometry("700x500")

    app.notes_window.grid_columnconfigure(0, weight=1)
    app.notes_window.grid_rowconfigure(1, weight=1)

    ctk.CTkLabel(app.notes_window, text="Ghi chú nhanh", font=("Segoe UI", 20, "bold")).grid(row=0, column=0, padx=20, pady=(20, 10), sticky="w")

    app.notes_text = ctk.CTkTextbox(app.notes_window, font=("Segoe UI", 13))
    app.notes_text.grid(row=1, column=0, padx=20, pady=10, sticky="nsew")

    ctk.CTkButton(app.notes_window, text="Lưu ghi chú", command=lambda: save_notes(app)).grid(row=2, column=0, padx=20, pady=15, sticky="e")

    load_notes(app)

def load_notes(app):
    path = os.path.join(os.path.expanduser("~"), "DATA_DAITO", "notes.txt")
    if not os.path.isfile(path):
        return
    try:
        with open(path, "r", encoding="utf-8") as f:
            content = f.read()
        app.notes_text.insert("1.0", content)
    except Exception:
        pass

def save_notes(app):
    folder = os.path.join(os.path.expanduser("~"), "DATA_DAITO")
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, "notes.txt")

    with open(path, "w", encoding="utf-8") as f:
        f.write(app.notes_text.get("1.0", "end-1c"))
    messagebox.showinfo("Thành công", "Đã lưu ghi chú.")