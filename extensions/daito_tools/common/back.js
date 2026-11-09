// Thanh "← Tất cả công cụ" ở đầu popup của từng công cụ, để quay về menu DAITO Tools.
(() => {
  const bar = document.createElement('div');
  bar.style.cssText =
    'display:flex;align-items:center;padding:6px 10px;background:#1f2937;' +
    'font:600 12px/1.2 "Segoe UI",Arial,sans-serif;position:relative;z-index:9999;';
  const link = document.createElement('a');
  link.href = chrome.runtime.getURL('hub/hub.html');
  link.textContent = '← Tất cả công cụ';
  link.style.cssText = 'color:#e5e7eb;text-decoration:none;cursor:pointer;';
  link.addEventListener('mouseenter', () => (link.style.color = '#ffffff'));
  link.addEventListener('mouseleave', () => (link.style.color = '#e5e7eb'));
  bar.appendChild(link);
  document.body.prepend(bar);
})();
