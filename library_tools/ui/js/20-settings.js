// ---------- settings (kept in this browser) ----------
// One place for choices about how the app behaves; each takes effect at once.
const SETTINGS = [
  {key: 'reopenLast', label: 'Open each PDF where I last left it',
   note: 'Off: PDFs always open at the first page.', dflt: true},
  {key: 'guessLinks', label: 'Guess links in PDFs that have none',
   note: 'Some PDFs have no clickable equation, reference or figure numbers; the reader then ' +
         'finds them in the text. Takes effect when a PDF is opened.', dflt: true},
  {key: 'askTab', label: 'Show the Ask tab (AI questions about the paper) in the reader',
   note: 'Off: the reader has only Notes and Details. Takes effect when a PDF is opened.', dflt: true},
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
  // the Ask tab in the reader: a free Gemini key, kept in this browser only
  const key = el('input', {type: 'password', placeholder: 'none', autocomplete: 'off', style: 'flex:1'});
  key.value = store.get('geminiKey') || '';
  key.addEventListener('change', () => { store.set('geminiKey', key.value.trim()); toast(key.value.trim() ? 'Key saved' : 'Key removed'); });
  const model = el('input', {type: 'text', placeholder: 'auto', style: 'width:14em'});
  model.value = store.get('geminiModel') || '';
  model.addEventListener('change', () => { store.set('geminiModel', model.value.trim()); toast('Saved'); });
  const ask = el('div', {class: 'setting'},
    el('div', {}, 'Gemini key for the reader’s ', el('b', {}, 'Ask'), ' tab and for summaries (free from ',
      el('a', {href: 'https://aistudio.google.com/apikey', target: '_blank', rel: 'noopener'}, 'aistudio.google.com/apikey'), ')'),
    el('div', {class: 'row'}, key, el('button', {onclick: () => { key.value = ''; key.dispatchEvent(new Event('change')); }}, 'Remove')),
    el('div', {class: 'row small muted'}, 'Model: ', model, ' (auto: the newest free “flash-lite”, then “flash”)'));
  openModal('Settings', [naming, rows, ask, el('p', {class: 'small muted'},
    'In the reader, Alt+\u2190 or Backspace goes back to where you were before following a link.')]);
}
