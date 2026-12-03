# DAITO Tools – Chrome Extension

Gộp tất cả extension của team vào **một** extension. Bấm icon **D** trên thanh toolbar → chọn công cụ.

| Công cụ | Dùng ở đâu | Cách mở |
|---|---|---|
| 🚫 禁止チェッカー | Google Sheets (sheet tên bắt đầu `VN_`) hoặc file Excel/CSV | Bấm trong menu → mở popup công cụ |
| 🎙️ Meeting Translator | Google Meet | Bấm trong menu → mở popup công cụ |
| 🖼️ IDATEN Helper | idaten.ne.jp, Google Sheets | Bấm trong menu → bật/tắt panel trên trang. Tab **Ảnh & thông số**: crawl ảnh/spec/giá. Cả 2 tab đọc trang bằng fetch HTML (không render, nhanh), tự chuyển sang render trong iframe ẩn khi dữ liệu chỉ có sau khi JavaScript chạy. Tab **Kiểm tra hết hàng**: dán 発注番号 hoặc JAN → đọc bảng エリア別次回入荷予定 → mỗi mã 1 dòng (bảng nhiều dòng gom vào cùng ô); không có bảng, 次回入荷予定 không phải ngày hoặc cách hôm nay hơn 1 tháng = 欠品, trong vòng 1 tháng = file riêng; xuất vào `Downloads\IDATEN_STOCK\` (欠品 / 入荷予定_1ヶ月以内 / エラー). Chạy song song 1–10 luồng (mặc định 5), tự thử lại 1 lần khi lỗi mạng/timeout. Nút Reset xóa kết quả đã lưu để chạy lại từ đầu |
| 🧁 Macaron | Hệ thống nội bộ (trang có bảng sản phẩm) | Bấm trong menu → dán mã bất kỳ (JAN, 商品コード, マカロンコード, 発注コード…) → Run Mapping → bảng có lọc, copy TSV |
| Ⓜ️ Macaron Register | Google Sheets (sheet `VN_…` có cột `MEMO`) | Bấm trong menu → **Tạo file template** → 7 file template Macaron lưu vào `Downloads\macaron_register\{tên}\`. Cài 1 lần: `extensions/macaron_register/install.bat` (xem README trong đó) |
| 🏭 DEJE 仕入先 | hrnb.diyfactory.jp/deje-supplier/create | Tự chạy khi app DATA DAITO (SC → 仕入先別 → cột HORUNBA → Mở HRNB) mở trang: chọn 対応状況/担当者/仕入先/倉庫/対応内容 và viết nội dung mail cố định. Chỉ điền form khi đã đăng nhập, không tự lưu. Trình duyệt mặc định phải là Chrome/Edge có cài extension này |
| ✂️ Name Cutter | Bất kỳ đâu (dán cột tên) | Bấm trong menu → dán tên → Process → New Name · Cut Part · Color (TSV); tách màu ở mọi tên, chỉ cắt tên > 50 ký tự |

- Công cụ hợp với trang đang mở được đánh dấu **Trang này**.
- Trong popup của từng công cụ, bấm **← Tất cả công cụ** để quay về menu.

## Cài đặt

1. Chrome → `chrome://extensions` → bật **Developer mode**
2. **Load unpacked** → chọn thư mục `daito_tools`
3. **Gỡ (Remove) 3 extension cũ** (禁止チェッカー, Meeting Assistant, IDATEN Extension) để chúng không chạy song song với bản gộp.
4. Reload (F5) các tab Google Sheets / Meet / IDATEN đang mở.

Cập nhật code: sửa file → bấm **Reload** trên card DAITO Tools ở `chrome://extensions`.

## Cấu trúc

```
daito_tools/
├── manifest.json        # quyền + content script của tất cả công cụ
├── background.js        # service worker chung: importScripts background của từng công cụ
├── hub/                 # menu chọn công cụ (popup chính)
├── common/back.js       # thanh "← Tất cả công cụ"
├── icons/
├── prohibited/          # 禁止チェッカー
├── meeting/             # Meeting Translator
├── idaten/              # IDATEN Helper
├── macaron/             # Macaron (inject theo yêu cầu, không có content script)
├── register/            # Macaron Register (popup; Python qua native messaging ../macaron_register/host)
├── deje/                # DEJE 仕入先 (content script, điền form từ #fragment do app mở)
└── namecut/             # Name Cutter (popup; danh sách màu ở đầu namecut/popup.js)
```

## Thêm công cụ mới

1. Copy công cụ vào thư mục con mới, vd `daito_tools/new_tool/`.
2. Gộp `permissions`, `host_permissions`, `content_scripts` vào `manifest.json`
   (đường dẫn file tính từ gốc `daito_tools/`, vd `new_tool/content.js`).
3. Có background → thêm đường dẫn vào `importScripts(...)` trong `background.js`.
   Lưu ý: các background dùng chung một phạm vi, **không được trùng tên** biến/hàm cấp cao nhất.
4. Trong code của công cụ, sửa các đường dẫn `files: [...]` / `chrome.runtime.getURL(...)` thêm tiền tố thư mục.
5. Thêm 1 mục vào `TOOLS` trong `hub/hub.js`. Nếu công cụ có popup, thêm
   `<script src="../common/back.js"></script>` trước `</body>` của popup đó.

## Nguồn gốc các thư mục

| Thư mục trong `daito_tools/` | Copy từ |
|---|---|
| `prohibited/` | `extensions/prohibited-checker-extension/` |
| `meeting/` | `extensions/meeting_assistant/` |
| `idaten/` | `extensions/extension_idaten/` (chỉ `background.js`, `content.js`) |

Đường dẫn đã sửa sau khi copy (cần sửa lại nếu copy đè bản mới):

- `idaten/background.js`: `files: ["content.js"]` → `["idaten/content.js"]`
- `prohibited/js/popup.js`: `files: ['js/content.js']` → `['prohibited/js/content.js']`
- `meeting/popup.js`: `getURL(\`preview.html?…\`)` → `getURL(\`meeting/preview.html?…\`)`
- `meeting/subtitles/launcher.js`: `getURL("subtitles/subtitles.html")` → `getURL("meeting/subtitles/subtitles.html")`
- `meeting/popup.html`, `prohibited/popup.html`: thêm `<script src="../common/back.js"></script>` trước `</body>`

## Ghi chú

- Gemini API key cho tóm tắt AI được nhập trong cửa sổ Preview của Meeting và lưu trong `chrome.storage.local` của máy đó – không nằm trong code.
