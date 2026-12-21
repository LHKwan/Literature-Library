// ---------- settings (kept in this browser, except the library's name and the AI) ----------
// One place for choices about how the app behaves; each takes effect at once.
const SETTINGS = [
  {key: 'autoSave', label: 'Save highlights, comments and drawings automatically',
   note: 'Each finished one is written into the PDF a moment later, so leaving the reader, ' +
         'reloading or closing the tab never loses it. Off: only Save to library (Ctrl+S) saves.', dflt: true},
  {key: 'reopenLast', label: 'Open each PDF where I last left it',
   note: 'Off: PDFs always open at the first page.', dflt: true},
  {key: 'guessLinks', label: 'Guess links in PDFs that have none',
   note: 'Some PDFs have no clickable equation, reference or figure numbers; the reader then ' +
         'finds them in the text. Takes effect when a PDF is opened.', dflt: true},
];
const setting = s => { const v = store.get(s.key); return v === null ? s.dflt : v === '1'; };
function openSettings() {
  // the library's name: kept in library.json, so every browser shows it
  const name = el('input', {type: 'text', placeholder: CFG.title, style: 'flex:1', maxlength: 80});
  name.value = CFG.title;
  name.addEventListener('change', async () => {
    const j = await act('/api/set_title', {title: name.value}, 'Saved');
    if (!j) return;
    CFG.title = name.value = j.title;
    document.title = j.title;
    const h = document.querySelector('header h1'); if (h) h.textContent = j.title;
  });
  const naming = el('div', {class: 'setting first'}, el('div', {}, 'Library name'),
    el('div', {class: 'row'}, name), el('div', {class: 'small muted'}, 'Shown at the top of the page and on the browser tab. Leave empty for the folder\u2019s name.'));
  const rows = SETTINGS.map(s => {
    const box = el('input', {type: 'checkbox'});
    box.checked = setting(s);
    box.addEventListener('change', () => { store.set(s.key, box.checked ? '1' : '0'); toast('Saved'); });
    return el('label', {class: 'setting'}, box, el('span', {}, s.label, el('div', {class: 'small muted'}, s.note)));
  });
  // which AI answers questions and writes summaries: kept by the app, not in this browser
  openModal('Settings', [naming, rows, APP ? colourSettings() : null, APP ? aiSettings() : null, el('p', {class: 'small muted'},
    'In the reader, Alt+\u2190 or Backspace goes back to where you were before following a link.')]);
}
