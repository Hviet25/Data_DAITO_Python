import csv
import json
import os
import re
import unicodedata
from collections import Counter, defaultdict
from copy import copy
from datetime import datetime
from pathlib import Path
from tkinter import messagebox

import customtkinter as ctk
import openpyxl
import pandas as pd
from openpyxl.formatting.formatting import ConditionalFormattingList
from openpyxl.styles.colors import COLOR_INDEX
from openpyxl.utils import get_column_letter

from layout.widgets import (BLUE_TEXT, ERROR_TEXT, MUTED, OK_TEXT, WARN_TEXT, FilePicker, LogBox, PageSwitch, PrimaryButton,
                            Segmented, TileRow, WrapLabel, caption, ghost_button, page_header, run_async, section,
                            side_panel)
from tabs.idaten_tool import STOCK_TILES, IdatenTab, find_resource, is_keppin, normalize_code

# ----------------------------------------------------------------------
# Cấu hình
# ----------------------------------------------------------------------
# Mã nhà cung cấp có sẵn: chỉ dùng để đặt tên file kết quả. Mã thêm bằng nút + lưu ở SUPPLIERS_FILE.
SUPPLIERS = ["428", "240", "498"]
OWN_TAB_SUPPLIERS = {"662": "662 - Daiwabo", "646": "646 - Kudaku", "62": "62 - 山善"}      # NCC có logic riêng → không xử lý ở tab Chung
SUPPLIERS_FILE = Path(os.environ.get("APPDATA") or Path.home()) / "DATA_DAITO" / "keppin_suppliers.json"
SUPPLIER_RE = re.compile(r"^[0-9A-Za-z_-]{1,20}$")

STATUSES = ["販売", "欠品", "廃番"]
STATUS_COLORS = {"販売": "#2b8a3e", "欠品": "#B45309", "廃番": "#B42318"}
STATUS_COLUMN = "ステータス"
DATE_COLUMN = "期日指定"
EDI_CODE_COLUMNS = ["JANコード", "商品コード"]      # cột của EDI dùng để đối chiếu mã với file JP
STOCK_COLUMNS = ["在庫数", "数量"]                 # tên cột tồn kho đã gặp trong file JP

NO_VALUE = "—"
NO_STOCK = "(không có)"
COND_ZERO, COND_POSITIVE, COND_ALL = "= 0", "> 0", "Lấy tất cả mã"


def load_added_suppliers():
    try:
        saved = json.loads(SUPPLIERS_FILE.read_text(encoding="utf-8"))
        return [s for s in saved if isinstance(s, str) and SUPPLIER_RE.match(s)
                and s not in SUPPLIERS and s not in OWN_TAB_SUPPLIERS]
    except (OSError, ValueError, TypeError):
        return []


def save_added_suppliers(codes):
    SUPPLIERS_FILE.parent.mkdir(parents=True, exist_ok=True)
    SUPPLIERS_FILE.write_text(json.dumps(codes), encoding="utf-8")


# ----------------------------------------------------------------------
# Đọc / ghi file, chọn dòng (không phụ thuộc giao diện, dùng chung cho mọi tab)
# ----------------------------------------------------------------------
def normalize_jan(value):
    return re.sub(r"\s+", "", "" if value is None else str(value))


def normalize_header(value):
    return re.sub(r"\s+", "", "" if value is None else str(value).replace("\ufeff", ""))


def parse_stock(value):
    """Số tồn kho; ô trống hoặc không phải số → None."""
    try:
        return float(normalize_jan(value).replace(",", ""))
    except ValueError:
        return None


def read_source_file(path):
    """Đọc CSV (cp932) / Excel → {"path", "headers", "rows", "dialect", "encoding"}."""
    ext = Path(path).suffix.lower()
    dialect = encoding = None
    if ext == ".csv":
        encoding = "cp932"
        with open(path, "r", encoding=encoding, newline="") as f:
            sample = f.read(4096)
            f.seek(0)
            try:
                dialect = csv.Sniffer().sniff(sample, delimiters=",\t;")
            except csv.Error:
                dialect = csv.excel
            table = list(csv.reader(f, dialect))
        if not table:
            raise ValueError(f"File CSV rỗng: {path}")
        headers, body = table[0], table[1:]
    elif ext in (".xlsx", ".xls"):
        df = pd.read_excel(path, dtype=str, keep_default_na=False)
        headers, body = list(df.columns), df.values.tolist()
    else:
        raise ValueError(f"Chỉ hỗ trợ file CSV, XLSX hoặc XLS: {path}")
    headers = [normalize_header(h) for h in headers]
    rows = [{h: str(r[i]).strip() if i < len(r) else "" for i, h in enumerate(headers)} for r in body]
    return {"path": path, "headers": headers, "rows": rows, "dialect": dialect, "encoding": encoding}


def require_columns(data, label, columns):
    missing = [c for c in columns if c not in data["headers"]]
    if missing:
        raise ValueError(f"File {label} không có cột: {', '.join(missing)}")


def read_edi_file(path):
    edi = read_source_file(path)
    require_columns(edi, "EDI", [STATUS_COLUMN, DATE_COLUMN])
    if not any(c in edi["headers"] for c in EDI_CODE_COLUMNS):
        raise ValueError(f"File EDI không có cột mã ({' / '.join(EDI_CODE_COLUMNS)}).")
    return edi


def detect_code_columns(jp, edi):
    """
    Cặp cột (JP, EDI) trùng nhau nhiều mã nhất. So bằng dữ liệu chứ không bằng tên cột vì mỗi NCC đặt tên
    một kiểu (JANコード / 自社コード / 大都様コード / 定番コード...), và 商品コード của JP có thể là mã nội bộ của NCC.
    Trả về (cột JP, cột EDI); không trùng mã nào → (None, None).
    """
    best, best_hits = (None, None), 0
    for edi_col in (c for c in EDI_CODE_COLUMNS if c in edi["headers"]):
        edi_codes = {normalize_jan(r[edi_col]) for r in edi["rows"]} - {""}
        for jp_col in filter(None, jp["headers"]):
            hits = len(edi_codes & {normalize_jan(r[jp_col]) for r in jp["rows"]})
            if hits > best_hits:
                best, best_hits = (jp_col, edi_col), hits
    return best


def detect_stock_column(jp):
    return (next((c for c in STOCK_COLUMNS if c in jp["headers"]), None)
            or next((h for h in jp["headers"] if "在庫" in h), None))


def select_jp_codes(jp, code_col, stock_col, condition):
    """Tập mã của file JP thoả điều kiện tồn kho."""
    codes = set()
    for row in jp["rows"]:
        if condition != COND_ALL:
            stock = parse_stock(row[stock_col])
            if stock is None or not (stock == 0 if condition == COND_ZERO else stock > 0):
                continue
        codes.add(normalize_jan(row[code_col]))
    return codes - {""}


def select_edi_rows(edi, code_col, codes, source):
    """Các dòng EDI có mã trong danh sách và ĐANG ở trạng thái nguồn."""
    return [r for r in edi["rows"] if r[STATUS_COLUMN] == source and normalize_jan(r[code_col]) in codes]


