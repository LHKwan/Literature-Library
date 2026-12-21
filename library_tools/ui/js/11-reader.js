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
  let askBox = null;  // the Ask tab, made when first opened (its conversation lasts while the reader is open)
  // The side panel folds away to a thin strip (remembered; a reader in its own tab starts folded).
  const body = el('div', {class: 'rbody'});
  const fold = on => { body.classList.toggle('folded', on); if (!(opts && opts.wide)) store.set('folded', on ? '1' : ''); };
  const strip = el('button', {class: 'rstrip', title: 'Show notes and details', onclick: () => fold(false)}, '‹', el('span', {}, 'Notes'));
  const showTab = which => {
    // the Ask tab is always there: without an AI it still makes a prompt to paste into any AI chat
    if (reader) reader.tab = which;
    put(tabs, ['Notes', 'Details', 'Ask'].map(t => el('button', {class: 'tab' + (t === which ? ' on' : ''), onclick: () => showTab(t)}, t)),
      el('span', {class: 'spacer'}),
      el('button', {class: 'rfold', title: 'Hide this panel (the PDF takes the full width)', onclick: () => fold(true)}, '›'));
    if (which === 'Ask' && !askBox) askBox = askPane(p, f, notes);
    put(pane, which === 'Notes' ? notes.node : which === 'Ask' ? askBox.node : detailsGrid(reader ? reader.p : p, false));
    if (which === 'Details') typeset(pane);
    if (which === 'Ask') askBox.focus();
  };
  showTab('Notes');
  const fileSel = p.files.length > 1 ? el('select', {title: 'Which PDF to show'}, p.files.map((x, i) =>
    el('option', {value: i}, fileLabel(x)))) : null;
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
  if (readerChannel) readerChannel.postMessage({type: 'open', id: p.id, from: TAB_ID});
}
// Two readers of one PDF would save over each other: this one closes as the new tab opens,
// after its notes are saved (so the new tab shows them).
async function moveToNewTab(e) {
  e.preventDefault();
  if (!reader || reader.moving) return;  // a second click while this one runs
  const href = e.currentTarget.href;
  if (pdfDirty() && !confirm('Your highlights or drawings in this PDF are not saved yet. Open it in a new tab anyway (they are lost)?')) return;
  const saving = reader.notes.flush();  // sent now, before the new tab asks for the notes
  const tab = window.open(href, '_blank');  // at once, while the click still allows a new tab
  if (!tab) { toast('The browser blocked the new tab'); return; }
  try { tab.opener = null; } catch (err) {}
  reader.moving = true;
  await saving;
  await closeReader(true);
}
// One reader per paper across the browser's tabs: a reader opening a paper closes the same
// paper's reader in other tabs (unless it has unsaved highlights; then the new one is told).
const readerChannel = 'BroadcastChannel' in window ? new BroadcastChannel('library-reader') : null;
if (readerChannel) readerChannel.onmessage = async ({data}) => {
  if (!reader || !data || reader.p.id !== data.id || data.from === TAB_ID) return;
  if (data.type === 'open') {
    if (pdfDirty() && !(await savePdfNow())) { readerChannel.postMessage({type: 'busy', id: data.id, from: TAB_ID}); return; }
    await closeReader(true);
    toast('This paper was opened in another tab');
  } else if (data.type === 'busy') {
    toast('This paper is also open in another tab, with unsaved highlights: save them there first');
  }
};
const TAB_ID = Math.random().toString(36).slice(2);
// Save the open PDF's highlights now (automatic saving on): true when nothing is left unsaved.
async function savePdfNow() {
  try {
    const w = reader && reader.frame && reader.frame.contentWindow;
    if (!w || !w.readerSaveNow || !w.readerAutoSave || !w.readerAutoSave()) return false;
    return await w.readerSaveNow();
  } catch (e) { return false; }
}
function pdfDirty() {
  try { return !!(reader && reader.frame && reader.frame.contentWindow.readerIsDirty && reader.frame.contentWindow.readerIsDirty()); }
  catch (e) { return false; }
}
// force: close without asking about unsaved highlights (the person was asked already)
async function closeReader(force) {
  if (!reader) return true;
  if (force !== true && pdfDirty() && !(await savePdfNow()) &&
      !confirm('Your highlights or drawings in this PDF are not saved yet. Close without saving them?')) return false;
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
// Backspace, for keyboards where Alt+Left is remapped (not in a text box such as the notes)
document.addEventListener('keydown', e => {
  if (!reader || e.key !== 'Backspace' || e.altKey || e.shiftKey || e.ctrlKey || e.metaKey) return;
  if (inTextBox(e.target) || (e.target && e.target.tagName === 'SELECT')) return;
  let can = false;
  try { can = reader.frame.contentWindow.readerCanGoBack(); } catch (err) {}
  if (can) { e.preventDefault(); readerBack(); }
});
document.addEventListener('mousedown', e => { if (reader && e.button === 3) e.preventDefault(); });
document.addEventListener('mouseup', e => { if (reader && e.button === 3) { e.preventDefault(); readerBack(); } });
window.addEventListener('beforeunload', e => {
  if (pdfDirty()) {
    savePdfNow();   // saved if the page stays (or lives long enough); the browser asks meanwhile
    e.preventDefault(); e.returnValue = '';
  }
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
