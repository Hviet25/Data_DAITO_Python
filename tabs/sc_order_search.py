"""SC - Order to Supplier search.

Paste many 発注番号 (order_code) -> look them up -> show the dates in a table (copy / export to Excel).

Each search runs, on one connection:
  1. edi.t_order_direct (+ edi.t_delivery for 出荷日)          -> found here = 直送
  2. edi.t_order + edi.t_order_detail, for the codes NOT found in 1 -> 配送区分 = t_order.delivery
  3. hrnb.dt_order_to_supplier for the codes found in 2 -> 出荷期限 (shipment_date_period) + 南港予定日 (arrival_date)
  4. キャンセル理由 (edi.m_order_type.name where cancel_flg = 1): from t_order_direct for 直送,
     from t_order_detail for the rest - empty when the order is not cancelled
Each group is shown with only its own columns. See the SQL and VIEWS below.

edi.* uses the code exactly as pasted. hrnb.* keeps codes without the JP trailing "0": a 10-character
code ending in "0" is trimmed to 9 characters for query 3 only.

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

try:
    import pymysql
except ImportError:  # shown in the UI instead of crashing the whole app
    pymysql = None

# {} is replaced by the "%s, %s, ..." placeholders - the codes themselves are always query parameters.
# DISTINCT: detail tables have one row per product -> without it the same order would repeat.
# LEFT JOIN: an order whose delivery/detail row is missing still shows (with empty dates).
# 1. 直送
DIRECT_SQL = ("SELECT DISTINCT od.order_code, od.order_date, od.shipment_date_period, od.shipment_date_plan, d.shipment_date "
              "FROM edi.t_order_direct od LEFT JOIN edi.t_delivery d ON d.t_delivery_id = od.t_delivery_id "
              "WHERE od.order_code IN ({})")
DIRECT_COLUMNS = ["order_code", "order_date", "shipment_date_period", "shipment_date_plan", "shipment_date"]
# 2. everything else (南港, ...)
ORDER_SQL = ("SELECT DISTINCT o.order_code, o.delivery, o.order_date, dt.shipment_date_plan, "
             "dt.shipment_date FROM edi.t_order o LEFT JOIN edi.t_order_detail dt ON dt.order_code = o.order_code "
             "WHERE o.order_code IN ({})")
ORDER_COLUMNS = ["order_code", "delivery", "order_date", "shipment_date_plan", "shipment_date"]
# 3. 出荷期限 + 南港予定日 for the orders of 2 - hrnb codes have no trailing "0" (see db_code)
NANKO_SQL = ("SELECT DISTINCT order_code, shipment_date_period, arrival_date FROM hrnb.dt_order_to_supplier "
             "WHERE order_code IN ({})")
NANKO_COLUMNS = ["order_code", "shipment_date_period", "arrival_date"]
# 4. キャンセル理由 - cancelled rows only, from the table the order was found in (直送 -> t_order_direct, else t_order_detail)
DIRECT_CANCEL_SQL = ("SELECT DISTINCT od.order_code, mo.name FROM edi.t_order_direct od "
                     "INNER JOIN edi.m_order_type mo ON mo.m_order_type_id = od.m_order_type_id "
                     "WHERE od.order_code IN ({}) AND od.cancel_flg = 1")
DETAIL_CANCEL_SQL = ("SELECT DISTINCT dt.order_code, mo.name FROM edi.t_order_detail dt "
                     "INNER JOIN edi.m_order_type mo ON mo.m_order_type_id = dt.m_order_type_id "
                     "WHERE dt.order_code IN ({}) AND dt.cancel_flg = 1")
CANCEL_COLUMNS = ["order_code", "name"]
TABLES = ("edi.t_order_direct, edi.t_delivery, edi.t_order, edi.t_order_detail, edi.m_order_type, "
          "hrnb.dt_order_to_supplier")

DIRECT = "直送"       # found in edi.t_order_direct
NANKO = "南港・他"    # found in edi.t_order - its 配送区分 is t_order.delivery
MISSING = "該当なし"  # found nowhere

# columns shown for each group: (row key, header)
VIEWS = {
    DIRECT: [("order_code", "発注番号"), ("delivery", "配送区分"), ("order_date", "受注日"),
             ("shipment_date_period", "出荷期限"), ("shipment_date_plan", "出荷予定日"), ("shipment_date", "出荷日"),
             ("cancel_reason", "キャンセル理由")],
    NANKO: [("order_code", "発注番号"), ("delivery", "配送区分"), ("order_date", "受注日"),
            ("shipment_date_period", "出荷期限"), ("shipment_date_plan", "出荷予定日"), ("shipment_date", "出荷完了日"),
            ("nanko_date", "南港予定日"), ("cancel_reason", "キャンセル理由")],
}
HIGHLIGHT_COLUMN = "shipment_date_plan"   # 出荷予定日 - the important one, highlighted in the table and Excel
MISSING_HEADERS = ["発注番号", "状態"]
BATCH_SIZE = 1000  # codes per query, keeps each IN (...) a sane size
CONFIG_FILE = Path(os.environ.get("APPDATA") or Path.home()) / "DATA_DAITO" / "sc_database.json"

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
        1054: "Sai tên cột (kiểm tra các câu SQL ở đầu file).",
        1142: "User không có quyền SELECT trên bảng này.",
        1146: "Không tìm thấy bảng (kiểm tra các câu SQL ở đầu file).",
        2003: "Không kết nối được tới host/port (kiểm tra VPN, firewall, host, port).",
        2005: "Không tìm thấy host (sai tên host?).",
        2013: "Mất kết nối giữa chừng (query quá lâu hoặc mạng yếu).",
    }
    if code not in hints:
        return f"{type(exc).__name__}: {exc}"
    detail = f"\n{exc.args[1]}" if code in (1054, 1142, 1146) and len(exc.args) > 1 else ""  # names the table/column
    return hints[code] + detail


# ---------------------------------------------------------------- data
def select_in(cur, sql, columns, codes):
    """Run sql for the codes in batches -> rows as dicts {column: value}."""
    rows = []
    for start in range(0, len(codes), BATCH_SIZE):
        part = codes[start:start + BATCH_SIZE]
        cur.execute(sql.format(", ".join(["%s"] * len(part))), part)
        rows.extend(dict(zip(columns, row)) for row in cur.fetchall())
    return rows


def code_key(value):
    return cell_text(value).strip().lower()


def merge_dates(values):
    """Several hrnb rows for one order: one value if they agree, else all of them as text."""
    values = list(dict.fromkeys(v for v in values if v is not None))
    if len(values) <= 1:
        return values[0] if values else None
    return " / ".join(sorted(cell_text(v) for v in values))


def fetch_orders(cfg, codes):
    """Codes as pasted -> rows (dicts) for 直送 and 南港・他, each with its "group"."""
    with connect(connection_settings(cfg)) as conn, conn.cursor() as cur:
        direct = select_in(cur, DIRECT_SQL, DIRECT_COLUMNS, codes)
        in_direct = {code_key(r["order_code"]) for r in direct}
        rest = [c for c in codes if code_key(c) not in in_direct]
        orders = select_in(cur, ORDER_SQL, ORDER_COLUMNS, rest)
        hrnb_codes = list(dict.fromkeys(db_code(cell_text(r["order_code"]).strip()) for r in orders))
        nanko = select_in(cur, NANKO_SQL, NANKO_COLUMNS, hrnb_codes)
        direct_codes = [c for c in codes if code_key(c) in in_direct]
        direct_cancel = cancel_reasons(select_in(cur, DIRECT_CANCEL_SQL, CANCEL_COLUMNS, direct_codes))
        detail_cancel = cancel_reasons(select_in(cur, DETAIL_CANCEL_SQL, CANCEL_COLUMNS, rest))

    hrnb = {}  # trimmed code -> its hrnb rows
    for r in nanko:
        hrnb.setdefault(code_key(r["order_code"]), []).append(r)
    for r in direct:
        r.update(group=DIRECT, delivery=DIRECT, cancel_reason=direct_cancel.get(code_key(r["order_code"])))
    for r in orders:
        hits = hrnb.get(code_key(db_code(cell_text(r["order_code"]).strip())), [])
        r["group"] = NANKO
        r["shipment_date_period"] = merge_dates(h["shipment_date_period"] for h in hits)
        r["nanko_date"] = merge_dates(h["arrival_date"] for h in hits)
        r["cancel_reason"] = detail_cancel.get(code_key(r["order_code"]))
    return direct + orders


def cancel_reasons(rows):
    """Cancelled rows -> {code: 理由}. One order can have several cancelled lines: distinct names joined by " / "."""
    names = {}
    for r in rows:
        names.setdefault(code_key(r["order_code"]), []).append(r["name"])
    return {code: merge_dates(values) for code, values in names.items()}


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
    """One record per DB row, in pasted order. A code with no row gets one MISSING record in its place."""
    by_code = {}
    for row in rows:
        by_code.setdefault(code_key(row["order_code"]), []).append(row)
    records = []
    for code in inputs:
        hits = by_code.get(code_key(code))
        if hits:
            records += [{"input": code, "row": row, "group": row["group"]} for row in hits]
        else:
            records.append({"input": code, "row": {}, "group": MISSING})
    return records


def view_headers(group):
    return MISSING_HEADERS if group == MISSING else [h for _, h in VIEWS[group]]


def view_values(rec):
    """Raw values for the record's own view (dates stay dates - used for Excel)."""
    if rec["group"] == MISSING:
        return [rec["input"], MISSING]
    return [rec["row"].get(col) for col, _ in VIEWS[rec["group"]]]


