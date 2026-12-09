"""Widget và màu dùng chung cho các tool có bố cục: tiêu đề / panel nhập bên trái / kết quả bên phải."""
import os
import re
import threading
import tkinter
import tkinter.font
import unicodedata
from tkinter import filedialog, messagebox

import customtkinter as ctk
from PIL import Image

from layout.theme import (ACCENT, ACCENT_HOVER, BLUE_TEXT, BORDER, CONTROL, DISABLED, ERROR_TEXT, FIELD, MUTED, OK_TEXT, TEXT, TILE,
                          WARN_TEXT)

SMALL = ("Segoe UI", 11)
JP_FONT = ("Meiryo UI", 12)
LOG_MAX_LINES = 3000


def format_number(value):
    return f"{value:,}" if isinstance(value, int) else str(value)


def shorten(text, width):
    """Cắt giữa chuỗi cho vừa độ rộng (ký tự Nhật tính 2), giữ phần đầu và đuôi file."""
    def size(s):
        return sum(2 if unicodedata.east_asian_width(c) in "WFA" else 1 for c in s)
    if size(text) <= width:
        return text
    head, tail = text, ""
    while tail != text and size(tail) < width // 3:
        tail = text[len(text) - len(tail) - 1:]
    while head and size(head) + size(tail) + 1 > width:
        head = head[:-1]
    return f"{head}…{tail}"


def run_async(widget, work, done):
    """Chạy work() ở luồng nền rồi gọi done(kết quả, lỗi | None) trên luồng giao diện."""
    box = {}

    def target():
        try:
            box["result"] = work()
        except Exception as e:
            box["error"] = e

    def poll():
        if thread.is_alive():
            widget.after(100, poll)
        else:
            done(box.get("result"), box.get("error"))
    thread = threading.Thread(target=target, daemon=True)
    thread.start()
    widget.after(100, poll)


# ----------------------------------------------------------------------
# Chữ, nút
# ----------------------------------------------------------------------
def page_header(parent, title, subtitle):
    """Tiêu đề trang. Cột 1 trở đi của khung trả về để trống cho nút / trạng thái bên phải."""
    head = ctk.CTkFrame(parent, fg_color="transparent")
    head.grid_columnconfigure(0, weight=1)
    ctk.CTkLabel(head, text=title, font=ctk.CTkFont(size=20, weight="bold")).grid(row=0, column=0, sticky="w")
    WrapLabel(head, text=subtitle, height=18).grid(row=1, column=0, sticky="ew")
    return head


def side_panel(parent, width):
    """Panel nhập liệu bên trái, độ rộng cố định."""
    panel = ctk.CTkFrame(parent, corner_radius=12, width=width)
    panel.grid_propagate(False)
    panel.grid_columnconfigure(0, weight=1)
    return panel


def result_panel(parent):
    """Panel kết quả bên phải, chiếm phần còn lại."""
    panel = ctk.CTkFrame(parent, corner_radius=12)
    panel.grid(row=0, column=1, padx=(12, 0), sticky="nsew")
    panel.grid_columnconfigure(0, weight=1)
    return panel


def tool_page(tab, title, subtitle, width=300):
    """Bố cục chung của một tool: tiêu đề, panel nhập bên trái, panel kết quả bên phải. Trả về (trái, phải)."""
    tab.grid_columnconfigure(0, weight=1)
    tab.grid_rowconfigure(1, weight=1)
    page_header(tab, title, subtitle).grid(row=0, column=0, padx=20, pady=(16, 10), sticky="ew")
    body = ctk.CTkFrame(tab, fg_color="transparent")
    body.grid(row=1, column=0, padx=20, pady=(0, 16), sticky="nsew")
    body.grid_columnconfigure(1, weight=1)
    body.grid_rowconfigure(0, weight=1)
    left = side_panel(body, width)
    left.grid(row=0, column=0, sticky="ns")
    return left, result_panel(body)


def section(parent, text):
    return ctk.CTkLabel(parent, text=text, font=ctk.CTkFont(size=14, weight="bold"), anchor="w")


def caption(parent, text):
    return ctk.CTkLabel(parent, text=text, font=SMALL, text_color=MUTED, anchor="w", justify="left", height=18)


def ghost_button(parent, text, command, **kwargs):
    """Nút phụ: chỉ có viền."""
    options = dict(height=32, corner_radius=8, fg_color="transparent", border_width=1, border_color=BORDER,
                   text_color=TEXT, hover_color=CONTROL)
    return ctk.CTkButton(parent, text=text, command=command, **{**options, **kwargs})


