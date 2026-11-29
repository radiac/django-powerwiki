export function setup() {
  if (!navigator.clipboard) {
    return;
  }
  document.querySelectorAll('.powerwiki__copyable').forEach(el => {
    // Capture text before the button is inserted so it's excluded from the copy
    const text = el.textContent.trim();

    const btn = document.createElement('button');
    btn.className = 'powerwiki__copy-btn';
    btn.textContent = 'Copy';
    el.appendChild(btn);

    btn.addEventListener('click', () => {
      const showOverlay = () => {
        const overlay = document.createElement('div');
        overlay.className = 'powerwiki__copy-overlay';
        overlay.textContent = 'Copied';
        el.appendChild(overlay);
        setTimeout(() => overlay.remove(), 1000);
      };

      navigator.clipboard.writeText(text).then(showOverlay);
    });
  });
}
