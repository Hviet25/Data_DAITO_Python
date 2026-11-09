"""No19.Unei: Amazon price automation, adding new SKUs (UNEI tab)."""
import os
import re
import shutil
from tkinter import filedialog, messagebox

import customtkinter as ctk
from openpyxl import load_workbook

from tabs.unei import START_DIR, FileChecklist, JobWarning, UneiTool, surface, template_path, today_mmdd

AUTOMATE_TEMPLATE = "06.2_Flat.File.AutomatePricing.xlsx"  # shared with No6.Unei
SHINKI_TEMPLATE = "新規あり_TEMPLATE.xlsx"

# AutomatePricing
AP_SHEET = "価格の自動設定テンプレート"
AP_UPDATE_START = 2
AP_TEMPLATE_START = 4

# 新規あり
SHINKI_UPDATE_START = 2
SHINKI_TEMPLATE_START = 2


def to_cell(value):
    if value is None:
        return ""
    if isinstance(value, float) and value == int(value):
        return str(int(value))
    if isinstance(value, int):
        return str(value)
    s = str(value).strip()
    return "" if s.lower() in ("", "nan", "none") else s


def to_int_or_str(value):
    if value is None:
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(value) if value == int(value) else value
    s = str(value).strip()
    if not s or s.lower() in ("nan", "none", "#n/a", "#na"):
        return None
    try:
        f = float(s.replace(",", ""))
        return int(f) if f == int(f) else f
    except ValueError:
        return s


def parse_error_txts(txt_paths):
    skus = set()
    for path in txt_paths:
        if not os.path.isfile(path):
            continue
        content = None
        for enc in ("utf-8", "utf-8-sig", "cp932", "shift_jis", "euc-jp"):
            try:
                with open(path, "r", encoding=enc) as f:
                    content = f.readlines()
                break
            except (UnicodeDecodeError, UnicodeError):
                continue
        if content is None:
            continue

        data_start = 0
        for i, line in enumerate(content):
            if "SKU" in line and (
                "エラー" in line
                or "エラーコード" in line
                or "処理されたファイルの行番号" in line
            ):
                data_start = i + 1
                break
        else:
            data_start = 5

        for line in content[data_start:]:
            line = line.strip()
            if not line:
                continue
            parts = re.split(r"\t+", line)
            if len(parts) < 2:
                parts = re.split(r"\s{2,}", line)
            if len(parts) < 2:
                parts = line.split()
            if len(parts) >= 2:
                candidate = parts[1].strip()
                if candidate and re.match(r"^[A-Za-z0-9\-_.]+$", candidate):
                    skus.add(candidate)
    return skus


def read_update_for_automate(path):
    wb = load_workbook(path, read_only=True, data_only=True)
    ws = wb.active
    rows = []
    for excel_row in ws.iter_rows(min_row=AP_UPDATE_START, values_only=True):
        if not excel_row:
            continue
        sku = excel_row[1] if len(excel_row) > 1 else None
        if sku is None or str(sku).strip() == "":
            continue
        sku = str(sku).strip()
        min_p = excel_row[2] if len(excel_row) > 2 else None
        max_p = excel_row[3] if len(excel_row) > 3 else None
        rule = excel_row[10] if len(excel_row) > 10 else None
        rows.append((sku, min_p, max_p, rule))
    wb.close()
    return rows


def export_automate_txt(template_path_, data_rows, output_path):
    wb = load_workbook(template_path_, read_only=True, data_only=True)
    if AP_SHEET not in wb.sheetnames:
        names = ", ".join(wb.sheetnames)
        wb.close()
        raise ValueError(f"Sheet '{AP_SHEET}' not found.\nAvailable: {names}")
    ws = wb[AP_SHEET]
    headers = [
        list(row)
        for row in ws.iter_rows(min_row=1, max_row=AP_TEMPLATE_START - 1, values_only=True)
    ]
    wb.close()

    with open(output_path, "w", encoding="utf-8", newline="") as f:
        for row in headers:
            f.write("\t".join("" if v is None else str(v) for v in row) + "\n")
        for sku, min_p, max_p, rule in data_rows:
            line = [to_cell(sku), to_cell(min_p), to_cell(max_p), "JP", "JPY", to_cell(rule), "START", "", ""]
            f.write("\t".join(line) + "\n")


