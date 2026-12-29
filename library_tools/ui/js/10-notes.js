// ---------- notes (stored as notes/<key>.md) ----------
const NOTES_HINT = 'Markdown with LaTeX: $E = mc^2$ inline, $$\\int f\\,dx$$ displayed, # heading, - list, **bold**, | table |, \\$ for a dollar sign, [[ to link another paper. Saved automatically.';
function notesBox(p, compact) {
  const locked = p.notes_unread ? el('div', {class: 'vnote small unreadnote'}, 'The notes file of this paper cannot be read at the moment (open in another program, or not text). What it says is not shown here.') : null;
  let body = p.notes || '', version = p.notes_version || '', dirty = false, timer = null, ta = null, saving = 0;
  let offline = false, refused = false;
  let sent = null;   // the text last sent to the app
  const box = el('div', {class: 'field notes'});
  const rendered = el('div', {class: 'rendered'});
  const view = el('div', {class: 'notesview'}, rendered);   // the typing box goes beside the result where there is room
  rendered.addEventListener('click', e => {   // a link to a page of the PDF (30-marks.js)
    const a = e.target.closest('a[data-page]');
    if (!a || e.ctrlKey || e.metaKey || e.shiftKey) return;
    e.preventDefault(); followPageLink(byId(p.id) || p, a.dataset.page);
  });
  const status = el('span', {class: 'hint'});
  const editBtn = el('button', {class: 'link small'});
  const codeBtn = APP ? el('button', {class: 'link small', title: 'Open this note as a Markdown file in VS Code (notes/' + (p.key || 'untitled') + '.md)'}, 'Open in VS Code') : null;
  const imageBtn = el('button', {class: 'link small', hidden: true, title: 'Add an image from this computer; you can also paste one (Ctrl+V) or drop it here',
    onclick: () => chooseImages(addImages)}, 'Add image…');
  const conflict = el('div', {class: 'conflict', hidden: true});
  const show = text => {
    rendered.innerHTML = text ? renderNotes(text, APP ? p : null) : '<span class="muted small">No notes yet.' + (APP ? ' Click <b>Add notes</b>' + (codeBtn ? ' or open the file in VS Code' : '') + '.' : '') + '</span>';
    typeset(rendered);
  };
  const label = () => {
    imageBtn.hidden = !ta; editBtn.title = ta ? 'Show only the formatted notes (Esc)' : 'Type notes, with the result beside or below';
    editBtn.textContent = ta ? 'Hide typing box' : (body ? 'Edit notes' : 'Add notes');
  };
  // One save after the other: of two at once, the later text could arrive first and look like a
  // change made by another program.
  let last = null;
  function save(force) {
    const run = last ? last.then(() => saveNow(force)) : saveNow(force), mine = run.catch(() => {}).then(() => { if (last === mine) last = null; });
    last = mine;
    return run;
  }
  async function saveNow(force) {
    if (!ta || (!dirty && !force)) return true;
    clearTimeout(timer); status.textContent = 'Saving…';
    const text = ta.value, before = sent; sent = text;
    saving++;
    try {
      const j = await api('/api/update', {id: p.id, fields: {notes: text, notes_version: version}});
      conflict.hidden = true; offline = refused = false;
      version = j.notes_version || ''; body = text; p.notes = text; p.notes_version = version; prepareOne(p);
      if (ta && ta.value === text) {
        dirty = false;
        if ((noteDrafts.get(p.id) || {}).from === api_) noteDrafts.delete(p.id);
      }
      for (const nb of noteBoxes) if (nb !== api_ && nb.id === p.id) nb.refresh();   // the same notes in the reader or in Details
      status.textContent = 'Saved ✓'; return true;
    } catch (e) {
      if (e.status === 409 && !(e.data && e.data.conflict)) {
        sent = before;
        // the app is busy (e.g. rescanning): keep the text and try again shortly
        status.textContent = 'Waiting for the app to finish its task… your text is kept';
        clearTimeout(timer); timer = setTimeout(() => save(true), 3000);
        return false;
      }
      if (e.data && e.data.conflict) {
        // the "other program" may be this page: a save under way while the page was drawn again
        const there = await api('/api/note?id=' + encodeURIComponent(p.id)).catch(() => null);
        if (there && ta && before !== null && there.version !== version && noteText(there.body) === noteText(before)) { version = there.version; return saveNow(true); }
        if (there && ta && !there.version) {   // its file was renamed or deleted: what is typed goes into a new one
          version = ''; const ok = await saveNow(true);
          if (ok) toast('The file of these notes was renamed or deleted in another program: your text is saved in a new one.');
          return ok;
        }
        sent = before; status.textContent = '';
        // changes in different places: both are kept, without a question
        const both = there && ta ? mergeNotes(body, ta.value, there.body) : null;
        if (both && both.merged !== null) {
          setText(both.merged); body = there.body; version = there.version; dirty = true; show(ta.value);
          const ok = await saveNow(true);
          if (ok) toast('This note was also changed in another program: both changes are kept.');
          return ok;
        }
        conflict.hidden = false;
        put(conflict, 'The same lines of this note were changed in another program (e.g. VS Code). ',
          el('button', {class: 'link', onclick: async () => {
            const j = await api('/api/note?id=' + encodeURIComponent(p.id)).catch(() => null);
            if (!j || !ta) return;
            const m = mergeNotes(body, ta.value, j.body);
            setText(m.merged === null ? m.both : m.merged); body = j.body; version = j.version; conflict.hidden = true; dirty = true; show(ta.value); save(true);
          }}, 'Keep both'), ' · ',
          el('button', {class: 'link', onclick: () => reloadNote(true)}, 'Load that version'), ' · ',
          el('button', {class: 'link', onclick: async () => { const j = await api('/api/note?id=' + p.id); version = j.version; conflict.hidden = true; save(true); }}, 'Keep mine'));
      } else if (!e.status) {   // the app was stopped: save as soon as it runs again
        if (!offline) toast(e.message);
        offline = true; sent = before; status.textContent = 'Not saved: the app is not running. Your text is kept here';
        clearTimeout(timer); timer = setTimeout(() => save(true), 5000);
      } else if (lostNotes(p, ta && ta.value, e.message)) status.textContent = '';
      else {   // e.g. the file or its folder is read-only: this stays here until it is written
        if (!refused) toast(e.message);
        refused = true; sent = before; status.textContent = 'Not saved: the notes file cannot be written. Your text is kept here and tried again';
        clearTimeout(timer); timer = setTimeout(() => save(true), 5000);
      }
      return false;
    } finally { saving--; }
  }
  // Another text in the open box; the cursor stays at the same words.
  function setText(text) {
    const old = ta.value, at = ta.selectionStart, top = ta.scrollTop, focused = document.activeElement === ta;
    let same = 0; while (same < at && old[same] === text[same]) same++;
    ta.value = text;
    if (focused) { const pos = same === at ? at : Math.max(0, text.length - (old.length - at)); ta.setSelectionRange(pos, pos); }
    ta.scrollTop = top;
  }
  async function reloadNote(discard) {
    if ((dirty || saving) && !discard) return;
    let j; try { j = await api('/api/note?id=' + encodeURIComponent(p.id)); } catch (e) { return; }
    if ((dirty || saving) && !discard) return;   // typed meanwhile: saving looks at both
    conflict.hidden = true;
    if (j.version === version && !discard) return;
    body = j.body; version = j.version; p.notes = body; p.notes_version = version; dirty = false; prepareOne(p);
    if (ta) setText(body);
    show(body); label(); rowCache.delete(p.id);
  }
  function openEditor() {
    ta = el('textarea', {placeholder: NOTES_HINT, rows: compact ? 8 : 18, 'data-keep': 'notes:' + p.id}); ta.value = body;
    linkPicker(ta, p.id);   // first: its Esc and Enter come before those of the box
    ta.addEventListener('input', () => {
      dirty = true; status.textContent = 'Editing…';
      clearTimeout(timer); timer = setTimeout(() => { show(ta.value); save(); }, 900);
    });
    ta.addEventListener('paste', e => {
      const images = pastedImages(e.clipboardData);
      if (images.length) { e.preventDefault(); addImages(images); }
    });
    ta.addEventListener('keydown', e => {
      if (e.key === 'Escape' || (e.key === 'Enter' && (e.ctrlKey || e.metaKey))) { e.preventDefault(); e.stopPropagation(); closeEditor(); }
    });
    view.insertBefore(el('div', {class: 'editor'}, ta, el('div', {class: 'hint', style: 'margin:3px 0 6px'}, NOTES_HINT + ' Paste (Ctrl+V) or drop an image to add it. Esc hides this box.')), rendered);
    label(); ta.focus();
    if (APP) reloadNote();   // it may have been changed in another program since the page was drawn
  }
  async function closeEditor() {
    do {   // again for what was typed or added while it was being saved
      if (!(await save())) { if (!conflict.hidden) toast('First choose above the box which version of this note to keep.'); return; }
      while (saving) await new Promise(r => setTimeout(r, 50));
      if (!ta) return;
    } while (dirty);
    const ed = box.querySelector('.editor'); if (ed) ed.remove();
    ta = null; label(); show(body);
    if (compact) { rowCache.delete(p.id); }
  }
  editBtn.addEventListener('click', () => ta ? closeEditor() : openEditor());
  if (codeBtn) codeBtn.addEventListener('click', async () => {
    await save();
    try {
      const j = await api('/api/note_file', {id: p.id});
      if (j.vscode) { window.location.href = j.vscode; toast('Opening in VS Code… (save there; the app picks it up)'); return; }
      openModal('VS Code is not installed', el('div', {},
        el('p', {}, 'Your notes on this paper are a plain Markdown file, ', el('code', {class: 'nomath'}, j.rel),
          ', in the library folder. Any text editor can change it; the app picks up what you save.'),
        el('p', {class: 'small muted'}, 'To use VS Code, install it from code.visualstudio.com.')),
        [el('button', {class: 'primary', onclick: async () => { closeModal(); await act('/api/open_note', {id: p.id}, 'Opening it…'); }},
          'Open it with my default editor')]);
    } catch (e) { alert(e.message); }
  });
  box.append(el('div', {class: 'row', style: 'justify-content:space-between'}, el('span', {class: 'lbl'}, 'Notes'),
    el('span', {class: 'row'}, status, APP ? imageBtn : null, APP ? editBtn : null, codeBtn)), ...(locked ? [locked] : []), conflict, view);
  label(); show(body);
  const draft = noteDrafts.get(p.id);
  if (APP && draft !== undefined) {  // the editor was open before the page was redrawn, or its text is not saved yet
    noteDrafts.delete(p.id); draft.from.drop(); noteBoxes.delete(draft.from);
    version = draft.version; body = draft.base; sent = draft.sent;   // a change made elsewhere meanwhile is still noticed
    openEditor(); ta.value = draft.text; dirty = draft.dirty; show(draft.text);
    if (dirty) timer = setTimeout(() => save(true), 300);
  }
  // While the page is closing, a normal request may be cancelled: send unsaved text with keepalive.
  const lastChance = () => {
    if (!ta || !dirty) return;
    try { fetch('/api/update', {method: 'POST', keepalive: true, headers: {'X-Token': CFG.token, 'Content-Type': 'application/json'},
      body: JSON.stringify({id: p.id, fields: {notes: ta.value, notes_version: version}})}); } catch (e) {}
  };
  // Add a paragraph at the end of the notes (from the Ask tab), saved at once.
  async function add(text, again) {
    if (ta) { ta.value = (ta.value.trim() ? ta.value.replace(/\s*$/, '\n\n') : '') + text; dirty = true; show(ta.value); return save(true); }
    const old = body;
    body = (body.trim() ? body.replace(/\s*$/, '\n\n') : '') + text;
    try {
      const j = await api('/api/update', {id: p.id, fields: {notes: body, notes_version: version}});
      version = j.notes_version || ''; p.notes = body; p.notes_version = version; prepareOne(p);
      show(body); label(); return true;
    } catch (e) {
      body = old;
      // changed in another program a moment ago: add to what it is now
      if (e.data && e.data.conflict && !again) { await reloadNote(true); return add(text, true); }
      toast(e.data && e.data.conflict ? 'The note was changed elsewhere: open Notes and try again' : e.message); return false;
    }
  }
  // Images are saved beside the notes and linked at the cursor, or at the end when the editor is closed.
  async function addImages(files) {
    status.textContent = 'Adding the image…';
    const links = await saveNoteImages(p, files);
    status.textContent = '';
    if (!links.length) return;
    return insert(links.join('\n\n'));
  }
  // Paragraphs at the cursor, or at the end when the typing box is closed; saved at once.
  async function insert(text) {
    if (!ta) return add(text);
    const before = ta.value.slice(0, ta.selectionStart), after = ta.value.slice(ta.selectionEnd);
    const insert = (/(^|\n\n)$/.test(before) ? '' : before.endsWith('\n') ? '\n' : '\n\n') + text + (after.startsWith('\n\n') ? '' : after.startsWith('\n') ? '\n' : '\n\n');
    ta.focus();
    // as if typed, so that Ctrl+Z takes it out again
    if (document.activeElement !== ta || !document.execCommand('insertText', false, insert)) { ta.setRangeText(insert, ta.selectionStart, ta.selectionEnd, 'end'); ta.dispatchEvent(new Event('input')); }
    clearTimeout(timer); show(ta.value); return save();
  }
  if (APP) dropImages(box, addImages);
  const api_ = {node: box, id: p.id, title: p.title, compact, editing: () => !!ta, inConflict: () => !conflict.hidden, isRefused: () => refused,
    draft: () => ({text: ta.value, base: body, version, sent, dirty, from: api_}), text: () => (ta ? ta.value : body), refresh: () => reloadNote(false),
    redraw: () => show(ta ? ta.value : body),
    flush: () => save(), isDirty: () => dirty, drop: () => { clearTimeout(timer); dirty = false; ta = null; }, lastChance, add, insert};
  noteBoxes.add(api_);
  if (APP) reloadNote(false);   // the file may have changed since the page was loaded
  return api_;
}
// Two changed versions of one note. merged: both changes, when they are in different lines, else
// null; both: the text with the two versions of those lines one after the other.
function mergeNotes(base, mine, theirs) {
  const lines = s => { const t = noteText(s); return t ? t.split('\n') : []; };
  const B = lines(base), M = lines(mine), T = lines(theirs);
  const change = X => {   // the lines a..b of the old text became these
    let a = 0, z = 0;
    while (a < B.length && a < X.length && B[a] === X[a]) a++;
    while (z < B.length - a && z < X.length - a && B[B.length - 1 - z] === X[X.length - 1 - z]) z++;
    return {a, b: B.length - z, text: X.slice(a, X.length - z)};
  };
  const m = change(M), t = change(T), same = M.join('\n') === T.join('\n');
  if (same || (t.a === t.b && !t.text.length)) return {merged: M.join('\n'), both: M.join('\n')};
  if (m.a === m.b && !m.text.length) return {merged: T.join('\n'), both: T.join('\n')};
  const [x, y] = m.a <= t.a ? [m, t] : [t, m];
  if (x.b < y.a) return {merged: [...B.slice(0, x.a), ...x.text, ...B.slice(x.b, y.a), ...y.text, ...B.slice(y.b)].join('\n'), both: ''};
  const a = x.a, b = Math.max(m.b, t.b), part = c => [...B.slice(a, c.a), ...c.text, ...B.slice(c.b, b)];
  return {merged: null, both: [...B.slice(0, a), ...part(m), '', '*From the other program:*', '', ...part(t), ...B.slice(b)].join('\n')};
}
// The paper left the library while its notes were typed (going back to a backup in another tab): the text
// stays on the screen until it is copied.
function lostNotes(p, text, why) {
  if (byId(p.id) && !/^No paper /.test(why) || !(text || '').trim()) return false;
  const kept = el('textarea', {rows: 10, 'aria-label': 'Your notes'}); kept.value = text;
  openModal('These notes could not be saved', el('div', {}, el('p', {class: 'intro'}, '“' + p.title + '” is no longer in the library: it was removed in another tab, or an earlier backup without it is open now. Copy your text to keep it.'), kept),
    [el('button', {class: 'primary', onclick: async () => { if (await copyText(kept.value)) { noteDrafts.delete(p.id); closeModal(); toast('Copied ✓'); } else kept.select(); }}, 'Copy the text')], true);
  unsaved = () => true;
  return true;
}
const noteBoxes = new Set();
const noteDrafts = new Map();  // paper id -> an open editor's text, version and box, while no box shows it (29-keeptext.js)
const noteText = text => String(text).replace(/\r\n/g, '\n').replace(/^\n+|\n+$/g, '');   // as the app keeps notes
window.addEventListener('focus', () => lookOutside());