def write_edi(edi, changes, supplier, name):
    """Ghi [(dòng EDI, trạng thái mới)] với 期日指定 = hôm nay ra <NCC>_<tên>_<ngày>.csv cạnh file EDI."""
    now = datetime.now()
    path = str(Path(edi["path"]).parent / f"{supplier}_{name}_{now:%d%m%Y}.csv")
    with open(path, "w", encoding=edi["encoding"] or "utf-8-sig", newline="") as f:
        writer = csv.writer(f, dialect=edi["dialect"] or csv.excel, lineterminator="\r\n")
        writer.writerow(edi["headers"])
        for row, target in changes:
            new = {**row, STATUS_COLUMN: target, DATE_COLUMN: f"{now:%Y-%m-%d}"}
            writer.writerow([new[h] for h in edi["headers"]])
    return path


def export_edi(edi, rows, supplier, target, name=None):
    """Chuyển mọi dòng trong rows sang cùng 1 trạng thái."""
    return write_edi(edi, [(row, target) for row in rows], supplier, name or target)


# ----------------------------------------------------------------------
# Giao diện
# ----------------------------------------------------------------------
class StatusFlow(ctk.CTkFrame):
    """
    [trạng thái đang có trong EDI]  →  [trạng thái đích]
    Bên trái lấy từ cột ステータス của file (không sửa được); file có nhiều trạng thái thì chọn nhóm dòng cần chuyển.
    targets: {nguồn: [các đích cho phép]}.
    """

    def __init__(self, master, targets, on_change):
        super().__init__(master, fg_color="transparent")
        self.targets, self.on_change = targets, on_change
        self.sources = []                     # các trạng thái có trong file
        self.source = self.target = None
        font = ("Meiryo UI", 14, "bold")
        caption(self, "Trạng thái EDI").grid(row=0, column=0, sticky="w")
        self.seg_source = Segmented(self, height=38, font=font, command=self.pick_source)
        self.seg_source.grid(row=1, column=0, sticky="w")
        ctk.CTkLabel(self, text="→", font=ctk.CTkFont(size=22, weight="bold"), text_color=MUTED).grid(row=1, column=1, padx=12)
        caption(self, "Chuyển thành").grid(row=0, column=2, sticky="w")
        self.seg_target = Segmented(self, height=38, font=font, command=self.pick_target)
        self.seg_target.grid(row=1, column=2, sticky="w")
        self.lbl_counts = caption(self, "")
        self.lbl_counts.grid(row=2, column=0, columnspan=3, pady=(4, 0), sticky="w")
        self.load(None)

    def load(self, edi):
        """Đọc lại trạng thái từ dữ liệu EDI (None: chưa có file)."""
        counts = Counter(r[STATUS_COLUMN] for r in edi["rows"]) if edi else Counter()
        self.sources = [s for s in STATUSES if s in counts] + [s for s in counts if s and s not in STATUSES]
        self.seg_source.set_values(self.sources or [NO_VALUE])
        self.seg_source.configure(state="normal" if self.sources else "disabled")
        self.lbl_counts.configure(text=" · ".join(f"{s or '(trống)'} {n:,} dòng" for s, n in counts.most_common())
                                  or "Chọn File EDI để đọc trạng thái")
        # Mặc định: nhóm đầu tiên có thể chuyển
        self.show_targets(next((s for s in self.sources if self.targets.get(s)), next(iter(self.sources), None)))

    def show_targets(self, source):
        self.source = source
        options = self.targets.get(source, [])
        self.seg_source.configure(selected_color=STATUS_COLORS.get(source, "gray40"),
                                  selected_hover_color=STATUS_COLORS.get(source, "gray40"))
        self.seg_source.set(source or "")
        self.seg_target.set_values(options or [NO_VALUE])
        self.seg_target.configure(state="normal" if options else "disabled")
        self.show_target(options[0] if options else None)

    def show_target(self, target):
        self.target = target
        color = STATUS_COLORS.get(target, "gray40")
        self.seg_target.configure(selected_color=color, selected_hover_color=color)
        self.seg_target.set(target or "")

    def pick_source(self, source):
        self.show_targets(source)
        self.on_change()

    def pick_target(self, target):
        self.show_target(target)
        self.on_change()


def check_pickers(*pickers):
    """Các file đã sẵn sàng và chưa bị sửa từ lúc xem trước? Không thì báo và trả về False."""
    for picker in pickers:
        if not picker.path:
            messagebox.showerror("Lỗi", f"Vui lòng chọn {picker.label}!")
            return False
    changed = [picker.refresh() for picker in pickers]
    if any(changed):
        if all(picker.data for picker in pickers):
            messagebox.showinfo("File đã thay đổi", "File vừa được đọc lại. Hãy xem lại số liệu rồi bấm chạy lần nữa.")
        return False
    return True


class KeppinHanbaiTab(ctk.CTkFrame):
    def __init__(self, master, **kwargs):
        super().__init__(master, fg_color="transparent", **kwargs)
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)
        head = page_header(self, "欠品・販売", "Chuyển trạng thái EDI theo file tồn kho của nhà cung cấp")
        head.grid(row=0, column=0, padx=20, pady=(16, 10), sticky="ew")
        self.switch = PageSwitch(head)
        self.switch.grid(row=0, column=1, rowspan=2, sticky="e")
        self.general_tab, self.daiwabo_tab, self.kudaku_tab = GeneralTab(self), DaiwaboTab(self), KudakuTab(self)
        self.yamazen_tab = YamazenTab(self)
        for name, tab in (("Chung", self.general_tab), (OWN_TAB_SUPPLIERS["662"], self.daiwabo_tab),
                          (OWN_TAB_SUPPLIERS["646"], self.kudaku_tab), (OWN_TAB_SUPPLIERS["62"], self.yamazen_tab)):
            tab.grid(row=1, column=0, padx=20, pady=(0, 16), sticky="nsew")
            self.switch.add(name, tab)
        self.switch.show("Chung")


