"""No6.Unei: Amazon price automation maintenance (UNEI tab)."""
import csv
import gc
import os
import re
import shutil
from decimal import Decimal, InvalidOperation
from tkinter import filedialog, messagebox

import customtkinter as ctk
from openpyxl import load_workbook

from tabs.unei import START_DIR, FileChecklist, JobWarning, UneiTool, surface, template_path, today_mmdd

AUTOMATE_TEMPLATE = "06.2_Flat.File.AutomatePricing.xlsx"
INVENTORY_TEMPLATE = "06.1_Flat.File.PriceInventory.jp.xlsm"
CHUNK_SIZE = 10000
ANY_SOURCE = [("All files", "*.*"), ("Excel", "*.xlsx *.xlsm"), ("CSV/TXT", "*.csv *.txt *.tsv")]
EXCEL_FIRST = [("Excel", "*.xlsx *.xlsm"), ("All files", "*.*")]

# Automate Pricing
AP_TEMPLATE_SHEET = "価格の自動設定テンプレート"
AP_TEMPLATE_START = 4
AP_SOURCE_START = 2

# STOP Pricing
STOP_TEMPLATE_SHEET = "価格の自動設定テンプレート"
STOP_TEMPLATE_START = 4
STOP_SOURCE_START = 2

# Price Inventory
PI_TEMPLATE_SHEET = "テンプレート"
PI_TEMPLATE_START = 7
PI_SOURCE_START = 2
DEFAULT_SHIPPING = "出品者出荷（デフォルト）"
DELETE_MIN_PRICE = "販売者許可最低価格 (Amazonで販売, JP)を削除する"
DELETE_MAX_PRICE = "販売者許可最大価格 (Amazonで販売, JP)を削除する"


# ============================================================
# TRANSLATIONS
# ============================================================

