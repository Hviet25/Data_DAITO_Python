"""SC - Order to Supplier search.

Paste many 発注番号 (order_code) -> query hrnb.dt_order_to_supplier -> show the dates in a table
(copy to clipboard / export to Excel).

JP data has an extra "0" at the end of the code: a 10-character code ending in "0" is trimmed to
9 characters before querying. 9-character codes are used as they are.

Security
- No credentials in the code or the repo. Settings are saved per Windows user in
  %APPDATA%\\DATA_DAITO\\sc_database.json, outside the project folder, so git and the .exe never see them.
- The password in that file is encrypted with Windows DPAPI: only the same Windows account on the
  same PC can decrypt it. Copying the file to another PC/user gives nothing usable.
- The order codes are sent as query parameters (%s), never pasted into the SQL text -> no SQL injection.
- Every connection is forced READ ONLY, and you should still use a DB user that only has SELECT.
"""
import base64
import ctypes
import json
import os
import re
import threading
import time
from ctypes import wintypes
from datetime import date, datetime
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

import customtkinter as ctk
from tksheet import Sheet
from tabs.authority import Authority

try:
    import pymysql
except ImportError:  # shown in the UI instead of crashing the whole app
    pymysql = None

TABLE = "hrnb.dt_order_to_supplier"
# (DB column, header shown in the table / Excel). The first one is the code we search by.
COLUMNS = [
    ("order_code", "発注番号"),
    ("order_date", "受注日"),
    ("shipment_date_period", "出荷期限"),
    ("edi_delivery_date", "出荷予定日"),
    ("arrival_date", "出荷日"),
]
HIGHLIGHT_COLUMN = "edi_delivery_date"   # 出荷予定日 - the important one, highlighted in the table and Excel
INPUT_HEADER = "入力コード"      # the code exactly as pasted (with the JP "0")
NOT_FOUND = "該当なし"
BATCH_SIZE = 1000  # codes per query, keeps each IN (...) a sane size
CONFIG_FILE = Path(os.environ.get("APPDATA") or Path.home()) / "DATA_DAITO" / "sc_database.json"

FILTERS = ["Tất cả", "Tìm thấy", "Không thấy"]
GREEN = ("#2b8a3e", "#4ade80")
RED = ("#B42318", "#F97066")
MUTED = ("gray45", "gray60")

# table colours per appearance mode
TABLE_COLORS = {
    "Light": dict(bg="#FFFFFF", fg="#111827", head_bg="#EEF1F5", grid="#E5E7EB", stripe="#F7F9FC", select="#DBEAFE",
                  key_bg="#FFF1C2", key_fg="#7A4B00", key_head_bg="#F59E0B", key_head_fg="#FFFFFF",
                  miss_bg="#FEF3F2", miss_fg="#B42318", scroll="#C7CDD6", scroll_hover="#9AA3AF"),
    "Dark": dict(bg="#1F2226", fg="#E5E7EB", head_bg="#2A2E33", grid="#33373D", stripe="#25292E", select="#1E3A5F",
                 key_bg="#3A3120", key_fg="#FCD34D", key_head_bg="#B45309", key_head_fg="#FFFFFF",
                 miss_bg="#3A1F1F", miss_fg="#FCA5A5", scroll="#4B5563", scroll_hover="#6B7280"),
}


# ---------------------------------------------------------------- password encryption (Windows DPAPI)
class _Blob(ctypes.Structure):
    _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]


def _dpapi(data, protect):
    crypt32, kernel32 = ctypes.windll.crypt32, ctypes.windll.kernel32
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    buf = ctypes.create_string_buffer(data, len(data))
    blob_in = _Blob(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))
    blob_out = _Blob()
    func = crypt32.CryptProtectData if protect else crypt32.CryptUnprotectData
    if not func(ctypes.byref(blob_in), None, None, None, None, 0x1, ctypes.byref(blob_out)):  # 0x1 = no UI
        raise ctypes.WinError()
    try:
        return ctypes.string_at(blob_out.pbData, blob_out.cbData)
    finally:
        kernel32.LocalFree(ctypes.cast(blob_out.pbData, ctypes.c_void_p))


def encrypt_password(password):
    return base64.b64encode(_dpapi(password.encode("utf-8"), True)).decode("ascii")


def decrypt_password(token):
    return _dpapi(base64.b64decode(token), False).decode("utf-8")