class PrimaryButton(ctk.CTkButton):
    """Nút chính màu xanh dương (mỗi màn hình nên chỉ có 1); khi bị khoá thì chuyển xám để phân biệt rõ."""

    def __init__(self, master, **kwargs):
        options = dict(height=40, corner_radius=8, fg_color=ACCENT, hover_color=ACCENT_HOVER, text_color="white",
                       font=ctk.CTkFont(size=14, weight="bold"))
        super().__init__(master, **{**options, **kwargs})
        if kwargs.get("state") == "disabled":
            self.configure(state="disabled")

    def configure(self, require_redraw=False, **kwargs):
        if "state" in kwargs:
            kwargs.setdefault("fg_color", DISABLED if kwargs["state"] == "disabled" else ACCENT)
        super().configure(require_redraw=require_redraw, **kwargs)


class WrapLabel(ctk.CTkLabel):
    """Nhãn tự xuống dòng theo độ rộng hiện có (đặt với sticky="ew")."""

    def __init__(self, master, **kwargs):
        super().__init__(master, **{**dict(anchor="w", justify="left", font=SMALL, text_color=MUTED, wraplength=200), **kwargs})
        # Chỉ theo dõi khung ngoài: CTkLabel.bind gắn cả vào chữ bên trong, 2 độ rộng khác nhau sẽ gây lặp vô hạn
        tkinter.Misc.bind(self, "<Configure>", self.schedule_rewrap, add="+")
        self.pending = False

    def schedule_rewrap(self, event):
        if not self.pending:
            self.pending = True
            self.after(20, self.rewrap)

    def rewrap(self):
        self.pending = False
        width = max(60, int(self.winfo_width() / ctk.ScalingTracker.get_widget_scaling(self)) - 4)
        if abs(width - self.cget("wraplength")) > 2:
            self.configure(wraplength=width)


# ----------------------------------------------------------------------
# Các phần của panel (mỗi hàm đặt sẵn vào hàng row)
# ----------------------------------------------------------------------
def path_field(panel, row, label, command, placeholder="", value="", first=False):
    """Nhãn, ô đường dẫn và nút Duyệt. Trả về ô nhập."""
    box = ctk.CTkFrame(panel, fg_color="transparent")
    box.grid(row=row, column=0, padx=14, pady=(12 if first else 0, 10), sticky="ew")
    box.grid_columnconfigure(0, weight=1)
    caption(box, label).grid(row=0, column=0, columnspan=2, pady=(0, 2), sticky="ew")
    entry = ctk.CTkEntry(box, placeholder_text=placeholder, height=34, width=80)
    if value:
        entry.insert(0, value)
    entry.grid(row=1, column=0, sticky="ew")
    ctk.CTkButton(box, text="Duyệt", width=60, height=34, command=command).grid(row=1, column=1, padx=(6, 0))
    return entry


def code_input(panel, title, hint, count):
    """Tiêu đề + ô dán mã (hàng 0-3), đếm mã khi gõ / dán. count(text) → chuỗi hiển thị; box.recount() đếm lại."""
    panel.grid_rowconfigure(2, weight=1)
    section(panel, title).grid(row=0, column=0, padx=14, pady=(12, 0), sticky="ew")
    WrapLabel(panel, text=hint, height=18).grid(row=1, column=0, padx=14, pady=(0, 6), sticky="ew")
    box = ctk.CTkTextbox(panel, height=60, wrap="none", undo=True, font=("Consolas", 12))
    box.grid(row=2, column=0, padx=14, sticky="nsew")
    label = caption(panel, "0 mã")
    label.grid(row=3, column=0, padx=14, pady=(4, 4), sticky="ew")

    def recount(event=None):
        label.configure(text=count(box.get("1.0", "end")))
    box.recount = recount
    box.bind("<KeyRelease>", recount, add="+")
    box.bind("<<Paste>>", lambda e: box.after(10, recount), add="+")
    return box


def action_buttons(panel, row, text, command, *others):
    """Nút chính ở cuối panel, các nút phụ (chữ, lệnh) chia đều bên dưới. Trả về [nút chính, *nút phụ]."""
    bar = ctk.CTkFrame(panel, fg_color="transparent")
    bar.grid(row=row, column=0, padx=14, pady=(8, 14), sticky="sew")
    buttons = [PrimaryButton(bar, text=text, command=command)]
    buttons[0].grid(row=0, column=0, columnspan=max(1, len(others)), sticky="ew")
    bar.grid_columnconfigure(tuple(range(max(1, len(others)))), weight=1, uniform="action")
    for col, (label, action) in enumerate(others):
        button = ghost_button(bar, label, action, width=60)
        button.grid(row=1, column=col, padx=(0 if col == 0 else 4, 0 if col == len(others) - 1 else 4), pady=(8, 0), sticky="ew")
        buttons.append(button)
    return buttons