TEXTS = {
    "en": {
        "window_title": "Amazon Pricing Tools",
        "main_title": "Amazon Pricing Automation Tools",
        "lang_btn": "🇻🇳 Tiếng Việt",
        "status_ready": "Ready",
        "same_folder": "same folder as the source file",

        # Tabs
        "tab_update": "  Update Pricing  ",
        "tab_split": "  Split File  ",
        "tab_stop": "  STOP Pricing  ",
        "tab_inventory": "  Price Inventory  ",
        "tab_match": "  Matching Process  ",

        # Common
        "browse": "Browse...",
        "file_name": "File name:",
        "no_need_txt": "(no need .txt)",
        "default": "Default",
        "missing_file": "Missing file",
        "missing_name": "Missing name",
        "missing_template": "Missing template",
        "error": "Error",
        "completed": "Completed",
        "permission_error": "Permission Error",
        "file_exists": "File already exists",
        "overwrite": "This file already exists:\n\n{path}\n\nOverwrite?",
        "confirm": "Confirm",
        "cancelled": "Cancelled.",
        "error_occurred": "Error occurred.",
        "an_error": "An error occurred",
        "line_must_int": "Line numbers must be integers >= 1.",
        "start_line_must_int": "Start line must be an integer >= 1.",
        "cannot_write": "Cannot write file.\n\nPlease close the XLSM file in Excel and try again.",
        "no_data": "No data found in source.",
        "source_not_exist": "Source file does not exist.",
        "template_not_exist": "Template file does not exist.",
        "sheet_not_found": "Sheet '{sheet}' not found.\n\nAvailable sheets:\n{names}",
        "sheet_not_exist": "Sheet '{sheet}' does not exist.",
        "format_not_supported": "Source format not supported.",
        "encoding_error": "Could not detect file encoding.",

        # Update tab
        "up_box1": "1. Select Files",
        "up_update_file": "Update File:",
        "up_template": "Template:",
        "up_box2": "2. Data Positions",
        "up_source_start": "Update starts from line:",
        "up_template_start": "Template write data from line:",
        "up_default2": "(default 2)",
        "up_default4": "(default 4)",
        "up_box3": "3. Mapping",
        "up_mapping": (
            "Update A → Template A (sku)\n"
            "Update B → Template B (minimum-seller-allowed-price)\n"
            "Update C → Template C (maximum-seller-allowed-price)\n"
            "Update E → Template F (rule-name)\n"
            "Template D = JP  |  E = JPY  |  G = START  |  H, I = empty"
        ),
        "up_box4": "4. Output File Name",
        "up_btn": "PROCESS UPDATE FILE",
        "up_select_update": "Select Update File",
        "up_select_template": "Select Template",
        "up_please_select": "Please select the Update file.",
        "up_not_found": "Update file not found.",
        "up_please_template": "Please select Flat.File.AutomatePricing.xlsx.",
        "up_template_not_found": "Template file not found.",
        "up_please_name": "Please enter the output file name.",
        "up_reading": "Reading Update file...",
        "up_only_rows": "Update file only has {n} rows.",
        "up_reading_template": "Reading template...",
        "up_not_enough_sheets": "Template does not have enough 4 sheets.",
        "up_wrong_sheet": "4th sheet name is incorrect. Expected 「{name}」.\n\n{names}",
        "up_exporting": "Exporting UTF-8...",
        "up_done": "Done: {n:,} rows",
        "up_created": "File created:\n\n{path}\n\nData rows: {n:,}\n",

        # Stop tab
        "st_box1": "1. Select Files",
        "st_data_file": "Data File:",
        "st_template": "Template:",
        "st_box2": "2. Starting Lines",
        "st_source_start": "Data file - start from line:",
        "st_template_start": "Template - write data from line:",
        "st_default2": "Default: 2",
        "st_default4": "Default: 4",
        "st_box3": "3. STOP Mapping",
        "st_mapping": (
            "Column B (product code) → Template column A (sku)\n"
            "Template column D (country-code) = JP\n"
            "Template column G (rule-action) = STOP\n"
            "Template columns B, C, E, F, H, I left empty."
        ),
        "st_box4": "4. Output File Name",
        "st_btn": "CREATE STOP FILE",
        "st_select_source": "Select Data File",
        "st_select_template": "Select Template File",
        "st_please_select": "Please select the data file.",
        "st_not_found": "Data file not found.",
        "st_please_template": "Please select the template file.",
        "st_template_not_found": "Template file not found.",
        "st_please_name": "Please enter the output file name.",
        "st_reading": "Reading data file...",
        "st_only_rows": "Data file only has {n:,} rows.",
        "st_checking": "Checking template...",
        "st_not_enough_sheets": "Template does not have enough 4 sheets.",
        "st_wrong_sheet": "4th sheet must be named:\n{name}\n\n{names}",
        "st_creating": "Creating STOP file...",
        "st_done": "Done: {n:,} product codes",
        "st_created": "File created:\n\n{path}\n\nProduct codes: {n:,}\n",

        # Inventory tab
        "pi_box1": "1. SOURCE FILE",
        "pi_data_file": "Data File:",
        "pi_box2": "2. TEMPLATE",
        "pi_template_xlsm": "Template .xlsm:",
        "pi_box3": "3. SETTINGS",
        "pi_start_line": "Source start line:",
        "pi_template_sheet": "Template sheet:",
        "pi_box4": "4. MAPPING",
        "pi_mapping": (
            "Source B → Template A : Product Code / SKU\n"
            "Source E → Template G : Price\n"
            "Price = 0 → B=Seller Fulfilled (Default), C=0, D=30\n"
            "Price ≠ 0 → B/C/D empty, G=price\n"
            "Template I → Delete min price  |  J → Delete max price\n"
            "Sort price → HIGH → LOW  |  Price output → INTEGER"
        ),
        "pi_box5": "5. OUTPUT",
        "pi_btn": "EXPORT .XLSM FILE",
        "pi_select_source": "Select Source File",
        "pi_select_template": "Select Template XLSM",
        "pi_source_selected": "Source file selected",
        "pi_template_selected": "Template selected",
        "pi_missing_source": "Missing Source",
        "pi_please_source": "Please select the source file.",
        "pi_missing_template": "Missing Template",
        "pi_please_template": "Please select the template .xlsm.",
        "pi_reading_excel": "Reading source Excel...",
        "pi_reading_txt": "Reading source TXT/CSV...",
        "pi_sorting": "Sorting prices...",
        "pi_creating": "Creating XLSM file...",
        "pi_clearing": "Clearing old data...",
        "pi_writing": "Writing data...",
        "pi_saving": "Saving XLSM file...",
        "pi_done_status": "Completed!",
        "pi_step1": "Step 1/4: Reading source...",
        "pi_step2": "Step 2/4: Checking template...",
        "pi_step3": "Step 3/4: Processing {n:,} rows...",
        "pi_step4": "Step 4/4: Exporting XLSM...",
        "pi_exported": "File exported successfully!\n\nFile:\n{path}\n\nRows: {n:,}",

        # Report tab

        # Split tab
        
        # Matching Process tab
        "tab_match": "  Matching Process  ",
        "mp_box1": "1. Update.xlsx File",
        "mp_update_file": "Update File:",
        "mp_box2": "2. Error TXT Files (multiple allowed)",
        "mp_add_txt": "Add TXT...",
        "mp_remove_txt": "Remove selected",
        "mp_clear_txt": "Clear all",
        "mp_box3": "3. Templates",
        "mp_auto_tpl": "AutomatePricing:",
        "mp_inv_tpl": "PriceInventory:",
        "mp_box4": "4. Mapping",
        "mp_mapping": (
            "Match SKUs from error TXT with Update.xlsx\n"
            "AutomatePricing: A=sku, B=min, C=max, D=JP, E=JPY, F=rule, G=START\n"
            "PriceInventory: A=sku, G=sell price, I=min, J=max (integers, no .0)"
        ),
        "mp_btn": "RUN MATCHING PROCESS",
        "mp_select_update": "Select Update.xlsx",
        "mp_select_txt": "Select Error TXT files",
        "mp_select_auto": "Select AutomatePricing template",
        "mp_select_inv": "Select PriceInventory template",
        "mp_please_update": "Please select a valid Update.xlsx file.",
        "mp_please_txt": "Please select at least one error TXT file.",
        "mp_please_auto": "AutomatePricing template not found.",
        "mp_please_inv": "PriceInventory template not found.",
        "mp_no_sku": "No SKUs extracted from TXT files.",
        "mp_no_match": "No SKUs matched between TXT and Update.",
        "mp_parsing": "Parsing error TXT files...",
        "mp_loading": "Loading Update.xlsx...",
        "mp_matching": "Matching SKUs...",
        "mp_filling_auto": "Filling AutomatePricing...",
        "mp_filling_inv": "Filling PriceInventory...",
        "mp_done": "Done: {n:,} matched SKUs",
        "mp_result": (
            "Matching completed!\n\n"
            "Matched: {matched:,} SKUs\n"
            "Not found in Update: {not_found:,}\n\n"
            "TXT: {txt}\n"
            "XLSM: {xlsm}"
        ),

        "sp_box1": "1. Select Source File",
        "sp_box2": "2. Split Start Line",
        "sp_start_from": "Start from line:",
        "sp_example": "Example: 4 → lines 1-3 kept in all output files",
        "sp_box3": "3. Output File Name",
        "sp_box4": "Info",
        "sp_info": (
            "• Max {chunk:,} DATA rows per file\n"
            "• TITLE lines above are kept in every output file\n"
            "• Save folder: {folder}"
        ),
        "sp_btn": "SPLIT FILE",
        "sp_select": "Select Source File",
        "sp_please_select": "Please select the source file.",
        "sp_not_found": "Source file not found.",
        "sp_please_name": "Please enter the output file name.",
        "sp_reading": "Reading file...",
        "sp_only_rows": "File only has {n:,} rows.\nYou entered start line: {start}",
        "sp_confirm_msg": (
            "Total rows: {total:,}\n"
            "Split start line: {start:,}\n"
            "Title rows: {title:,}\n"
            "Data rows: {data:,}\n"
            "Files to create: {files:,}\n\n"
            "Each file: max {chunk:,} data rows\n\nContinue?"
        ),
        "sp_creating": "Creating files...",
        "sp_creating_status": "Creating: {i}/{total} → {rows:,} rows",
        "sp_done": "Done: {n:,} files",
        "sp_completed": (
            "SPLIT COMPLETED!\n\n"
            "Total rows: {total:,}\n"
            "Title: {title:,}\n"
            "Data: {data:,}\n"
            "Files: {files:,}\n\n"
            "Saved to:\n{folder}"
        ),
    },
    "vi": {
        "window_title": "Amazon Pricing Tools",
        "main_title": "Amazon価格自動化メンテ",
        "lang_btn": "🇬🇧 English",
        "status_ready": "Sẵn sàng",
        "same_folder": "cùng thư mục với file nguồn",

        # Tabs
        "tab_update": "  Update Pricing  ",
        "tab_split": "  Split File  ",
        "tab_stop": "  STOP Pricing  ",
        "tab_inventory": "  Price Inventory  ",
        "tab_match": "  Matching Process  ",

        # Common
        "browse": "Chọn...",
        "file_name": "Tên file:",
        "no_need_txt": "(không cần .txt)",
        "default": "Mặc định",
        "missing_file": "Thiếu file",
        "missing_name": "Thiếu tên",
        "missing_template": "Thiếu template",
        "error": "Lỗi",
        "completed": "Hoàn thành",
        "permission_error": "Lỗi quyền truy cập",
        "file_exists": "File đã tồn tại",
        "overwrite": "File này đã tồn tại:\n\n{path}\n\nGhi đè?",
        "confirm": "Xác nhận",
        "cancelled": "Đã hủy.",
        "error_occurred": "Có lỗi.",
        "an_error": "Đã xảy ra lỗi",
        "line_must_int": "Line phải là số nguyên >= 1.",
        "start_line_must_int": "Dòng bắt đầu phải là số nguyên >= 1.",
        "cannot_write": "Không thể ghi file.\n\nHãy đóng file XLSM trong Excel rồi chạy lại.",
        "no_data": "Không tìm thấy dữ liệu trong source.",
        "source_not_exist": "Source file không tồn tại.",
        "template_not_exist": "Template file không tồn tại.",
        "sheet_not_found": "Không tìm thấy sheet '{sheet}'.\n\nSheet hiện có:\n{names}",
        "sheet_not_exist": "Sheet '{sheet}' không tồn tại.",
        "format_not_supported": "Định dạng source không được hỗ trợ.",
        "encoding_error": "Không đọc được encoding của file.",

        # Update tab
        "up_box1": "1. Chọn file",
        "up_update_file": "File Update:",
        "up_template": "Template:",
        "up_box2": "2. Vị trí dữ liệu",
        "up_source_start": "Update bắt đầu từ line:",
        "up_template_start": "Template ghi data từ line:",
        "up_default2": "(mặc định 2)",
        "up_default4": "(mặc định 4)",
        "up_box3": "3. Mapping",
        "up_mapping": (
            "Update A → Template A (sku)\n"
            "Update B → Template B (minimum-seller-allowed-price)\n"
            "Update C → Template C (maximum-seller-allowed-price)\n"
            "Update E → Template F (rule-name)\n"
            "Template D = JP  |  E = JPY  |  G = START  |  H, I = trống"
        ),
        "up_box4": "4. Tên file output",
        "up_btn": "XỬ LÝ FILE UPDATE",
        "up_select_update": "Chọn file Update",
        "up_select_template": "Chọn template",
        "up_please_select": "Hãy chọn file Update.",
        "up_not_found": "Không tìm thấy file Update.",
        "up_please_template": "Hãy chọn file Flat.File.AutomatePricing.xlsx.",
        "up_template_not_found": "Không tìm thấy file template.",
        "up_please_name": "Hãy nhập tên file output.",
        "up_reading": "Đang đọc file Update...",
        "up_only_rows": "Update chỉ có {n} dòng.",
        "up_reading_template": "Đang đọc template...",
        "up_not_enough_sheets": "Template không có đủ 4 sheet.",
        "up_wrong_sheet": "Sheet thứ 4 không đúng tên 「{name}」.\n\n{names}",
        "up_exporting": "Đang xuất UTF-8...",
        "up_done": "Hoàn thành: {n:,} dòng",
        "up_created": "Đã tạo file:\n\n{path}\n\nSố dòng dữ liệu: {n:,}\n",

        # Stop tab
        "st_box1": "1. Chọn file",
        "st_data_file": "File dữ liệu:",
        "st_template": "Template:",
        "st_box2": "2. Dòng bắt đầu",
        "st_source_start": "File dữ liệu - lấy từ line:",
        "st_template_start": "Template - ghi data từ line:",
        "st_default2": "Mặc định: 2",
        "st_default4": "Mặc định: 4",
        "st_box3": "3. STOP Mapping",
        "st_mapping": (
            "Cột B (product code) → Template cột A (sku)\n"
            "Template cột D (country-code) = JP\n"
            "Template cột G (rule-action) = STOP\n"
            "Các cột B, C, E, F, H, I của template để trống."
        ),
        "st_box4": "4. Tên file output",
        "st_btn": "TẠO FILE STOP",
        "st_select_source": "Chọn file dữ liệu",
        "st_select_template": "Chọn file template",
        "st_please_select": "Hãy chọn file dữ liệu.",
        "st_not_found": "Không tìm thấy file dữ liệu.",
        "st_please_template": "Hãy chọn file template.",
        "st_template_not_found": "Không tìm thấy file template.",
        "st_please_name": "Hãy nhập tên file output.",
        "st_reading": "Đang đọc file dữ liệu...",
        "st_only_rows": "File dữ liệu chỉ có {n:,} dòng.",
        "st_checking": "Đang kiểm tra template...",
        "st_not_enough_sheets": "Template không có đủ 4 sheet.",
        "st_wrong_sheet": "Sheet thứ 4 phải có tên:\n{name}\n\n{names}",
        "st_creating": "Đang tạo file STOP...",
        "st_done": "Hoàn thành: {n:,} product code",
        "st_created": "Đã tạo file:\n\n{path}\n\nSố product code: {n:,}\n",

        # Inventory tab
        "pi_box1": "1. SOURCE FILE",
        "pi_data_file": "File dữ liệu:",
        "pi_box2": "2. TEMPLATE",
        "pi_template_xlsm": "Template .xlsm:",
        "pi_box3": "3. CÀI ĐẶT",
        "pi_start_line": "Dòng bắt đầu Source:",
        "pi_template_sheet": "Template sheet:",
        "pi_box4": "4. MAPPING",
        "pi_mapping": (
            "Source B → Template A : Product Code / SKU\n"
            "Source E → Template G : Price\n"
            "Price = 0 → B=出品者出荷（デフォルト）, C=0, D=30\n"
            "Price ≠ 0 → B/C/D trống, G=giá\n"
            "Template I → Xóa giá tối thiểu  |  J → Xóa giá tối đa\n"
            "Sort price → CAO → THẤP  |  Price output → SỐ NGUYÊN"
        ),
        "pi_box5": "5. OUTPUT",
        "pi_btn": "XUẤT FILE .XLSM",
        "pi_select_source": "Chọn Source File",
        "pi_select_template": "Chọn Template XLSM",
        "pi_source_selected": "Đã chọn source file",
        "pi_template_selected": "Đã chọn template",
        "pi_missing_source": "Thiếu Source",
        "pi_please_source": "Hãy chọn source file.",
        "pi_missing_template": "Thiếu Template",
        "pi_please_template": "Hãy chọn template .xlsm.",
        "pi_reading_excel": "Đang đọc source Excel...",
        "pi_reading_txt": "Đang đọc source TXT/CSV...",
        "pi_sorting": "Đang sắp xếp giá...",
        "pi_creating": "Đang tạo file XLSM...",
        "pi_clearing": "Đang xóa dữ liệu cũ...",
        "pi_writing": "Đang ghi dữ liệu...",
        "pi_saving": "Đang lưu file XLSM...",
        "pi_done_status": "Hoàn thành!",
        "pi_step1": "Bước 1/4: Đọc source...",
        "pi_step2": "Bước 2/4: Kiểm tra template...",
        "pi_step3": "Bước 3/4: Xử lý {n:,} dòng...",
        "pi_step4": "Bước 4/4: Xuất XLSM...",
        "pi_exported": "Đã xuất file thành công!\n\nFile:\n{path}\n\nSố dòng: {n:,}",

        # Report tab

        # Split tab
        
        # Matching Process tab
        "tab_match": "  Matching Process  ",
        "mp_box1": "1. File Update.xlsx",
        "mp_update_file": "File Update:",
        "mp_box2": "2. File TXT lỗi (có thể chọn nhiều)",
        "mp_add_txt": "Thêm TXT...",
        "mp_remove_txt": "Xóa chọn",
        "mp_clear_txt": "Xóa hết",
        "mp_box3": "3. Template",
        "mp_auto_tpl": "AutomatePricing:",
        "mp_inv_tpl": "PriceInventory:",
        "mp_box4": "4. Mapping",
        "mp_mapping": (
            "Ghép SKU từ TXT lỗi với Update.xlsx\n"
            "AutomatePricing: A=sku, B=min, C=max, D=JP, E=JPY, F=rule, G=START\n"
            "PriceInventory: A=sku, G=giá bán, I=min, J=max (số nguyên, không .0)"
        ),
        "mp_btn": "CHẠY MATCHING PROCESS",
        "mp_select_update": "Chọn Update.xlsx",
        "mp_select_txt": "Chọn file TXT lỗi",
        "mp_select_auto": "Chọn template AutomatePricing",
        "mp_select_inv": "Chọn template PriceInventory",
        "mp_please_update": "Hãy chọn file Update.xlsx hợp lệ.",
        "mp_please_txt": "Hãy chọn ít nhất 1 file TXT lỗi.",
        "mp_please_auto": "Không tìm thấy template AutomatePricing.",
        "mp_please_inv": "Không tìm thấy template PriceInventory.",
        "mp_no_sku": "Không extract được SKU nào từ file TXT.",
        "mp_no_match": "Không có SKU nào match giữa TXT và Update.",
        "mp_parsing": "Đang đọc file TXT lỗi...",
        "mp_loading": "Đang đọc Update.xlsx...",
        "mp_matching": "Đang ghép SKU...",
        "mp_filling_auto": "Đang tạo AutomatePricing...",
        "mp_filling_inv": "Đang tạo PriceInventory...",
        "mp_done": "Hoàn thành: {n:,} SKU matched",
        "mp_result": (
            "Matching xong!\n\n"
            "Matched: {matched:,} SKUs\n"
            "Không có trong Update: {not_found:,}\n\n"
            "TXT: {txt}\n"
            "XLSM: {xlsm}"
        ),

        "sp_box1": "1. Chọn file nguồn",
        "sp_box2": "2. Dòng bắt đầu tách",
        "sp_start_from": "Bắt đầu từ dòng:",
        "sp_example": "Ví dụ: 4 → dòng 1-3 được giữ nguyên trong tất cả file",
        "sp_box3": "3. Tên file output",
        "sp_box4": "Thông tin",
        "sp_info": (
            "• Mỗi file tối đa {chunk:,} dòng DATA\n"
            "• Các dòng TITLE phía trên được giữ nguyên ở mọi file\n"
            "• Thư mục lưu: {folder}"
        ),
        "sp_btn": "TÁCH FILE",
        "sp_select": "Chọn file nguồn",
        "sp_please_select": "Hãy chọn file nguồn.",
        "sp_not_found": "Không tìm thấy file nguồn.",
        "sp_please_name": "Hãy nhập tên file output.",
        "sp_reading": "Đang đọc file...",
        "sp_only_rows": "File chỉ có {n:,} dòng.\nBạn nhập dòng bắt đầu: {start}",
        "sp_confirm_msg": (
            "Tổng số dòng: {total:,}\n"
            "Dòng bắt đầu tách: {start:,}\n"
            "Số dòng title: {title:,}\n"
            "Số dòng data: {data:,}\n"
            "Số file sẽ tạo: {files:,}\n\n"
            "Mỗi file: tối đa {chunk:,} dòng data\n\nTiếp tục?"
        ),
        "sp_creating": "Đang tạo file...",
        "sp_creating_status": "Đang tạo: {i}/{total} → {rows:,} dòng",
        "sp_done": "Hoàn thành: {n:,} file",
        "sp_completed": (
            "ĐÃ TÁCH XONG!\n\n"
            "Tổng dòng: {total:,}\n"
            "Title: {title:,}\n"
            "Data: {data:,}\n"
            "Số file: {files:,}\n\n"
            "Lưu tại:\n{folder}"
        ),
    },
}


