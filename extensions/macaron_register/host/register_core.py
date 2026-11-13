"""Macaron Register - fill logic (port of data_register.py, Colab).

Used by native_host.py: the DAITO Tools extension sends the VN_ sheet as CSV, this fills the
Excel templates in driver/macaron_template/ and saves the files to a local folder.

Env:  MACARON_TEMPLATE_DIR  template folder (default: <repo>/driver/macaron_template)
      MACARON_OUTPUT_DIR    output folder   (default: %USERPROFILE%/Downloads/macaron_register)
"""
from __future__ import annotations

import csv
import io
import os
import re
import unicodedata
from collections import Counter
from copy import copy
from dataclasses import dataclass
from pathlib import Path

from openpyxl import load_workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE, Cell
from openpyxl.styles import Alignment

ROOT = Path(__file__).resolve().parents[3]  # host -> macaron_register -> extensions -> repo
TEMPLATE_DIR = Path(os.environ.get("MACARON_TEMPLATE_DIR") or ROOT / "driver" / "macaron_template")
OUTPUT_DIR = Path(os.environ.get("MACARON_OUTPUT_DIR") or Path.home() / "Downloads" / "macaron_register")

# ---------------------------------------------------------------------------
# Mappings: template column -> source sheet column (same as data_register.py).
# A non-string value (e.g. 1) or "" is written as a constant.
# ---------------------------------------------------------------------------
MAPPING_NEW = {
    "画像番号": "", "商品名": "商品名", "原価(税抜)": "原価(税抜)", "メーカー名": "メーカー名",
    "入数": "入数", "入数単位": "入数単位", "出荷予定日数": "出荷予定日数", "出荷数": "出荷数",
    "出荷単位": "出荷単位", "基本コメント": "基本コメント", "品番/型番": "品番/型番",
    "JANコード": "JANコード", "定価(税込)": "定価(税込)", "第一カテゴリ": "第一カテゴリ",
    "第二カテゴリ": "第二カテゴリ", "第三カテゴリ": "第三カテゴリ", "第四カテゴリ": "第四カテゴリ",
    "サイズ": "サイズ", "重量": "重量", "容量": "容量", "カラー": "カラー", "ブランド名": "ブランド名",
    "売価(税込)": "売価(税込)", "発売日": "発売日", "直送区分": "直送区分", "発注番号": "発注番号",
    "検索キー": "検索キー", "直送送料": "直送送料", "仕入送料": "仕入送料",
    "梱包サイズ(縦)": "梱包サイズ(縦)", "梱包サイズ(横)": "梱包サイズ(横)",
    "梱包サイズ(高さ)": "梱包サイズ(高さ)", "仕入先": "仕入先",
}
MAPPING_PRICE = {
    "商品番号": "", "JANコード": "JANコード", "入数": "入数", "出荷数": 1,
    "原価(税抜)": "原価(税抜)", "出荷予定日数": "出荷予定日数", "定価(税込)": "", "仕入先コード": "仕入先",
}
MAPPING_COMMENT = {"商品番号": "", "JAN": "JANコード", "基本コメント": "基本コメント"}
MAPPING_INFO = {
    "画像番号": "", "Janコード": "JANコード", "商品名": "商品名", "品番/型番": "品番/型番",
    "サイズ": "サイズ", "色": "カラー", "容量": "容量", "重量": "重量", "付属品": "", "材質": "",
    "ブランド名": "ブランド名", "原産国": "", "検索キー": "検索キー",
    "梱包サイズ(縦)": "梱包サイズ(縦)", "梱包サイズ(横)": "梱包サイズ(横)",
    "梱包サイズ(高さ)": "梱包サイズ(高さ)", "型番前": "", "画像注釈": "",
}
MAPPING_IMAGE = {"product_jan": "JANコード", "product_img_num": "画像番号"}

COMMENT_COLUMN = "基本コメント"  # written left/top aligned with wrap, like the Colab script


@dataclass(frozen=True)
class Job:
    label: str        # shown in the extension
    source: str       # "new" (đăng ký mới) or "price" (đăng ký giá)
    template: str     # file in TEMPLATE_DIR
    suffix: str       # output: {spreadsheet}_{suffix}.xlsx
    mapping: dict
    end_marker: bool = False  # write -1 in column A after the last row


