// ---------- reader (PDF + notes side by side) ----------
let reader = null;
window.libraryPdfSaved = () => { reloadQuiet(); };
async function reloadQuiet() {
  try { DATA = prepare(await api('/api/library')); } catch (e) { return; }
  rowCache.clear(); if (!reader) renderAll();
}
// The reader of a paper as its own page: a new browser tab opens the library at this address.
const readerHref = (p, fileIndex) => '#read=' + encodeURIComponent(p.id) + (fileIndex ? '&file=' + fileIndex : '');
function openFromAddress() {
  const m = /^#read=([^&]+)(?:&file=(\d+))?$/.exec(location.hash);
  const p = m && DATA.papers.find(x => x.id === decodeURIComponent(m[1]));
  if (!APP || !p || !(p.files.length || p.arxiv)) return;
  const i = Number(m[2]) || 0;
  openReader(p, i < p.files.length ? i : 0, {wide: true});
}
function openReader(p, fileIndex, opts) {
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
  // The side panel folds away to a thin strip (remembered; a reader in its own tab starts folded).
  const body = el('div', {class: 'rbody'});
  const fold = on => { body.classList.toggle('folded', on); if (!(opts && opts.wide)) store.set('folded', on ? '1' : ''); };
  const strip = el('button', {class: 'rstrip', title: 'Show notes and details', onclick: () => fold(false)}, '‹', el('span', {}, 'Notes'));
  const showTab = which => {
    if (reader) reader.tab = which;
    put(tabs, ['Notes', 'Details'].map(t => el('button', {class: 'tab' + (t === which ? ' on' : ''), onclick: () => showTab(t)}, t)),
      el('span', {class: 'spacer'}),
      el('button', {class: 'rfold', title: 'Hide this panel (the PDF takes the full width)', onclick: () => fold(true)}, '›'));
    put(pane, which === 'Notes' ? notes.node : detailsGrid(reader ? reader.p : p, false));
    if (which !== 'Notes') typeset(pane);
  };
  showTab('Notes');
  const fileSel = p.files.length > 1 ? el('select', {title: 'Which PDF to show'}, p.files.map((x, i) =>
    el('option', {value: i}, (x.folder ? x.folder + '/' : '') + x.name))) : null;
  const wide = !!(opts && opts.wide);  // a reader in its own tab stays one when it reopens
  if (fileSel) { fileSel.value = String(fileIndex || 0); fileSel.addEventListener('change', async () => { if (await closeReader()) openReader(p, Number(fileSel.value), {wide}); }); }
  put(root,
    el('div', {class: 'rhead'},
      el('button', {onclick: closeReader, title: 'Back to the list (your notes are saved)'}, '← Library'),
      el('span', {class: 'rtitle', title: p.title}, p.title),
      fileSel,
      f ? el('a', {href: readerHref(p, fileIndex), target: '_blank', rel: 'noopener', class: 'small',
        title: 'Open this reader in a new browser tab, full width (saving and notes still work)',
        onclick: e => moveToNewTab(e), onauxclick: e => { if (e.button === 1) moveToNewTab(e); }}, 'Open in new tab') : null),
    body);
  put(body, pdfPane, divider, el('div', {class: 'rside'}, tabs, pane), strip);
  fold(opts && opts.wide ? true : store.get('folded') === '1');
  if (wide) history.replaceState(null, '', readerHref(p, fileIndex));
  typeset(root.querySelector('.rtitle'));
  reader = {p, frame, notes, fileIndex: fileIndex || 0, tab: 'Notes', showTab, wide};
}
// Two readers of one PDF would save over each other: this one closes as the new tab opens,
// after its notes are saved (so the new tab shows them).
async function moveToNewTab(e) {
  e.preventDefault();
  if (!reader) return;
  const href = e.currentTarget.href;
  if (pdfDirty() && !confirm('Your highlights or drawings in this PDF are not saved yet. Open it in a new tab anyway (they are lost)?')) return;
  await reader.notes.flush();
  window.open(href, '_blank', 'noopener');
  await closeReader(true);
}
function pdfDirty() {
  try { return !!(reader && reader.frame && reader.frame.contentWindow.readerIsDirty && reader.frame.contentWindow.readerIsDirty()); }
  catch (e) { return false; }
}
// force: close without asking about unsaved highlights (the person was asked already)
async function closeReader(force) {
  if (!reader) return true;
  if (force !== true && pdfDirty() && !confirm('Your highlights or drawings in this PDF are not saved yet. Close without saving them?')) return false;
  await reader.notes.flush();
  reader = null;
  $('reader').classList.remove('on'); put($('reader')); document.body.style.overflow = '';
  if (location.hash) history.replaceState(null, '', location.pathname + location.search);
  await reload();
  return true;
}
// Alt+Left and the mouse's back button: back to where a link in the PDF was followed from,
// never away from the library page while the reader is open.
const readerBack = () => { try { reader.frame.contentWindow.readerBack(); } catch (e) {} };
// On a Mac, Option+Left in a text box moves the cursor by a word: leave it to the text box.
// Elsewhere Alt+Left is the browser's Back everywhere, which would leave the library page.
const IS_MAC = /Mac|iPhone|iPad/.test(navigator.platform);
const inTextBox = t => t && (t.tagName === 'TEXTAREA' || t.isContentEditable ||
  (t.tagName === 'INPUT' && !/^(checkbox|radio|button|submit|reset)$/.test(t.type)));
document.addEventListener('keydown', e => {
  if (!reader || !e.altKey || e.shiftKey || e.ctrlKey || e.metaKey || e.key !== 'ArrowLeft') return;
  if (IS_MAC && inTextBox(e.target)) return;
  e.preventDefault(); readerBack();
});
document.addEventListener('mouseup', e => { if (reader && e.button === 3) { e.preventDefault(); readerBack(); } });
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
  const wide = open >= 0 && reader.wide;
  if (open >= 0 && !(await closeReader())) return;
  if (!(await act('/api/undo_edits', {id: p.id, sha1: f.sha1, folder: f.folder}, 'Annotations removed'))) return;
  await reload();
  const q = DATA.papers.find(x => x.id === p.id);
  if (open >= 0 && q) openReader(q, open, {wide});
}
