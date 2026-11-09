// DAITO Tools – service worker chung.
// MV3 chỉ cho 1 background script, nên nạp background của từng công cụ vào đây.
// Muốn thêm công cụ mới có background: thêm đường dẫn vào danh sách dưới.
// (prohibited checker không có background.)
importScripts(
  'idaten/background.js',
  'meeting/background.js'
);
