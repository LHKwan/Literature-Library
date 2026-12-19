// ---------- reader (PDF + notes side by side) ----------
let reader = null;
window.libraryPdfSaved = () => { reloadQuiet(); };
async function reloadQuiet() {
  try { DATA = prepare(await api('/api/library')); } catch (e) { return; }
  rowCache.clear(); if (!reader) renderAll();
}
function openReader(p, fileIndex) {
  hidePop();
  const root = $('reader'); root.classList.add('on'); document.body.style.overflow = 'hidden';
  const f = p.files[fileIndex || 0];
  const split = Number(store.get('split')) || 60;
  const pdfPane = el('div', {class: 'rpdf', style: 'flex:0 0 ' + split + '%'});
  let frame = null;
  if (f) {
    const q = new URLSearchParams({file: '/' + pdfHref(f), id: p.id, sha1: f.sha1, folder: f.folder});
    frame = el('iframe', {src: '/reader?' + q, title: 'PDF'});
    pdfPane.append(frame);
  } else {
    const sel = folderSelect(projectsOf(p)[0] || '');
    pdfPane.append(el('div', {class: 'nopdf'}, el('p', {}, 'No PDF stored for this paper.'),
      onlineHref(p) ? el('p', {}, el('a', {href: onlineHref(p), target: '_blank', rel: 'noopener'}, 'Open it online')) : null,
      p.arxiv ? el('p', {}, el('button', {onclick: () => { closeReader(); startJob({type: 'get_pdf', id: p.id, folder: sel.value}, 'Downloading the PDF'); }}, 'Download the PDF from arXiv'), ' into ', sel) : null));
  }
  const divider = el('div', {class: 'rdiv', title: 'Drag to resize'});
  divider.addEventListener('mousedown', e => {
    e.preventDefault(); if (frame) frame.style.pointerEvents = 'none';
    const move = ev => { const pct = Math.min(80, Math.max(25, 100 * ev.clientX / window.innerWidth)); pdfPane.style.flex = '0 0 ' + pct + '%'; store.set('split', String(Math.round(pct))); };
    const up = () => { document.removeEventListener('mousemove', move); document.removeEventListener('mouseup', up); if (frame) frame.style.pointerEvents = ''; };
    document.addEventListener('mousemove', move); document.addEventListener('mouseup', up);
  });
  const notes = notesBox(p, false);
  const pane = el('div', {class: 'rpane'});
  const tabs = el('div', {class: 'rtabs'});
  const showTab = which => {
    if (reader) reader.tab = which;
    put(tabs, ['Notes', 'Details'].map(t => el('button', {class: 'tab' + (t === which ? ' on' : ''), onclick: () => showTab(t)}, t)));
    put(pane, which === 'Notes' ? notes.node : detailsGrid(reader ? reader.p : p, false));
    if (which !== 'Notes') typeset(pane);
  };
  showTab('Notes');
  const fileSel = p.files.length > 1 ? el('select', {title: 'Which PDF to show'}, p.files.map((x, i) =>
    el('option', {value: i}, (x.folder ? x.folder + '/' : '') + x.name))) : null;
  if (fileSel) { fileSel.value = String(fileIndex || 0); fileSel.addEventListener('change', async () => { if (await closeReader()) openReader(p, Number(fileSel.value)); }); }
  put(root,
    el('div', {class: 'rhead'},
      el('button', {onclick: closeReader, title: 'Back to the list (your notes are saved)'}, '← Library'),
      el('span', {class: 'rtitle', title: p.title}, p.title),
      fileSel,
      f ? el('a', {href: pdfHref(f), target: '_blank', rel: 'noopener', class: 'small', title: 'Open the PDF in a new browser tab'}, 'Open in new tab') : null),
    el('div', {class: 'rbody'}, pdfPane, divider, el('div', {class: 'rside'}, tabs, pane)));
  typeset(root.querySelector('.rtitle'));
  reader = {p, frame, notes, fileIndex: fileIndex || 0, tab: 'Notes', showTab};
}
async function closeReader() {
  if (!reader) return true;
  const dirtyPdf = reader.frame && reader.frame.contentWindow && reader.frame.contentWindow.readerIsDirty && reader.frame.contentWindow.readerIsDirty();
  if (dirtyPdf && !confirm('Your highlights or drawings in this PDF are not saved yet. Close without saving them?')) return false;
  await reader.notes.flush();
  reader = null;
  $('reader').classList.remove('on'); put($('reader')); document.body.style.overflow = '';
  await reload();
  return true;
}
window.addEventListener('beforeunload', e => {
  if (reader && reader.frame && reader.frame.contentWindow && reader.frame.contentWindow.readerIsDirty && reader.frame.contentWindow.readerIsDirty()) { e.preventDefault(); e.returnValue = ''; }
});

function folderSelect(value) {
  const sel = el('select', {});
  sel.append(el('option', {value: ''}, 'papers/ (no project)'));
  for (const f of DATA.folders) sel.append(el('option', {value: f}, 'papers/' + f));
  sel.append(el('option', {value: '__new__'}, 'New project folder…'));
  sel.value = DATA.folders.includes(value) ? value : '';
  sel.addEventListener('change', () => {
    if (sel.value !== '__new__') return;
    const name = (prompt('Name of the new project folder (inside papers/):') || '').trim().replace(/[\\/:*?"<>|]+/g, '-');
    if (!name) { sel.value = ''; return; }
    if (![...sel.options].some(o => o.value === name)) sel.insertBefore(el('option', {value: name}, 'papers/' + name), sel.lastChild);
    sel.value = name;
  });
  return sel;
}
async function undoEdits(p, f) {
  if (!confirm('Remove every highlight, text box and drawing you saved in "' + f.name + '"?\n\nThe PDF goes back exactly to how it was before you annotated it. This cannot be undone.')) return;
  const open = reader && reader.p.id === p.id ? reader.fileIndex : -1;
  if (open >= 0 && !(await closeReader())) return;
  if (!(await act('/api/undo_edits', {id: p.id, sha1: f.sha1, folder: f.folder}, 'Annotations removed'))) return;
  await reload();
  const q = DATA.papers.find(x => x.id === p.id);
  if (open >= 0 && q) openReader(q, open);
}