# ---------------------------------------------------------------- config file
def load_config():
    try:
        return json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def save_config(cfg):
    CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
    CONFIG_FILE.write_text(json.dumps(cfg, indent=2), encoding="utf-8")


def connection_settings(cfg):
    """Config dict (encrypted password) -> kwargs for pymysql.connect."""
    if not cfg.get("host") or not cfg.get("user"):
        raise ValueError("Chưa cấu hình database. Bấm ⚙ Cài đặt DB.")
    try:
        password = decrypt_password(cfg["password"]) if cfg.get("password") else ""
    except (OSError, ValueError):
        raise ValueError("Không giải mã được mật khẩu (khác máy / khác user Windows). Nhập lại mật khẩu trong ⚙ Cài đặt DB.")
    return {
        "host": cfg["host"],
        "port": int(cfg.get("port") or 3306),
        "user": cfg["user"],
        "password": password,
        "ssl_ca": cfg.get("ssl_ca") or None,
    }


def connect(settings):
    if pymysql is None:
        raise RuntimeError("Thiếu thư viện PyMySQL. Chạy lại setup.bat.")
    return pymysql.connect(
        **settings,
        charset="utf8mb4",
        connect_timeout=10,
        read_timeout=120,
        write_timeout=30,
        init_command="SET SESSION TRANSACTION READ ONLY",
    )


def friendly_error(exc):
    code = exc.args[0] if exc.args and isinstance(exc.args[0], int) else None
    hints = {
        1045: "Sai user hoặc mật khẩu.",
        1054: "Sai tên cột trong bảng (kiểm tra COLUMNS ở đầu file).",
        1142: f"User không có quyền SELECT trên {TABLE}.",
        1146: f"Không tìm thấy bảng {TABLE}.",
        2003: "Không kết nối được tới host/port (kiểm tra VPN, firewall, host, port).",
        2005: "Không tìm thấy host (sai tên host?).",
        2013: "Mất kết nối giữa chừng (query quá lâu hoặc mạng yếu).",
    }
    return hints.get(code, f"{type(exc).__name__}: {exc}")


# ---------------------------------------------------------------- data
def fetch_orders(cfg, codes):
    """Rows (tuples in COLUMNS order) for the given order codes."""
    select = ", ".join(col for col, _ in COLUMNS)
    key = COLUMNS[0][0]
    rows = []
    with connect(connection_settings(cfg)) as conn, conn.cursor() as cur:
        for start in range(0, len(codes), BATCH_SIZE):
            part = codes[start:start + BATCH_SIZE]
            placeholders = ", ".join(["%s"] * len(part))
            cur.execute(f"SELECT {select} FROM {TABLE} WHERE {key} IN ({placeholders})", part)
            rows.extend(cur.fetchall())
    return rows


def parse_codes(text):
    """Pasted text -> unique codes, in pasted order."""
    seen, codes = set(), []
    for raw in re.split(r"[\s,;、，]+", text):
        code = raw.strip().strip("'\"")
        if code and code not in seen:
            seen.add(code)
            codes.append(code)
    return codes


def db_code(code):
    """JP codes carry an extra trailing "0": 10 characters ending in 0 -> drop it. 9 characters stay."""
    return code[:-1] if len(code) == 10 and code.endswith("0") else code


def cell_text(value):
    if value is None:
        return ""
    if isinstance(value, datetime):
        return value.strftime("%Y/%m/%d %H:%M" if (value.hour or value.minute or value.second) else "%Y/%m/%d")
    if isinstance(value, date):
        return value.strftime("%Y/%m/%d")
    if isinstance(value, (bytes, bytearray)):
        return value.decode("utf-8", errors="replace")
    return str(value)


def build_records(inputs, rows):
    """One record per DB row, in pasted order. A code with no row gets one 'not found' record in its place."""
    by_code = {}
    for row in rows:
        by_code.setdefault(cell_text(row[0]).strip().lower(), []).append(row)
    records = []
    for code in inputs:
        hits = by_code.get(db_code(code).lower())
        if hits:
            records += [{"input": code, "values": row, "found": True} for row in hits]
        else:
            records.append({"input": code, "values": (None,) * len(COLUMNS), "found": False})
    return records


