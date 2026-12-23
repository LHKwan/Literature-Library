// ---------- highlights and comments of the open PDF into the notes, one at a time ----------
// Each is copied as a quote, with the comment below it and a link to its page. What was copied is
// remembered by its place in the PDF (p.noted, see litlib/library/marks.py), so "Add new" adds only
// the others, also after the copy in the notes was edited or deleted.
const NEAR = 2;   // points: another program may round the corners of a mark
const markHash = text => { let h = 5381; for (const c of text) h = (h * 33 ^ c.codePointAt(0)) >>> 0; return h.toString(36); };
const sameMark = (m, n) => m.page === n.page && m.rect.every((v, i) => Math.abs(v - n.rect[i]) <= NEAR);
function markText(m, f, main, commentOnly) {
  const link = '[p. ' + m.page + '](#page=' + m.page + (main ? '' : '&file=' + encodeURIComponent(f.name)
    .replace(/[()]/g, c => (c === '(' ? '%28' : '%29'))) + ')';
  const quote = m.quote.replace(/\$/g, '\\$');
  return m.quote && !commentOnly ? '> \u201c' + quote + '\u201d (' + link + ')' + (m.note ? '\n\n' + m.note : '') : link + ': ' + m.note;
}
// A page link in the notes: "#page=5", or "#page=2&file=..." for a PDF other than the first.
// The name is compared without the key too, which may have changed since.
function pageOf(p, ref) {
  const m = /^#page=(\d+)(?:&file=(.+))?$/.exec(ref), rest = s => s.slice(s.indexOf('_') + 1);
  let name = '', i = 0;
  try { name = decodeURIComponent(m[2] || ''); } catch (e) {}
  if (name) {
    i = p.files.findIndex(f => f.name === name);
    if (i < 0) i = p.files.findIndex(f => rest(f.name) === rest(name));
  } else if (!p.files.length) i = -1;
  return {page: Number(m[1]), i, name};
}
const pageHref = (p, ref) => { const {page, i} = pageOf(p, ref); return i < 0 ? '#' : readerHref(p, i, page); };
function followPageLink(p, ref) {
  const {page, i, name} = pageOf(p, ref);
  if (i < 0) { toast(name ? 'The PDF of this link is no longer with this paper: ' + name : 'This paper has no PDF here'); return; }
  if (reader && reader.p.id === p.id && reader.frame && reader.fileIndex === i) {
    try { reader.frame.contentWindow.readerGoTo(page); } catch (e) {}
    return;
  }
  openAt(p, i, page);
}
async function openAt(p, i, page) {
  const wide = !!(reader && reader.wide);
  if (reader && !(await closeReader(false, true))) return;
  openReader(byId(p.id) || p, i, {wide, page});
}

// The list above the notes in the reader, folded to one line; nothing at all without marks.
function marksPanel(p, notes) {
  let marks = [], open = false, busy = false, asked = 0;
  const box = el('div', {class: 'marks', hidden: true});
  const here = () => reader && reader.p.id === p.id ? reader : null;
  const file = () => here().p.files[here().fileIndex];
  const paper = () => byId(p.id) || p;
  // 'in' the notes already, 'comment' (copied before, but the comment is new), or 'new'
  const state = m => {
    const main = here().fileIndex === 0, seen = (paper().noted || []).find(n => sameMark(m, n));
    if ((seen && (!m.note || seen.note === markHash(m.note))) || notes.text().includes(markText(m, file(), main))) return 'in';
    return seen ? 'comment' : 'new';
  };
  async function add(list) {
    if (busy || !list.length || !here()) return;
    busy = true; draw();
    try {
      const texts = list.map(m => markText(m, file(), here().fileIndex === 0, state(m) === 'comment'));
      const together = texts.join('\n\n');
      await notes.insert(together);
      if (!notes.text().includes(together)) return;   // the notes said why
      const j = await api('/api/noted', {id: p.id, marks: list.map(m => ({page: m.page, rect: m.rect, note: m.note ? markHash(m.note) : ''}))});
      paper().noted = j.noted;
      toast(list.length === 1 ? 'Copied into your notes' : list.length + ' copied into your notes');
    } catch (e) { toast(e.message); } finally { busy = false; draw(); }
  }
  function draw() {
    if (!here()) return;
    box.hidden = !marks.length;
    if (!marks.length) { put(box); return; }
    const states = marks.map(state), fresh = marks.filter((_, i) => states[i] !== 'in');
    const top = box.querySelector('.marklist') ? box.querySelector('.marklist').scrollTop : 0;
    put(box, el('div', {class: 'row'},
      el('button', {class: 'link small', 'aria-expanded': String(open), title: 'The highlights and comments in this PDF',
        onclick: () => { open = !open; draw(); }}, (open ? '▾ ' : '▸ ') + 'Highlights and comments (' + marks.length + ')'),
      el('span', {class: 'spacer'}),
      fresh.length ? el('button', {class: 'link small', disabled: busy, title: 'Copy those that are not in your notes yet; what you wrote stays as it is',
        onclick: () => add(fresh)}, 'Add ' + fresh.length + ' new to notes') : el('span', {class: 'hint'}, 'all in your notes')),
    open ? el('div', {class: 'marklist'}, marks.map((m, i) => el('div', {class: 'mark'},
      el('button', {class: 'link small', title: 'Show it in the PDF', onclick: () => { try { reader.frame.contentWindow.readerGoTo(m.page, m.rect); } catch (e) {} }}, 'p. ' + m.page),
      el('div', {class: 'nomath'}, m.quote ? el('div', {class: 'markquote', title: m.quote}, m.quote) : null, m.note ? el('div', {class: 'marknote', title: m.note}, m.note) : null),
      el('button', {class: 'link small' + (states[i] === 'in' ? ' done' : ''), disabled: busy,
        title: states[i] === 'in' ? 'Copied before. Click to copy it again' : states[i] === 'comment' ? 'Copied before; its comment is new. Click to add the comment' : 'Copy it into your notes, with a link to its page',
        onclick: () => add([m])}, states[i] === 'in' ? 'In notes ✓' : states[i] === 'comment' ? 'Add comment' : 'To notes')))) : null);
    if (open) box.querySelector('.marklist').scrollTop = top;
  }
  async function update() {
    const r = here(), mine = ++asked;
    if (!r || !r.frame) return;
    let list = [];
    try { list = await r.frame.contentWindow.readerMarks(); } catch (e) { return; }
    if (mine !== asked || here() !== r) return;
    marks = list; draw();
  }
  return {node: box, update, draw, add};
}
// told by the PDF frame: a document was opened or saved
window.libraryMarksChanged = frame => { if (reader && reader.marks && reader.frame && reader.frame.contentWindow === frame) reader.marks.update(); };
// "To notes" beside a highlight in the PDF
window.libraryMarkToNotes = async (frame, mark) => {
  if (!reader || !reader.marks || !reader.frame || reader.frame.contentWindow !== frame) return;
  if (!mark) { toast('There is no text under this mark to copy (a scanned page or a figure?). Add a comment to it and copy that.'); return; }
  await reader.marks.add([mark]);
};
