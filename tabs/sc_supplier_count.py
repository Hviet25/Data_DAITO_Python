"""SC - 仕入先別 (count the suppliers of a list of 発注番号).

Part 1 - paste 発注番号 -> one read-only query per table -> which 仕入先 (suppliercd) each order belongs to,
counted per 仕入先 and split by delivery type:
  直送 = found in edi.t_order_direct
  南港 = found in edi.t_order (only the codes NOT already found in t_order_direct, like Order to Supplier)
Each 仕入先 gets a 処理 by its number of orders (thresholds below, not shown); suppliercd 251 is always 除外.
仕入先名 = master_plus.mst_supplier.supplier_nm. On Monday and Tuesday every 仕入先 whose name starts with
アサヒペン is shown in red. Rows keep the pasted order (a 仕入先 sits where its first 発注番号 was pasted).

Part 2 (frame) - the "Mở HRNB" cell of a 仕入先 (column HORUNBA, only for 詳細取得 / コードリスト送信;
ファイル送信 and 251 are handled by hand) opens https://hrnb.diyfactory.jp/deje-supplier/create in the
DEFAULT browser, with only suppliercd + 倉庫 in the URL #fragment (never sent to the server).
The extension also writes the fixed mail text (kept in the extension, unchanged) into the editor.
The DAITO Tools extension (extensions/daito_tools/deje/content.js) fills the form ONLY when the form is
on the page, i.e. the user is already logged in. Not logged in -> the site shows its login page and nothing
happens. Nothing is submitted: the user checks the form and saves it by hand.
The app never logs in, never reads cookies and never touches the site itself.

DB connection, settings dialog and security: shared with tabs/sc_order_search.py (same saved config,
DPAPI-encrypted password, READ ONLY session, codes sent as query parameters).
"""
import re
import threading
import time
import unicodedata
import webbrowser
from datetime import datetime
from urllib.parse import urlencode

import customtkinter as ctk
from tksheet import Sheet

from tabs.sc_order_search import (GREEN, MUTED, RED, TABLE_COLORS, DbSettingsDialog, cell_text, code_key,
                                  connect, connection_settings, friendly_error, load_config, parse_codes,
                                  pymysql, select_in)

# DISTINCT order_code + suppliercd -> an order with several product rows is counted once per 仕入先.
DIRECT_SQL = "SELECT DISTINCT order_code, suppliercd FROM edi.t_order_direct WHERE order_code IN ({})"
NANKO_SQL = "SELECT DISTINCT order_code, suppliercd FROM edi.t_order WHERE order_code IN ({})"
COLUMNS = ["order_code", "suppliercd"]
NAME_SQL = "SELECT DISTINCT supplier_cd, supplier_nm FROM master_plus.mst_supplier WHERE supplier_cd IN ({})"
NAME_COLUMNS = ["supplier_cd", "supplier_nm"]

# Monday + Tuesday (datetime.weekday() 0 and 1): 仕入先 whose name starts with this -> whole row red
RED_PREFIX = "アサヒペン"
RED_WEEKDAYS = (0, 1)
RED_ROW = {"bg": "#7F1D1D", "fg": "#FFFFFF"}

DIRECT = "直送"
NANKO = "南港"
MISSING = "該当なし"

EXCLUDED_SUPPLIER = "251"  # skipped in every case
FILE_FROM = 10             # 1 order -> 詳細取得, 2..FILE_FROM-1 -> コードリスト送信, FILE_FROM or more -> ファイル送信
DETAIL, CODE_LIST, SEND_FILE, SKIP = "詳細取得", "コードリスト送信", "ファイル送信", "除外 (251)"

SUPPLIERS = "仕入先別"
ORDERS = "発注番号別"
VIEWS = {
    SUPPLIERS: [("delivery", "区分"), ("supplier", "仕入先CD"), ("name", "仕入先名"), ("count", "件数"),
                ("hrnb", "HORUNBA"), ("codes", "発注番号")],
    ORDERS: [("order_code", "発注番号"), ("delivery", "区分"), ("supplier", "仕入先CD"), ("name", "仕入先名")],
    MISSING: [("order_code", "発注番号"), ("state", "状態")],
}
COLUMN_WIDTHS = {"区分": 56, "仕入先CD": 80, "仕入先名": 200, "件数": 56, "HORUNBA": 96, "発注番号": 110, "状態": 92}