def read_update_not_in_txt(path, error_skus):
    """Keep Update rows whose product_code is NOT in error_skus (#N/A)."""
    wb = load_workbook(path, read_only=True, data_only=True)
    ws = wb.active
    rows = []
    for excel_row in ws.iter_rows(min_row=SHINKI_UPDATE_START, values_only=True):
        if not excel_row:
            continue
        sku = excel_row[1] if len(excel_row) > 1 else None
        if sku is None or str(sku).strip() == "":
            continue
        sku = str(sku).strip()
        if sku in error_skus:
            continue  # matched → skip

        asin = excel_row[0] if len(excel_row) > 0 else None
        col_g = excel_row[6] if len(excel_row) > 6 else None
        col_o = excel_row[14] if len(excel_row) > 14 else None
        rows.append({
            "A": None if asin is None else str(asin).strip(),
            "B": sku,
            "C": col_g,
            "D": col_o,
        })
    wb.close()
    return rows


def export_shinki(template_path_, rows, output_path):
    shutil.copy2(template_path_, output_path)
    wb = load_workbook(output_path)
    ws = wb.active

    if ws.max_row >= SHINKI_TEMPLATE_START:
        for row in ws.iter_rows(
            min_row=SHINKI_TEMPLATE_START,
            max_row=max(ws.max_row, SHINKI_TEMPLATE_START),
            min_col=1,
            max_col=4,
        ):
            for cell in row:
                cell.value = None

    for i, item in enumerate(rows):
        r = SHINKI_TEMPLATE_START + i
        ws.cell(row=r, column=1).value = item["A"]
        ws.cell(row=r, column=2).value = item["B"]

        val_c = to_int_or_str(item["C"])
        cell_c = ws.cell(row=r, column=3)
        cell_c.value = val_c
        if isinstance(val_c, int):
            cell_c.number_format = "0"

        val_d = to_int_or_str(item["D"])
        cell_d = ws.cell(row=r, column=4)
        if val_d is None:
            cell_d.value = None if item["D"] is None else str(item["D"]).strip()
        else:
            cell_d.value = val_d
            if isinstance(val_d, int):
                cell_d.number_format = "0"

    wb.save(output_path)
    wb.close()