def t(key, lang="en", **kwargs):
    """Get translated text."""
    text = TEXTS.get(lang, TEXTS["en"]).get(key, key)
    if kwargs:
        try:
            return text.format(**kwargs)
        except (KeyError, ValueError):
            return text
    return text


# ============================================================
# HELPERS
# ============================================================

def value_to_text(value):
    if value is None:
        return ""
    return str(value)


def price_number(value):
    if value is None:
        return Decimal("0")
    if isinstance(value, int):
        return Decimal(value)
    if isinstance(value, float):
        return Decimal(str(value))
    text = str(value).strip().replace(",", "")
    if not text:
        return Decimal("0")
    try:
        return Decimal(text)
    except (InvalidOperation, ValueError, TypeError):
        return Decimal("0")


def format_price(value):
    if value is None:
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(value)
    if isinstance(value, Decimal):
        return int(value)
    text = str(value).strip().replace(",", "")
    if not text:
        return None
    try:
        return int(Decimal(text))
    except (InvalidOperation, ValueError, TypeError):
        return None


def read_any_file(path, start_line=1):
    """Read Excel / CSV / TXT → list of rows (list of lists)."""
    ext = os.path.splitext(path)[1].lower()

    if ext in [".xlsx", ".xlsm"]:
        wb = load_workbook(path, read_only=True, data_only=True)
        ws = wb.active
        rows = [list(r) for r in ws.iter_rows(values_only=True)]
        wb.close()
        return rows

    encodings = ["utf-8-sig", "utf-8", "utf-16", "cp932", "shift_jis", "cp1252"]
    for enc in encodings:
        try:
            with open(path, "r", encoding=enc, newline="") as f:
                sample = f.read(4096)
                f.seek(0)
                try:
                    dialect = csv.Sniffer().sniff(sample, delimiters="\t,;")
                except csv.Error:
                    dialect = csv.excel_tab
                return [list(r) for r in csv.reader(f, dialect)]
        except (UnicodeDecodeError, UnicodeError):
            continue
    raise ValueError(t("encoding_error"))