# Part 2 - the web form. Only these values travel in the URL; the fixed choices + mail text are in the extension.
DEJE_URL = "https://hrnb.diyfactory.jp/deje-supplier/create"
DEJE_STOCK = {DIRECT: "direct", NANKO: "nanko"}
HRNB_ACTIONS = (DETAIL, CODE_LIST)  # ファイル送信 (FILE_FROM+ codes) and 251: no button, done by hand
HRNB_BUTTON = "Mở HRNB ↗"
SUPPLIER_PATTERN = re.compile(r"^[A-Za-z0-9_-]{1,20}$")  # same check in the extension


# ---------------------------------------------------------------- data
def supplier_text(value):
    return cell_text(value).strip()


def action_for(supplier, count):
    if supplier == EXCLUDED_SUPPLIER:
        return SKIP
    if count == 1:
        return DETAIL
    return CODE_LIST if count < FILE_FROM else SEND_FILE


def fetch_suppliers(cfg, codes):
    """Codes as pasted -> (rows {order_code, suppliercd, delivery}, {suppliercd: 仕入先名}, name note)."""
    with connect(connection_settings(cfg)) as conn, conn.cursor() as cur:
        direct = select_in(cur, DIRECT_SQL, COLUMNS, codes)
        in_direct = {code_key(r["order_code"]) for r in direct}
        nanko = select_in(cur, NANKO_SQL, COLUMNS, [c for c in codes if code_key(c) not in in_direct])
        suppliers = list(dict.fromkeys(supplier_text(r["suppliercd"]) for r in direct + nanko))
        names, note = fetch_names(cur, suppliers)
    for r in direct:
        r["delivery"] = DIRECT
    for r in nanko:
        r["delivery"] = NANKO
    return direct + nanko, names, note


def fetch_names(cur, suppliers):
    """仕入先CD -> 仕入先名 from master_plus.mst_supplier. Never fails the search: on an error the names stay empty."""
    if not suppliers:
        return {}, ""
    try:
        rows = select_in(cur, NAME_SQL, NAME_COLUMNS, suppliers)
    except Exception as exc:
        return {}, f"仕入先名 lỗi: {friendly_error(exc)}"
    found = {}
    for r in rows:
        found.setdefault(supplier_text(r["supplier_cd"]), []).append(cell_text(r["supplier_nm"]).strip())
    names = {cd: " / ".join(dict.fromkeys(n for n in values if n)) for cd, values in found.items()}
    return names, ""


def is_red(name, today=None):
    """Monday/Tuesday + name starting with アサヒペン (half-width ｱｻﾋﾍﾟﾝ too, via NFKC)."""
    today = today or datetime.now()
    return today.weekday() in RED_WEEKDAYS and unicodedata.normalize("NFKC", name or "").strip().startswith(RED_PREFIX)


def build_result(inputs, rows, names=None):
    """-> (supplier records, order records, missing records), all in pasted order."""
    names = names or {}
    by_code = {}
    for r in rows:
        by_code.setdefault(code_key(r["order_code"]), []).append(r)

    groups = {}  # (区分, 仕入先) -> its codes, in pasted order
    orders, missing = [], []
    for code in inputs:
        hits = by_code.get(code_key(code))
        if not hits:
            missing.append({"order_code": code, "state": MISSING})
            continue
        for r in hits:
            key = (r["delivery"], supplier_text(r["suppliercd"]))
            codes = groups.setdefault(key, [])
            if code not in codes:
                codes.append(code)
            orders.append({"order_code": code, "delivery": key[0], "supplier": key[1], "name": names.get(key[1], "")})

    # groups keeps insertion order = the order of each 仕入先's first pasted 発注番号
    suppliers = [{"delivery": d, "supplier": s, "name": names.get(s, ""), "count": len(c), "codes": c,
                  "action": action_for(s, len(c))} for (d, s), c in groups.items()]
    for r in suppliers:
        r["hrnb"] = HRNB_BUTTON if r["action"] in HRNB_ACTIONS else ""
    return suppliers, orders, missing