class GeneralTab(ctk.CTkFrame):
    """
    Dùng cho mọi NCC. Trạng thái nguồn đọc từ cột ステータス của file EDI, người dùng chọn trạng thái đích;
    cột mã / cột tồn kho tự nhận từ dữ liệu và có thể chỉnh lại.
    """

    def __init__(self, master, **kwargs):
        super().__init__(master, fg_color="transparent", **kwargs)
        self.added_suppliers = load_added_suppliers()
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)
        self.build_left()
        self.build_right()
        self.refresh_suppliers(SUPPLIERS[0])
        self.on_files_change()

    # ------------------------------------------------------------------
    # Dựng giao diện
    # ------------------------------------------------------------------
    def build_left(self):
        left = side_panel(self, 290)
        left.grid(row=0, column=0, sticky="ns")
        left.grid_rowconfigure(5, weight=1)

        section(left, "Nhà cung cấp").grid(row=0, column=0, padx=14, pady=(12, 4), sticky="ew")
        bar = ctk.CTkFrame(left, fg_color="transparent")
        bar.grid(row=1, column=0, padx=14, sticky="ew")
        bar.grid_columnconfigure(0, weight=1)
        self.menu_supplier = ctk.CTkOptionMenu(bar, height=34, corner_radius=8, values=[NO_VALUE], dynamic_resizing=False,
                                               command=lambda _: self.refresh_suppliers())
        self.menu_supplier.grid(row=0, column=0, sticky="ew")
        bold = ctk.CTkFont(size=16, weight="bold")
        ghost_button(bar, "+", self.add_supplier, width=34, height=34, font=bold).grid(row=0, column=1, padx=(6, 0))
        self.btn_remove = ghost_button(bar, "−", self.remove_supplier, width=34, height=34, font=bold)
        self.btn_remove.grid(row=0, column=2, padx=(6, 0))

        section(left, "File").grid(row=2, column=0, padx=14, pady=(14, 4), sticky="ew")
        files = ctk.CTkFrame(left, fg_color="transparent")
        files.grid(row=3, column=0, padx=14, sticky="ew")
        files.grid_columnconfigure(0, weight=1)
        self.pick_jp = FilePicker(files, "File JP", read_source_file, self.on_files_change)
        self.pick_jp.grid(row=0, column=0, sticky="ew")
        self.pick_edi = FilePicker(files, "File EDI", read_edi_file, self.on_files_change)
        self.pick_edi.grid(row=1, column=0, pady=(8, 0), sticky="ew")

        match = ctk.CTkFrame(left, fg_color="transparent")
        match.grid(row=4, column=0, padx=14, pady=(14, 0), sticky="ew")
        match.grid_columnconfigure((0, 1), weight=1, uniform="match")
        section(match, "Đối chiếu").grid(row=0, column=0, sticky="w")
        self.lbl_match = caption(match, "")
        self.lbl_match.grid(row=0, column=1, sticky="e")

        def menu(row, col, text, command):
            padx = (0, 4) if col == 0 else (4, 0)
            caption(match, text).grid(row=row, column=col, padx=padx, pady=(4, 0), sticky="w")
            m = ctk.CTkOptionMenu(match, height=30, corner_radius=8, values=[NO_VALUE], dynamic_resizing=False, width=80,
                                  font=("Meiryo UI", 11), command=command)
            m.grid(row=row + 1, column=col, padx=padx, sticky="ew")
            return m
        self.menu_jp_code = menu(1, 0, "Cột mã JP", lambda _: self.refresh_preview())
        self.menu_edi_code = menu(1, 1, "Cột mã EDI", lambda _: self.refresh_preview())
        self.menu_stock = menu(3, 0, "Cột tồn kho JP", lambda _: self.on_target_change())
        self.menu_condition = menu(3, 1, "Tồn kho", lambda _: self.refresh_preview())

        self.btn_start = PrimaryButton(left, text="Xuất file EDI", command=self.start)
        self.btn_start.grid(row=6, column=0, padx=14, pady=14, sticky="ew")

    def build_right(self):
        right = ctk.CTkFrame(self, corner_radius=12)
        right.grid(row=0, column=1, padx=(12, 0), sticky="nsew")
        right.grid_columnconfigure(0, weight=1)
        right.grid_rowconfigure(2, weight=1)
        self.flow = StatusFlow(right, {s: [t for t in STATUSES if t != s] for s in STATUSES}, self.on_target_change)
        self.flow.grid(row=0, column=0, padx=14, pady=(12, 14), sticky="w")
        self.tiles = TileRow(right, [("codes", "Mã JP đủ điều kiện", None, " "), ("rows", "Dòng EDI sẽ chuyển", BLUE_TEXT, " ")])
        self.tiles.grid(row=1, column=0, padx=14, pady=(0, 12), sticky="ew")
        self.txt_log = LogBox(right)
        self.txt_log.grid(row=2, column=0, padx=14, pady=(0, 14), sticky="nsew")

    def log(self, text):
        self.txt_log.add(text)

    @staticmethod
    def set_menu(menu, values, selected=None):
        """Đổ danh sách vào ô chọn; danh sách rỗng → khoá ô."""
        menu.configure(values=values or [NO_VALUE], state="normal" if values else "disabled")
        menu.set(selected or (values[0] if values else NO_VALUE))

    # ------------------------------------------------------------------
    # Nhà cung cấp
    # ------------------------------------------------------------------
    def refresh_suppliers(self, selected=None):
        selected = selected or self.menu_supplier.get()
        self.menu_supplier.configure(values=SUPPLIERS + self.added_suppliers)
        self.menu_supplier.set(selected)
        self.btn_remove.configure(state="normal" if selected in self.added_suppliers else "disabled")

    def store_suppliers(self, selected):
        self.refresh_suppliers(selected)
        try:
            save_added_suppliers(self.added_suppliers)
        except OSError as e:
            messagebox.showwarning("Nhà cung cấp", f"Không lưu được danh sách, chỉ dùng được trong lần mở này:\n{e}")

    def add_supplier(self):
        text = ctk.CTkInputDialog(title="Thêm nhà cung cấp", text="Mã nhà cung cấp mới:").get_input()
        code = normalize_code(text)
        if not code:
            return
        if code in OWN_TAB_SUPPLIERS:
            messagebox.showinfo("Nhà cung cấp", f"NCC {code} có logic riêng, hãy dùng tab「{OWN_TAB_SUPPLIERS[code]}」.")
        elif not SUPPLIER_RE.match(code):
            messagebox.showerror("Lỗi", "Mã nhà cung cấp chỉ gồm chữ, số, - hoặc _ (tối đa 20 ký tự).")
        elif code in SUPPLIERS + self.added_suppliers:
            self.refresh_suppliers(code)
        else:
            self.added_suppliers.append(code)
            self.store_suppliers(code)

    def remove_supplier(self):
        code = self.menu_supplier.get()
        if code in self.added_suppliers and messagebox.askyesno("Nhà cung cấp", f"Xoá mã {code} khỏi danh sách?"):
            self.added_suppliers.remove(code)
            self.store_suppliers(SUPPLIERS[0])

    # ------------------------------------------------------------------
    # File → các lựa chọn → xem trước
    # ------------------------------------------------------------------
    def on_files_change(self):
        jp, edi = self.pick_jp.data, self.pick_edi.data
        self.flow.load(edi)
        jp_col = edi_col = None
        if jp and edi:
            jp_col, edi_col = detect_code_columns(jp, edi)
        if jp and not jp_col:
            jp_col = next((h for h in jp["headers"] if "JAN" in unicodedata.normalize("NFKC", h).upper()), None)
        jp_headers = [h for h in jp["headers"] if h] if jp else []
        self.set_menu(self.menu_jp_code, jp_headers, jp_col)
        self.set_menu(self.menu_edi_code, [c for c in EDI_CODE_COLUMNS if c in edi["headers"]] if edi else [], edi_col)
        self.set_menu(self.menu_stock, [NO_STOCK] + jp_headers if jp else [], detect_stock_column(jp) if jp else None)
        self.on_target_change()

    def on_target_change(self):
        """Điều kiện mặc định theo trạng thái đích: → 販売 thì còn hàng (> 0), → 欠品 / 廃番 thì hết hàng (= 0)."""
        if not self.pick_jp.data:
            self.set_menu(self.menu_condition, [])
        elif self.menu_stock.get() == NO_STOCK:       # file JP là danh sách mã (vd. 廃盤リスト của 498)
            self.set_menu(self.menu_condition, [COND_ALL])
        else:
            self.set_menu(self.menu_condition, [COND_ZERO, COND_POSITIVE, COND_ALL],
                          COND_POSITIVE if self.flow.target == "販売" else COND_ZERO)
        self.refresh_preview()

    def select(self):
        """(số mã JP đủ điều kiện, các dòng EDI sẽ chuyển) theo lựa chọn hiện tại; chưa đủ thông tin → None."""
        jp, edi = self.pick_jp.data, self.pick_edi.data
        if not jp or not edi or not self.flow.target:
            return None
        codes = select_jp_codes(jp, self.menu_jp_code.get(), self.menu_stock.get(), self.menu_condition.get())
        return len(codes), select_edi_rows(edi, self.menu_edi_code.get(), codes, self.flow.source)

    def refresh_match(self):
        """Số mã trùng giữa 2 cột đang chọn: 0 nghĩa là sai file hoặc sai cột."""
        jp, edi = self.pick_jp.data, self.pick_edi.data
        if not jp or not edi:
            self.lbl_match.configure(text="tự nhận từ file", text_color=MUTED)
            return
        jp_codes = {normalize_jan(r[self.menu_jp_code.get()]) for r in jp["rows"]}
        edi_codes = {normalize_jan(r[self.menu_edi_code.get()]) for r in edi["rows"]}
        hits = len((jp_codes & edi_codes) - {""})
        self.lbl_match.configure(text=f"✓ trùng {hits:,} mã" if hits else "⚠ không trùng mã nào",
                                 text_color=OK_TEXT if hits else WARN_TEXT)

    def refresh_preview(self):
        self.refresh_match()
        picked = self.select()
        if picked is None:
            self.tiles.clear()
            self.tiles.note(codes="Chọn File JP và File EDI", rows=" ")
        else:
            condition = self.menu_condition.get()
            self.tiles.set(codes=picked[0], rows=len(picked[1]))
            self.tiles.note(codes="Tất cả mã trong file" if condition == COND_ALL else f"{self.menu_stock.get()} {condition}",
                            rows=f"{self.flow.source} → {self.flow.target}")
        self.btn_start.configure(state="normal" if picked and picked[1] else "disabled")

    # ------------------------------------------------------------------
    # Xử lý
    # ------------------------------------------------------------------
    def start(self):
        if not check_pickers(self.pick_jp, self.pick_edi):
            return
        code_count, rows = self.select()
        source, target, supplier, edi = self.flow.source, self.flow.target, self.menu_supplier.get(), self.pick_edi.data
        try:
            path = export_edi(edi, rows, supplier, target, f"{source}-{target}" if len(self.flow.sources) > 1 else None)
        except Exception as e:
            self.log(f"Lỗi: {type(e).__name__}: {e}")
            messagebox.showerror("Lỗi", f"Xử lý thất bại:\n{e}")
            return
        self.log("\n".join([
            f"=== NCC {supplier} · {source} → {target} · {datetime.now():%Y-%m-%d %H:%M}",
            f"Đối chiếu: JP「{self.menu_jp_code.get()}」 ↔ EDI「{self.menu_edi_code.get()}」",
            f"Tồn kho: {self.menu_stock.get()} · điều kiện: {self.menu_condition.get()} → {code_count:,} mã JP",
            f"Đã chuyển {len(rows):,} / {len(edi['rows']):,} dòng EDI",
            f"File kết quả: {path}"]))
        messagebox.showinfo("Hoàn tất", f"Đã chuyển {len(rows)} dòng EDI: {source} → {target}.\n\nFile:\n{path}")