def progress_log(panel, row, text, **log_options):
    """Dòng trạng thái + thanh tiến độ + nhật ký (chiếm 3 hàng từ row)."""
    panel.grid_rowconfigure(row + 2, weight=1)
    label = WrapLabel(panel, text=text)
    label.grid(row=row, column=0, padx=14, pady=(14 if row == 0 else 0, 0), sticky="ew")
    bar = ctk.CTkProgressBar(panel, height=8)
    bar.set(0)
    bar.grid(row=row + 1, column=0, padx=14, pady=(4, 10), sticky="ew")
    log = LogBox(panel, **log_options)
    log.grid(row=row + 2, column=0, padx=14, pady=(0, 14), sticky="nsew")
    return label, bar, log


# ----------------------------------------------------------------------
# Khối chức năng
# ----------------------------------------------------------------------
class PreviewBox(ctk.CTkFrame):
    """Khung xem ảnh vừa xử lý."""
    SIZE = 210

    def __init__(self, master, text):
        super().__init__(master, fg_color=FIELD, border_width=1)
        self.grid_propagate(False)
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)
        self.label = ctk.CTkLabel(self, text=text, font=SMALL, text_color=MUTED)
        self.label.grid(row=0, column=0, padx=8, pady=8)

    def show(self, path):
        try:
            with Image.open(path) as source:
                image = source.convert("RGB")
        except OSError:
            return
        image.thumbnail((self.SIZE, self.SIZE))
        self.label.configure(image=ctk.CTkImage(image, size=image.size), text="")


class Segmented(ctk.CTkSegmentedButton):
    """Nhóm nút chọn 1, mỗi nút có khoảng đệm quanh chữ (bản gốc của customtkinter ép sát chữ)."""

    def __init__(self, master, font=JP_FONT, padding=26, **kwargs):
        self.measure, self.padding = tkinter.font.Font(family=font[0], size=-font[1], weight=(*font, "normal")[2]).measure, padding
        super().__init__(master, font=font, dynamic_resizing=False, **kwargs)

    def set_values(self, values):
        self.configure(values=values, width=sum(self.measure(v) + self.padding for v in values))


class PageSwitch(Segmented):
    """Nút chuyển trang: add(tên, khung đã grid) rồi show(tên)."""

    def __init__(self, master, **kwargs):
        super().__init__(master, height=32, command=self.show, **kwargs)
        self.pages = {}

    def add(self, name, frame):
        self.pages[name] = frame
        self.set_values(list(self.pages))

    def show(self, name):
        for frame in self.pages.values():
            frame.grid_remove()
        self.pages[name].grid()
        self.set(name)


class TileRow(ctk.CTkFrame):
    """Hàng ô số liệu. tiles: [(khoá, tiêu đề, màu số | None, chú thích)]."""

    def __init__(self, master, tiles):
        super().__init__(master, fg_color="transparent")
        self.values, self.notes = {}, {}
        for i, (key, title, color, note) in enumerate(tiles):
            self.grid_columnconfigure(i, weight=1, uniform="tile")
            tile = ctk.CTkFrame(self, corner_radius=10, fg_color=TILE)
            tile.grid(row=0, column=i, padx=(0 if i == 0 else 4, 0 if i == len(tiles) - 1 else 4), sticky="nsew")
            tile.grid_columnconfigure(0, weight=1)
            caption(tile, title).grid(row=0, column=0, padx=12, pady=(8, 0), sticky="ew")
            self.values[key] = ctk.CTkLabel(tile, text="–", anchor="w", height=26, text_color=color or TEXT,
                                            font=ctk.CTkFont(size=20, weight="bold"))
            self.values[key].grid(row=1, column=0, padx=12, pady=(0, 0 if note else 8), sticky="ew")
            if note:
                self.notes[key] = WrapLabel(tile, text=note, font=("Segoe UI", 10), height=16)
                self.notes[key].grid(row=2, column=0, padx=12, pady=(0, 8), sticky="ew")

    def set(self, **values):
        for key, value in values.items():
            self.values[key].configure(text=format_number(value))

    def note(self, **notes):
        for key, text in notes.items():
            self.notes[key].configure(text=text)

    def clear(self):
        self.set(**dict.fromkeys(self.values, "–"))


