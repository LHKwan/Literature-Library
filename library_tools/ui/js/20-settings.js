// ---------- settings (kept in this browser, except the library's name and the AI) ----------
// One place for choices about how the app behaves; each takes effect at once.
const SETTINGS = [
  {key: 'autoSave', label: 'Save highlights, comments and drawings automatically',
   note: 'Each finished one is written into the PDF about a second later, and at once when you leave ' +
         'the reader. Off: only Save to library (Ctrl+S) saves.', dflt: true},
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
  // journal names: kept in library.json, since library.bib is written by the app
  const journals = el('select', {}, el('option', {value: 'abbreviated'}, 'Abbreviated (Phys. Rev. B)'),
    el('option', {value: 'full'}, 'Full (Physical Review B)'));
  journals.value = CFG.fullJournal ? 'full' : 'abbreviated';
  journals.addEventListener('change', async () => {
    const j = await act('/api/set_journal_names', {style: journals.value}, 'Saved');
    if (j) { CFG.fullJournal = j.full; await reload(); }
  });
  const journalRow = APP ? el('div', {class: 'setting'}, el('div', {}, 'Journal names'), el('div', {class: 'row'}, journals),
    el('div', {class: 'small muted'}, 'In BibTeX entries, library.bib and the Journal column.')) : null;
  // how entries are written: also kept there
  const bibBox = (key, label, note) => {
    const box = el('input', {type: 'checkbox', checked: CFG.bibtex[key]});
    box.addEventListener('change', async () => {
      const j = await act('/api/set_bibtex_style', {changes: {[key]: box.checked}}, 'Saved');
      if (j) { CFG.bibtex = j.bibtex; await reload(); } else box.checked = CFG.bibtex[key];
    });
    return el('label', {class: 'setting'}, box, el('span', {}, label, el('div', {class: 'small muted'}, note)));
  };
  const bibRows = APP ? [
    bibBox('eprint', 'BibTeX: add the arXiv number to published papers', 'In the fields eprint, archivePrefix and primaryClass. Styles that do not know them leave them out.'),
    bibBox('latex', 'BibTeX: write accents as LaTeX commands', 'Schollw{\\"o}ck instead of Schollwöck, for older BibTeX setups that cannot read UTF-8.')] : null;
  // own LaTeX macros: also kept there, so notes look the same in every browser
  const macros = el('textarea', {rows: 3, class: 'macros', spellcheck: false, 'aria-label': 'LaTeX macros',
    placeholder: '\\newcommand{\\Hil}{\\mathcal{H}}\n\\DeclareMathOperator{\\sgn}{sgn}'});
  macros.value = CFG.macros;
  const macroNote = el('div', {class: 'small macrobad', role: 'status', hidden: true});
  const checkMacros = () => {
    const bad = window.mathjaxFailed || !mjReady ? [] : defineMacros(macros.value);
    macroNote.hidden = !bad.length;
    macroNote.textContent = bad.length ? 'Not understood, so left out: ' + bad.map(b => b.slice(0, 80)).join('   ') : '';
  };
  macros.addEventListener('change', async () => {
    const j = await act('/api/set_macros', {macros: macros.value}, 'Saved');
    if (j) { CFG.macros = j.macros; checkMacros(); await reload(); for (const nb of noteBoxes) nb.redraw(); }
  });
  if (CFG.macros) checkMacros();
  const macroRow = APP ? el('div', {class: 'setting'}, el('div', {}, 'My LaTeX macros'), macros, macroNote,
    el('div', {class: 'small muted'}, 'For maths in notes and summaries; paste them from your preamble. \\ket, \\Tr, \\expval and the rest of the physics package work already.')) : null;
  // file names: kept in library.json (the app renames on every scan)
  const naming2 = el('select', {}, el('option', {value: 'keep_mine'}, 'Author2024_Title.pdf, but keep names I give a PDF myself'),
    el('option', {value: 'all'}, 'Author2024_Title.pdf for every PDF'), el('option', {value: 'off'}, 'Keep all file names as they are'));
  naming2.value = CFG.renaming || 'keep_mine';
  naming2.addEventListener('change', async () => {
    if (naming2.value === 'all' && !confirm('The next rescan then renames every PDF of an identified paper, also those that you named yourself. Your names are not kept. Go on?')) { naming2.value = CFG.renaming || 'keep_mine'; return; }
    const j = await act('/api/set_renaming', {policy: naming2.value}, 'Saved');
    if (j) CFG.renaming = j.renaming;
  });
  const renameRow = APP ? el('div', {class: 'setting'}, el('div', {}, 'File names'), el('div', {class: 'row'}, naming2),
    el('div', {class: 'small muted'}, 'How rescans name the PDFs of identified papers. A name you give a PDF in your file manager counts as yours.')) : null;
  const rows = SETTINGS.map(s => {
    const box = el('input', {type: 'checkbox'});
    box.checked = setting(s);
    box.addEventListener('change', () => { store.set(s.key, box.checked ? '1' : '0'); toast('Saved'); });
    return el('label', {class: 'setting'}, box, el('span', {}, s.label, el('div', {class: 'small muted'}, s.note)));
  });
  // which AI answers questions and writes summaries: kept by the app, not in this browser
  openModal('Settings', [naming, journalRow, bibRows, renameRow, macroRow, APP ? watchSettings() : null, rows, APP ? colourSettings() : null, APP ? backupSettings() : null, APP ? aiSettings() : null,
    el('div', {class: 'setting small muted', style: 'flex-direction:row'}, el('button', {class: 'link', onclick: openShortcuts}, 'Keyboard shortcuts (?)'),
      APP ? el('button', {class: 'link', style: 'margin-left:14px', title: 'What the app warned about or changed by itself', onclick: openMessages}, 'Messages') : null,
      el('span', {class: 'spacer'}), 'Version ' + CFG.version)]);
}