class DaiwaboTab(IdatenTab):
    """
    NCC 662 - Daiwabo. Kế thừa IdatenTab để dùng lại nguyên phần đăng nhập và "Kiểm tra hết hàng".
      販売 → 欠品 (chỉ xét 在庫数 = 0 trong file JP):
        1) 商品状況 = メーカー完売 / メーカー在庫限り / 当社在庫限り → 欠品
        2) 商品状況 = 通常, 受発注品 = 受発注品                     → 欠品
        3) 商品状況 = 通常, 受発注品 = 在庫品 → kiểm tra ダイワボウ様品番 trên IDATEN, kết quả 欠品 → 欠品
        商品状況 (cột K) để trống = 通常.
      欠品 → 販売: 在庫数 > 0, xử lý như các NCC khác.
    """
    SUPPLIER = "662"
    LOGIN_PREFIX = "IDATEN · "
    TARGETS = {"販売": ["欠品"], "欠品": ["販売"]}
    END_STATUSES = {"メーカー完売", "メーカー在庫限り", "当社在庫限り"}
    JP_COLUMNS = ("JAN", "ダイワボウ様品番", "在庫数", "商品状況", "受発注品")
    SALE_COLUMNS = ("JAN", "在庫数")
    EDI_CODE = "JANコード"

    def __init__(self, master, **kwargs):
        self.plan = None       # {"edi", "direct": set JAN, "idaten": {ダイワボウ様品番: set JAN}} của lượt đang chạy
        super().__init__(master, **kwargs)

    # ------------------------------------------------------------------
    # Giao diện
    # ------------------------------------------------------------------
    def build_ui(self):
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        left = side_panel(self, 290)
        left.grid(row=0, column=0, sticky="ns")
        left.grid_rowconfigure(4, weight=1)
        self.build_login_status(left).grid(row=0, column=0, padx=14, pady=(14, 8), sticky="ew")
        self.lbl_login.pack(side="left")
        self.build_login_form(left, vertical=True).grid(row=1, column=0, padx=14, sticky="ew")
        section(left, "File").grid(row=2, column=0, padx=14, pady=(8, 4), sticky="w")
        files = ctk.CTkFrame(left, fg_color="transparent")
        files.grid(row=3, column=0, padx=14, sticky="ew")
        files.grid_columnconfigure(0, weight=1)
        self.pick_jp = FilePicker(files, "File JP", read_source_file, self.refresh_preview)
        self.pick_jp.grid(row=0, column=0, sticky="ew")
        self.pick_edi = FilePicker(files, "File EDI", self.read_edi, self.on_edi_change)
        self.pick_edi.grid(row=1, column=0, pady=(8, 0), sticky="ew")
        self.btn_stock_start, self.btn_stock_stop, self.btn_stock_reset = self.build_run_buttons(
            left, 5, self.start, self.reset_stock)

        right = self.build_result_panel(self)
        self.flow = StatusFlow(right, self.TARGETS, self.refresh_preview)
        self.flow.grid(row=0, column=0, padx=14, pady=(12, 14), sticky="w")
        # 販売 → 欠品: 3 trường hợp của file JP + kết quả IDATEN; 欠品 → 販売: xem trước như tab Chung
        self.case_tiles = TileRow(right, [("1", "TH1 · 完売", None, "Gồm 在庫限り, chuyển 欠品 ngay"),
                                          ("2", "TH2 · 受発注品", None, "Chuyển 欠品 ngay"),
                                          ("3", "TH3 · 在庫品", BLUE_TEXT, "Kiểm tra trên IDATEN")])
        self.case_tiles.grid(row=1, column=0, padx=14, pady=(0, 8), sticky="ew")
        self.stock_tiles = TileRow(right, STOCK_TILES)
        self.stock_tiles.grid(row=2, column=0, padx=14, pady=(0, 8), sticky="ew")
        self.sale_tiles = TileRow(right, [("codes", "JAN đủ điều kiện", None, "在庫数 > 0"),
                                          ("rows", "Dòng EDI sẽ chuyển", BLUE_TEXT, "欠品 → 販売")])
        self.sale_tiles.grid(row=1, column=0, padx=14, pady=(0, 8), sticky="ew")
        # IdatenTab ghi log đăng nhập và log kiểm tra vào 2 ô riêng; ở đây dùng chung 1 ô
        self.lbl_stock, self.bar_stock, self.txt_log = self.build_progress(right, 3, "Kết quả lưu cùng thư mục với file EDI.")
        self.txt_stock_log = self.txt_log
        self.refresh_preview()

    def update_buttons(self):
        idle = self.running is None
        self.btn_stock_start.configure(state="normal" if idle else "disabled")
        self.btn_stock_stop.configure(state="disabled" if idle else "normal")
        self.btn_stock_reset.configure(state="normal" if idle else "disabled")

    def read_edi(self, path):
        edi = read_edi_file(path)
        require_columns(edi, "EDI", [self.EDI_CODE])
        return edi

    def on_edi_change(self):
        self.flow.load(self.pick_edi.data)
        self.refresh_preview()

    def refresh_preview(self):
        jp, edi, to_sale = self.pick_jp.data, self.pick_edi.data, self.flow.target == "販売"
        for tiles, shown in ((self.case_tiles, not to_sale), (self.stock_tiles, not to_sale), (self.sale_tiles, to_sale)):
            tiles.grid() if shown else tiles.grid_remove()
        self.case_tiles.clear()
        self.sale_tiles.clear()
        if not jp:
            return
        if to_sale and all(c in jp["headers"] for c in self.SALE_COLUMNS):
            jans = self.sale_jans(jp)
            self.sale_tiles.set(codes=len(jans), rows=len(select_edi_rows(edi, self.EDI_CODE, jans, "欠品")))
        elif not to_sale and all(c in jp["headers"] for c in self.JP_COLUMNS):
            counts = self.classify_jp(jp["rows"])[2]
            self.case_tiles.set(**{k: counts[k] for k in ("1", "2", "3")})

    # ------------------------------------------------------------------
    # Xử lý
    # ------------------------------------------------------------------
    @staticmethod
    def sale_jans(jp):
        return select_jp_codes(jp, "JAN", "在庫数", COND_POSITIVE)

    def start(self):
        if not check_pickers(self.pick_jp, self.pick_edi):
            return
        jp, edi, source, target = self.pick_jp.data, self.pick_edi.data, self.flow.source, self.flow.target
        try:
            if not target:
                raise ValueError("File EDI không có dòng nào đang ở trạng thái 販売 hoặc 欠品.")
            # Kiểm tra cột trước khi chạy IDATEN (có thể mất hàng chục phút)
            require_columns(jp, "JP", self.JP_COLUMNS if target == "欠品" else self.SALE_COLUMNS)
            if target == "欠品":
                self.start_keppin(jp, edi)
            else:
                self.export(edi, self.sale_jans(jp), source, target)
        except Exception as e:
            self.show_error(e)

    def show_error(self, e):
        self.log(f"Lỗi: {type(e).__name__}: {e}")
        messagebox.showerror("Lỗi", f"Xử lý thất bại:\n{e}")

    def classify_jp(self, rows):
        """Chia các dòng 在庫数 = 0 theo 3 trường hợp. Trả về (JAN → 欠品 ngay, {mã cần kiểm tra IDATEN: JAN}, số dòng)."""
        direct, idaten = set(), {}
        counts = {"1": 0, "2": 0, "3": 0, "other": 0, "blank": 0}
        for row in rows:
            if parse_stock(row["在庫数"]) != 0:
                continue
            jan = normalize_jan(row["JAN"])
            code = normalize_code(row["ダイワボウ様品番"])
            status, kind = normalize_code(row["商品状況"]), normalize_code(row["受発注品"])
            if not status:                  # file JP có lúc để trống 商品状況 thay vì ghi 通常
                status = "通常"
                counts["blank"] += 1
            if jan and status in self.END_STATUSES:
                counts["1"] += 1
                direct.add(jan)
            elif jan and status == "通常" and kind == "受発注品":
                counts["2"] += 1
                direct.add(jan)
            elif jan and code and status == "通常" and kind == "在庫品":
                counts["3"] += 1
                idaten.setdefault(code, set()).add(jan)
            else:
                counts["other"] += 1
        return direct, idaten, counts

    def start_keppin(self, jp, edi):
        direct, idaten, counts = self.classify_jp(jp["rows"])
        self.log(f"在庫数 = 0 · TH1 (完売 / 在庫限り): {counts['1']} dòng · TH2 (通常 + 受発注品): {counts['2']} dòng · "
                 f"TH3 (通常 + 在庫品, kiểm tra IDATEN): {counts['3']} dòng")
        if counts["blank"]:
            self.log(f"{counts['blank']} dòng 在庫数 = 0 để trống 商品状況 → coi là 通常.")
        if counts["other"]:
            self.log(f"⚠ {counts['other']} dòng 在庫数 = 0 không thuộc trường hợp nào (hoặc thiếu JAN / 品番), bỏ qua.")

        self.plan = {"edi": edi, "direct": direct, "idaten": idaten}
        if not idaten:
            self.export_keppin(set())
        elif not self.logged_in():
            messagebox.showerror("Lỗi", f"Có {len(idaten)} mã cần kiểm tra trên IDATEN.\n"
                                        "Vui lòng đăng nhập IDATEN và xác nhận OTP trước!")
        else:
            self.launch_stock("\n".join(idaten), os.path.dirname(os.path.abspath(edi["path"])))

    def on_stock_finished(self, job):
        """Kiểm tra IDATEN xong → JAN của các mã 欠品 + TH1 + TH2 → file EDI. Còn mã chưa kiểm tra thì chưa xuất."""
        if any(it["status"] == "pending" for it in job["items"]):
            self.log("Chưa xuất file EDI: còn mã chưa kiểm tra, bấm Bắt đầu / Tiếp tục để chạy tiếp.")
            return
        errors = [it["input"] for it in job["items"] if it["status"] != "done"]
        if errors and not messagebox.askyesno(
                "Có mã lỗi",
                f"{len(errors)} mã không kiểm tra được trên IDATEN (xem file エラー):\n"
                + "\n".join(errors[:10]) + ("\n..." if len(errors) > 10 else "")
                + "\n\nYes: xuất file EDI luôn, các mã này giữ nguyên 販売."
                  "\nNo: chưa xuất, bấm Bắt đầu / Tiếp tục để thử lại."):
            self.log("Chưa xuất file EDI. Bấm Bắt đầu / Tiếp tục để thử lại các mã lỗi.")
            return
        jans = set().union(*(self.plan["idaten"][it["input"]] for it in job["items"] if is_keppin(it)))
        self.log(f"TH3: {sum(map(is_keppin, job['items']))}/{len(job['items'])} mã là 欠品 trên IDATEN.")
        try:
            self.export_keppin(jans)
        except Exception as e:
            # Giữ kết quả IDATEN: sửa xong (vd. đóng file đang mở) bấm Bắt đầu là xuất lại ngay
            self.show_error(e)

    def export_keppin(self, idaten_jans):
        self.export(self.plan["edi"], self.plan["direct"] | idaten_jans, "販売", "欠品")
        self.stock_job = None      # đã xuất: lần sau kiểm tra IDATEN lại từ đầu, không dùng kết quả cũ

    def export(self, edi, jans, source, target):
        rows = select_edi_rows(edi, self.EDI_CODE, jans, source)
        path = export_edi(edi, rows, self.SUPPLIER, target)
        self.log(f"{source} → {target}: {len(jans):,} JAN đủ điều kiện, đã chuyển {len(rows):,} / {len(edi['rows']):,} dòng EDI")
        self.log(f"File kết quả: {path}")
        messagebox.showinfo("Hoàn tất", f"Đã chuyển {len(rows)} dòng EDI: {source} → {target}.\n\nFile:\n{path}")