JOBS = [
    Job("商品登録", "new", "register_template_ue.xlsx", "register_template", MAPPING_NEW),
    Job("価格登録", "price", "update_price_invoice_ue.xlsx", "update_price_template", MAPPING_PRICE),
    Job("基本コメント (mới)", "new", "update_basic_comment.xlsx", "update_new_comment_template", MAPPING_COMMENT, True),
    Job("基本コメント (giá)", "price", "update_basic_comment.xlsx", "update_price_comment_template", MAPPING_COMMENT, True),
    Job("基本情報更新", "price", "update_product_name.xlsx", "update_info_template", MAPPING_INFO),
    Job("画像更新 (mới)", "new", "update_image.xlsx", "update_image_new_template", MAPPING_IMAGE),
    Job("画像更新 (giá)", "price", "update_image.xlsx", "update_image_price_template", MAPPING_IMAGE),
]

# ---------------------------------------------------------------------------
# Matching helpers
# ---------------------------------------------------------------------------
def norm_header(value) -> str:
    """'原価（税抜） ' == '原価(税抜)', 'Memo' == 'MEMO', 'Janコード' == 'JANコード'."""
    return re.sub(r"\s+", " ", unicodedata.normalize("NFKC", str(value or ""))).strip().casefold()


def fold_vi(text) -> str:
    """Lowercase, drop Vietnamese accents: 'ĐĂNG KÝ Mới' -> 'dang ky moi'."""
    s = unicodedata.normalize("NFD", str(text or "")).replace("đ", "d").replace("Đ", "D")
    s = "".join(ch for ch in s if unicodedata.category(ch) != "Mn")
    return re.sub(r"\s+", " ", s).strip().casefold()


# "đăng ký" / "đăng kí", any case, with or without accents
RE_NEW = re.compile(r"dang\s*k[iy]\s*moi")
RE_PRICE = re.compile(r"dang\s*k[iy]\s*gia")


@dataclass
class SheetData:
    header_row: int            # 1-based row number of the header in the sheet
    columns: dict              # norm_header(name) -> column index
    new_rows: list
    price_rows: list
    total_rows: int


def parse_sheet(csv_text: str) -> SheetData:
    table = list(csv.reader(io.StringIO(csv_text.lstrip("﻿"))))
    header_idx = next(
        (i for i, row in enumerate(table[:30]) if any(norm_header(c) == "memo" for c in row)), None
    )
    if header_idx is None:
        raise ValueError("Không tìm thấy cột MEMO trong 30 dòng đầu của sheet.")

    columns = {}
    for idx, name in enumerate(table[header_idx]):
        key = norm_header(name)
        if key and key not in columns:  # first column wins on duplicate headers
            columns[key] = idx
    memo_idx = columns["memo"]

    body = [row for row in table[header_idx + 1:] if any(c.strip() for c in row)]
    new_rows, price_rows = [], []
    for row in body:
        memo = fold_vi(row[memo_idx] if memo_idx < len(row) else "")
        if RE_NEW.search(memo):
            new_rows.append(row)
        if RE_PRICE.search(memo):
            price_rows.append(row)
    return SheetData(header_idx + 1, columns, new_rows, price_rows, len(body))


def clean_value(value):
    if value is None or value == "":
        return None
    if isinstance(value, str):
        return ILLEGAL_CHARACTERS_RE.sub("", value)
    return value


# ---------------------------------------------------------------------------
# Uniform data-row style
# ---------------------------------------------------------------------------
def data_row_styles(wb, ws, columns: list, comment_cols: set) -> dict:
    """One style per column for every data row, so all rows look the same.

    Border / fill / number format / alignment = the most common style of that column in the
    template's data rows (stray formatting in row 2 is ignored). Font = the workbook default
    font for every cell, so no row ends up in Arial / 9pt while the others are Calibri.
    """
    default_font = copy(wb._fonts[0])
    comment_align = Alignment(horizontal="left", vertical="top", wrap_text=True)
    # A cell missing from the XML is shown by Excel with cell style 0.
    blank = Cell(ws)
    blank._style = copy(wb._cell_styles[0])
    styles = {}
    for col in columns:
        counts, first = Counter(), {}
        for r in range(2, ws.max_row + 1):
            cell = ws._cells.get((r, col))  # read only, do not create cells
            if cell is None or cell._style is None:
                cell = blank
            key = tuple(cell._style)
            counts[key] += 1
            first.setdefault(key, cell)
        model = first[counts.most_common(1)[0][0]] if counts else None
        styles[col] = {
            "font": default_font,
            "border": copy(model.border) if model else None,
            "fill": copy(model.fill) if model else None,
            "number_format": model.number_format if model else None,
            "protection": copy(model.protection) if model else None,
            "alignment": comment_align if col in comment_cols else (copy(model.alignment) if model else None),
        }
    return styles


