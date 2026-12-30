// ---------- reader (PDF + notes side by side) ----------
let reader = null;
// Call a function of the PDF's frame; undefined if there is no PDF, or it is not loaded yet.
function inFrame(name, ...args) { try { return reader.frame.contentWindow[name](...args); } catch (e) { return undefined; } }
const fromReader = frame => !!(reader && reader.frame && reader.frame.contentWindow === frame);   // a message from the open PDF
// Highlights were saved. beside: the PDF had been changed by another program meanwhile, so they are
// in a second PDF, which the reader goes on with.
window.libraryPdfSaved = async (id, sha1, beside) => {
  await reloadQuiet();
  if (!reader || reader.p.id !== id) return;
  const i = reader.p.files.findIndex(f => f.sha1 === sha1);
  if (i >= 0) showFile(i);
  if (beside) toast('This PDF was also changed by another program. Both are kept: that version as it is, yours as “' + beside + '”.', 12000);
};
// Another file of the paper is now the one shown: the address and the choice of PDFs follow.
function showFile(i) {
  reader.fileIndex = i; reader.drawFiles();
  if (!closing) history.replaceState(history.state, '', readerHref(reader.p, i, reader.page));
}
// A PDF or note open here may be changed by another program or by OneDrive: look every few
// seconds, show the new version, and keep what is being typed or drawn here.
const LOOK_EVERY = 4000;
let looking = false;
async function lookOutside(first) {
  for (const nb of noteBoxes) if (nb.node.isConnected) nb.refresh(); else noteBoxes.delete(nb);
  const shown = () => inFrame('readerFile');
  const s = shown(), r = reader;
  if (looking || !s || s.busy) return;
  looking = true;
  try {
    const now = await api('/api/pdf_state?' + new URLSearchParams({id: r.p.id, sha1: s.sha1, folder: s.folder, name: s.name}));
    const t = reader === r && shown();
    // with highlights not saved yet, saving keeps both versions
    if (t && t.dirty && t.sha1 === s.sha1 && now.sha1 !== s.sha1 && r.told !== now.sha1) {
      r.told = now.sha1;
      toast('This PDF was changed by another program, and your highlights here are not saved yet. Save to library keeps both versions.', 9000);
    }
    if (!t || t.busy || t.dirty || t.sha1 !== s.sha1 || (now.sha1 === s.sha1 && now.name === s.name && now.folder === s.folder)) return;
    await leavePlace();
    await reloadQuiet();
    const i = reader === r ? r.p.files.findIndex(f => f.sha1 === now.sha1 && f.name === now.name && f.folder === now.folder) : -1;
    if (i < 0 || (shown() || {}).dirty) return;
    // in place of the old address: the browser's Back would lead to a file that is no longer there
    r.frame.contentWindow.location.replace(readerSrc(r.p, r.p.files[i], r.page));
    showFile(i);
    if (now.doubt && now.sha1 !== s.sha1) toast({other: 'This file now seems to hold another paper.', older: 'This file is now an older version, without the latest highlights.', damaged: 'This file is now damaged.'}[now.doubt] + ' Go back to the library to decide what to do.', 9000);
    else if (!first && now.sha1 !== s.sha1) toast('This PDF was changed by another program: the new version is shown.');
  } catch (e) {} finally { looking = false; }
}
if (APP) setInterval(() => { if (document.visibilityState === 'visible') lookOutside(); }, LOOK_EVERY);
function readerSrc(p, f, page) {
  const q = new URLSearchParams({file: '/' + pdfHref(f), id: p.id, sha1: f.sha1, folder: f.folder, name: f.name});
  if (page) q.set('page', page);
  return '/reader?' + q;
}
async function reloadQuiet() {
  try { DATA = prepare(await api('/api/library')); } catch (e) { return; }
  rowCache.clear(); if (!reader) { renderAll(); return; }
  const q = byId(reader.p.id), files = p => JSON.stringify(p.files);
  if (!q || files(q) === files(reader.p)) return;
  reader.p = q;   // e.g. "Remove my annotations" after the first highlight
  if (reader.tab === 'Details') keepCursor(() => reader.showTab('Details'));
}
// The reader is a page of its own: the paper, its file and the page shown are in the address
// (#read=ID&file=1&page=5). The browser's Back returns to the list, F5 keeps the paper open,
// and a bookmark or a new tab opens it.
const readerHref = (p, fileIndex, page) => '#read=' + encodeURIComponent(p.id) + (fileIndex ? '&file=' + fileIndex : '') +
  (page > 1 ? '&page=' + page : '');
