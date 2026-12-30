// ---------- highlights and comments of the open PDF into the notes, one at a time ----------
// Each is copied as a quote, with the comment below it and a link to its page. What was copied is
// remembered by its place in the PDF (p.noted, see litlib/library/marks.py), so "Add new" adds only
// the others, also after the copy in the notes was edited or deleted.
const NEAR = 2;   // points: another program may round the corners of a mark
const markHash = text => { let h = 5381; for (const c of text) h = (h * 33 ^ c.codePointAt(0)) >>> 0; return h.toString(36); };
const sameMark = (m, n) => m.page === n.page && m.rect.every((v, i) => Math.abs(v - n.rect[i]) <= NEAR);
// Its link also holds the place on the page, so that a double-click finds the highlight again also after
// the words were edited: "#page=5&at=48,700,300,720" (points; "&then=..." is the rest on the next page).
const placeOf = rect => rect.map(v => Math.round(v)).join(',');
const withoutPlaces = text => text.replace(/(\(#page=\d+)(?:&at=[-\d,]+)?(?:&then=[-\d,]+)?/g, '$1');
// files: the PDFs of the paper. The folder is named only where two of them have the same name.
const fileRef = (f, files) => (files.some(g => g !== f && g.name === f.name) && f.folder ? f.folder + '/' : '') + f.name;
function markText(m, f, main, commentOnly, files = []) {
  const link = '[p. ' + m.page + '](#page=' + m.page + '&at=' + placeOf(m.rect) + (m.then ? '&then=' + placeOf(m.then) : '') + (main ? '' : '&file=' + encodeURIComponent(fileRef(f, files))
    .replace(/[()]/g, c => (c === '(' ? '%28' : '%29'))) + ')';
  const quote = m.quote.replace(/\$/g, '\\$');
  return m.quote && !commentOnly ? '> \u201c' + quote + '\u201d (' + link + ')' + (m.note ? '\n\n' + m.note : '') : link + ': ' + m.note;
}
// A page link in the notes: "#page=5", with "&at=..." (see markText), and "&file=..." for a PDF other than the first.
// The name is compared without the key too, which may have changed since.
function pageOf(p, ref) {
  const m = /^#page=(\d+)(?:&(.+))?$/.exec(ref), part = name => (new RegExp('(?:^|&)' + name + '=([^&]*)').exec(m[2] || '') || [])[1], rest = s => s.slice(s.indexOf('_') + 1);
  let name = '', i = 0;
  try { name = decodeURIComponent(part('file') || ''); } catch (e) {}
  if (name) {
    const at = name.lastIndexOf('/'), folder = name.slice(0, Math.max(at, 0));
    name = name.slice(at + 1);
    if (at > 0) i = p.files.findIndex(f => f.name === name && f.folder === folder);
    if (at <= 0 || i < 0) i = p.files.findIndex(f => f.name === name);
    if (i < 0) i = p.files.findIndex(f => (f.names || []).includes(name));   // renamed since
    if (i < 0) i = p.files.findIndex(f => rest(f.name) === rest(name));
  } else if (!p.files.length) i = -1;
  const place = name => { const v = (part(name) || '').split(',').map(Number); return v.length === 4 && v.every(isFinite) ? v : null; };
  return {page: Number(m[1]), i, name, at: place('at'), then: place('then')};
}
const pageHref = (p, ref) => { const {page, i} = pageOf(p, ref); return i < 0 ? '#' : readerHref(p, i, page); };
// from: the link as pageLinks gives it; quote: its quote was double-clicked, not the link itself.
function followPageLink(p, ref, from, quote) {
  const {page, i, name} = pageOf(p, ref);
  if (i < 0) { toast(name ? 'The PDF of this link is no longer with this paper: ' + name : 'This paper has no PDF here'); return; }
  if (reader && reader.p.id === p.id && reader.frame && reader.fileIndex === i) {
    reader.marks.show(from || {ref, words: ''}, quote);
    return;
  }
  openAt(p, i, page, {link: from || {ref, words: ''}, quote});
}
async function openAt(p, i, page, goal) {
  const wide = !!(reader && reader.wide);
  if (reader && !(await closeReader(false, true))) return;
  openReader(byId(p.id) || p, i, {wide, page, goal});
}

// The list above the notes in the reader, folded to one line; nothing at all without marks.
function marksPanel(p, notes, goal) {
  let marks = [], open = false, busy = false, asked = 0, loaded = false;
  const box = el('div', {class: 'marks', hidden: true});
  const here = () => reader && reader.p.id === p.id ? reader : null;
  const file = () => here().p.files[here().fileIndex];
  const paper = () => byId(p.id) || p;
  // 'in' the notes already, 'comment' (copied before, but the comment is new), or 'new'
  const state = m => {
    const main = here().fileIndex === 0, seen = (paper().noted || []).find(n => sameMark(m, n));
    const written = () => withoutPlaces(notes.text()).includes(withoutPlaces(markText(m, file(), main, false, paper().files)));
    if ((seen && (!m.note || seen.note === markHash(m.note))) || written()) return 'in';
    return seen ? 'comment' : 'new';
  };
  // A sentence highlighted over a page break is two marks: the last of one page, and the first of the next, going on
  // in small letters, with no words of the page between them (see reaches in reader/marks.js). They are copied as one quote.
  const next = m => {
    const n = marks[marks.indexOf(m) + 1];
    return n && n.page === m.page + 1 && m.toEnd && n.fromStart && m.quote && !m.note && !/[.!?:;]["\u201d')]?$/.test(m.quote) && /^\p{Ll}/u.test(n.quote) ? n : null;
  };
  async function add(list) {
    if (busy || !list.length || !here()) return;
    list = list.map(m => marks.find(n => sameMark(n, m) && n.quote === m.quote) || m);
    busy = true; draw();
    try {
      if (list.length === 1) list = [marks.find(m => next(m) && next(m) === list[0] && state(m) !== 'in'), list[0], next(list[0])]
        .filter(m => m && (m === list[0] || state(m) !== 'in'));
      const joined = new Set(), texts = [];
      for (const m of list) {
        if (joined.has(m)) continue;
        const n = next(m), main = here().fileIndex === 0;
        if (n && list.includes(n) && state(m) !== 'comment' && state(n) !== 'comment') {
          joined.add(n);
          const quote = /\p{L}[-\u2010\u00ad]$/u.test(m.quote) ? m.quote.slice(0, -1) + n.quote : m.quote + ' ' + n.quote;
          texts.push(markText({...m, quote, note: n.note, then: n.rect}, file(), main, false, paper().files));
        } else texts.push(markText(m, file(), main, state(m) === 'comment', paper().files));
      }
      const together = texts.join('\n\n');
      await notes.insert(together);
      if (!notes.text().includes(together)) return;   // the notes said why
      const j = await api('/api/noted', {id: p.id, marks: list.map(m => ({page: m.page, rect: m.rect, note: m.note ? markHash(m.note) : ''}))});
      paper().noted = j.noted;
      toast((texts.length === 1 ? 'Copied into your notes' : texts.length + ' copied into your notes') +
        (store.get('jumped') ? '' : '. Double-click a highlight or its quote to go from one to the other.'));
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
      el('button', {class: 'link small', title: 'Show it in the PDF', onclick: () => inFrame('readerShowMarks', [m])}, 'p. ' + m.page),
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
    marks = list; loaded = true; draw();
    if (goal) { const {link, quote} = goal; goal = null; show(link, quote, true); }
  }
  // The marks that a link of the notes is about: by its place, else (copied by an earlier version, or the
  // highlight was changed) by its words, if one mark fits clearly better than the others.
  // anyFile: also for a link to another PDF of the paper, whose order changes when one is added.
  function marksOf(link, list = marks, anyFile = false) {
    const {page, i, at, then} = link.ref ? pageOf(paper(), link.ref) : {page: 0, i: here().fileIndex};
    if (i !== here().fileIndex && !anyFile) return [];
    const by = (rect, n) => rect && list.find(m => m.page === n && m.rect.every((v, k) => Math.abs(v - rect[k]) <= NEAR + 0.5));
    const found = [by(at, page), by(then, page + 1)].filter(Boolean);
    if (found.length || anyFile) return found;
    const fits = list.map(m => ({m, fit: likeness(link.words, m.quote || m.note)})).filter(x => x.fit).sort((a, b) => b.fit - a.fit);
    const near = fits.filter(x => x.m.page === page), [best, other] = near.length ? near : fits;
    if (!best || (other && other.fit > 0.75 * best.fit)) return [];
    const n = next(best.m);
    return n && likeness(link.words, n.quote) > 0.75 ? [best.m, n] : [best.m];
  }
  // From the notes to the highlight of a link
  async function show(link, quote, opening) {
    if (!here()) return;
    if (!loaded) { goal = {link, quote}; return; }
    const found = marksOf(link, marks, link.moved), {page, at} = link.ref ? pageOf(paper(), link.ref) : {};
    if (found.length) { store.set('jumped', '1'); inFrame('readerShowMarks', found, opening); }
    else if (at) {
      const r = here(), others = paper().files.filter((f, k) => k !== r.fileIndex);
      for (const f of link.moved ? [] : others) {   // copied from another PDF, before the order or the names of the files changed
        const list = await r.frame.contentWindow.readerMarksOf(f).catch(() => []);
        if (here() !== r) return;
        if (marksOf(link, list, true).length) { openAt(paper(), paper().files.indexOf(f), page, {link: {...link, moved: true}, quote}); return; }
      }
      inFrame('readerShowMarks', [{page, rect: at, top: at[3], boxes: [at]}], opening);
      toast('This highlight is no longer in the PDF. This is where it was.');
    } else {
      if (page && !opening) inFrame('readerGoTo', page);
      if (quote) toast(page ? 'No highlight clearly matches this quote, so this is only its page.' : 'No highlight in this PDF clearly matches this quote.');
    }
  }
  // From a highlight to its quote in the notes: the next one with each double-click, if there are several
  let last = null, turn = 0;
  function find(m) {
    const links = notes.pageLinks(), direct = links.filter(l => marksOf(l).includes(m));
    const mine = direct.length ? direct : links.filter(l => marksOf(l, marks, true).includes(m));
    if (!mine.length) return false;
    turn = last && sameMark(last, m) ? (turn + 1) % mine.length : 0; last = m;
    here().openNotes(); store.set('jumped', '1');
    notes.reveal(mine[turn]);
    if (mine.length > 1) toast('Place ' + (turn + 1) + ' of ' + mine.length + ' in your notes. Double-click again for the next one.');
    return true;
  }
  // Its line in the list, with its "To notes"
  function offer(m) {
    here().openNotes(); open = true; draw();
    const row = box.querySelectorAll('.mark')[marks.findIndex(n => sameMark(n, m))];
    if (row) { row.scrollIntoView({block: 'nearest'}); flash(row); }
  }
  return {node: box, update, draw, add, show, offer,
    find: m => { const mine = marks.find(n => sameMark(n, m) && n.quote === m.quote); return !!mine && find(mine); }};
}
// How much two texts have in common, from 0 to 1: pairs of neighbouring words, so that common words alone do not count.
function likeness(a, b) {
  const words = s => String(s || '').normalize('NFKD').toLowerCase().match(/[\p{L}\p{N}]+/gu) || [];
  const [x, y] = [words(a), words(b)], pairs = w => w.slice(1).map((v, i) => w[i] + ' ' + v);
  if (!x.length || !y.length) return 0;
  if (x.join('') === y.join('')) return 1;
  const p = pairs(x), q = pairs(y), left = [...q], both = p.filter(v => { const i = left.indexOf(v); if (i >= 0) left.splice(i, 1); return i >= 0; }).length;
  const share = both / (Math.min(p.length, q.length) || 1);
  return both >= 2 && share >= 0.4 ? 0.8 * share + 0.2 * both / Math.max(p.length, q.length) : 0;
}
// Show for a moment where something is
function flash(node) {
  node.classList.remove('flash'); void node.offsetWidth; node.classList.add('flash');
  node.addEventListener('animationend', () => node.classList.remove('flash'), {once: true});
}
// told by the PDF frame: a document was opened or saved
window.libraryMarksChanged = frame => { if (fromReader(frame) && reader.marks) reader.marks.update(); };
// A highlight in the PDF was double-clicked: to its quote. False if it has none. offer: show it in the list to be
// copied, for marks that have no "To notes" beside them.
window.libraryMarkFind = async (frame, mark, offer) => {
  if (!fromReader(frame) || !reader.marks) return true;
  await reader.marks.update();
  if (!fromReader(frame) || reader.marks.find(mark)) return true;
  if (offer) reader.marks.offer(mark);
  toast('Not in your notes yet. Press “To notes” to copy it.');
  return false;
};
// "To notes" beside a highlight in the PDF
window.libraryMarkToNotes = async (frame, mark) => {
  if (!fromReader(frame) || !reader.marks) return;
  if (!mark) { toast('There is no text under this mark to copy (a scanned page or a figure?). Add a comment to it and copy that.'); return; }
  await reader.marks.update();
  if (fromReader(frame)) await reader.marks.add([mark]);
};