# ============================================================
# WORK: each runs in a background thread, and touches no widget
# ============================================================

def process_update(update, template, source_start, template_start, output_file, lang, report):
    report(status=t("up_reading", lang))
    source_rows = read_any_file(update)
    if source_start > len(source_rows):
        raise ValueError(t("up_only_rows", lang, n=len(source_rows)))

    data_rows = source_rows[source_start - 1:]
    mapped = []
    for row in data_rows:
        if len(row) < 5:
            continue
        a, b, c, e = row[0], row[1], row[2], row[4]
        if all(v is None or str(v).strip() == "" for v in [a, b, c, e]):
            continue
        mapped.append([a, b, c, e])

    report(status=t("up_reading_template", lang), progress=40)
    wb = load_workbook(template, read_only=True, data_only=True)
    if len(wb.sheetnames) < 4:
        wb.close()
        raise ValueError(t("up_not_enough_sheets", lang))
    if wb.sheetnames[3] != AP_TEMPLATE_SHEET:
        names = "\n".join(f"Sheet {i+1}: {n}" for i, n in enumerate(wb.sheetnames))
        wb.close()
        raise ValueError(t("up_wrong_sheet", lang, name=AP_TEMPLATE_SHEET, names=names))

    ws = wb.worksheets[3]
    template_top = [
        list(row) for row in ws.iter_rows(min_row=1, max_row=template_start - 1, values_only=True)
    ]
    wb.close()

    report(status=t("up_exporting", lang), progress=70)
    with open(output_file, "w", encoding="utf-8", newline="") as f:
        for row in template_top:
            f.write("\t".join("" if v is None else str(v) for v in row) + "\n")
        for a, b, c, e in mapped:
            output_row = [a, b, c, "JP", "JPY", e, "START", "", ""]
            f.write("\t".join("" if v is None else str(v) for v in output_row) + "\n")
    return len(mapped)


def process_stop(source, template, source_start, template_start, output_file, lang, report):
    report(status=t("st_reading", lang))
    rows = read_any_file(source)
    if source_start > len(rows):
        raise ValueError(t("st_only_rows", lang, n=len(rows)))

    data_rows = rows[source_start - 1:]
    product_codes = []
    for row in data_rows:
        if len(row) < 2:
            continue
        pc = row[1]
        if pc is None:
            continue
        pc = str(pc).strip()
        if pc:
            product_codes.append(pc)

    report(status=t("st_checking", lang), progress=40)
    wb = load_workbook(template, read_only=True, data_only=True)
    if len(wb.sheetnames) < 4:
        wb.close()
        raise ValueError(t("st_not_enough_sheets", lang))
    if wb.sheetnames[3] != STOP_TEMPLATE_SHEET:
        names = "\n".join(f"Sheet {i+1}: {n}" for i, n in enumerate(wb.sheetnames))
        wb.close()
        raise ValueError(t("st_wrong_sheet", lang, name=STOP_TEMPLATE_SHEET, names=names))

    ws = wb.worksheets[3]
    template_header = [
        list(row) for row in ws.iter_rows(min_row=1, max_row=template_start - 1, values_only=True)
    ]
    wb.close()

    report(status=t("st_creating", lang), progress=70)
    with open(output_file, "w", encoding="utf-8", newline="") as f:
        for row in template_header:
            f.write("\t".join(value_to_text(v) for v in row) + "\n")
        for pc in product_codes:
            output_row = [pc, "", "", "JP", "", "", "STOP", "", ""]
            f.write("\t".join(output_row) + "\n")
    return len(product_codes)


def pi_read_source(file_path, start_line, lang, report):
    ext = os.path.splitext(file_path)[1].lower()

    if ext in [".xlsx", ".xlsm"]:
        report(status=t("pi_reading_excel", lang))
        wb = load_workbook(file_path, read_only=True, data_only=True)
        ws = wb.active
        rows = []
        for excel_row in ws.iter_rows(min_row=start_line, values_only=True):
            if not excel_row:
                continue
            product_code = excel_row[1] if len(excel_row) > 1 else None
            price = excel_row[4] if len(excel_row) > 4 else None
            if product_code is None:
                continue
            product_code = str(product_code).strip()
            if not product_code:
                continue
            rows.append({"product_code": product_code, "price": price_number(price)})
        wb.close()
        return rows

    elif ext in [".txt", ".csv"]:
        report(status=t("pi_reading_txt", lang))
        all_rows = read_any_file(file_path)
        data_rows = all_rows[start_line - 1:]
        rows = []
        for row in data_rows:
            if len(row) < 2:
                continue
            product_code = str(row[1]).strip()
            if not product_code:
                continue
            price = row[4] if len(row) > 4 else ""
            rows.append({"product_code": product_code, "price": price_number(price)})
        return rows
    else:
        raise Exception(t("format_not_supported", lang))


def pi_create_output_rows(source_rows, lang, report):
    report(status=t("pi_sorting", lang))
    source_rows.sort(key=lambda x: x["price"], reverse=True)
    output_rows = []
    total = len(source_rows)

    for index, item in enumerate(source_rows, start=1):
        price_decimal = item["price"]
        price_int = format_price(price_decimal)
        if price_int is None:
            price_int = 0

        if price_decimal == Decimal("0"):
            row = {
                "A": item["product_code"],
                "B": DEFAULT_SHIPPING,
                "C": 0,
                "D": 30,
                "G": None,
                "I": DELETE_MIN_PRICE,
                "J": DELETE_MAX_PRICE
            }
        else:
            row = {
                "A": item["product_code"],
                "B": None,
                "C": None,
                "D": None,
                "G": price_int,
                "I": DELETE_MIN_PRICE,
                "J": DELETE_MAX_PRICE
            }
        output_rows.append(row)

        if total > 0 and index % 100 == 0:
            report(progress=(index / total) * 30)

    return output_rows


