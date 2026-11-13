# Macaron Register

Thay notebook Colab `data_register.py`: đọc **sheet `VN_…`** → lọc cột `MEMO` → điền vào 5 template Macaron → **7 file**.

| # | Template | File nguồn | Dữ liệu | File ra |
|---|---|---|---|---|
| 1 | 商品登録 | `register_template_ue.xlsx` | đăng ký mới | `{tên}_register_template.xlsx` |
| 2 | 価格登録 | `update_price_invoice_ue.xlsx` | đăng ký giá | `{tên}_update_price_template.xlsx` |
| 3 | 基本コメント | `update_basic_comment.xlsx` (+ `-1` ở cột A sau dòng cuối) | mới / giá | `{tên}_update_new_comment_template.xlsx`, `{tên}_update_price_comment_template.xlsx` |
| 4 | 基本情報更新 | `update_product_name.xlsx` | đăng ký giá | `{tên}_update_info_template.xlsx` |
| 5 | 画像更新 | `update_image.xlsx` | mới / giá | `{tên}_update_image_new_template.xlsx`, `{tên}_update_image_price_template.xlsx` |

`{tên}` = tên spreadsheet (bỏ đuôi `.xlsx`). Mapping cột giữ nguyên như Colab (ở đầu `host/register_core.py` và `apps_script/Code.gs` – sửa cả 2 chỗ nếu đổi).

## Quy tắc (cả 2 cách)

- **Sheet**: tự chọn sheet có tên bắt đầu bằng `VN_` (không phân biệt hoa/thường). Đang mở sheet `VN_` nào thì lấy sheet đó;
  không có sheet `VN_` thì dùng sheet đang mở và báo ⚠. Trong DAITO Tools có thể chọn sheet khác ở ô *Sheet dữ liệu*.
- **Header** = dòng đầu tiên (trong 30 dòng) có ô `MEMO`.
- **Lọc MEMO**: không phân biệt hoa/thường, có dấu hay không dấu, `ký`/`kí`: `Đăng ký mới`, `ĐĂNG KÝ MỚI`, `dang ki moi` đều khớp.
- **Tên cột** so khớp bỏ qua hoa/thường, khoảng trắng và full-width: `原価（税抜）` = `原価(税抜)`.
- Giá trị lấy **đúng như hiển thị** trên sheet, nên JAN `0012…` giữ số 0 đầu.
- **Định dạng đồng bộ**: mọi dòng dữ liệu cùng 1 kiểu – mỗi cột lấy kiểu phổ biến nhất của cột đó trong template
  (viền, nền, định dạng số), **font = font mặc định của template** cho tất cả ô (không còn dòng Arial / 9pt lẫn vào),
  chiều cao dòng tự động (dòng 2 của template comment bị cố định 15pt làm mất chữ khi xuống dòng). 基本コメント căn trái-trên, wrap.

Khác bản Colab: cột nguồn không có trong sheet → **để trống** và báo tên cột (Colab ghi *tên cột* vào mọi ô);
nhóm 0 dòng → **không tạo file**.

---

## Cách dùng chính: DAITO Tools (1 nút bấm)

```
Google Sheets ──CSV sheet VN_──► Ⓜ️ Macaron Register (popup DAITO Tools)
                                       │ Chrome tự chạy Python (native messaging) – không cần mở server
                                       ▼
                     host/native_host.bat → register_core.py (openpyxl)
                     đọc driver/macaron_template/ → ghi Downloads\macaron_register\{tên}\
```

### Cài đặt (1 lần mỗi máy)

1. `setup.bat` ở thư mục gốc (đã có thì bỏ qua) – bước cuối tự đăng ký Macaron Register.
2. `chrome://extensions` → **Reload** card *DAITO Tools*.
3. Double-click **`extensions\macaron_register\install.bat`** → thấy `[OK] Đã cài…`.
   (Làm sau bước 2 để nó đọc đúng ID extension trong Chrome.)

Nếu popup vẫn báo *Lần đầu dùng…*: bấm **Copy** cạnh ID extension trong popup, rồi chạy
`install.bat <dán ID>` trong cmd. Gỡ: `install.bat --uninstall`.

### Dùng hằng ngày

Mở file Google Sheets → icon **D** → **Macaron Register** → **Tạo file template** → **📂 Mở thư mục**.
Không cần mở cửa sổ nào khác. Mỗi lần ~1 giây. Chạy lại cùng tên sẽ ghi đè (đóng file trong Excel trước).

Đổi thư mục: biến môi trường `MACARON_TEMPLATE_DIR` / `MACARON_OUTPUT_DIR` (Windows *Environment Variables*).
Lỗi lạ từ Python được ghi ở `%TEMP%\macaron_register_host.log`.

---

## Cách 2: Google Apps Script (thuần cloud)

Menu **Macaron** ngay trong Google Sheets → sidebar → tải 7 file về máy. Template đọc từ Google Drive.
File `.xlsx` được sửa ở mức XML (giữ nguyên định dạng, data validation, sheet カテゴリ, query table…); cùng quy tắc sheet `VN_`
và định dạng đồng bộ như trên (đã test cho ra file giống hệt bản DAITO Tools).

### Cài đặt

1. Upload 5 file trong `driver/macaron_template/` lên Drive, thư mục tên **`MACARON_TEMPLATE`**
   (thư mục Colab đang dùng). Hoặc dán ID thư mục vào `TEMPLATE_FOLDER_ID` trong `Code.gs`.
2. Spreadsheet → **Extensions › Apps Script** → dán `Code.gs`; tạo file HTML **`Sidebar`** và dán `Sidebar.html`.
3. **Project Settings** → bật *Show "appsscript.json"* → dán `appsscript.json`.
4. Lưu → tải lại spreadsheet → **Macaron › Tạo file đăng ký** → cấp quyền lần đầu → Chrome hỏi *tải nhiều file* → **Allow**.

### Hạn chế

- Script gắn vào **từng** spreadsheet (trừ khi admin publish thành Editor Add-on nội bộ qua Google Workspace Marketplace).
- **Không chạy trên file `.xlsx` mở trong Sheets** (URL có `rtpof=true`) – phải *File › Save as Google Sheets* trước.
- ~5–15 giây mỗi lần.

## Nên dùng cách nào?

**DAITO Tools** cho công việc hằng ngày: 1 nút, ~1 giây, file nằm sẵn trong thư mục, template sửa trực tiếp trong repo.
Apps Script chỉ khi máy không có repo/Python.