def view_cells(rec):
    return [cell_text(v) for v in view_values(rec)]


def key_column(group):
    """Index of the highlighted column (出荷予定日) in a view, or None."""
    if group == MISSING:
        return None
    cols = [col for col, _ in VIEWS[group]]
    return cols.index(HIGHLIGHT_COLUMN) if HIGHLIGHT_COLUMN in cols else None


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
            text=(f"Bảng: {TABLES}.\nKết nối luôn ở chế độ READ ONLY.\n"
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
                    for sql, columns in ((DIRECT_SQL, DIRECT_COLUMNS), (ORDER_SQL, ORDER_COLUMNS), (NANKO_SQL, NANKO_COLUMNS),
                                         (DIRECT_CANCEL_SQL, CANCEL_COLUMNS), (DETAIL_CANCEL_SQL, CANCEL_COLUMNS)):
                        select_in(cur, sql, columns, ["__test__"])  # checks every table/column, returns nothing
                msg, ok = f"Kết nối OK - server {version}, đọc được cả 6 bảng.", True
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

        self.colors = TABLE_COLORS["Light"]
        self._press = (0, 1)
        self.records, self.missing, self.shown = [], [], []
        self.by_group = {}             # 区分 -> its records, in the current sort order
        self.group = DIRECT            # the view on screen
        self._rendered_group = None
        self.view_labels = {}          # segmented-button label -> 区分
        self.sort_state = (None, False)
        self.dialog = None

        self._build_header()
        self._build_input_panel()
        self._build_result_panel()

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
        ctk.CTkLabel(head, text="edi + hrnb  •  tra cứu ngày theo 発注番号  •  直送 / 南港・他", font=("Segoe UI", 11),
                     text_color=MUTED).grid(row=1, column=0, sticky="w")
        self.conn_label = ctk.CTkLabel(head, text="", height=28, corner_radius=14, font=("Segoe UI", 11),
                                       fg_color=("#EEF1F5", "#2A2E33"))
        self.conn_label.grid(row=0, column=1, rowspan=2, padx=10)
        ctk.CTkButton(head, text="⚙  Cài đặt DB", width=110, height=32, fg_color="transparent", border_width=1,
                      text_color=("gray15", "gray90"), command=self.open_settings).grid(row=0, column=2, rowspan=2)

    def _build_input_panel(self):
        panel = ctk.CTkFrame(self, corner_radius=12, width=184)
        panel.grid(row=1, column=0, padx=(20, 6), pady=(0, 10), sticky="ns")
        panel.grid_rowconfigure(2, weight=1)
        panel.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(panel, text="発注番号", font=ctk.CTkFont(size=14, weight="bold")).grid(row=0, column=0, padx=14, pady=(14, 0), sticky="w")
        ctk.CTkLabel(panel, text="Dán từ Excel, mỗi dòng 1 mã.\nDán nguyên mã (giữ số 0 cuối).",
                     justify="left", font=("Segoe UI", 11), text_color=MUTED).grid(row=1, column=0, padx=14, pady=(2, 8), sticky="w")

        self.codes_box = ctk.CTkTextbox(panel, width=156, corner_radius=8, border_width=1, wrap="none",
                                        font=("Consolas", 12))
        self.codes_box.grid(row=2, column=0, padx=14, sticky="nsew")
        self.codes_box.bind("<Control-Return>", lambda e: (self.search(), "break")[1])
        self.codes_box.bind("<KeyRelease>", lambda e: self.update_code_count())
        self.codes_box.bind("<<Paste>>", lambda e: self.after(10, self.update_code_count))

        self.code_count = ctk.CTkLabel(panel, text="", font=("Segoe UI", 11), text_color=MUTED, justify="left")
        self.code_count.grid(row=3, column=0, padx=14, pady=(6, 8), sticky="w")

        self.btn_search = ctk.CTkButton(panel, text="Tìm kiếm", height=40, font=ctk.CTkFont(size=14, weight="bold"),
                                        fg_color="#2b8a3e", hover_color="#1b5e20", command=self.search)
        self.btn_search.grid(row=4, column=0, padx=14, sticky="ew")
        ctk.CTkButton(panel, text="Xóa hết", height=30, fg_color="transparent", border_width=1,
                      text_color=("gray15", "gray90"), command=self.clear).grid(row=5, column=0, padx=14, pady=(8, 0), sticky="ew")

        self.status = ctk.CTkLabel(panel, text="", wraplength=156, justify="left", font=("Segoe UI", 11))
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
        # click the "Không thấy" tile's link to copy the missing codes
        link = self.tiles["missing"][1]
        link.configure(cursor="hand2")
        link.bind("<Button-1>", lambda e: self.copy_missing() if self.missing else None)

        # toolbar: one button per 区分 (each has its own columns)
        bar = ctk.CTkFrame(panel, fg_color="transparent")
        bar.grid(row=1, column=0, columnspan=2, padx=14, pady=(0, 8), sticky="ew")
        bar.grid_columnconfigure(1, weight=1)
        self.views = ctk.CTkSegmentedButton(bar, values=[DIRECT], height=30, font=("Meiryo UI", 12),
                                            command=self.on_view_change)
        self.views.grid(row=0, column=0, sticky="w")
        self.btn_copy = ctk.CTkButton(bar, text="Copy", width=70, height=30, command=self.copy_shown)
        self.btn_copy.grid(row=0, column=3, padx=4)
        self.btn_export = ctk.CTkButton(bar, text="Excel", width=70, height=30, command=self.export_excel)
        self.btn_export.grid(row=0, column=4, padx=(4, 0))

        # table - tksheet instead of ttk.Treeview because Treeview cannot colour a single column.
        # "clam" lets tksheet colour its scrollbars (the Windows theme ignores colours); no other tab uses ttk.
        ttk.Style(self).theme_use("clam")
        self.sheet = Sheet(panel, headers=view_headers(self.group), data=[], show_row_index=False, show_top_left=False,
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
        key = key_column(self.group)
        if key is not None:
            self.sheet.highlight_columns(key, bg=c["key_bg"], fg=c["key_fg"], highlight_header=False, redraw=False)
            self.sheet.highlight_cells(column=key, canvas="header", bg=c["key_head_bg"], fg=c["key_head_fg"], redraw=False)
        if self.group == MISSING:  # the 状態 column
            self.sheet.highlight_columns(len(MISSING_HEADERS) - 1, bg=c["miss_bg"], fg=c["miss_fg"],
                                         highlight_header=False, redraw=False)
        self.sheet.redraw()

    def fit_columns(self):
        """Spread the columns over the full table width."""
        width = {"発注番号": 92, "配送区分": 64, "状態": 92, "キャンセル理由": 100}
        base = [width.get(h, 76) for h in view_headers(self.group)]
        key = key_column(self.group)
        if key is not None:
            base[key] = 92
        extra = max(0, self.sheet.MT.winfo_width() - sum(base) - 4) // len(base)
        self.sheet.set_column_widths([w + extra for w in base])
        self.sheet.redraw()

    def _header_press(self, event):
        self._press = (event.x, self.sheet.CH.rsz_w)

    def _header_release(self, event):
        x, resizing = self._press
        if resizing is None and abs(event.x - x) < 4:
            col = self.sheet.identify_column(event, allow_end=False)
            if col is not None and col < len(view_headers(self.group)):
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
        self.code_count.configure(text=f"{len(codes)} mã\nCtrl+Enter để tìm")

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
        self.btn_search.configure(state="disabled", text="Đang tìm...")
        self.set_status(f"Đang truy vấn {len(inputs)} mã...")
        started = time.perf_counter()

        def work():
            try:
                rows = fetch_orders(cfg, inputs)
                seconds = time.perf_counter() - started
                self.after(0, lambda: self.show_result(inputs, rows, seconds))
            except Exception as exc:
                msg = friendly_error(exc)
                self.after(0, lambda: self.set_status(f"Lỗi: {msg}", False))
            finally:
                self.after(0, lambda: self.btn_search.configure(state="normal", text="Tìm kiếm"))

        threading.Thread(target=work, daemon=True).start()

    def show_result(self, inputs, rows, seconds):
        self.records = build_records(inputs, rows)
        self.missing = [r["input"] for r in self.records if r["group"] == MISSING]
        self.by_group = {}
        for rec in self.records:
            self.by_group.setdefault(rec["group"], []).append(rec)
        # open the first 区分 that has rows
        self.group = next((g for g in VIEWS if self.by_group.get(g)), MISSING)
        self.sort_state = (None, False)
        self.update_view_buttons()
        self.render_table()

        found = len(inputs) - len(self.missing)
        self.set_tile("input", str(len(inputs)))
        self.set_tile("found", str(found), f"{len(rows)} dòng dữ liệu", GREEN)
        self.set_tile("missing", str(len(self.missing)), "⧉ Copy mã thiếu" if self.missing else " ",
                      RED if self.missing else ("gray10", "gray95"))
        self.tiles["missing"][1].configure(text_color=RED if self.missing else MUTED)
        self.set_tile("time", f"{seconds:.2f}s", datetime.now().strftime("lúc %H:%M:%S"))
        self.set_status("Xong." if not self.missing else f"Xong - {len(self.missing)} mã không có trong DB.", not self.missing)

    def update_view_buttons(self):
        """One segment per group, with its row count."""
        groups = list(VIEWS) + [MISSING]
        self.view_labels = {}
        for g in groups:
            label = f"  {g}  {len(self.by_group.get(g, []))}  " if self.records else f"  {g}  "
            self.view_labels[label] = g
        self.views.configure(values=list(self.view_labels))
        self.views.set(next(label for label, g in self.view_labels.items() if g == self.group))

    def on_view_change(self, label):
        self.group = self.view_labels.get(label, self.group)
        self.sort_state = (None, False)
        self.render_table()

    def render_table(self):
        self.shown = self.by_group.get(self.group, [])
        headers = view_headers(self.group)
        arrows = {self.sort_state[0]: " ▼" if self.sort_state[1] else " ▲"}
        new_view = self._rendered_group != self.group
        self.sheet.deselect("all", redraw=False)
        self.sheet.headers([h + arrows.get(i, "") for i, h in enumerate(headers)], reset_col_positions=new_view, redraw=False)
        self.sheet.set_sheet_data([view_cells(r) for r in self.shown], reset_col_positions=new_view, redraw=False)
        self.sheet.see(0, 0, redraw=False)
        self._rendered_group = self.group
        if new_view:
            self.fit_columns()
        self.apply_highlights()

        if not self.records:
            self.show_empty("Dán 発注番号 bên trái rồi bấm Tìm kiếm")
        elif not self.shown:
            self.show_empty(f"Không có dòng {self.group} nào")
        else:
            self.empty.place_forget()
        self.btn_copy.configure(state="normal" if self.shown else "disabled")
        self.btn_export.configure(state="normal" if self.records else "disabled")

    def show_empty(self, text):
        self.empty.configure(text=text)
        self.empty.place(in_=self.sheet, relx=0.5, rely=0.55, anchor="center")

    def sort_by(self, col_idx):
        rows = self.by_group.get(self.group)
        if not rows:
            return
        last, desc = self.sort_state
        desc = not desc if last == col_idx else False
        # empty cells always go to the bottom, whatever the direction
        filled = [r for r in rows if view_cells(r)[col_idx]]
        empty = [r for r in rows if not view_cells(r)[col_idx]]
        filled.sort(key=lambda r: view_cells(r)[col_idx], reverse=desc)
        self.by_group[self.group] = filled + empty
        self.sort_state = (col_idx, desc)
        self.render_table()

    def reset_results(self):
        self.records, self.missing, self.shown, self.by_group = [], [], [], {}
        self.group = DIRECT
        self.sort_state = (None, False)
        for key in self.tiles:
            self.set_tile(key, "–")
        self.update_view_buttons()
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

    def copy_shown(self):
        clean = lambda v: v.replace("\t", " ").replace("\r", " ").replace("\n", " ")
        lines = ["\t".join(view_headers(self.group))] + ["\t".join(clean(c) for c in view_cells(r)) for r in self.shown]
        self.to_clipboard("\n".join(lines), f"{len(self.shown)} dòng {self.group}")

    def copy_missing(self):
        self.to_clipboard("\n".join(self.missing), f"{len(self.missing)} mã không thấy")

    def export_excel(self):
        """All 区分 in one file, one sheet each, every sheet with its own columns."""
        path = filedialog.asksaveasfilename(
            title="Lưu kết quả", defaultextension=".xlsx", filetypes=[("Excel Files", "*.xlsx")],
            initialfile=f"order_to_supplier_{datetime.now():%Y%m%d_%H%M}.xlsx")
        if not path:
            return
        try:
            import pandas as pd
            from openpyxl.styles import Font, PatternFill
            with pd.ExcelWriter(path, engine="openpyxl") as writer:
                for group in list(VIEWS) + [MISSING]:
                    records = self.by_group.get(group)
                    if not records:
                        continue
                    data = [[cell_text(v) if isinstance(v, (bytes, bytearray)) else v for v in view_values(r)]
                            for r in records]
                    pd.DataFrame(data, columns=view_headers(group)).to_excel(writer, sheet_name=group, index=False)
                    sheet = writer.sheets[group]
                    for col in sheet.columns:
                        sheet.column_dimensions[col[0].column_letter].width = 16
                        for cell in col[1:]:
                            if isinstance(cell.value, date):  # datetime is a date too
                                v = cell.value
                                has_time = isinstance(v, datetime) and (v.hour or v.minute or v.second)
                                cell.number_format = "yyyy/mm/dd hh:mm" if has_time else "yyyy/mm/dd"
                    sheet.freeze_panes = "A2"
                    key = key_column(group)
                    if key is not None:
                        letter = sheet.cell(row=1, column=key + 1).column_letter
                        for cell in sheet[letter]:
                            cell.fill = PatternFill("solid", fgColor="FFF1C2")
                        sheet[f"{letter}1"].fill = PatternFill("solid", fgColor="F59E0B")
                        sheet[f"{letter}1"].font = Font(bold=True, color="FFFFFF")
            self.set_status(f"Đã lưu: {path}", True)
        except Exception as exc:
            messagebox.showerror("Lỗi", f"Không lưu được file:\n{exc}")
