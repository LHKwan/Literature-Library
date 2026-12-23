// ---------- links between papers in the notes: [[Key]], as in Obsidian ----------
// [[Key]], [[Key|other words]] and [[Key#page=5]] open that paper. A key it had before works too
// (DATA.old_keys, see litlib/library/links.py), so changing a key breaks no link here.
const LINK_RE = /(!?)\[\[([^\[\]|#\n]+)(#[^\[\]|\n]*)?(?:\\?\|([^\[\]\n]+))?\]\]/g;
let keyMap = null, keyMapOf = null;
function paperOfKey(name) {
  if (keyMapOf !== DATA) {
    keyMap = new Map(); keyMapOf = DATA;
    const byIds = new Map(DATA.papers.map(p => [p.id, p]));
    for (const [key, id] of Object.entries(DATA.old_keys || {})) if (byIds.has(id)) keyMap.set(key.toLowerCase(), byIds.get(id));
    for (const p of DATA.papers) if (p.key) keyMap.set(p.key.toLowerCase(), p);
  }
  // Obsidian may write the folder or the ending too
  return keyMap.get(name.trim().replace(/^.*\//, '').replace(/\.md$/i, '').toLowerCase()) || null;
}
const linkPage = part => Number((/^#page=(\d+)$/.exec(part || '') || [])[1]) || 0;
const linkHref = (p, page) => (p.files.length || p.arxiv ? readerHref(p, 0, page) : '#');
// One link as HTML (its parts are escaped already); null for what is no link to a paper, such as
// the code [[7,1,3]]. live: whether it can be clicked (not in the read-only page).
function linkHtml(name, part, words, live) {
  const p = paperOfKey(name), key = name.trim();
  if (!p) return /^[a-z][\w:.+\/-]{2,}$/i.test(key) ? ['<span class="nolink" title="No paper here has the key ' + key + '">', '</span>', null] : null;
  const page = linkPage(part), text = words || p.key + (page ? ', p. ' + page : '');
  const about = esc([plain(p.title), p.authors, p.year].filter(Boolean).join(' · '));
  return live ? ['<a class="paperlink" href="' + esc(linkHref(p, page)) + '" data-link="' + esc(p.id) + '" data-at="' + page + '" title="' + about + '">', '</a>', text]
    : ['<span class="paperlink" title="' + about + '">', '</span>', text];
}
// Open a paper from a link in another one: in the reader, or its row when there is no PDF. The
// browser's Back returns to the paper that had the link.
async function openPaper(p, page) {
  p = byId(p.id) || p;
  const wide = !!(reader && reader.wide), from = !!reader;
  if (reader && reader.p.id === p.id) { if (page && reader.fileIndex === 0) { try { reader.frame.contentWindow.readerGoTo(page); } catch (e) {} } return; }
  const inReader = p.files.length || p.arxiv;
  if (reader && !(await closeReader(false, !!inReader))) return;
  p = byId(p.id) || p;
  if (inReader) { openReader(p, 0, {wide, page, push: from}); return; }
  S.tab = 'library'; S.open.add(p.id); rowCache.delete(p.id); renderAll();
  if (!showRow(p.id)) toast(p.key + ' has no PDF, and the filters hide it in the list.');
}
document.addEventListener('click', e => {
  const a = e.target.closest && e.target.closest('a[data-link]');
  if (!a || e.ctrlKey || e.metaKey || e.shiftKey) return;
  e.preventDefault(); e.stopPropagation();
  const p = byId(a.dataset.link);
  if (p) openPaper(p, Number(a.dataset.at) || 0);
}, true);

// The papers whose notes link to p, each with the line of the first link.
function mentionsOf(p) {
  const out = [];
  for (const q of DATA.papers) {
    if (q.id === p.id || !q.notes || !q.notes.includes('[[')) continue;
    const line = q.notes.replace(/^```[\s\S]*?^```/gm, '').split('\n').find(l =>
      [...l.replace(/`[^`]*`/g, '').matchAll(LINK_RE)].some(m => !m[1] && (paperOfKey(m[2]) || {}).id === p.id));
    if (line) out.push({p: q, line: line.replace(/^[\s>#*+-]+/, '')});
  }
  return out.sort((a, b) => (a.p.key || '').localeCompare(b.p.key || ''));
}
function mentionedIn(p) {
  const list = mentionsOf(p);
  if (!list.length) return null;
  return el('div', {class: 'field'}, el('div', {class: 'lbl', title: 'Papers whose notes link to this one'}, 'Mentioned in'),
    list.map(({p: q, line}) => {
      const name = q.key || q.title;
      return el('div', {class: 'mention'}, APP ? el('a', {class: 'paperlink', href: linkHref(q), 'data-link': q.id, title: q.title}, name) : el('b', {}, name),
        el('span', {class: 'small muted nomath'}, ' ' + line.replace(LINK_RE, (all, no, key, part, words) => words || key)));
    }));
}

// The list that opens while [[ is typed in a notes box: a paper is picked with Enter, Tab or a click.
function linkPicker(ta, own) {
  let menu = null, items = [], active = -1, at = -1, closedAt = -1;
  function close() {
    if (menu) { menu.remove(); menu = null; }
    if (tpOpen && tpOpen.box === ta) tpOpen = null;
    window.removeEventListener('scroll', place, true);
  }
  // the text between [[ and the cursor, or null
  function typed() {
    if (ta.selectionStart !== ta.selectionEnd) return null;
    const m = /(^|[^!\[])\[\[([^\[\]|#,\n]{0,80})$/.exec(ta.value.slice(0, ta.selectionStart));
    return m ? {q: m[2], at: ta.selectionStart - m[2].length} : null;
  }
  function find(q) {
    const terms = searchTerms(q), low = fold(q).trim();
    const found = DATA.papers.filter(p => p.key && p.id !== own && p.state !== 'missing' &&
      terms.every(t => fold(p.key).includes(t) || holds(p._t, t) || holds(p._a, t) || String(p.year) === t));
    const rank = p => (fold(p.key).startsWith(low) ? 0 : fold(p.key).includes(low) ? 1 : p._t.startsWith(low) ? 2 : 3);
    if (!low) return found.sort((a, b) => (b.added || '').localeCompare(a.added || '')).slice(0, 30);
    return found.map(p => [rank(p), p]).sort((a, b) => a[0] - b[0] || a[1].key.localeCompare(b[1].key)).slice(0, 30).map(x => x[1]);
  }
  function refresh() {
    const t = typed();
    if (!t) { close(); closedAt = -1; return; }
    if (t.at === closedAt) return;            // closed with Esc: stays closed for this link
    items = find(t.q); at = t.at; active = t.q.trim() && items.length ? 0 : -1;
    if (!items.length && t.q.trim()) { close(); return; }
    if (!menu) {
      if (tpOpen) tpOpen.close();
      menu = el('div', {class: 'tp-menu linkmenu', role: 'listbox', 'aria-label': 'Papers'}); document.body.append(menu);
      tpOpen = {box: ta, close}; window.addEventListener('scroll', place, true);
    }
    put(menu, t.q.trim() ? null : el('div', {class: 'tp-head'}, items.length ? 'Type a key, title or author' : 'No other paper with a key yet'),
      items.map((p, i) => {
        const row = el('div', {class: 'tp-item' + (i === active ? ' active' : ''), role: 'option'},
          el('div', {class: 'nomath'}, el('b', {}, p.key), el('span', {class: 'linktitle'}, plain(p.title)),
            p.summary ? el('span', {class: 'linksum'}, plain(p.summary)) : null));
        row.addEventListener('mousedown', e => { e.preventDefault(); pick(p); });
        row.addEventListener('mousemove', () => { if (active !== i) { active = i; mark(); } });
        return row;
      }));
    menu.scrollTop = 0; place();
  }
  function mark() {
    if (!menu) return;
    const rows = menu.querySelectorAll('.tp-item');
    rows.forEach((r, i) => r.classList.toggle('active', i === active));
    if (rows[active]) rows[active].scrollIntoView({block: 'nearest'});
  }
  // below the line of the link: a copy of the text box tells where that is
  function place() {
    if (!menu || !ta.isConnected) { close(); return; }
    const style = getComputedStyle(ta), copy = el('div'), spot = el('span', {}, '[');
    for (const k of ['boxSizing', 'width', 'padding', 'border', 'font', 'lineHeight', 'letterSpacing', 'tabSize']) copy.style[k] = style[k];
    Object.assign(copy.style, {position: 'absolute', visibility: 'hidden', whiteSpace: 'pre-wrap', overflowWrap: 'break-word', top: '0', left: '-9999px'});
    copy.append(ta.value.slice(0, at), spot); document.body.append(copy);
    const box = ta.getBoundingClientRect(), x = spot.offsetLeft, y = spot.offsetTop - ta.scrollTop, line = spot.offsetHeight;
    copy.remove();
    const top = box.top + Math.min(Math.max(0, y), box.height - line), below = window.innerHeight - top - line, up = below < 200 && top > below;
    const width = Math.min(440, window.innerWidth - 16);
    menu.style.width = width + 'px';
    menu.style.left = Math.max(8, Math.min(box.left + x, window.innerWidth - width - 8)) + 'px';
    menu.style.maxHeight = Math.min(320, Math.max(80, (up ? top : below) - 12)) + 'px';
    menu.style.top = up ? '' : top + line + 4 + 'px'; menu.style.bottom = up ? window.innerHeight - top + 4 + 'px' : '';
  }
  function pick(p) {
    const end = ta.selectionStart, closed = ta.value.slice(end, end + 2) === ']]' ? 2 : 0;
    close(); ta.focus(); ta.setSelectionRange(at, end + closed);
    // as if typed, so that Ctrl+Z takes it out again
    if (!document.execCommand('insertText', false, p.key + ']]')) { ta.setRangeText(p.key + ']]', at, end + closed, 'end'); ta.dispatchEvent(new Event('input')); }
  }
  ta.addEventListener('input', refresh);
  ta.addEventListener('click', refresh);
  ta.addEventListener('blur', close);
  ta.addEventListener('keyup', e => { if (/^(Arrow(Left|Right)|Home|End)$/.test(e.key)) refresh(); });
  ta.addEventListener('keydown', e => {
    if (!menu || e.isComposing || e.ctrlKey || e.metaKey || e.altKey) return;
    if ((e.key === 'ArrowDown' || e.key === 'ArrowUp') && items.length && !e.shiftKey) {
      active = e.key === 'ArrowDown' ? (active + 1) % items.length : (active <= 0 ? items.length - 1 : active - 1); mark();
    } else if ((e.key === 'Enter' || e.key === 'Tab') && !e.shiftKey && items[active]) pick(items[active]);
    else if (e.key === 'Escape') { closedAt = at; close(); }
    else return;
    e.preventDefault(); e.stopImmediatePropagation();
  });
}