function readAddress() {
  const m = /^#read=([^&]+)(?:&file=(\d+))?(?:&page=(\d+))?$/.exec(location.hash);
  let p = null;
  try { p = m && byId(decodeURIComponent(m[1])); } catch (e) {}
  if (!APP || !p || !(p.files.length || p.arxiv)) return null;
  const i = Number(m[2]) || 0;
  return {p, file: i < p.files.length ? i : 0, page: Number(m[3]) || 0};
}
// history.state.reader: "list" when the list is the entry before this one (Back leads there),
// "link" when a paper with a link to this one is, "tab" for a reader opened by its address (it takes the full width).
const readerState = () => (history.state && history.state.reader) || '';
function openFromAddress() {
  const a = readAddress();
  if (a) openReader(a.p, a.file, {wide: readerState() === 'link' ? !!history.state.wide : readerState() !== 'list', page: a.page});
}
// Back, Forward or an edited address
let leaving = null;   // set while the reader closes itself with history.back()
window.addEventListener('popstate', async () => {
  if (leaving) { leaving(); return; }
  const a = readAddress();
  if (reader && (!a || a.p.id !== reader.p.id || a.file !== reader.fileIndex)) {
    const here = readerHref(reader.p, reader.fileIndex, reader.page), state = {reader: 'list'};
    if (!(await closeReader(false, true))) { history.pushState(state, '', here); return; }
  }
  if (!reader) openFromAddress();
});
// The page shown, told by the PDF frame: into the address (browsers limit how often)
let pageTimer = null;
window.libraryReaderPage = (frame, page) => {
  if (!fromReader(frame)) return;
  reader.page = page;
  clearTimeout(pageTimer);
  pageTimer = setTimeout(() => {
    if (reader && !closing) history.replaceState(history.state, '', readerHref(reader.p, reader.fileIndex, reader.page));
  }, 400);
};
function openReader(p, fileIndex, opts) {
  hidePop();
  const root = $('reader'); root.classList.add('on'); document.body.style.overflow = 'hidden';
  const f = p.files[fileIndex || 0];
  const split = Number(store.get('split')) || 60;
  const pdfPane = el('div', {class: 'rpdf', style: 'flex:0 0 ' + split + '%'});
  let frame = null;
  if (f) {
    frame = el('iframe', {src: readerSrc(p, f, opts && opts.page), title: 'PDF'});
    frame.addEventListener('load', () => lookOutside(true), {once: true});
    pdfPane.append(frame);
  } else {
    pdfPane.append(el('div', {class: 'nopdf'}, el('p', {}, 'No PDF stored for this paper.'),
      onlineHref(p) ? el('p', {}, el('a', {href: onlineHref(p), target: '_blank', rel: 'noopener'}, 'Open it online')) : null,
      APP ? el('p', {}, downloadPdf(p, closeReader)) : null));
  }
  const divider = el('div', {class: 'rdiv', title: 'Drag to resize'});
  divider.addEventListener('mousedown', e => {
    e.preventDefault(); if (frame) frame.style.pointerEvents = 'none';
    const move = ev => { const pct = Math.min(80, Math.max(25, 100 * ev.clientX / window.innerWidth)); pdfPane.style.flex = '0 0 ' + pct + '%'; store.set('split', String(Math.round(pct))); };
    const up = () => { document.removeEventListener('mousemove', move); document.removeEventListener('mouseup', up); if (frame) frame.style.pointerEvents = ''; };
    document.addEventListener('mousemove', move); document.addEventListener('mouseup', up);
  });
  const notes = notesBox(p, false);
  const marks = f ? marksPanel(p, notes, opts && opts.goal) : null;   // the PDF's highlights and comments, to copy
  if (marks) notes.node.firstElementChild.after(marks.node);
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
  const fileBox = el('span', {style: 'display:contents'});
  const wide = !!(opts && opts.wide);  // a reader in its own tab stays one when it reopens
  const drawFiles = () => {
    const q = reader ? reader.p : p;
    if (q.files.length < 2) { put(fileBox); return; }
    const sel = el('select', {title: 'Which PDF to show'}, q.files.map((x, i) => el('option', {value: i}, fileLabel(x))));
    sel.value = String(reader ? reader.fileIndex : fileIndex || 0);
    sel.addEventListener('change', async () => { if (await closeReader(false, true)) openReader(q, Number(sel.value), {wide}); });
    put(fileBox, sel);
  };
  drawFiles();
  put(root,
    el('div', {class: 'rhead'},
      el('button', {onclick: () => closeReader(), title: 'Back to the list (your notes are saved)'}, '← Library'),
      el('span', {class: 'rtitle', title: p.title}, p.title),
      fileBox,
      f ? el('a', {href: readerHref(p, fileIndex), target: '_blank', rel: 'noopener', class: 'small',
        title: 'Open this reader in a new browser tab, full width (saving and notes still work)',
        onclick: e => moveToNewTab(e), onauxclick: e => { if (e.button === 1) moveToNewTab(e); }}, 'Open in new tab') : null),
    body);
  put(body, pdfPane, divider, el('div', {class: 'rside'}, tabs, pane), strip);
  fold(opts && opts.wide ? true : store.get('folded') === '1');
  const page = (opts && opts.page) || 0, address = readerHref(p, fileIndex, page);
  if (opts && opts.push) history.pushState({reader: 'link', wide}, '', address);
  else if (/^#read=/.test(location.hash)) history.replaceState({reader: readerState() || (wide ? 'tab' : 'list'), wide}, '', address);
  else history.pushState({reader: 'list'}, '', address);
  typeset(root.querySelector('.rtitle'));
  reader = {p, frame, notes, marks, fileIndex: fileIndex || 0, tab: 'Notes', showTab, drawFiles, wide, page,
    openNotes: () => { if (body.classList.contains('folded')) fold(false); if (reader.tab !== 'Notes') showTab('Notes'); }};
  if (readerChannel) readerChannel.postMessage({type: 'open', id: p.id, from: TAB_ID});
}
// Two readers of one PDF would save over each other: this one closes as the new tab opens,
// after its notes are saved (so the new tab shows them).
async function moveToNewTab(e) {
  e.preventDefault();
  if (!reader || reader.moving) return;  // a second click while this one runs
  const href = e.currentTarget.href;
  if (pdfDirty() && !confirm('Your highlights or drawings in this PDF are not saved yet. Open it in a new tab anyway (they are lost)?')) return;
  leavePlace();
  const saving = reader.notes.flush();  // sent now, before the new tab asks for the notes
  const tab = window.open(href, '_blank');  // at once, while the click still allows a new tab
  if (!tab) { toast('The browser blocked the new tab'); return; }
  try { tab.opener = null; } catch (err) {}
  reader.moving = true;
  await saving;
  await closeReader(true);
}
// One reader per paper across the browser's tabs: a reader opening a paper takes over from the
// same paper's reader in other tabs, which then says so (unless that one has unsaved
// highlights; then the new one is told).
const readerChannel = 'BroadcastChannel' in window ? new BroadcastChannel('library-reader') : null;
if (readerChannel) readerChannel.onmessage = async ({data}) => {
  if (!reader || !data || reader.p.id !== data.id || data.from === TAB_ID) return;
  if (data.type === 'open') {
    if (pdfDirty() && !(await savePdfNow())) { readerChannel.postMessage({type: 'busy', id: data.id, from: TAB_ID}); return; }
    await parkReader();
  } else if (data.type === 'busy') {
    toast('This paper is also open in another tab, with unsaved highlights: save them there first');
  }
};
async function parkReader() {
  const {p, fileIndex, wide, page} = reader;
  await Promise.all([leavePlace(), leaveNotes(reader.notes)]);
  // no PDF and no notes to save here any more, but still this paper's page
  reader = {p, frame: null, notes: {flush: async () => true, isDirty: () => false}, fileIndex, tab: '', showTab: () => {}, drawFiles: () => {}, wide, page, parked: true};
  put($('reader'),
    el('div', {class: 'rhead'}, el('button', {onclick: () => closeReader()}, '← Library'), el('span', {class: 'rtitle'}, p.title)),
    el('div', {class: 'rparked'},
      el('p', {}, el('b', {}, 'This paper is now open in another tab.')),
      el('p', {class: 'muted'}, 'A paper is open in one tab at a time, so that highlights and notes are not saved over each other. Everything you did here is saved.'),
      el('p', {}, el('button', {class: 'primary', onclick: async () => {
        await reload();   // the notes and highlights made in the other tab
        const q = byId(p.id);
        if (!q) { closeReader(); return; }
        reader = null;
        openReader(q, fileIndex < q.files.length ? fileIndex : 0, {wide});
      }}, 'Read it here instead'))));
  typeset($('reader').querySelector('.rtitle'));
}
const TAB_ID = Math.random().toString(36).slice(2);
// Save the open PDF's highlights now (automatic saving on): true when nothing is left unsaved.
async function savePdfNow() {
  try {
    const w = reader && reader.frame && reader.frame.contentWindow;
    if (!w || !w.readerSaveNow || !w.readerAutoSave || !w.readerAutoSave()) return false;
    return await w.readerSaveNow();
  } catch (e) { return false; }
}
const pdfDirty = () => !!inFrame('readerIsDirty');
// The PDF frame saves the page and zoom it is at; wait for it (not for long) before removing the frame.
function leavePlace() {
  return Promise.race([inFrame('readerLeaving'), new Promise(done => setTimeout(done, 1500))]);
}
// force: close without asking about unsaved highlights (the person was asked already)
// stay: leave the address alone (another reader follows, or Back has changed it already)
let closing = null;   // a second click while it closes must not take a second step back, nor may the address change
function closeReader(force, stay) {
  if (!closing) closing = closeNow(force, stay).finally(() => { closing = null; });
  return closing;
}
async function closeNow(force, stay) {
  if (!reader) return true;
  const id = reader.p.id;
  if (force !== true && pdfDirty() && !(await savePdfNow()) &&
      !confirm('Your highlights or drawings in this PDF are not saved yet. Close without saving them?')) return false;
  await Promise.all([leavePlace(), leaveNotes(reader.notes)]);
  reader = null;
  clearTimeout(pageTimer);
  $('reader').classList.remove('on'); put($('reader')); document.body.style.overflow = '';
  if (stay !== true && readAddress()) {
    // the list is one step back; a reader opened by its address becomes the list
    if (readerState() === 'list') {
      await new Promise(done => { leaving = done; setTimeout(done, 1000); history.back(); });
      leaving = null;
    } else history.replaceState(null, '', location.pathname + location.search);
  }
  await reload();
  if (stay !== true) {   // the keyboard goes on from the paper just read
    const box = Array.from(document.querySelectorAll('input.sel')).find(b => b.dataset.id === id), row = box && box.closest('tr');
    if (row && (document.activeElement === document.body || !document.activeElement)) row.querySelector('a.title').focus({preventScroll: true});
  }
  return true;
}
// Esc: first what is open in the PDF (find bar, tool), then the reader itself
// Esc pressed in the PDF with nothing open there
window.libraryReaderEscape = () => { if (reader && $('modal').hidden) closeReader(); };
// The PDF takes the keys (arrows, Page Down, Ctrl+F) once it is open, unless something is being typed.
window.libraryReaderReady = () => !!reader && $('modal').hidden && !inTextBox(document.activeElement);
const readerEscape = () => inFrame('readerEscape');
// Alt+Left and the mouse's back button: back to where a link in the PDF was followed from,
// never away from the library page while the reader is open.
const readerBack = () => inFrame('readerBack');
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
  if (inFrame('readerCanGoBack')) { e.preventDefault(); readerBack(); }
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
    const name = (prompt('Name of the new project folder (inside papers/):') || '').trim();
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
  const q = byId(p.id);
  if (open >= 0 && q) openReader(q, open, {wide});
}