# ----------------------------------------------------------------------
# NCC 646 - Kudaku
# ----------------------------------------------------------------------
KUDAKU_LAST_COLUMN = 6                  # file tạm giữ cột A → F của file gốc, ステータス nằm ở cột G
KUDAKU_COLUMNS = ("CD", "商品名", "現在庫数")
KUDAKU_CODE_LENGTH = 6


def kudaku_code(value):
    """CD / 仕入先商品コード về cùng 1 dạng: bỏ dấu ' và khoảng trắng, mã số ngắn hơn 6 ký tự thì thêm 0 ở đầu."""
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    code = normalize_code("" if value is None else str(value)).lstrip("'`’‘")
    return code.zfill(KUDAKU_CODE_LENGTH) if code.isdecimal() else code


def is_red_fill(cell):
    """Ô tô nền đỏ (đỏ chuẩn hoặc đỏ đậm, không tính hồng / cam)."""
    if cell.fill.fill_type != "solid":
        return False
    color = cell.fill.fgColor
    if color.type == "rgb":
        rgb = color.rgb
    elif color.type == "indexed" and color.indexed < len(COLOR_INDEX):
        rgb = COLOR_INDEX[color.indexed]
    else:
        return False
    r, g, b = (int(rgb[-6:][i:i + 2], 16) for i in (0, 2, 4))
    return r >= 0xC0 and g <= 0x40 and b <= 0x40