def record_cells(rec):
    if rec["found"]:
        return [rec["input"]] + [cell_text(v) for v in rec["values"]]
    return [rec["input"], NOT_FOUND] + [""] * (len(COLUMNS) - 1)


# ---------------------------------------------------------------- settings dialog
class DbSettingsDialog(ctk.CTkToplevel):
    def __init__(self, master, on_saved):
        super().__init__(master)
        self.on_saved = on_saved
        self.cfg = load_config()
        self.title("Cài đặt Database - SC")
        self.geometry("520x430")
        self.resizable(False, False)
        self.transient(master.winfo_toplevel())
        self.grid_columnconfigure(1, weight=1)

        self.entries = {}
        fields = [
            ("host", "Host", self.cfg.get("host", ""), ""),
            ("port", "Port", str(self.cfg.get("port", 3306)), ""),
            ("user", "User", self.cfg.get("user", ""), ""),
            ("password", "Password", "", "(đã lưu - để trống để giữ nguyên)" if self.cfg.get("password") else ""),
            ("ssl_ca", "SSL CA (tùy chọn)", self.cfg.get("ssl_ca", ""), "file .pem nếu server bắt SSL"),
        ]
        for row, (key, label, value, placeholder) in enumerate(fields):
            ctk.CTkLabel(self, text=label, font=ctk.CTkFont(weight="bold")).grid(row=row, column=0, padx=(20, 10), pady=6, sticky="w")
            entry = ctk.CTkEntry(self, height=34, placeholder_text=placeholder, show="•" if key == "password" else "")
            entry.grid(row=row, column=1, padx=(0, 20 if key != "ssl_ca" else 6), pady=6, sticky="ew")
            if value:
                entry.insert(0, value)
            self.entries[key] = entry
        ctk.CTkButton(self, text="...", width=36, height=34, command=self.browse_ca).grid(row=4, column=2, padx=(0, 20), pady=6)

        ctk.CTkLabel(
            self, justify="left", wraplength=470, font=("Segoe UI", 11), text_color=("gray40", "gray60"),
            text=(f"Bảng: {TABLE}  •  Kết nối luôn ở chế độ READ ONLY.\n"
                  "Mật khẩu được mã hóa bằng Windows (DPAPI): chỉ tài khoản Windows này trên máy này giải mã được.\n"
                  f"File lưu: {CONFIG_FILE}"),
        ).grid(row=5, column=0, columnspan=3, padx=20, pady=(10, 6), sticky="w")

        self.status = ctk.CTkLabel(self, text="", wraplength=470, justify="left")
        self.status.grid(row=6, column=0, columnspan=3, padx=20, pady=4, sticky="w")

        buttons = ctk.CTkFrame(self, fg_color="transparent")
        buttons.grid(row=7, column=0, columnspan=3, padx=20, pady=(8, 16), sticky="ew")
        buttons.grid_columnconfigure(0, weight=1)
        ctk.CTkButton(buttons, text="Xóa cấu hình", width=110, fg_color="transparent", border_width=1,
                      text_color=RED, border_color=RED, hover_color=("#FEE4E2", "#3A1A1A"),
                      command=self.delete).grid(row=0, column=0, sticky="w")
        self.btn_test = ctk.CTkButton(buttons, text="Kiểm tra kết nối", width=130, command=self.test)
        self.btn_test.grid(row=0, column=1, padx=6)
        ctk.CTkButton(buttons, text="Lưu", width=90, fg_color="#2b8a3e", hover_color="#1b5e20", command=self.save).grid(row=0, column=2)

        self.after(100, self._focus)

    def _focus(self):
        self.lift()
        self.grab_set()
        self.entries["host"].focus_set()

    def browse_ca(self):
        path = filedialog.askopenfilename(parent=self, title="Chọn SSL CA", filetypes=[("Certificate", "*.pem *.crt"), ("All Files", "*.*")])
        if path:
            self.entries["ssl_ca"].delete(0, "end")
            self.entries["ssl_ca"].insert(0, path)

    def form_config(self):
        """Form values -> config dict with the password already encrypted."""
        values = {k: e.get().strip() for k, e in self.entries.items()}
        values["password"] = self.entries["password"].get()  # passwords may have spaces
        if not values["host"] or not values["user"]:
            raise ValueError("Host và User là bắt buộc.")
        if not values["port"].isdigit():
            raise ValueError("Port phải là số (MySQL mặc định 3306).")
        password = encrypt_password(values["password"]) if values["password"] else self.cfg.get("password", "")
        return {"host": values["host"], "port": int(values["port"]), "user": values["user"],
                "password": password, "ssl_ca": values["ssl_ca"]}

    def set_status(self, text, ok=None):
        color = {True: GREEN, False: RED}.get(ok, ("gray30", "gray70"))
        self.status.configure(text=text, text_color=color)

    def test(self):
        try:
            cfg = self.form_config()
        except ValueError as exc:
            self.set_status(str(exc), False)
            return
        self.btn_test.configure(state="disabled")
        self.set_status("Đang kết nối...")

        def work():
            try:
                with connect(connection_settings(cfg)) as conn, conn.cursor() as cur:
                    cur.execute("SELECT VERSION()")
                    version = cur.fetchone()[0]
                    cur.execute(f"SELECT {', '.join(c for c, _ in COLUMNS)} FROM {TABLE} LIMIT 1")
                msg, ok = f"Kết nối OK - server {version}, đọc được {TABLE}.", True
            except Exception as exc:
                msg, ok = friendly_error(exc), False
            self.after(0, lambda: (self.set_status(msg, ok), self.btn_test.configure(state="normal")))

        threading.Thread(target=work, daemon=True).start()

    def save(self):
        try:
            cfg = self.form_config()
            save_config(cfg)
        except (ValueError, OSError) as exc:
            self.set_status(str(exc), False)
            return
        self.on_saved()
        self.destroy()

    def delete(self):
        if not messagebox.askyesno("Xóa cấu hình", "Xóa host/user/mật khẩu đã lưu trên máy này?", parent=self):
            return
        try:
            CONFIG_FILE.unlink(missing_ok=True)
        except OSError as exc:
            self.set_status(str(exc), False)
            return
        self.on_saved()
        self.destroy()


