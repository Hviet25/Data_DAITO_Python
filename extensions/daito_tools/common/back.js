// macOS-style toolbar at the top of every tool popup: "‹ Công cụ" back to the DAITO Tools menu
// + the tool name (from <title>). Styles: .mac-toolbar in common/mac.css.
(() => {
  const bar = document.createElement('div');
  bar.className = 'mac-toolbar';

  const back = document.createElement('button');
  back.className = 'mac-back';
  back.type = 'button';
  back.title = 'Quay về danh sách công cụ (Esc)';
  back.innerHTML =
    '<svg viewBox="0 0 16 16" aria-hidden="true"><path d="M10 3.5 5.5 8l4.5 4.5" fill="none" ' +
    'stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>';
  back.append('Công cụ');
  const goHub = () => (location.href = chrome.runtime.getURL('hub/hub.html'));
  back.addEventListener('click', goHub);

  const title = document.createElement('span');
  title.className = 'mac-title';
  title.textContent = document.title;

  bar.append(back, title, document.createElement('span'));
  document.body.prepend(bar);

  // Esc goes back to the menu unless the user is typing in a field.
  document.addEventListener('keydown', (e) => {
    if (e.key !== 'Escape' || e.defaultPrevented) return;
    if (/^(INPUT|TEXTAREA|SELECT)$/.test(document.activeElement?.tagName)) {
      document.activeElement.blur();
      return;
    }
    goHub();
  });
})();