def find_kudaku_header(wb):
    """(sheet, dòng tiêu đề, {tên cột: số cột}) của sheet có đủ CD, 商品名, 現在庫数 trong cột A → F."""
    for ws in wb.worksheets:
        for cells in ws.iter_rows(min_row=1, max_row=10, max_col=KUDAKU_LAST_COLUMN):
            found = {normalize_header(c.value): c.column for c in cells if c.value is not None}
            if all(name in found for name in KUDAKU_COLUMNS):
                return ws, cells[0].row, found
    raise ValueError(f"Không có sheet nào đủ các cột {', '.join(KUDAKU_COLUMNS)} trong phạm vi cột A → F.")


def read_kudaku_file(path):
    """
    Đọc file JP và dựng luôn file tạm (chưa lưu): cột A → F giữ nguyên định dạng + cột ステータス:
      (1) ô 商品名 tô đỏ → 廃番   (2) 現在庫数 chứa 欠品中 → 欠品   (3) còn lại → 販売
    Dòng vừa đỏ vừa 欠品中 là 廃番. Trả về {"workbook", "rows": [(mã, trạng thái)]}.
    """
    if Path(path).suffix.lower() not in (".xlsx", ".xlsm"):
        raise ValueError("File JP của 646 phải là .xlsx (cần đọc màu ô).")
    wb = openpyxl.load_workbook(path, data_only=True)
    ws, header_row, columns = find_kudaku_header(wb)
    for other in wb.sheetnames:
        if other != ws.title:
            del wb[other]
    wb.active = 0

    # Bỏ cột G trở đi. Xoá thẳng trong _cells vì delete_cols dời từng ô, quá chậm với file > 40.000 dòng
    for key in [key for key in ws._cells if key[1] > KUDAKU_LAST_COLUMN]:
        del ws._cells[key]
    for letter, dim in list(ws.column_dimensions.items()):
        if dim.min and dim.min > KUDAKU_LAST_COLUMN:
            del ws.column_dimensions[letter]
        elif dim.max and dim.max > KUDAKU_LAST_COLUMN:
            dim.max = KUDAKU_LAST_COLUMN
    rules, ws.conditional_formatting = ws.conditional_formatting, ConditionalFormattingList()
    for block in rules:
        if all(area.max_col <= KUDAKU_LAST_COLUMN for area in block.sqref.ranges):
            for rule in block.rules:
                ws.conditional_formatting.add(str(block.sqref), rule)

    status_col = KUDAKU_LAST_COLUMN + 1
    rows = []
    for cells in ws.iter_rows(min_row=header_row, max_col=KUDAKU_LAST_COLUMN):
        code_cell, name_cell, stock_cell = (cells[columns[name] - 1] for name in KUDAKU_COLUMNS)
        if cells[0].row == header_row:
            status = STATUS_COLUMN
        elif code_cell.value is None and name_cell.value is None:
            continue
        else:
            if is_red_fill(name_cell):
                status = "廃番"
            elif "欠品中" in normalize_code(stock_cell.value):
                status = "欠品"
            else:
                status = "販売"
            code = kudaku_code(code_cell.value)
            if code:
                code_cell.value = code        # chữ thuần, giữ số 0, không còn dấu ' ẩn ở đầu ô
                code_cell.number_format = "@"
                code_cell.quotePrefix = False
                rows.append((code, status))
        cell = ws.cell(cells[0].row, status_col, status)
        cell._style = copy(cells[-1]._style)
    ws.column_dimensions[get_column_letter(status_col)].width = 12
    if ws.auto_filter.ref:
        ws.auto_filter.ref = f"A{header_row}:{get_column_letter(status_col)}{ws.max_row}"
        ws.auto_filter.filterColumn = []
        ws.auto_filter.sortState = None
    return {"workbook": wb, "rows": rows}