def pi_export_xlsm(template_file, output_file, output_rows, lang, report):
    report(status=t("pi_creating", lang))
    shutil.copy2(template_file, output_file)
    report(progress=40)

    wb = load_workbook(output_file, keep_vba=True)
    if PI_TEMPLATE_SHEET not in wb.sheetnames:
        wb.close()
        raise Exception(t("sheet_not_exist", lang, sheet=PI_TEMPLATE_SHEET))

    ws = wb[PI_TEMPLATE_SHEET]

    report(status=t("pi_clearing", lang))
    max_row = ws.max_row
    if max_row >= PI_TEMPLATE_START:
        for row in ws.iter_rows(min_row=PI_TEMPLATE_START, max_row=max_row, min_col=1, max_col=10):
            for cell in row:
                cell.value = None

    report(status=t("pi_writing", lang), progress=55)
    total = len(output_rows)

    for index, item in enumerate(output_rows):
        excel_row = PI_TEMPLATE_START + index

        ws.cell(row=excel_row, column=1).value = item["A"]
        ws.cell(row=excel_row, column=2).value = item["B"]

        cell_c = ws.cell(row=excel_row, column=3)
        cell_c.value = item["C"]
        if item["C"] is not None:
            cell_c.number_format = "0"

        cell_d = ws.cell(row=excel_row, column=4)
        cell_d.value = item["D"]
        if item["D"] is not None:
            cell_d.number_format = "0"

        cell_g = ws.cell(row=excel_row, column=7)
        if item["G"] is None:
            cell_g.value = None
        else:
            cell_g.value = int(item["G"])
            cell_g.number_format = "0"

        ws.cell(row=excel_row, column=9).value = item["I"]
        ws.cell(row=excel_row, column=10).value = item["J"]

        if total > 0 and index % 100 == 0:
            report(progress=55 + ((index + 1) / total) * 40)

    report(status=t("pi_saving", lang))
    wb.save(output_file)
    wb.close()


def process_inventory(source_file, template_file, start_line, output_file, lang, report):
    report(status=t("pi_step1", lang))
    source_rows = pi_read_source(source_file, start_line, lang, report)
    if not source_rows:
        raise Exception(t("no_data", lang))
    report(progress=20)

    report(status=t("pi_step2", lang))
    wb = load_workbook(template_file, read_only=True, keep_vba=True)
    if PI_TEMPLATE_SHEET not in wb.sheetnames:
        names = "\n".join(wb.sheetnames)
        wb.close()
        raise Exception(t("sheet_not_found", lang, sheet=PI_TEMPLATE_SHEET, names=names))
    wb.close()
    report(progress=30)

    report(status=t("pi_step3", lang, n=len(source_rows)))
    output_rows = pi_create_output_rows(source_rows, lang, report)

    report(status=t("pi_step4", lang))
    pi_export_xlsm(template_file, output_file, output_rows, lang, report)
    return len(output_rows)


def mp_parse_txt_skus(txt_paths):
    """Extract unique SKUs from Amazon error TXT files."""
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
            data_start = 5  # line 6 (0-indexed 5)

        for line in content[data_start:]:
            line = line.strip()
            if not line:
                continue
            parts = re.split(r"\t+|\s{2,}", line)
            if len(parts) < 2:
                parts = line.split()
            if len(parts) >= 2:
                candidate = parts[1].strip()
                if candidate and re.match(r"^[A-Za-z0-9\-_]+$", candidate):
                    skus.add(candidate)
    return skus


def mp_load_update(xlsx_path):
    """Load Update.xlsx → list of dicts keyed by product_code."""
    wb = load_workbook(xlsx_path, read_only=True, data_only=True)
    ws = wb.active
    rows = list(ws.iter_rows(values_only=True))
    wb.close()
    if not rows:
        return []

    # Find header row
    header = [str(c).strip() if c is not None else "" for c in rows[0]]
    col_map = {}
    wanted = {
        "product_code": ["product_code", "sku", "SKU"],
        "下限価格": ["下限価格", "min_price", "minimum"],
        "上限価格": ["上限価格", "max_price", "maximum"],
        "販売価格": ["販売価格", "sell_price", "price"],
        "新ルール名": ["新ルール名", "rule_name", "rule"],
    }
    for key, aliases in wanted.items():
        for i, h in enumerate(header):
            if h in aliases or any(a.lower() == h.lower() for a in aliases):
                col_map[key] = i
                break

    if "product_code" not in col_map:
        # Fallback: assume columns by position from original mapping
        # product_code, 下限価格, 上限価格, 販売価格, 新ルール名 somewhere
        for i, h in enumerate(header):
            if "product" in h.lower() or h.lower() == "sku":
                col_map["product_code"] = i
                break
        if "product_code" not in col_map and len(header) > 0:
            col_map["product_code"] = 0

    data = []
    for row in rows[1:]:
        if not row:
            continue
        idx = col_map.get("product_code", 0)
        if idx >= len(row) or row[idx] is None:
            continue
        sku = str(row[idx]).strip()
        if not sku or sku.lower() == "nan":
            continue

        def get_col(name, default=None):
            i = col_map.get(name)
            if i is None or i >= len(row):
                return default
            return row[i]

        data.append({
            "product_code": sku,
            "下限価格": get_col("下限価格"),
            "上限価格": get_col("上限価格"),
            "販売価格": get_col("販売価格"),
            "新ルール名": get_col("新ルール名"),
        })
    return data


def mp_to_int(value):
    """Convert to integer without trailing .0; return None if empty."""
    if value is None:
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(value)
    text = str(value).strip().replace(",", "")
    if not text or text.lower() == "nan":
        return None
    try:
        return int(Decimal(text))
    except (InvalidOperation, ValueError, TypeError):
        return None


def mp_fill_automate_txt(template_path_, matched, output_path, lang):
    """Write AutomatePricing as UTF-8 tab TXT. Keep template header rows 1-3."""
    wb = load_workbook(template_path_, read_only=True, data_only=True)
    sheet_name = AP_TEMPLATE_SHEET
    if sheet_name not in wb.sheetnames:
        sheet_name = wb.sheetnames[-1] if wb.sheetnames else None
    if sheet_name is None:
        wb.close()
        raise Exception(t("sheet_not_exist", lang, sheet=AP_TEMPLATE_SHEET))
    ws = wb[sheet_name]
    headers = [
        list(row)
        for row in ws.iter_rows(min_row=1, max_row=AP_TEMPLATE_START - 1, values_only=True)
    ]
    wb.close()

    with open(output_path, "w", encoding="utf-8", newline="") as f:
        for row in headers:
            f.write("\t".join("" if v is None else str(v) for v in row) + "\n")
        for item in matched:
            min_p = mp_to_int(item["下限価格"])
            max_p = mp_to_int(item["上限価格"])
            rule = item["新ルール名"]
            output_row = [
                item["product_code"],
                "" if min_p is None else str(min_p),
                "" if max_p is None else str(max_p),
                "JP",
                "JPY",
                "" if rule is None else str(rule),
                "START",
                "",
                "",
            ]
            f.write("\t".join(output_row) + "\n")


