// ---------- settings (kept in this browser) ----------
// One place for choices about how the app behaves; each takes effect at once.
const SETTINGS = [
  {key: 'reopenLast', label: 'Open each PDF where I last left it',
   note: 'Off: PDFs always open at the first page.', dflt: true},
  {key: 'guessLinks', label: 'Guess links in PDFs that have none',
   note: 'Some PDFs have no clickable equation, reference or figure numbers; the reader then ' +
         'finds them in the text. Takes effect when a PDF is opened.', dflt: true},
];
const setting = s => { const v = store.get(s.key); return v === null ? s.dflt : v === '1'; };
function openSettings() {
  const rows = SETTINGS.map(s => {
    const box = el('input', {type: 'checkbox'});
    box.checked = setting(s);
    box.addEventListener('change', () => { store.set(s.key, box.checked ? '1' : '0'); toast('Saved'); });
    return el('label', {class: 'setting'}, box, el('span', {}, s.label, el('div', {class: 'small muted'}, s.note)));
  });
  openModal('Settings', [rows, el('p', {class: 'small muted'},
    'In the reader, Alt+\u2190 or Backspace goes back to where you were before following a link.')]);
}