def map_kudaku(jp, edi):
    """
    So trạng thái file JP với EDI theo mã. Trả về:
      changes: [(dòng EDI, trạng thái mới)] chỉ gồm dòng khác trạng thái, missing: số dòng EDI không có trong JP,
      conflicts: mã có nhiều dòng trong JP với trạng thái khác nhau (không tự chuyển).
    """
    by_code = defaultdict(set)
    for code, status in jp["rows"]:
        by_code[code].add(status)
    conflicts = sorted(code for code, statuses in by_code.items() if len(statuses) > 1)
    changes, missing = [], 0
    for row in edi["rows"]:
        code = kudaku_code(row[KudakuTab.EDI_CODE])
        statuses = by_code.get(code) if code else None
        if not statuses:
            missing += 1
        elif len(statuses) == 1:
            (status,) = statuses
            if status != row[STATUS_COLUMN]:
                changes.append(({**row, KudakuTab.EDI_CODE: code}, status, row[STATUS_COLUMN]))
    return changes, missing, conflicts


class KudakuTab(ctk.CTkFrame):
    """NCC 646 - Kudaku: trạng thái lấy từ màu ô 商品名 và 現在庫数 của file JP, map CD ↔ 仕入先商品コード."""
    SUPPLIER = "646"
    EDI_CODE = "仕入先商品コード"

    def __init__(self, master, **kwargs):
        super().__init__(master, fg_color="transparent", **kwargs)
        self.mapped = None                    # kết quả map_kudaku của 2 file đang chọn
        self.busy = False
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        left = side_panel(self, 290)
        left.grid(row=0, column=0, sticky="ns")
        left.grid_rowconfigure(3, weight=1)
        section(left, "File").grid(row=0, column=0, padx=14, pady=(12, 4), sticky="ew")
        files = ctk.CTkFrame(left, fg_color="transparent")
        files.grid(row=1, column=0, padx=14, sticky="ew")
        files.grid_columnconfigure(0, weight=1)
        self.pick_jp = FilePicker(files, "File JP", read_kudaku_file, self.refresh_preview, (".xlsx", ".xlsm"), background=True)
        self.pick_jp.grid(row=0, column=0, sticky="ew")
        self.pick_edi = FilePicker(files, "File EDI", self.read_edi, self.refresh_preview)
        self.pick_edi.grid(row=1, column=0, pady=(8, 0), sticky="ew")
        WrapLabel(left, text="Map CD (JP) ↔ 仕入先商品コード (EDI). Mã số thiếu số 0 ở đầu được tự thêm cho đủ 6 ký tự."
                  ).grid(row=2, column=0, padx=14, pady=(10, 0), sticky="ew")
        self.btn_start = PrimaryButton(left, text="Xuất file EDI", command=self.start)
        self.btn_start.grid(row=4, column=0, padx=14, pady=14, sticky="ew")

        right = ctk.CTkFrame(self, corner_radius=12)
        right.grid(row=0, column=1, padx=(12, 0), sticky="nsew")
        right.grid_columnconfigure(0, weight=1)
        right.grid_rowconfigure(4, weight=1)
        section(right, "Trạng thái trong file JP").grid(row=0, column=0, padx=14, pady=(12, 4), sticky="ew")
        self.jp_tiles = TileRow(right, [("廃番", "廃番", ERROR_TEXT, "商品名 tô đỏ"), ("欠品", "欠品", WARN_TEXT, "現在庫数 = 欠品中"),
                                        ("販売", "販売", OK_TEXT, "Các dòng còn lại")])
        self.jp_tiles.grid(row=1, column=0, padx=14, pady=(0, 12), sticky="ew")
        section(right, "So với file EDI").grid(row=2, column=0, padx=14, pady=(0, 4), sticky="ew")
        self.edi_tiles = TileRow(right, [("changes", "Dòng EDI sẽ chuyển", BLUE_TEXT, " "),
                                         ("missing", "Không có trong file JP", None, "Giữ nguyên, không xuất")])
        self.edi_tiles.grid(row=3, column=0, padx=14, pady=(0, 12), sticky="ew")
        self.txt_log = LogBox(right)
        self.txt_log.grid(row=4, column=0, padx=14, pady=(0, 14), sticky="nsew")
        self.refresh_preview()

    def read_edi(self, path):
        edi = read_edi_file(path)
        require_columns(edi, "EDI", [self.EDI_CODE])
        return edi

    def update_button(self):
        ready = self.mapped and self.mapped[0] and not self.busy
        self.btn_start.configure(state="normal" if ready else "disabled", text="Đang xuất..." if self.busy else "Xuất file EDI")

    def refresh_preview(self):
        jp, edi = self.pick_jp.data, self.pick_edi.data
        self.mapped = map_kudaku(jp, edi) if jp and edi else None
        self.jp_tiles.clear()
        self.edi_tiles.clear()
        self.edi_tiles.note(changes="Chọn File JP và File EDI")
        if jp:
            counts = Counter(status for _, status in jp["rows"])
            self.jp_tiles.set(**{s: counts[s] for s in STATUSES})
        if self.mapped:
            changes, missing, conflicts = self.mapped
            self.edi_tiles.set(changes=len(changes), missing=missing)
            self.edi_tiles.note(changes=self.describe(changes) or "Trạng thái EDI đã khớp với file JP")
            if conflicts:
                self.txt_log.add(f"⚠ {len(conflicts)} mã CD có nhiều dòng với trạng thái khác nhau trong file JP, không tự chuyển: "
                                 + ", ".join(conflicts[:20]) + ("..." if len(conflicts) > 20 else ""))
        self.update_button()

    @staticmethod
    def describe(changes):
        moves = Counter(f"{old or '(trống)'} → {new}" for _, new, old in changes)
        return " · ".join(f"{move}: {n:,}" for move, n in moves.most_common())

    def start(self):
        if not check_pickers(self.pick_jp, self.pick_edi):
            return
        workbook, edi, changes = self.pick_jp.data["workbook"], self.pick_edi.data, self.mapped[0]
        temp_path = str(Path(edi["path"]).parent / f"{self.SUPPLIER}_temp_{datetime.now():%d%m%Y}.xlsx")

        def work():
            workbook.save(temp_path)
            return write_edi(edi, [(row, new) for row, new, _ in changes], self.SUPPLIER, STATUS_COLUMN)

        def done(path, error):
            self.busy = False
            self.update_button()
            if error is not None:
                self.txt_log.add(f"Lỗi: {type(error).__name__}: {error}")
                messagebox.showerror("Lỗi", f"Xử lý thất bại:\n{error}")
                return
            lines = [f"=== NCC {self.SUPPLIER} · {datetime.now():%Y-%m-%d %H:%M}"]
            lines += [f"{row[self.EDI_CODE]}  {old or '(trống)'} → {new}  {row.get('商品名', '')}" for row, new, old in changes[:50]]
            if len(changes) > 50:
                lines.append(f"... và {len(changes) - 50:,} dòng khác")
            self.txt_log.add("\n".join(lines + [f"Đã chuyển {len(changes):,} / {len(edi['rows']):,} dòng EDI",
                                                f"File kết quả: {path}", f"File tạm: {temp_path}"]))
            messagebox.showinfo("Hoàn tất", f"Đã chuyển {len(changes)} dòng EDI ({self.describe(changes)}).\n\n"
                                            f"File:\n{path}\n\nFile tạm để kiểm tra:\n{temp_path}")
        self.busy = True
        self.update_button()
        run_async(self, work, done)


