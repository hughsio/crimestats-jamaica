document.querySelectorAll('[data-copy]').forEach(b => {
  const label = b.textContent;
  b.addEventListener('click', async () => {
    try { await navigator.clipboard.writeText(b.dataset.copy); b.textContent = 'Copied'; }
    catch { window.prompt('Copy this:', b.dataset.copy); }
    setTimeout(() => { b.textContent = label; }, 2000);
  });
});
