// Counts a few useful clicks in Umami. Links to police and support services are never counted.
const track = (name, data) => { try { window.umami?.track(name, data); } catch { /* never get in the visitor's way */ } };
const text = el => el?.textContent.trim();

document.addEventListener('click', e => {
  const el = e.target.closest?.('a, button, .parish');
  if (!el) return;
  const href = el.getAttribute('href') || '';
  if (href.startsWith('https://wa.me/')) track('WhatsApp share', {page: location.pathname});
  else if (href.startsWith('mailto:')) track('Email link');
  else if (el.hasAttribute('download')) track('Download', {file: href.split('?')[0].replace(/^(\.\.\/)+/, '').split('/').slice(-2).join('/')});
  else if (el.dataset.copy) track(text(el) === 'Copied' ? 'Copy again' : text(el), {item: el.closest('figure')?.id || 'text'});
  else if (el.dataset.parish) track('Map parish', {parish: el.dataset.parish});
  else if (el.dataset.crime) track('Crime picked', {crime: el.dataset.crime});
}, true);
document.getElementById('finder')?.addEventListener('submit', () => track('Area search', {area: document.getElementById('area').value}));