class No19UneiTab(UneiTool):
    def __init__(self, master, **kwargs):
        super().__init__(master, "Amazonアマゾン価格自動化追加", "Ready", **kwargs)

        self.ap_update = ctk.StringVar()
        self.ap_template = ctk.StringVar(value=template_path(AUTOMATE_TEMPLATE))
        self.ap_output = ctk.StringVar(value=f"Flat.File.AutomatePricing{today_mmdd()}Update")
        self.na_update = ctk.StringVar()
        self.na_template = ctk.StringVar(value=template_path(SHINKI_TEMPLATE))
        self.na_output = ctk.StringVar(value=f"新規あり{today_mmdd()}")
        self.na_txt_paths = []

        self.tabs, (page_ap, page_na) = self.tabbed_body(["Update → AutomatePricing", "Update + TXT → 新規あり"])
        self._build_ap_tab(page_ap)
        self._build_na_tab(page_na)

    # ============================================================
    # TAB 1: Update → AutomatePricing
    # ============================================================

    def _build_ap_tab(self, page):
        box1 = self.section(page, "1. File Update.xlsx")
        self.file_row(box1, 1, "", self.ap_update, "Browse...", self._ap_browse_update)

        box2 = self.section(page, "2. Template Flat.File.AutomatePricing.xlsx")
        self.file_row(box2, 1, "", self.ap_template, "Browse...", self._ap_browse_template)

        box3 = self.section(page, "3. Mapping")
        self.note(box3, 1, (
            "Update B (product_code)  →  Template A (sku)\n"
            "Update C (下限)          →  Template B (min price)\n"
            "Update D (上限)          →  Template C (max price)\n"
            "Template D = JP  |  E = JPY\n"
            "Update K (delivery_comment)  →  Template F (rule-name)\n"
            "Template G = START\n"
            "Data: Update row 2+  →  Template row 4+  |  UTF-8 tab TXT"
        ))

        box4 = self.section(page, "4. Output file name (no .txt needed)")
        self.value_row(box4, 1, "", self.ap_output, width=0)

        self.run_button(page, "PROCESS → UTF-8 TXT", self._ap_run)

    def _ap_browse_update(self):
        p = filedialog.askopenfilename(
            title="Select Update.xlsx", initialdir=START_DIR, filetypes=[("Excel", "*.xlsx *.xlsm"), ("All", "*.*")],
        )
        if p:
            self.ap_update.set(p)
            self.ap_output.set(f"Flat.File.AutomatePricing{today_mmdd()}Update")

    def _ap_browse_template(self):
        p = filedialog.askopenfilename(
            title="Select Flat.File.AutomatePricing.xlsx", initialdir=START_DIR,
            filetypes=[("Excel", "*.xlsx *.xlsm"), ("All", "*.*")],
        )
        if p:
            self.ap_template.set(p)

    def _ap_run(self):
        update_p = self.ap_update.get().strip()
        template_p = self.ap_template.get().strip()
        name = self.ap_output.get().strip()

        if not update_p or not os.path.isfile(update_p):
            messagebox.showerror("Error", "Please select a valid Update.xlsx file.")
            return
        if not template_p or not os.path.isfile(template_p):
            messagebox.showerror("Error", "Please select Flat.File.AutomatePricing.xlsx template.")
            return
        if not name:
            messagebox.showerror("Error", "Please enter output file name.")
            return
        if name.lower().endswith(".txt"):
            name = name[:-4]

        output_path = os.path.join(os.path.dirname(update_p) or START_DIR, name + ".txt")
        if os.path.exists(output_path):
            if not messagebox.askyesno("Overwrite?", f"File already exists:\n{output_path}\n\nOverwrite?"):
                return

        def work(report):
            report(status="Reading Update.xlsx...")
            data = read_update_for_automate(update_p)
            if not data:
                raise JobWarning("No data rows found in Update (from row 2).")
            report(status=f"Writing {len(data):,} rows → UTF-8 TXT...", progress=50)
            export_automate_txt(template_p, data, output_path)
            return len(data)

        def done(count):
            self.progress_bar.set(1)
            self.status.set(f"Done: {count:,} rows → AutomatePricing TXT")
            messagebox.showinfo("Completed", f"Created:\n{output_path}\n\nRows: {count:,}\nEncoding: UTF-8 (tab)")

        self.run_job(work, done)

    # ============================================================
    # TAB 2: Update + TXT → 新規あり
    # ============================================================

    def _build_na_tab(self, page):
        box1 = self.section(page, "1. File Update.xlsx")
        self.file_row(box1, 1, "", self.na_update, "Browse...", self._na_browse_update)

        box2 = self.section(page, "2. Error TXT files (multiple allowed)")
        self.na_txt_list = FileChecklist(box2, self.na_txt_paths)
        self.na_txt_list.grid(row=1, column=0, columnspan=3, sticky="ew", padx=14)
        buttons = ctk.CTkFrame(box2, fg_color=surface())
        buttons.grid(row=2, column=0, columnspan=3, sticky="w", padx=14, pady=8)
        for text, command in (
            ("Add TXT...", self._na_add_txts),
            ("Remove ticked", self.na_txt_list.remove_ticked),
            ("Clear all", self.na_txt_list.clear),
        ):
            ctk.CTkButton(buttons, text=text, width=110, height=30, corner_radius=8, command=command).pack(side="left", padx=(0, 8))

        box3 = self.section(page, "3. Template 新規あり.xlsx")
        self.file_row(box3, 1, "", self.na_template, "Browse...", self._na_browse_template)

        box4 = self.section(page, "4. Matching & mapping")
        self.note(box4, 1, (
            "MATCH: Update B (product_code) ↔ TXT SKU\n"
            "  → keep #N/A (not found in TXT), skip matched\n"
            "Export #N/A rows → 新規あり.xlsx:\n"
            "  Update A (asin_code)    →  Template A (ASIN)\n"
            "  Update B (product_code) →  Template B (product_code)\n"
            "  Update G (ギリ)         →  Template C (best_price)\n"
            "  Update O (delivery_flg) →  Template D (delivery_flg)\n"
            "Data: Update row 2 → Template row 2  |  Save .xlsx"
        ))

        box5 = self.section(page, "5. Output file name (no .xlsx needed)")
        self.value_row(box5, 1, "", self.na_output, width=0)

        self.run_button(page, "PROCESS → 新規あり.xlsx", self._na_run)

    def _na_browse_update(self):
        p = filedialog.askopenfilename(
            title="Select Update.xlsx", initialdir=START_DIR, filetypes=[("Excel", "*.xlsx *.xlsm"), ("All", "*.*")],
        )
        if p:
            self.na_update.set(p)
            self.na_output.set("新規あり")

    def _na_browse_template(self):
        p = filedialog.askopenfilename(
            title="Select 新規あり.xlsx template", initialdir=START_DIR,
            filetypes=[("Excel", "*.xlsx *.xlsm"), ("All", "*.*")],
        )
        if p:
            self.na_template.set(p)

    def _na_add_txts(self):
        paths = filedialog.askopenfilenames(
            title="Select error TXT files", initialdir=START_DIR, filetypes=[("Text", "*.txt"), ("All", "*.*")],
        )
        self.na_txt_list.add(paths)

    def _na_run(self):
        update_p = self.na_update.get().strip()
        template_p = self.na_template.get().strip()
        name = self.na_output.get().strip()
        txt_paths = list(self.na_txt_paths)

        if not update_p or not os.path.isfile(update_p):
            messagebox.showerror("Error", "Please select a valid Update.xlsx file.")
            return
        if not txt_paths:
            messagebox.showerror("Error", "Please add at least one error TXT file.")
            return
        if not template_p or not os.path.isfile(template_p):
            messagebox.showerror("Error", "Please select 新規あり.xlsx template.")
            return
        if not name:
            messagebox.showerror("Error", "Please enter output file name.")
            return
        if name.lower().endswith(".xlsx"):
            name = name[:-5]

        output_path = os.path.join(os.path.dirname(update_p) or START_DIR, name + ".xlsx")
        if os.path.exists(output_path):
            if not messagebox.askyesno("Overwrite?", f"File already exists:\n{output_path}\n\nOverwrite?"):
                return

        def work(report):
            report(status="Parsing error TXT files...")
            error_skus = parse_error_txts(txt_paths)
            if not error_skus:
                raise JobWarning("No SKUs extracted from TXT files.")

            report(status=f"Finding #N/A: Update B not in TXT ({len(error_skus):,} TXT SKUs)...", progress=30)
            na_rows = read_update_not_in_txt(update_p, error_skus)
            if not na_rows:
                raise JobWarning(
                    f"No #N/A rows.\nTXT SKUs: {len(error_skus):,}\nAll Update product_codes were found in TXT."
                )

            report(status=f"Writing {len(na_rows):,} #N/A rows → 新規あり.xlsx...", progress=60)
            export_shinki(template_p, na_rows, output_path)
            return len(error_skus), len(na_rows)

        def done(result):
            sku_count, na_count = result
            self.progress_bar.set(1)
            self.status.set(f"Done: {na_count:,} #N/A rows → 新規あり")
            messagebox.showinfo(
                "Completed",
                f"Created:\n{output_path}\n\nTXT SKUs: {sku_count:,}\n#N/A (not in TXT): {na_count:,}\nFormat: Excel .xlsx",
            )

        self.run_job(work, done)