def mp_fill_inventory_xlsm(template_path_, matched, output_path, lang):
    """Write PriceInventory xlsm with integer prices (no .0)."""
    shutil.copy2(template_path_, output_path)
    wb = load_workbook(output_path, keep_vba=True)
    if PI_TEMPLATE_SHEET not in wb.sheetnames:
        wb.close()
        raise Exception(t("sheet_not_exist", lang, sheet=PI_TEMPLATE_SHEET))
    ws = wb[PI_TEMPLATE_SHEET]

    max_row = ws.max_row
    if max_row >= PI_TEMPLATE_START:
        for row in ws.iter_rows(
            min_row=PI_TEMPLATE_START, max_row=max_row, min_col=1, max_col=10
        ):
            for cell in row:
                cell.value = None

    for index, item in enumerate(matched):
        excel_row = PI_TEMPLATE_START + index
        ws.cell(row=excel_row, column=1).value = item["product_code"]

        sell_p = mp_to_int(item["販売価格"])
        min_p = mp_to_int(item["下限価格"])
        max_p = mp_to_int(item["上限価格"])

        cell_g = ws.cell(row=excel_row, column=7)
        if sell_p is not None:
            cell_g.value = sell_p
            cell_g.number_format = "0"
        else:
            cell_g.value = None

        cell_i = ws.cell(row=excel_row, column=9)
        if min_p is not None:
            cell_i.value = min_p
            cell_i.number_format = "0"
        else:
            cell_i.value = None

        cell_j = ws.cell(row=excel_row, column=10)
        if max_p is not None:
            cell_j.value = max_p
            cell_j.number_format = "0"
        else:
            cell_j.value = None

    wb.save(output_path)
    wb.close()


def process_match(update_p, txt_paths, auto_tpl, inv_tpl, out_txt, out_xlsm, lang, report):
    report(status=t("mp_parsing", lang))
    error_skus = mp_parse_txt_skus(txt_paths)
    if not error_skus:
        raise JobWarning(t("mp_no_sku", lang))

    report(status=t("mp_loading", lang), progress=20)
    update_data = mp_load_update(update_p)

    report(status=t("mp_matching", lang), progress=40)
    matched = [r for r in update_data if r["product_code"] in error_skus]
    not_found = len(error_skus) - len(matched)
    if not matched:
        raise JobWarning(t("mp_no_match", lang))

    report(status=t("mp_filling_auto", lang), progress=55)
    mp_fill_automate_txt(auto_tpl, matched, out_txt, lang)

    report(status=t("mp_filling_inv", lang), progress=70)
    mp_fill_inventory_xlsm(inv_tpl, matched, out_xlsm, lang)
    return len(matched), not_found


def split_write(titles, data, output_folder, output_name, lang, report):
    number_of_files = (len(data) + CHUNK_SIZE - 1) // CHUNK_SIZE
    report(status=t("sp_creating", lang))
    for file_index, start_index in enumerate(range(0, len(data), CHUNK_SIZE), start=1):
        part = data[start_index: start_index + CHUNK_SIZE]
        output_file = os.path.join(output_folder, f"{output_name}_{file_index}.txt")

        with open(output_file, "w", encoding="utf-8", newline="") as f:
            for row in titles:
                f.write("\t".join("" if x is None else str(x) for x in row) + "\n")
            for row in part:
                f.write("\t".join("" if x is None else str(x) for x in row) + "\n")

        report(
            status=t("sp_creating_status", lang, i=file_index, total=number_of_files, rows=len(part)),
            progress=file_index / number_of_files * 100,
        )
    return number_of_files


# ============================================================
# THE TAB
# ============================================================