def apply_style(cell, style: dict) -> None:
    for attr, value in style.items():
        if value is not None:
            setattr(cell, attr, value)


def fill_template(template_path: Path, out_path: Path, data: SheetData, rows: list,
                  mapping: dict, end_marker: bool) -> list:
    """Fill rows into the active sheet of the template. Returns missing source columns."""
    wb = load_workbook(template_path)
    ws = wb.active
    template_cols = {}
    for c in ws[1]:
        if c.value not in (None, ""):
            template_cols.setdefault(norm_header(c.value), c.column)

    plan, missing, comment_cols = [], [], set()  # plan: (col, source_idx | None, constant)
    for target, source in mapping.items():
        col = template_cols.get(norm_header(target))
        if col is None:
            continue
        if isinstance(source, str) and source:
            src_idx = data.columns.get(norm_header(source))
            if src_idx is None:
                missing.append(source)  # Colab wrote the column NAME here; we leave it blank
            plan.append((col, src_idx, None))
            if norm_header(target) == norm_header(COMMENT_COLUMN):
                comment_cols.add(col)
        else:
            plan.append((col, None, source))

    header_cols = sorted(set(template_cols.values()))
    styles = data_row_styles(wb, ws, header_cols, comment_cols)

    for i, row in enumerate(rows):
        r = 2 + i
        ws.row_dimensions[r].height = None  # auto height (row 2 of some templates is fixed at 15pt)
        for col in header_cols:
            apply_style(ws.cell(row=r, column=col), styles[col])
        for col, src_idx, constant in plan:
            value = constant if src_idx is None else (row[src_idx] if src_idx < len(row) else "")
            ws.cell(row=r, column=col).value = clean_value(value)

    if end_marker:
        r = ws.max_row + 1
        ws.row_dimensions[r].height = None
        cell = ws.cell(row=r, column=1)
        cell.value = -1
        if 1 in styles:
            apply_style(cell, styles[1])

    wb.save(out_path)
    return missing


def safe_filename(name: str) -> str:
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name).strip().rstrip(".")
    return name or "spreadsheet"


def base_name(spreadsheet_name: str) -> str:
    """Same as os.path.splitext(basename(name)) in the Colab script: drops '.xlsx'."""
    name = re.sub(r"\.(xlsx|xlsm|xls|csv)$", "", spreadsheet_name.strip(), flags=re.I)
    return safe_filename(name)


def missing_templates() -> list:
    return sorted({j.template for j in JOBS if not (TEMPLATE_DIR / j.template).is_file()})


def generate(spreadsheet_name: str, csv_text: str) -> dict:
    data = parse_sheet(csv_text)
    base = base_name(spreadsheet_name)
    out_dir = OUTPUT_DIR / base
    out_dir.mkdir(parents=True, exist_ok=True)

    results, missing_all = [], set()
    for job in JOBS:
        rows = data.new_rows if job.source == "new" else data.price_rows
        file_name = f"{base}_{job.suffix}.xlsx"
        item = {"label": job.label, "source": job.source, "file": file_name, "rows": len(rows)}
        if not rows:
            item.update(status="skipped", message="0 dòng")
            results.append(item)
            continue
        try:
            missing = fill_template(TEMPLATE_DIR / job.template, out_dir / file_name, data,
                                    rows, job.mapping, job.end_marker)
            missing_all.update(missing)
            item.update(status="ok")
        except PermissionError:
            item.update(status="error", message="File đang mở trong Excel – đóng file rồi chạy lại.")
        except Exception as exc:  # report per file, keep going
            item.update(status="error", message=str(exc))
        results.append(item)

    return {
        "spreadsheet": base,
        "output_dir": str(out_dir),
        "header_row": data.header_row,
        "total_rows": data.total_rows,
        "new_count": len(data.new_rows),
        "price_count": len(data.price_rows),
        "missing_columns": sorted(missing_all),
        "files": results,
    }