class LogBox(ctk.CTkTextbox):
    """Nhật ký chỉ đọc (vẫn bôi đen, copy được), tô màu dòng lỗi / cảnh báo / thành công."""
    RULES = (("error", ERROR_TEXT, re.compile(r"LỖI|^Lỗi|^✗|^✖|\] LOI|^Gặp sự cố")),
             ("warn", WARN_TEXT, re.compile(r"⚠|△|⏸|↻|→ 欠品 ·|^Cảnh báo|^Đã bỏ qua|khong tim thay|KHONG TAI DUOC")),
             ("ok", OK_TEXT, re.compile(r"✓|^Đã lưu|^File kết quả|THÀNH CÔNG|^Thành công|^Hoàn tất|^Hoàn thành|^XONG |^Xong")),
             ("muted", MUTED, re.compile(r"^={3,}")))

    def __init__(self, master, **kwargs):
        options = dict(height=60, corner_radius=8, border_width=1, border_color=BORDER, font=("Segoe UI", 12), wrap="word")
        super().__init__(master, **{**options, **kwargs})
        for tag, color, _ in self.RULES:
            self.tag_config(tag, foreground=self._apply_appearance_mode(color))
        self.configure(state="disabled")

    def add(self, text):
        self.configure(state="normal")
        for line in text.split("\n"):
            tag = next((tag for tag, _, rule in self.RULES if rule.search(line)), None)
            self.insert("end", line + "\n", tag)
        extra = int(self.index("end-1c").split(".")[0]) - LOG_MAX_LINES
        if extra > 0:
            self.delete("1.0", f"{extra}.0")
        self.configure(state="disabled")
        self.see("end")

    def clear(self):
        self.configure(state="normal")
        self.delete("1.0", "end")
        self.configure(state="disabled")


class FilePicker(ctk.CTkFrame):
    """
    Ô chọn 1 file dữ liệu: bấm để chọn, đọc ngay bằng reader(path) → dict có "rows", hiện tên file và số dòng.
    on_change() chạy sau mỗi lần đọc (kể cả lỗi: khi đó data = None).
    background: đọc ở luồng nền, dùng cho file nặng (on_change chạy thêm 1 lần lúc bắt đầu đọc).
    """

    def __init__(self, master, label, reader, on_change, types=(".csv", ".xlsx", ".xls"), background=False):
        super().__init__(master, corner_radius=10, fg_color=TILE, border_width=1, border_color=BORDER)
        self.label, self.reader, self.on_change = label, reader, on_change
        self.types, self.background = types, background
        self.path, self.data, self.mtime = "", None, None
        self.loading = None                   # đánh dấu lượt đọc đang chạy
        self.grid_columnconfigure(0, weight=1)
        parts = [caption(self, label)]
        parts[0].grid(row=0, column=0, padx=12, pady=(7, 0), sticky="ew")
        self.lbl_name = ctk.CTkLabel(self, text="Chưa chọn file", anchor="w", height=20, font=("Meiryo UI", 12, "bold"))
        self.lbl_name.grid(row=1, column=0, padx=12, sticky="ew")
        self.lbl_info = ctk.CTkLabel(self, text=f"Bấm để chọn {', '.join(types)}", anchor="w", height=18, font=SMALL, text_color=MUTED)
        self.lbl_info.grid(row=2, column=0, padx=12, pady=(0, 7), sticky="ew")
        for widget in (self, *parts, self.lbl_name, self.lbl_info):
            widget.configure(cursor="hand2")
            widget.bind("<Button-1>", lambda e: self.browse(), add="+")
            widget.bind("<Enter>", lambda e: self.configure(border_color=BLUE_TEXT), add="+")
            widget.bind("<Leave>", lambda e: self.configure(border_color=BORDER), add="+")

    def browse(self):
        path = filedialog.askopenfilename(
            title=f"Chọn {self.label}", initialdir=os.path.dirname(self.path) or None,
            filetypes=[("File dữ liệu", " ".join(f"*{t}" for t in self.types)), ("All files", "*.*")])
        if path:
            self.load(path)

    def load(self, path):
        self.path, self.data, self.mtime = path, None, None
        self.lbl_name.configure(text=shorten(os.path.basename(path), 27))
        self.lbl_info.configure(text="Đang đọc...", text_color=MUTED)
        self.update_idletasks()
        turn = self.loading = object()

        def read():
            return os.path.getmtime(path), self.reader(path)

        def done(result, error):
            if self.loading is turn:          # đã chọn file khác trong lúc đọc → bỏ kết quả cũ
                self.finish_load(result, error)

        if self.background:
            self.on_change()
            run_async(self, read, done)
            return
        try:
            result, error = read(), None
        except Exception as e:
            result, error = None, e
        done(result, error)

    def finish_load(self, result, error):
        self.loading = None
        if error is None:
            self.mtime, self.data = result
            folder = os.path.basename(os.path.dirname(self.path))
            self.lbl_info.configure(text=shorten(f"{len(self.data['rows']):,} dòng · {folder}", 34))
        else:
            self.lbl_info.configure(text="Không đọc được file", text_color=ERROR_TEXT)
        self.on_change()
        if error is not None:
            messagebox.showerror("Lỗi", f"Không đọc được {self.label}:\n{str(error) or type(error).__name__}")

    def refresh(self):
        """Đọc lại nếu file đã bị sửa từ lần đọc trước, hoặc lần trước đọc lỗi. Trả về True nếu vừa đọc lại."""
        if self.loading:
            return True
        if self.data is not None and os.path.isfile(self.path) and os.path.getmtime(self.path) == self.mtime:
            return False
        self.load(self.path)
        return True