# ---------------------------------------------------------------- main tab
class ScOrderSearchTab(ctk.CTkFrame):
    def __init__(self, master, **kwargs):
        super().__init__(master, fg_color="transparent", **kwargs)
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(1, weight=1)

        self.headers = [INPUT_HEADER] + [jp for _, jp in COLUMNS]
        self.key_col = 1 + [col for col, _ in COLUMNS].index(HIGHLIGHT_COLUMN)
        self.colors = TABLE_COLORS["Light"]
        self._press = (0, 1)
        self.records, self.missing, self.shown = [], [], []
        self.sort_state = (None, False)
        self.dialog = None

        self._build_header()
        self._build_input_panel()
        self._build_result_panel()
        Authority.add(self, 2, "Tyler").grid(columnspan=2)

        self.apply_table_theme(ctk.get_appearance_mode())
        ctk.AppearanceModeTracker.add(lambda mode: self.apply_table_theme(mode.capitalize()), self)
        self.refresh_conn_label()
        self.reset_results()

    # ---------- layout
    def _build_header(self):
        head = ctk.CTkFrame(self, fg_color="transparent")
        head.grid(row=0, column=0, columnspan=2, padx=20, pady=(18, 10), sticky="ew")
        head.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(head, text="Order to Supplier", font=ctk.CTkFont(size=20, weight="bold")).grid(row=0, column=0, sticky="w")
        ctk.CTkLabel(head, text=f"{TABLE}  •  tra cứu ngày theo 発注番号", font=("Segoe UI", 11),
                     text_color=MUTED).grid(row=1, column=0, sticky="w")
        self.conn_label = ctk.CTkLabel(head, text="", height=28, corner_radius=14, font=("Segoe UI", 11),
                                       fg_color=("#EEF1F5", "#2A2E33"))
        self.conn_label.grid(row=0, column=1, rowspan=2, padx=10)
        ctk.CTkButton(head, text="⚙  Cài đặt DB", width=110, height=32, fg_color="transparent", border_width=1,
                      text_color=("gray15", "gray90"), command=self.open_settings).grid(row=0, column=2, rowspan=2)

    def _build_input_panel(self):
        panel = ctk.CTkFrame(self, corner_radius=12, width=200)
        panel.grid(row=1, column=0, padx=(20, 6), pady=(0, 10), sticky="ns")
        panel.grid_rowconfigure(2, weight=1)
        panel.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(panel, text="発注番号", font=ctk.CTkFont(size=14, weight="bold")).grid(row=0, column=0, padx=14, pady=(14, 0), sticky="w")
        ctk.CTkLabel(panel, text="Dán từ Excel, mỗi dòng 1 mã.\nMã 10 ký tự có 0 cuối → tự bỏ số 0.",
                     justify="left", font=("Segoe UI", 11), text_color=MUTED).grid(row=1, column=0, padx=14, pady=(2, 8), sticky="w")

        self.codes_box = ctk.CTkTextbox(panel, width=172, corner_radius=8, border_width=1, wrap="none",
                                        font=("Consolas", 12))
        self.codes_box.grid(row=2, column=0, padx=14, sticky="nsew")
        self.codes_box.bind("<Control-Return>", lambda e: (self.search(), "break")[1])
        self.codes_box.bind("<KeyRelease>", lambda e: self.update_code_count())
        self.codes_box.bind("<<Paste>>", lambda e: self.after(10, self.update_code_count))

        self.code_count = ctk.CTkLabel(panel, text="", font=("Segoe UI", 11), text_color=MUTED, justify="left")
        self.code_count.grid(row=3, column=0, padx=14, pady=(6, 8), sticky="w")

        self.btn_search = ctk.CTkButton(panel, text="Tìm kiếm   (Ctrl+Enter)", height=40, font=ctk.CTkFont(size=14, weight="bold"),
                                        fg_color="#2b8a3e", hover_color="#1b5e20", command=self.search)
        self.btn_search.grid(row=4, column=0, padx=14, sticky="ew")
        ctk.CTkButton(panel, text="Xóa hết", height=30, fg_color="transparent", border_width=1,
                      text_color=("gray15", "gray90"), command=self.clear).grid(row=5, column=0, padx=14, pady=(8, 0), sticky="ew")

        self.status = ctk.CTkLabel(panel, text="", wraplength=172, justify="left", font=("Segoe UI", 11))
        self.status.grid(row=6, column=0, padx=14, pady=(8, 14), sticky="w")

    def _build_result_panel(self):
        panel = ctk.CTkFrame(self, corner_radius=12)
        panel.grid(row=1, column=1, padx=(6, 20), pady=(0, 10), sticky="nsew")
        panel.grid_columnconfigure(0, weight=1)
        panel.grid_rowconfigure(2, weight=1)

        # summary tiles
        tiles = ctk.CTkFrame(panel, fg_color="transparent")
        tiles.grid(row=0, column=0, columnspan=2, padx=14, pady=(14, 8), sticky="ew")
        self.tiles = {}
        for i, (key, caption) in enumerate([("input", "Mã đã nhập"), ("found", "Tìm thấy"),
                                            ("missing", "Không thấy"), ("time", "Thời gian")]):
            tiles.grid_columnconfigure(i, weight=1, uniform="tile")
            tile = ctk.CTkFrame(tiles, corner_radius=10, fg_color=("#F3F5F8", "#24272B"))
            tile.grid(row=0, column=i, padx=(0 if i == 0 else 4, 0 if i == 3 else 4), sticky="ew")
            ctk.CTkLabel(tile, text=caption, font=("Segoe UI", 11), text_color=MUTED).pack(anchor="w", padx=12, pady=(8, 0))
            value = ctk.CTkLabel(tile, text="–", font=ctk.CTkFont(size=20, weight="bold"))
            value.pack(anchor="w", padx=12)
            sub = ctk.CTkLabel(tile, text=" ", font=("Segoe UI", 10), text_color=MUTED)
            sub.pack(anchor="w", padx=12, pady=(0, 6))
            self.tiles[key] = (value, sub)

        # toolbar
        bar = ctk.CTkFrame(panel, fg_color="transparent")
        bar.grid(row=1, column=0, columnspan=2, padx=14, pady=(0, 8), sticky="ew")
        bar.grid_columnconfigure(1, weight=1)
        self.filter = ctk.CTkSegmentedButton(bar, values=FILTERS, height=30, command=lambda _: self.render_table())
        self.filter.set(FILTERS[0])
        self.filter.grid(row=0, column=0, sticky="w")
        self.btn_missing = ctk.CTkButton(bar, text="Copy mã thiếu", width=110, height=30, fg_color="transparent", border_width=1,
                                         text_color=RED, border_color=RED, hover_color=("#FEE4E2", "#3A1A1A"),
                                         command=self.copy_missing)
        self.btn_missing.grid(row=0, column=2, padx=4)
        self.btn_copy = ctk.CTkButton(bar, text="Copy", width=70, height=30, command=self.copy_shown)
        self.btn_copy.grid(row=0, column=3, padx=4)
        self.btn_export = ctk.CTkButton(bar, text="Excel", width=70, height=30, command=self.export_excel)
        self.btn_export.grid(row=0, column=4, padx=(4, 0))

        # table - tksheet instead of ttk.Treeview because Treeview cannot colour a single column.
        # "clam" lets tksheet colour its scrollbars (the Windows theme ignores colours); no other tab uses ttk.
        ttk.Style(self).theme_use("clam")
        self.sheet = Sheet(panel, headers=self.headers, data=[], show_row_index=False, show_top_left=False,
                           font=("Segoe UI", 10, "normal"), header_font=("Meiryo UI", 10, "bold"),
                           default_row_height=28, default_header_height=32)
        self.sheet.enable_bindings("single_select", "drag_select", "ctrl_select", "row_select", "column_width_resize",
                                   "double_click_column_resize", "arrowkeys", "copy", "select_all")  # read-only
        self.sheet.grid(row=2, column=0, columnspan=2, padx=14, pady=(0, 14), sticky="nsew")
        # click a header = sort (but not when the click is a column resize)
        self.sheet.CH.bind("<ButtonPress-1>", self._header_press, add="+")
        self.sheet.CH.bind("<ButtonRelease-1>", self._header_release, add="+")
        self.sheet.MT.bind("<Configure>", lambda e: self.after_idle(self.fit_columns), add="+")

        self.empty = ctk.CTkLabel(panel, text="", font=("Segoe UI", 12), text_color=MUTED)

    def apply_table_theme(self, mode):
        self.colors = c = TABLE_COLORS["Dark" if mode == "Dark" else "Light"]
        self.sheet.change_theme("dark" if mode == "Dark" else "light blue", redraw=False)
        self.sheet.set_options(
            table_bg=c["bg"], table_fg=c["fg"], table_grid_fg=c["grid"], frame_bg=c["bg"],
            header_bg=c["head_bg"], header_fg=c["fg"], header_grid_fg=c["grid"], header_border_fg=c["grid"],
            table_selected_cells_bg=c["select"], table_selected_rows_bg=c["select"],
            table_selected_cells_fg=c["fg"], table_selected_rows_fg=c["fg"],
            header_selected_cells_bg=c["head_bg"], header_selected_cells_fg=c["fg"],
            alternate_color=c["stripe"], redraw=False)
        scroll = {}
        for side in ("vertical", "horizontal"):
            scroll.update({f"{side}_scroll_troughcolor": c["bg"], f"{side}_scroll_bordercolor": c["bg"],
                           f"{side}_scroll_background": c["scroll"], f"{side}_scroll_not_active_bg": c["scroll"],
                           f"{side}_scroll_active_bg": c["scroll_hover"], f"{side}_scroll_pressed_bg": c["scroll_hover"],
                           f"{side}_scroll_lightcolor": c["scroll"], f"{side}_scroll_darkcolor": c["scroll"]})
        self.sheet.set_options(**scroll, redraw=False)
        self.empty.configure(fg_color=c["bg"], bg_color=c["bg"])
        self.apply_highlights()

    def apply_highlights(self):
        c = self.colors
        self.sheet.dehighlight_all(redraw=False)
        self.sheet.highlight_columns(self.key_col, bg=c["key_bg"], fg=c["key_fg"], highlight_header=False, redraw=False)
        self.sheet.highlight_cells(column=self.key_col, canvas="header", bg=c["key_head_bg"], fg=c["key_head_fg"], redraw=False)
        missing_rows = [i for i, r in enumerate(self.shown) if not r["found"]]
        if missing_rows:
            self.sheet.highlight_rows(missing_rows, bg=c["miss_bg"], fg=c["miss_fg"], redraw=False)
        self.sheet.redraw()

    def fit_columns(self):
        """Spread the columns over the full table width."""
        base = [96, 96] + [82] * (len(self.headers) - 2)
        base[self.key_col] = 100
        extra = max(0, self.sheet.MT.winfo_width() - sum(base) - 4) // len(base)
        self.sheet.set_column_widths([w + extra for w in base])
        self.sheet.redraw()

    def _header_press(self, event):
        self._press = (event.x, self.sheet.CH.rsz_w)

    def _header_release(self, event):
        x, resizing = self._press
        if resizing is None and abs(event.x - x) < 4:
            col = self.sheet.identify_column(event, allow_end=False)
            if col is not None and col < len(self.headers):
                self.sort_by(col)

    # ---------- small helpers
    def refresh_conn_label(self):
        cfg = load_config()
        if pymysql is None:
            text, color = "  ● Thiếu PyMySQL - chạy setup.bat  ", RED
        elif cfg.get("host") and cfg.get("user"):
            text, color = f"  ● {cfg['user']} @ {cfg['host']}:{cfg.get('port', 3306)}  ", GREEN
        else:
            text, color = "  ● Chưa cấu hình database  ", MUTED
        self.conn_label.configure(text=text, text_color=color)

    def open_settings(self):
        if self.dialog is not None and self.dialog.winfo_exists():
            self.dialog.focus()
            return
        self.dialog = DbSettingsDialog(self, on_saved=self.refresh_conn_label)

    def update_code_count(self):
        codes = parse_codes(self.codes_box.get("1.0", "end"))
        trimmed = sum(1 for c in codes if db_code(c) != c)
        text = f"{len(codes)} mã"
        if trimmed:
            text += f"  •  {trimmed} mã sẽ bỏ số 0 cuối"
        self.code_count.configure(text=text)

    def set_status(self, text, ok=None):
        color = {True: GREEN, False: RED}.get(ok, ("gray20", "gray80"))
        self.status.configure(text=text, text_color=color)

    def set_tile(self, key, value, sub=" ", color=("gray10", "gray95")):
        label, sub_label = self.tiles[key]
        label.configure(text=value, text_color=color)
        sub_label.configure(text=sub)

    # ---------- search
    def search(self):
        inputs = parse_codes(self.codes_box.get("1.0", "end"))
        if not inputs:
            self.set_status("Chưa có 発注番号 nào.", False)
            return
        cfg = load_config()
        if not cfg.get("host"):
            self.set_status("Chưa cấu hình database.", False)
            self.open_settings()
            return
        query_codes = list(dict.fromkeys(db_code(c) for c in inputs))
        self.btn_search.configure(state="disabled", text="Đang tìm...")
        self.set_status(f"Đang truy vấn {len(query_codes)} mã...")
        started = time.perf_counter()

        def work():
            try:
                rows = fetch_orders(cfg, query_codes)
                seconds = time.perf_counter() - started
                self.after(0, lambda: self.show_result(inputs, rows, seconds))
            except Exception as exc:
                msg = friendly_error(exc)
                self.after(0, lambda: self.set_status(f"Lỗi: {msg}", False))
            finally:
                self.after(0, lambda: self.btn_search.configure(state="normal", text="Tìm kiếm   (Ctrl+Enter)"))

        threading.Thread(target=work, daemon=True).start()

    def show_result(self, inputs, rows, seconds):
        self.records = build_records(inputs, rows)
        self.missing = [r["input"] for r in self.records if not r["found"]]
        found = len(inputs) - len(self.missing)
        self.sort_state = (None, False)
        self.filter.set(FILTERS[0])
        self.render_table()

        self.set_tile("input", str(len(inputs)))
        self.set_tile("found", str(found), f"{len(rows)} dòng dữ liệu", GREEN)
        self.set_tile("missing", str(len(self.missing)), "bấm 'Copy mã thiếu'" if self.missing else " ",
                      RED if self.missing else ("gray10", "gray95"))
        self.set_tile("time", f"{seconds:.2f}s", datetime.now().strftime("lúc %H:%M:%S"))
        self.set_status("Xong." if not self.missing else f"Xong - {len(self.missing)} mã không có trong DB.", not self.missing)

    def render_table(self):
        mode = self.filter.get()
        self.shown = [r for r in self.records
                      if mode == FILTERS[0] or r["found"] == (mode == FILTERS[1])]
        arrows = {self.sort_state[0]: " ▼" if self.sort_state[1] else " ▲"}
        self.sheet.deselect("all", redraw=False)
        self.sheet.set_sheet_data([record_cells(r) for r in self.shown], reset_col_positions=False, redraw=False)
        self.sheet.headers([h + arrows.get(i, "") for i, h in enumerate(self.headers)], redraw=False)
        self.sheet.see(0, 0, redraw=False)
        self.apply_highlights()

        if not self.records:
            self.show_empty("Dán 発注番号 bên trái rồi bấm Tìm kiếm")
        elif not self.shown:
            self.show_empty("Không có dòng nào")
        else:
            self.empty.place_forget()
        has_rows = "normal" if self.shown else "disabled"
        self.btn_copy.configure(state=has_rows)
        self.btn_export.configure(state=has_rows)
        self.btn_missing.configure(state="normal" if self.missing else "disabled")

    def show_empty(self, text):
        self.empty.configure(text=text)
        self.empty.place(in_=self.sheet, relx=0.5, rely=0.55, anchor="center")

    def sort_by(self, col_idx):
        if not self.records:
            return
        last, desc = self.sort_state
        desc = not desc if last == col_idx else False
        # empty cells always go to the bottom, whatever the direction
        filled = [r for r in self.records if record_cells(r)[col_idx]]
        empty = [r for r in self.records if not record_cells(r)[col_idx]]
        filled.sort(key=lambda r: record_cells(r)[col_idx], reverse=desc)
        self.records = filled + empty
        self.sort_state = (col_idx, desc)
        self.render_table()

    def reset_results(self):
        self.records, self.missing, self.shown = [], [], []
        self.sort_state = (None, False)
        for key in self.tiles:
            self.set_tile(key, "–")
        self.render_table()

    def clear(self):
        self.codes_box.delete("1.0", "end")
        self.update_code_count()
        self.reset_results()
        self.set_status("")

    # ---------- output
    def to_clipboard(self, text, what):
        self.clipboard_clear()
        self.clipboard_append(text)
        self.set_status(f"Đã copy {what} - dán thẳng vào Excel được.", True)

    def tsv(self, records):
        clean = lambda v: v.replace("\t", " ").replace("\r", " ").replace("\n", " ")
        lines = ["\t".join(self.headers)] + ["\t".join(clean(c) for c in record_cells(r)) for r in records]
        return "\n".join(lines)

    def copy_shown(self):
        self.to_clipboard(self.tsv(self.shown), f"{len(self.shown)} dòng")

    def copy_missing(self):
        self.to_clipboard("\n".join(self.missing), f"{len(self.missing)} mã không thấy")

    def export_excel(self):
        path = filedialog.asksaveasfilename(
            title="Lưu kết quả", defaultextension=".xlsx", filetypes=[("Excel Files", "*.xlsx")],
            initialfile=f"order_to_supplier_{datetime.now():%Y%m%d_%H%M}.xlsx")
        if not path:
            return
        try:
            import pandas as pd
            data = []
            for rec in self.shown:  # real date values so Excel can filter/sort them
                if rec["found"]:
                    values = [cell_text(v) if isinstance(v, (bytes, bytearray)) else v for v in rec["values"]]
                else:
                    values = [NOT_FOUND] + [None] * (len(COLUMNS) - 1)
                data.append([rec["input"]] + values)
            with pd.ExcelWriter(path, engine="openpyxl") as writer:
                pd.DataFrame(data, columns=self.headers).to_excel(writer, sheet_name="result", index=False)
                sheet = writer.sheets["result"]
                for col in sheet.columns:
                    sheet.column_dimensions[col[0].column_letter].width = 16
                    for cell in col[1:]:
                        if isinstance(cell.value, date):  # datetime is a date too
                            v = cell.value
                            has_time = isinstance(v, datetime) and (v.hour or v.minute or v.second)
                            cell.number_format = "yyyy/mm/dd hh:mm" if has_time else "yyyy/mm/dd"
                sheet.freeze_panes = "A2"
                from openpyxl.styles import Font, PatternFill
                key = sheet.cell(row=1, column=self.key_col + 1).column_letter
                for cell in sheet[key]:
                    cell.fill = PatternFill("solid", fgColor="FFF1C2")
                sheet[f"{key}1"].fill = PatternFill("solid", fgColor="F59E0B")
                sheet[f"{key}1"].font = Font(bold=True, color="FFFFFF")
            self.set_status(f"Đã lưu: {path}", True)
        except Exception as exc:
            messagebox.showerror("Lỗi", f"Không lưu được file:\n{exc}")