def view_cells(view, rec):
    cells = []
    for col, _ in VIEWS[view]:
        value = rec.get(col)
        if col == "codes":
            value = ", ".join(value)
        cells.append(cell_text(value))
    return cells


def deje_url(supplier, delivery):
    """Create-page URL with the variable data in the #fragment only (never sent to the server)."""
    if not SUPPLIER_PATTERN.match(supplier) or delivery not in DEJE_STOCK:
        raise ValueError(f"仕入先CD không hợp lệ: {supplier!r}")
    return DEJE_URL + "#" + urlencode({"daito_deje": "1", "supplier": supplier, "stock": DEJE_STOCK[delivery]})


# ---------------------------------------------------------------- tab
class ScSupplierCountTab(ctk.CTkFrame):
    def __init__(self, master, **kwargs):
        super().__init__(master, fg_color="transparent", **kwargs)
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(1, weight=1)

        self.colors = TABLE_COLORS["Light"]
        self.mode = "Light"
        self.data = {SUPPLIERS: [], ORDERS: [], MISSING: []}
        self.view = SUPPLIERS
        self.view_labels = {}
        self.searched = False
        self.dialog = None
        self.codes_popup = None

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
        ctk.CTkLabel(head, text="仕入先別", font=ctk.CTkFont(size=20, weight="bold")).grid(row=0, column=0, sticky="w")
        ctk.CTkLabel(head, text=f"edi  •  đếm 仕入先 theo 発注番号  •  直送 / 南港  •  bỏ qua {EXCLUDED_SUPPLIER}",
                     font=("Segoe UI", 11), text_color=MUTED).grid(row=1, column=0, sticky="w")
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

        self.codes_box = ctk.CTkTextbox(panel, width=156, corner_radius=8, border_width=1, wrap="none", font=("Consolas", 12))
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
        panel = self.result_panel = ctk.CTkFrame(self, corner_radius=12)
        panel.grid(row=1, column=1, padx=(6, 20), pady=(0, 10), sticky="nsew")
        panel.grid_columnconfigure(0, weight=1)
        panel.grid_rowconfigure(2, weight=1)

        tiles = ctk.CTkFrame(panel, fg_color="transparent")
        tiles.grid(row=0, column=0, padx=14, pady=(14, 8), sticky="ew")
        self.tiles = {}
        for i, (key, caption) in enumerate([("input", "Mã đã nhập"), (DIRECT, f"仕入先 {DIRECT}"),
                                            (NANKO, f"仕入先 {NANKO}"), ("missing", "Không thấy")]):
            tiles.grid_columnconfigure(i, weight=1, uniform="tile")
            tile = ctk.CTkFrame(tiles, corner_radius=10, fg_color=("#F3F5F8", "#24272B"))
            tile.grid(row=0, column=i, padx=(0 if i == 0 else 4, 0 if i == 3 else 4), sticky="ew")
            ctk.CTkLabel(tile, text=caption, font=("Segoe UI", 11), text_color=MUTED).pack(anchor="w", padx=12, pady=(8, 0))
            value = ctk.CTkLabel(tile, text="–", font=ctk.CTkFont(size=20, weight="bold"))
            value.pack(anchor="w", padx=12)
            sub = ctk.CTkLabel(tile, text=" ", font=("Segoe UI", 10), text_color=MUTED)
            sub.pack(anchor="w", padx=12, pady=(0, 6))
            self.tiles[key] = (value, sub)

        bar = ctk.CTkFrame(panel, fg_color="transparent")
        bar.grid(row=1, column=0, padx=14, pady=(0, 8), sticky="ew")
        bar.grid_columnconfigure(1, weight=1)
        self.views = ctk.CTkSegmentedButton(bar, values=[SUPPLIERS], height=30, font=("Meiryo UI", 12),
                                            command=self.on_view_change)
        self.views.grid(row=0, column=0, sticky="w")
        self.btn_copy = ctk.CTkButton(bar, text="Copy", width=70, height=30, command=self.copy_shown)
        self.btn_copy.grid(row=0, column=4, padx=(4, 0))

        self.sheet = Sheet(panel, headers=[h for _, h in VIEWS[self.view]], data=[], show_row_index=False,
                           show_top_left=False, font=("Segoe UI", 10, "normal"), header_font=("Meiryo UI", 10, "bold"),
                           default_row_height=28, default_header_height=32)
        self.sheet.enable_bindings("single_select", "drag_select", "ctrl_select", "row_select", "column_width_resize",
                                   "double_click_column_resize", "arrowkeys", "copy", "select_all")  # read-only
        self.sheet.grid(row=2, column=0, padx=14, pady=(0, 6), sticky="nsew")
        self.sheet.MT.bind("<Configure>", lambda e: self.after_idle(self.fit_columns), add="+")
        self.sheet.MT.bind("<ButtonRelease-1>", self._table_click, add="+")
        self.sheet.MT.bind("<Motion>", self._table_motion, add="+")
        self.sheet.MT.bind("<Double-Button-1>", self._open_codes_popup, add="+")
        for seq in ("<ButtonPress-1>", "<MouseWheel>"):
            self.sheet.MT.bind(seq, lambda e: self.close_codes_popup(), add="+")

        ctk.CTkLabel(panel, text=f"Bấm {HRNB_BUTTON} để mở form HRNB (chỉ điền khi đã đăng nhập, không tự lưu); "
                                 f"từ {FILE_FROM} mã hoặc {EXCLUDED_SUPPLIER}: tự xử lý.  "
                                 "Double-click ô 発注番号 để quét chọn / copy tự do.",
                     font=("Segoe UI", 10), text_color=MUTED).grid(row=3, column=0, padx=14, pady=(0, 10), sticky="w")

        self.empty = ctk.CTkLabel(panel, text="", font=("Segoe UI", 12), text_color=MUTED)

    def apply_table_theme(self, mode):
        self.mode = "Dark" if mode == "Dark" else "Light"
        self.colors = c = TABLE_COLORS[self.mode]
        self.sheet.change_theme("dark" if self.mode == "Dark" else "light blue", redraw=False)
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
        """アサヒペン rows red on Mon/Tue; HORUNBA cells look like buttons; the 状態 column of 該当なし is red."""
        self.sheet.dehighlight_all(redraw=False)
        cols = [col for col, _ in VIEWS[self.view]]
        dark = self.mode == "Dark"
        if "name" in cols:
            today = datetime.now()
            red = [row for row, rec in enumerate(self.data[self.view]) if is_red(rec.get("name"), today)]
            if red:
                self.sheet.highlight_rows(red, **RED_ROW, redraw=False)
        if "hrnb" in cols:  # the HORUNBA cells look like buttons
            idx = cols.index("hrnb")
            self.sheet.align_columns(idx, align="center", redraw=False)
            bg, fg = ("#1D4ED8", "#FFFFFF") if not dark else ("#1E3A8A", "#DBEAFE")
            for row, rec in enumerate(self.data[self.view]):
                if rec.get("hrnb"):
                    self.sheet.highlight_cells(row=row, column=idx, bg=bg, fg=fg, redraw=False)
        if self.view == MISSING:
            self.sheet.highlight_columns(cols.index("state"), bg=self.colors["miss_bg"], fg=self.colors["miss_fg"],
                                         highlight_header=False, redraw=False)
        self.sheet.redraw()

    def fit_columns(self):
        headers = [h for _, h in VIEWS[self.view]]
        base = [COLUMN_WIDTHS.get(h, 80) for h in headers]
        free = max(0, self.sheet.MT.winfo_width() - sum(base) - 4)
        if self.view == SUPPLIERS:
            base[-1] += free  # the code list (last column) takes the rest
        elif self.view == ORDERS:
            base[-1] += free  # 仕入先名 (last column) takes the rest
        else:
            base = [w + free // len(base) for w in base]
        self.sheet.set_column_widths(base)
        self.sheet.redraw()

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
        self.refresh_conn_label()
        self.btn_search.configure(state="disabled", text="Đang tìm...")
        self.set_status(f"Đang truy vấn {len(inputs)} mã...")
        started = time.perf_counter()

        def work():
            try:
                rows, names, note = fetch_suppliers(cfg, inputs)
                seconds = time.perf_counter() - started
                self.after(0, lambda: self.show_result(inputs, rows, seconds, names, note))
            except Exception as exc:
                msg = friendly_error(exc)
                self.after(0, lambda: self.set_status(f"Lỗi: {msg}", False))
            finally:
                self.after(0, lambda: self.btn_search.configure(state="normal", text="Tìm kiếm"))

        threading.Thread(target=work, daemon=True).start()

    def show_result(self, inputs, rows, seconds, names=None, note=""):
        suppliers, orders, missing = build_result(inputs, rows, names)
        self.data = {SUPPLIERS: suppliers, ORDERS: orders, MISSING: missing}
        self.searched = True
        self.view = SUPPLIERS
        self.update_view_buttons()
        self.render_table()

        self.set_tile("input", str(len(inputs)), f"{seconds:.2f}s  •  {datetime.now():%H:%M:%S}")
        for delivery in (DIRECT, NANKO):
            mine = [s for s in suppliers if s["delivery"] == delivery]
            codes = sum(s["count"] for s in mine)
            skipped = sum(1 for s in mine if s["action"] == SKIP)
            sub = f"{codes} mã" + (f"  •  {skipped} bỏ qua" if skipped else "")
            self.set_tile(delivery, str(len(mine) - skipped), sub, GREEN if mine else ("gray10", "gray95"))
        self.set_tile("missing", str(len(missing)), color=RED if missing else ("gray10", "gray95"))
        done = "Xong." if not missing else f"Xong - {len(missing)} mã không có trong DB."
        name_ok = bool(names) or not suppliers
        self.set_status(f"{done}\n{note}" if note else done, not missing and name_ok)

    def update_view_buttons(self):
        self.view_labels = {}
        for v in VIEWS:
            label = f"  {v}  {len(self.data[v])}  " if self.searched else f"  {v}  "
            self.view_labels[label] = v
        self.views.configure(values=list(self.view_labels))
        self.views.set(next(label for label, v in self.view_labels.items() if v == self.view))

    def on_view_change(self, label):
        self.view = self.view_labels.get(label, self.view)
        self.render_table()

    def render_table(self):
        self.close_codes_popup()
        shown = self.data[self.view]
        self.sheet.deselect("all", redraw=False)
        self.sheet.headers([h for _, h in VIEWS[self.view]], reset_col_positions=True, redraw=False)
        self.sheet.set_sheet_data([view_cells(self.view, r) for r in shown], reset_col_positions=True, redraw=False)
        self.sheet.see(0, 0, redraw=False)
        self.fit_columns()
        self.apply_highlights()

        if not self.searched:
            self.show_empty("Dán 発注番号 bên trái rồi bấm Tìm kiếm")
        elif not shown:
            self.show_empty(f"Không có dòng {self.view} nào")
        else:
            self.empty.place_forget()
        self.btn_copy.configure(state="normal" if shown else "disabled")

    def show_empty(self, text):
        self.empty.configure(text=text)
        self.empty.place(in_=self.sheet, relx=0.5, rely=0.55, anchor="center")

    def reset_results(self):
        self.data = {SUPPLIERS: [], ORDERS: [], MISSING: []}
        self.searched = False
        self.view = SUPPLIERS
        for key in self.tiles:
            self.set_tile(key, "–")
        self.update_view_buttons()
        self.render_table()

    def clear(self):
        self.codes_box.delete("1.0", "end")
        self.update_code_count()
        self.reset_results()
        self.set_status("")

    # ---------- HORUNBA buttons
    def _hrnb_record(self, event):
        """The 仕入先 record whose HORUNBA button is under the mouse, or None."""
        cols = [col for col, _ in VIEWS[self.view]]
        if "hrnb" not in cols:
            return None
        row = self.sheet.identify_row(event, allow_end=False)
        col = self.sheet.identify_column(event, allow_end=False)
        shown = self.data[self.view]
        if row is None or col != cols.index("hrnb") or row >= len(shown) or not shown[row].get("hrnb"):
            return None
        return shown[row]

    def _table_motion(self, event):
        self.sheet.MT.configure(cursor="hand2" if self._hrnb_record(event) else "")

    def _table_click(self, event):
        rec = self._hrnb_record(event)
        if rec:
            self.open_hrnb(rec)

    def open_hrnb(self, rec):
        try:
            url = deje_url(rec["supplier"], rec["delivery"])
        except ValueError as exc:
            self.set_status(str(exc), False)
            return
        webbrowser.open(url, new=2)
        self.set_status(f"Đã mở HRNB cho 仕入先 {rec['supplier']} ({rec['count']} mã). "
                        "Form chỉ được điền nếu đã đăng nhập - kiểm tra rồi tự bấm lưu.", True)

    # ---------- 発注番号 popup: the codes of one cell, one per line, free to select and copy
    def _open_codes_popup(self, event):
        cols = [col for col, _ in VIEWS[self.view]]
        if "codes" not in cols:
            return
        row = self.sheet.identify_row(event, allow_end=False)
        col = self.sheet.identify_column(event, allow_end=False)
        shown = self.data[self.view]
        if row is None or col != cols.index("codes") or row >= len(shown):
            return
        self.show_codes_popup(row, col, shown[row]["codes"])

    def show_codes_popup(self, row, col, codes):
        self.close_codes_popup()
        mt = self.sheet.MT
        x = int(mt.col_positions[col] - mt.canvasx(0))
        y = int(mt.row_positions[row] - mt.canvasy(0))
        width = max(int(mt.col_positions[col + 1] - mt.col_positions[col]), 180)
        height = min(len(codes), 14) * 20 + 16
        y = max(0, min(y, mt.winfo_height() - height))  # keep it inside the table
        box = ctk.CTkTextbox(self.result_panel, width=width, height=height, corner_radius=6, border_width=1,
                             border_color=("#3B82F6", "#3B82F6"), wrap="none", font=("Consolas", 12))
        box.insert("1.0", "\n".join(codes))
        box.tag_add("sel", "1.0", "end-1c")  # all selected: Ctrl+C right away, or drag to pick some
        text = box._textbox
        text.bind("<Key>", self._popup_key)
        for seq in ("<<Paste>>", "<<Cut>>", "<<Clear>>"):
            text.bind(seq, lambda e: "break")
        text.bind("<Escape>", lambda e: self.close_codes_popup())
        text.bind("<FocusOut>", lambda e: self.after(50, self._close_if_unfocused))
        box.place(in_=mt, x=x, y=y)
        box.lift()
        text.focus_set()
        self.codes_popup = box

    def _popup_key(self, event):
        """Read only: moving, selecting and copying work, typing does not."""
        ctrl = event.state & 0x4
        key = event.keysym.lower()
        if ctrl and key == "a":
            event.widget.tag_add("sel", "1.0", "end-1c")
            return "break"
        if ctrl and key in ("c", "insert"):
            return None
        if key in ("left", "right", "up", "down", "home", "end", "prior", "next", "escape") or \
                key.startswith(("shift", "control")):
            return None
        return "break"

    def _close_if_unfocused(self):
        box = self.codes_popup
        if box is not None and self.focus_get() is not box._textbox:
            self.close_codes_popup()

    def close_codes_popup(self):
        if self.codes_popup is not None:
            self.codes_popup.destroy()
            self.codes_popup = None

    # ---------- output
    def copy_shown(self):
        clean = lambda v: v.replace("\t", " ").replace("\r", " ").replace("\n", " ")
        rows = self.data[self.view]
        lines = ["\t".join(h for _, h in VIEWS[self.view])] + ["\t".join(clean(c) for c in view_cells(self.view, r)) for r in rows]
        self.clipboard_clear()
        self.clipboard_append("\n".join(lines))
        self.set_status(f"Đã copy {len(rows)} dòng {self.view} - dán thẳng vào Excel được.", True)