# ----------------------------------------------------------------------
# NCC 62 - 山善: file JP là danh sách mã 廃番 → điền vào template EDI
# ----------------------------------------------------------------------
YAMAZEN_TEMPLATE = "driver/keppin_hanbai_templates/management_62.csv"
YAMAZEN_JP_CODE = "product_code"
YAMAZEN_EDI_CODE = "商品コード"
YAMAZEN_STATUS = "廃番"


def read_yamazen_template():
    """Tiêu đề + mã hoá + định dạng CSV của template EDI 62 (bỏ các dòng trống có sẵn trong template)."""
    path = find_resource(YAMAZEN_TEMPLATE)
    if not path:
        raise FileNotFoundError(f"Không tìm thấy template {YAMAZEN_TEMPLATE}.")
    template = read_source_file(path)
    require_columns(template, "template", [STATUS_COLUMN, YAMAZEN_EDI_CODE, "仕入先コード"])
    return template


def read_yamazen_file(path):
    """File JP: mỗi dòng 1 mã ở cột product_code. Bỏ ô trống và mã trùng, giữ thứ tự."""
    jp = read_source_file(path)
    require_columns(jp, "JP", [YAMAZEN_JP_CODE])
    codes, blank = [], 0
    for row in jp["rows"]:
        code = normalize_code(row[YAMAZEN_JP_CODE])
        if code:
            codes.append(code)
        else:
            blank += 1
    unique = list(dict.fromkeys(codes))
    return {**jp, "codes": unique, "blank": blank, "duplicates": len(codes) - len(unique)}


def write_yamazen(template, codes, folder, supplier):
    """Ghi theo đúng cột / mã hoá của template: 商品コード = mã, 仕入先コード = NCC, ステータス = 廃番, 期日指定 = hôm nay."""
    path = str(Path(folder) / f"{supplier}_{YAMAZEN_STATUS}_{datetime.now():%d%m%Y}.csv")
    headers = template["headers"]
    today = f"{datetime.now():%Y-%m-%d}"
    with open(path, "w", encoding=template["encoding"] or "cp932", newline="") as f:
        writer = csv.writer(f, dialect=template["dialect"] or csv.excel, lineterminator="\r\n")
        writer.writerow(headers)
        for code in codes:
            row = dict.fromkeys(headers, "")
            row.update({YAMAZEN_EDI_CODE: code, "仕入先コード": supplier, STATUS_COLUMN: YAMAZEN_STATUS, DATE_COLUMN: today})
            writer.writerow([row[h] for h in headers])
    return path


class YamazenTab(ctk.CTkFrame):
    """NCC 62 - 山善: mọi mã trong file JP (cột product_code) → dòng EDI 廃番 theo template management_62.csv."""
    SUPPLIER = "62"

    def __init__(self, master, **kwargs):
        super().__init__(master, fg_color="transparent", **kwargs)
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        left = side_panel(self, 290)
        left.grid(row=0, column=0, sticky="ns")
        left.grid_rowconfigure(3, weight=1)
        section(left, "File").grid(row=0, column=0, padx=14, pady=(12, 4), sticky="ew")
        self.pick_jp = FilePicker(left, "File JP", read_yamazen_file, self.refresh_preview)
        self.pick_jp.grid(row=1, column=0, padx=14, sticky="ew")
        WrapLabel(left, text=f"product_code (JP) → {YAMAZEN_EDI_CODE}, 仕入先コード = {self.SUPPLIER}, "
                             f"ステータス = {YAMAZEN_STATUS}, 期日指定 = hôm nay. Ghi theo template management_62.csv, "
                             f"lưu cạnh file JP.").grid(row=2, column=0, padx=14, pady=(10, 0), sticky="ew")
        self.btn_start = PrimaryButton(left, text="Xuất file EDI", command=self.start)
        self.btn_start.grid(row=4, column=0, padx=14, pady=14, sticky="ew")

        right = ctk.CTkFrame(self, corner_radius=12)
        right.grid(row=0, column=1, padx=(12, 0), sticky="nsew")
        right.grid_columnconfigure(0, weight=1)
        right.grid_rowconfigure(2, weight=1)
        section(right, "Mã trong file JP").grid(row=0, column=0, padx=14, pady=(12, 4), sticky="ew")
        self.tiles = TileRow(right, [("codes", f"Mã sẽ chuyển {YAMAZEN_STATUS}", ERROR_TEXT, "Cột product_code"),
                                     ("skipped", "Bỏ qua", None, "Ô trống / mã trùng")])
        self.tiles.grid(row=1, column=0, padx=14, pady=(0, 12), sticky="ew")
        self.txt_log = LogBox(right)
        self.txt_log.grid(row=2, column=0, padx=14, pady=(0, 14), sticky="nsew")
        self.refresh_preview()

    def refresh_preview(self):
        jp = self.pick_jp.data
        self.tiles.clear()
        if jp:
            self.tiles.set(codes=len(jp["codes"]), skipped=jp["blank"] + jp["duplicates"])
            self.tiles.note(skipped=f"{jp['blank']:,} ô trống · {jp['duplicates']:,} mã trùng")
        self.btn_start.configure(state="normal" if jp and jp["codes"] else "disabled")

    def start(self):
        if not check_pickers(self.pick_jp):
            return
        codes = self.pick_jp.data["codes"]
        try:
            path = write_yamazen(read_yamazen_template(), codes, Path(self.pick_jp.path).parent, self.SUPPLIER)
        except Exception as e:
            self.txt_log.add(f"Lỗi: {type(e).__name__}: {e}")
            messagebox.showerror("Lỗi", f"Xử lý thất bại:\n{e}")
            return
        lines = [f"=== NCC {self.SUPPLIER} · {datetime.now():%Y-%m-%d %H:%M}"] + codes[:50]
        if len(codes) > 50:
            lines.append(f"... và {len(codes) - 50:,} mã khác")
        self.txt_log.add("\n".join(lines + [f"Đã xuất {len(codes):,} mã {YAMAZEN_STATUS}", f"File kết quả: {path}"]))
        messagebox.showinfo("Hoàn tất", f"Đã xuất {len(codes):,} mã {YAMAZEN_STATUS}.\n\nFile:\n{path}")