class No6UneiTab(UneiTool):
    TAB_KEYS = ["tab_update", "tab_split", "tab_stop", "tab_inventory", "tab_match"]

    def __init__(self, master, **kwargs):
        self.lang = "en"  # default language
        super().__init__(master, t("main_title", self.lang), t("status_ready", self.lang), **kwargs)

        self.lang_btn = ctk.CTkButton(
            self.header_frame, text=self.tr("lang_btn"), width=130, height=30, corner_radius=8, command=self.switch_language
        )
        self.lang_btn.pack(side="right")

        # Created once, so paths and names survive a language change.
        self.up_update_path = ctk.StringVar()
        self.up_template_path = ctk.StringVar(value=template_path(AUTOMATE_TEMPLATE))
        self.up_source_start = ctk.StringVar(value=str(AP_SOURCE_START))
        self.up_template_start = ctk.StringVar(value=str(AP_TEMPLATE_START))
        self.up_output_name = ctk.StringVar(value=f"Flat.File.AutomatePricing{today_mmdd()}Update")

        self.st_source_path = ctk.StringVar()
        self.st_template_path = ctk.StringVar(value=template_path(AUTOMATE_TEMPLATE))
        self.st_source_start = ctk.StringVar(value=str(STOP_SOURCE_START))
        self.st_template_start = ctk.StringVar(value=str(STOP_TEMPLATE_START))
        self.st_output_name = ctk.StringVar(value=f"Flat.File.AutomatePricing{today_mmdd()}Stop")

        self.pi_source = ctk.StringVar()
        self.pi_template = ctk.StringVar(value=template_path(INVENTORY_TEMPLATE))
        self.pi_start_line = ctk.StringVar(value=str(PI_SOURCE_START))
        self.pi_output_name = ctk.StringVar(value=f"Flat.File.PriceInventory.jp{today_mmdd()}Stop.xlsm")

        self.mp_update_path = ctk.StringVar()
        self.mp_auto_tpl = ctk.StringVar(value=template_path(AUTOMATE_TEMPLATE))
        self.mp_inv_tpl = ctk.StringVar(value=template_path(INVENTORY_TEMPLATE))
        self.mp_txt_paths = []

        self.sp_input = ctk.StringVar()
        self.sp_start_line = ctk.StringVar(value="4")
        self.sp_output_name = ctk.StringVar(value=f"Flat.File.AutomatePricing{today_mmdd()}Update")

        self.tabs, pages = self.tabbed_body(self.tab_names())
        self.fill_pages(pages)

    def tr(self, key, **kwargs):
        return t(key, self.lang, **kwargs)

    def warning_title(self):
        return self.tr("error")

    def error_title(self):
        return self.tr("error")

    def error_status(self):
        return self.tr("error_occurred")

    def switch_language(self):
        if self.running:
            return
        self.lang = "vi" if self.lang == "en" else "en"
        self.fill_pages(self.fresh_pages(self.tabs, self.tab_names()))
        gc.collect()  # the old widgets, before another tool's worker thread can pick them up
        self.title_label.configure(text=self.tr("main_title"))
        self.lang_btn.configure(text=self.tr("lang_btn"))

    def tab_names(self):
        return [self.tr(key).strip() for key in self.TAB_KEYS]  # the same in both languages

    def fill_pages(self, pages):
        self.build_update_tab(pages[0])
        self.build_split_tab(pages[1])
        self.build_stop_tab(pages[2])
        self.build_inventory_tab(pages[3])
        self.build_match_tab(pages[4])

    def confirm_overwrite(self, paths):
        existing = [path for path in paths if os.path.exists(path)]
        if not existing:
            return True
        return messagebox.askyesno(self.tr("file_exists"), self.tr("overwrite", path="\n".join(existing)))

    def line_numbers(self, *variables):
        """The entered line numbers, or None after telling the user they are invalid."""
        try:
            values = [int(variable.get()) for variable in variables]
            if any(value < 1 for value in values):
                raise ValueError
            return values
        except ValueError:
            messagebox.showerror(self.tr("error"), self.tr("line_must_int"))
            return None

    def browse(self, variable, title, filetypes):
        path = filedialog.askopenfilename(title=title, initialdir=START_DIR, filetypes=filetypes)
        if path:
            variable.set(path)
        return path

    # ========================================================
    # TAB 1: UPDATE PRICING
    # ========================================================

    def build_update_tab(self, page):
        box1 = self.section(page, self.tr("up_box1"))
        self.file_row(box1, 1, self.tr("up_update_file"), self.up_update_path, self.tr("browse"), self.up_choose_update)
        self.file_row(box1, 2, self.tr("up_template"), self.up_template_path, self.tr("browse"), self.up_choose_template)

        box2 = self.section(page, self.tr("up_box2"))
        self.value_row(box2, 1, self.tr("up_source_start"), self.up_source_start, self.tr("up_default2"))
        self.value_row(box2, 2, self.tr("up_template_start"), self.up_template_start, self.tr("up_default4"))

        box3 = self.section(page, self.tr("up_box3"))
        self.note(box3, 1, self.tr("up_mapping"))

        box4 = self.section(page, self.tr("up_box4"))
        self.value_row(box4, 1, self.tr("file_name"), self.up_output_name, self.tr("no_need_txt"), width=0)

        self.run_button(page, self.tr("up_btn"), self.up_process)

    def up_choose_update(self):
        if self.browse(self.up_update_path, self.tr("up_select_update"), ANY_SOURCE):
            self.up_output_name.set(f"Flat.File.AutomatePricing{today_mmdd()}Update")

    def up_choose_template(self):
        self.browse(self.up_template_path, self.tr("up_select_template"), EXCEL_FIRST)

    def up_process(self):
        update = self.up_update_path.get().strip()
        template = self.up_template_path.get().strip()

        if not update:
            messagebox.showwarning(self.tr("missing_file"), self.tr("up_please_select"))
            return
        if not os.path.isfile(update):
            messagebox.showerror(self.tr("error"), self.tr("up_not_found"))
            return
        if not template:
            messagebox.showwarning(self.tr("missing_template"), self.tr("up_please_template"))
            return
        if not os.path.isfile(template):
            messagebox.showerror(self.tr("error"), self.tr("up_template_not_found"))
            return

        lines = self.line_numbers(self.up_source_start, self.up_template_start)
        if lines is None:
            return

        output_name = self.up_output_name.get().strip()
        if not output_name:
            messagebox.showwarning(self.tr("missing_name"), self.tr("up_please_name"))
            return
        if output_name.lower().endswith(".txt"):
            output_name = output_name[:-4]

        output_file = os.path.join(os.path.dirname(update) or START_DIR, output_name + ".txt")
        if not self.confirm_overwrite([output_file]):
            return

        lang = self.lang

        def done(count):
            self.progress_bar.set(1)
            self.status.set(self.tr("up_done", n=count))
            messagebox.showinfo(self.tr("completed"), self.tr("up_created", path=output_file, n=count))

        self.run_job(lambda report: process_update(update, template, *lines, output_file, lang, report), done)

    # ========================================================
    # TAB 2: STOP PRICING
    # ========================================================

    def build_stop_tab(self, page):
        box1 = self.section(page, self.tr("st_box1"))
        self.file_row(box1, 1, self.tr("st_data_file"), self.st_source_path, self.tr("browse"), self.st_choose_source)
        self.file_row(box1, 2, self.tr("st_template"), self.st_template_path, self.tr("browse"), self.st_choose_template)

        box2 = self.section(page, self.tr("st_box2"))
        self.value_row(box2, 1, self.tr("st_source_start"), self.st_source_start, self.tr("st_default2"))
        self.value_row(box2, 2, self.tr("st_template_start"), self.st_template_start, self.tr("st_default4"))

        box3 = self.section(page, self.tr("st_box3"))
        self.note(box3, 1, self.tr("st_mapping"))

        box4 = self.section(page, self.tr("st_box4"))
        self.value_row(box4, 1, self.tr("file_name"), self.st_output_name, self.tr("no_need_txt"), width=0)

        self.run_button(page, self.tr("st_btn"), self.st_process)

    def st_choose_source(self):
        if self.browse(self.st_source_path, self.tr("st_select_source"), ANY_SOURCE):
            self.st_output_name.set(f"Flat.File.AutomatePricing{today_mmdd()}Stop")

    def st_choose_template(self):
        self.browse(self.st_template_path, self.tr("st_select_template"), EXCEL_FIRST)

    def st_process(self):
        source = self.st_source_path.get().strip()
        template = self.st_template_path.get().strip()

        if not source:
            messagebox.showwarning(self.tr("missing_file"), self.tr("st_please_select"))
            return
        if not os.path.isfile(source):
            messagebox.showerror(self.tr("error"), self.tr("st_not_found"))
            return
        if not template:
            messagebox.showwarning(self.tr("missing_template"), self.tr("st_please_template"))
            return
        if not os.path.isfile(template):
            messagebox.showerror(self.tr("error"), self.tr("st_template_not_found"))
            return

        lines = self.line_numbers(self.st_source_start, self.st_template_start)
        if lines is None:
            return

        output_name = self.st_output_name.get().strip()
        if not output_name:
            messagebox.showwarning(self.tr("missing_name"), self.tr("st_please_name"))
            return
        if output_name.lower().endswith(".txt"):
            output_name = output_name[:-4]

        output_file = os.path.join(os.path.dirname(source) or START_DIR, output_name + ".txt")
        if not self.confirm_overwrite([output_file]):
            return

        lang = self.lang

        def done(count):
            self.progress_bar.set(1)
            self.status.set(self.tr("st_done", n=count))
            messagebox.showinfo(self.tr("completed"), self.tr("st_created", path=output_file, n=count))

        self.run_job(lambda report: process_stop(source, template, *lines, output_file, lang, report), done)

    # ========================================================
    # TAB 3: PRICE INVENTORY
    # ========================================================

    def build_inventory_tab(self, page):
        box1 = self.section(page, self.tr("pi_box1"))
        self.file_row(box1, 1, self.tr("pi_data_file"), self.pi_source, self.tr("browse"), self.pi_select_source)

        box2 = self.section(page, self.tr("pi_box2"))
        self.file_row(box2, 1, self.tr("pi_template_xlsm"), self.pi_template, self.tr("browse"), self.pi_select_template)

        box3 = self.section(page, self.tr("pi_box3"))
        self.value_row(box3, 1, self.tr("pi_start_line"), self.pi_start_line, f"{self.tr('pi_template_sheet')} {PI_TEMPLATE_SHEET}")

        box4 = self.section(page, self.tr("pi_box4"))
        self.note(box4, 1, self.tr("pi_mapping"))

        box5 = self.section(page, self.tr("pi_box5"))
        self.value_row(box5, 1, self.tr("file_name"), self.pi_output_name, width=0)

        self.run_button(page, self.tr("pi_btn"), self.pi_export)

    def pi_select_source(self):
        path = self.browse(
            self.pi_source, self.tr("pi_select_source"),
            [("Excel", "*.xlsx *.xlsm"), ("Text", "*.txt *.csv"), ("All", "*.*")],
        )
        if path:
            self.pi_output_name.set(f"Flat.File.PriceInventory.jp{today_mmdd()}Stop.xlsm")
            self.status.set(self.tr("pi_source_selected"))

    def pi_select_template(self):
        path = self.browse(
            self.pi_template, self.tr("pi_select_template"),
            [("Excel Macro", "*.xlsm"), ("Excel", "*.xlsx"), ("All", "*.*")],
        )
        if path:
            self.status.set(self.tr("pi_template_selected"))

    def pi_export(self):
        source_file = self.pi_source.get().strip()
        template_file = self.pi_template.get().strip()
        output_name = self.pi_output_name.get().strip()

        if not source_file:
            messagebox.showwarning(self.tr("pi_missing_source"), self.tr("pi_please_source"))
            return
        if not os.path.isfile(source_file):
            messagebox.showerror(self.tr("error"), self.tr("source_not_exist"))
            return
        if not template_file:
            messagebox.showwarning(self.tr("pi_missing_template"), self.tr("pi_please_template"))
            return
        if not os.path.isfile(template_file):
            messagebox.showerror(self.tr("error"), self.tr("template_not_exist"))
            return

        if not output_name:
            output_name = "Price_Inventory_Output.xlsm"
        if not output_name.lower().endswith(".xlsm"):
            output_name += ".xlsm"

        output_file = os.path.join(os.path.dirname(source_file) or START_DIR, output_name)
        if not self.confirm_overwrite([output_file]):
            return

        try:
            start_line = int(self.pi_start_line.get())
        except ValueError:
            start_line = PI_SOURCE_START
        lang = self.lang

        def done(count):
            self.progress_bar.set(1)
            self.status.set(self.tr("pi_done_status"))
            messagebox.showinfo(self.tr("completed"), self.tr("pi_exported", path=output_file, n=count))

        def failed(error):
            if isinstance(error, PermissionError):
                self.status.set(self.tr("permission_error"))
                messagebox.showerror(self.tr("permission_error"), self.tr("cannot_write"))
            else:
                self.status.set(self.tr("an_error"))
                messagebox.showerror(self.tr("error"), str(error))

        self.run_job(
            lambda report: process_inventory(source_file, template_file, start_line, output_file, lang, report),
            done, failed,
        )

    # ========================================================
    # TAB 5: MATCHING PROCESS
    # ========================================================

    def build_match_tab(self, page):
        box1 = self.section(page, self.tr("mp_box1"))
        self.file_row(box1, 1, self.tr("mp_update_file"), self.mp_update_path, self.tr("browse"), self.mp_browse_update)

        box2 = self.section(page, self.tr("mp_box2"))
        self.mp_txt_list = FileChecklist(box2, self.mp_txt_paths)
        self.mp_txt_list.grid(row=1, column=0, columnspan=3, sticky="ew", padx=14)
        buttons = ctk.CTkFrame(box2, fg_color=surface())
        buttons.grid(row=2, column=0, columnspan=3, sticky="w", padx=14, pady=8)
        for text, command in (
            (self.tr("mp_add_txt"), self.mp_add_txts),
            (self.tr("mp_remove_txt"), self.mp_txt_list.remove_ticked),
            (self.tr("mp_clear_txt"), self.mp_txt_list.clear),
        ):
            ctk.CTkButton(buttons, text=text, height=30, corner_radius=8, command=command).pack(side="left", padx=(0, 8))

        box3 = self.section(page, self.tr("mp_box3"))
        self.file_row(box3, 1, self.tr("mp_auto_tpl"), self.mp_auto_tpl, self.tr("browse"), lambda: self.mp_browse_tpl(self.mp_auto_tpl, self.tr("mp_select_auto")))
        self.file_row(box3, 2, self.tr("mp_inv_tpl"), self.mp_inv_tpl, self.tr("browse"), lambda: self.mp_browse_tpl(self.mp_inv_tpl, self.tr("mp_select_inv")))

        box4 = self.section(page, self.tr("mp_box4"))
        self.note(box4, 1, self.tr("mp_mapping"))
        self.note(box4, 2, (
            f"Output TXT: Flat.File.AutomatePricing{today_mmdd()}Update_Process.txt\n"
            f"Output XLSM: Flat.File.AutomatePricing{today_mmdd()}UpdateError.xlsm"
        ))

        self.run_button(page, self.tr("mp_btn"), self.mp_run)

    def mp_browse_update(self):
        self.browse(self.mp_update_path, self.tr("mp_select_update"), [("Excel", "*.xlsx *.xlsm"), ("All", "*.*")])

    def mp_add_txts(self):
        paths = filedialog.askopenfilenames(
            title=self.tr("mp_select_txt"), initialdir=START_DIR, filetypes=[("Text", "*.txt"), ("All", "*.*")],
        )
        self.mp_txt_list.add(paths)

    def mp_browse_tpl(self, variable, title):
        self.browse(variable, title, [("Excel", "*.xlsx *.xlsm"), ("All", "*.*")])

    def mp_run(self):
        update_p = self.mp_update_path.get().strip()
        txt_paths = list(self.mp_txt_paths)
        auto_tpl = self.mp_auto_tpl.get().strip()
        inv_tpl = self.mp_inv_tpl.get().strip()

        if not update_p or not os.path.isfile(update_p):
            messagebox.showerror(self.tr("error"), self.tr("mp_please_update"))
            return
        if not txt_paths:
            messagebox.showerror(self.tr("error"), self.tr("mp_please_txt"))
            return
        if not auto_tpl or not os.path.isfile(auto_tpl):
            messagebox.showerror(self.tr("error"), self.tr("mp_please_auto"))
            return
        if not inv_tpl or not os.path.isfile(inv_tpl):
            messagebox.showerror(self.tr("error"), self.tr("mp_please_inv"))
            return

        mmdd = today_mmdd()
        folder = os.path.dirname(update_p) or START_DIR
        out_txt = os.path.join(folder, f"Flat.File.AutomatePricing{mmdd}Update_Process.txt")
        out_xlsm = os.path.join(folder, f"Flat.File.AutomatePricing{mmdd}UpdateError.xlsm")
        if not self.confirm_overwrite([out_txt, out_xlsm]):
            return

        lang = self.lang

        def done(result):
            matched, not_found = result
            self.progress_bar.set(1)
            self.status.set(self.tr("mp_done", n=matched))
            messagebox.showinfo(
                self.tr("completed"),
                self.tr("mp_result", matched=matched, not_found=not_found, txt=out_txt, xlsm=out_xlsm),
            )

        self.run_job(
            lambda report: process_match(update_p, txt_paths, auto_tpl, inv_tpl, out_txt, out_xlsm, lang, report), done,
        )

    # ========================================================
    # TAB 4: SPLIT FILE
    # ========================================================

    def build_split_tab(self, page):
        box1 = self.section(page, self.tr("sp_box1"))
        self.file_row(box1, 1, "", self.sp_input, self.tr("browse"), self.sp_choose_file)

        box2 = self.section(page, self.tr("sp_box2"))
        self.value_row(box2, 1, self.tr("sp_start_from"), self.sp_start_line, self.tr("sp_example"))

        box3 = self.section(page, self.tr("sp_box3"))
        self.value_row(box3, 1, self.tr("file_name"), self.sp_output_name, width=0)

        box4 = self.section(page, self.tr("sp_box4"))
        self.note(box4, 1, self.tr("sp_info", chunk=CHUNK_SIZE, folder=self.tr("same_folder")))

        self.run_button(page, self.tr("sp_btn"), self.sp_process)

    def sp_choose_file(self):
        path = self.browse(self.sp_input, self.tr("sp_select"), [
            ("Excel / CSV / TXT", "*.xlsx *.xlsm *.csv *.txt *.tsv"),
            ("Excel", "*.xlsx *.xlsm"),
            ("CSV", "*.csv"),
            ("Text", "*.txt *.tsv"),
            ("All files", "*.*"),
        ])
        if path:
            self.sp_output_name.set(f"Flat.File.AutomatePricing{today_mmdd()}Update")

    def sp_process(self):
        input_file = self.sp_input.get().strip()
        if not input_file:
            messagebox.showwarning(self.tr("missing_file"), self.tr("sp_please_select"))
            return
        if not os.path.isfile(input_file):
            messagebox.showerror(self.tr("error"), self.tr("sp_not_found"))
            return

        try:
            start_line = int(self.sp_start_line.get())
            if start_line < 1:
                raise ValueError
        except ValueError:
            messagebox.showerror(self.tr("error"), self.tr("start_line_must_int"))
            return

        output_name = self.sp_output_name.get().strip()
        if not output_name:
            messagebox.showwarning(self.tr("missing_name"), self.tr("sp_please_name"))
            return
        if output_name.lower().endswith(".txt"):
            output_name = output_name[:-4]

        lang = self.lang
        folder = os.path.dirname(input_file) or START_DIR

        def read(report):
            report(status=t("sp_reading", lang))
            all_lines = read_any_file(input_file)
            if start_line > len(all_lines):
                raise ValueError(t("sp_only_rows", lang, n=len(all_lines), start=start_line))
            return all_lines

        # Asking needs the UI thread, so reading and writing are two separate jobs.
        def confirm_then_write(all_lines):
            total_lines = len(all_lines)
            title_count = start_line - 1
            titles = all_lines[:title_count]
            data = all_lines[title_count:]
            number_of_files = (len(data) + CHUNK_SIZE - 1) // CHUNK_SIZE

            if not messagebox.askyesno(self.tr("confirm"), self.tr(
                "sp_confirm_msg", total=total_lines, start=start_line, title=title_count,
                data=len(data), files=number_of_files, chunk=CHUNK_SIZE,
            )):
                self.status.set(self.tr("cancelled"))
                return
            planned = [os.path.join(folder, f"{output_name}_{i}.txt") for i in range(1, number_of_files + 1)]
            if not self.confirm_overwrite(planned):
                self.status.set(self.tr("cancelled"))
                return

            def done(files):
                self.progress_bar.set(1)
                self.status.set(self.tr("sp_done", n=files))
                messagebox.showinfo(self.tr("completed"), self.tr(
                    "sp_completed", total=total_lines, title=title_count, data=len(data), files=files, folder=folder,
                ))

            self.run_job(lambda report: split_write(titles, data, folder, output_name, lang, report), done)

        self.run_job(read, confirm_then_write)
