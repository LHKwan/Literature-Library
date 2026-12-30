// ---------- library table ----------
// Maths in the table is typeset only for rows that scroll into view (fast with thousands of papers).
const lazyMath = new IntersectionObserver(entries => {
  for (const e of entries) if (e.isIntersecting) { lazyMath.unobserve(e.target); typeset(e.target); }
}, {rootMargin: '600px'});
const rowCache = new Map();
function matches(p) {
  if (S.starred && !p.starred) return false;
  if (S.status === 'recent') { if (!recentlyRead(p)) return false; }
  else if (S.status && (S.status === 'none' ? p.reading_status : p.reading_status !== S.status)) return false;
  if (S.project) { const pr = projectsOf(p); if (S.project === '(none)' ? pr.length : !pr.includes(S.project)) return false; }
  if (S.topic && !p.tags.includes(S.topic)) return false;
  const q = S.q.trim();
  if (!q) return true;
  if (S.field === 'fulltext') return !S.ft || (p.id in S.ft);
  if (S.field === 'year') {
    const r = yearRange(q);
    if (r) return Number(p.year) >= Math.max(1, r[0]) && Number(p.year) <= r[1];
  }
  const hay = S.field === 'title' ? p._t : S.field === 'author' ? p._a :
    S.field === 'journal' ? p._j : S.field === 'year' ? String(p.year) : S.field === 'text' ? p._x :
    p._all;
  return holdsAll(p, hay, searchTerms(q), S.field === 'all' || S.field === 'author');
}
const sortKey = {
  star: p => [p.starred ? 0 : 1, -(Number(p.year) || 0)],
  year: p => [Number(p.year) || 0, p._f, p._t],
  author: p => [p._f, Number(p.year) || 0],
  title: p => [p._t],
  journal: p => [fold(p.venue || p.journal), Number(p.year) || 0],
  added: p => [p.added, p._f],
  read: p => [p.read ? p.read.at : '', p._f]
};
function cmp(a, b) {
  const ka = sortKey[S.sort](a), kb = sortKey[S.sort](b);
  for (let i = 0; i < ka.length; i++) { if (ka[i] < kb[i]) return -S.dir; if (ka[i] > kb[i]) return S.dir; }
  return 0;
}
const listTab = () => S.tab === 'library' || S.tab === 'new';
const visiblePapers = () => livePapers().filter(p => (S.tab !== 'new' || p.new) && matches(p)).sort(cmp);

function renderLibrary() {
  const list = visiblePapers();
  shownIds = list.map(p => p.id);
  const main = $('main');
  const live = livePapers().length;
  if (!live) {
    put(main, el('div', {class: 'empty'}, 'No papers yet. ',
      APP ? 'Put PDFs into the papers folder and press Rescan folder, or use + Add paper.' : 'Put PDFs into the papers folder and run the app.'));
    return;
  }
  const th = (key, label, cls) => {
    const c = el('th', {class: (cls || '') + (key && S.sort === key ? (S.dir === 1 ? ' asc' : ' desc') : ''),
      'data-sort': key || null, title: key ? 'Sort by ' + label.toLowerCase() + ' (click again to reverse)' : null}, label);
    if (key) c.addEventListener('click', () => {
      if (S.sort === key) S.dir = -S.dir; else { S.sort = key; S.dir = (key === 'year' || key === 'added') ? -1 : 1; }
      store.set('sort', S.sort); store.set('dir', String(S.dir)); S.limit = PAGE; renderAll();
    });
    return c;
  };
  const tbody = el('tbody');
  const fresh = [];
  for (const p of list.slice(0, S.limit)) {
    let pair = rowCache.get(p.id);
    if (!pair || S.ft) { pair = safeBuild(buildRow, p); if (!S.ft) rowCache.set(p.id, pair); fresh.push(pair[0]); }
    tbody.append(pair[0]);
    if (S.open.has(p.id)) { if (!pair[1]) { pair[1] = safeBuild(buildDetails, p)[0]; fresh.push(pair[1]); } tbody.append(pair[1]); }
  }
  if (list.length > S.limit) {
    const more = el('tr', {}, el('td', {colspan: 8, class: 'muted small', style: 'text-align:center;padding:14px'},
      'Showing ' + S.limit + ' of ' + list.length + '. Scroll down for more.'));
    tbody.append(more);
    const obs = new IntersectionObserver(es => {
      if (es.some(e => e.isIntersecting)) { obs.disconnect(); S.limit += PAGE * 2; renderLibrary(); }
    }, {rootMargin: '800px'});
    obs.observe(more);
  }
  // papers that a search inside PDFs cannot find, because their PDF has no readable text
  const deaf = S.ft ? livePapers().filter(p => p.files.length && !p.files.some(f => !isAttachment(f) && !f.damaged && !f.password && !['none', 'signs'].includes(f.text))) : [];
  const unsearched = deaf.length ? el('div', {class: 'small muted', id: 'unsearched'}, (deaf.length === 1 ? 'One PDF' : deaf.length + ' PDFs') + ' could not be searched, for lack of readable text: ',
    deaf.slice(0, 5).map((p, i) => [i ? ', ' : '', el('button', {class: 'link small', title: p.title, onclick: () => openPaper(p)}, p.key || p.title || p.files[0].name)]), deaf.length > 5 ? ' and ' + (deaf.length - 5) + ' more.' : '.') : null;
  const table = el('table', {class: 'lib'},
    el('thead', {}, el('tr', {}, el('th', {class: 'c-sel'}, el('input', {type: 'checkbox', id: 'selall', onclick: e => {
        e.stopPropagation(); setSel(shownIds, !shownIds.every(id => S.sel.has(id)));
      }})), th('star', '★', 'c-star'), th('year', 'Year', 'c-year'), th('author', 'Authors', 'c-auth'),
      th('title', 'Title'), th('journal', 'Journal', 'c-jour'), th('added', 'Added', 'c-added'), th(null, '', 'c-cite'))),
    tbody);
  const pool = S.tab === 'new' ? DATA.papers.filter(p => p.new).length : live;
  put(main, unsearched, list.length ? table : !pool ? el('div', {class: 'empty'},
    'No new papers. Papers that Rescan folder or + Add paper finds wait here until you give them a topic or press Done.')
    : el('div', {class: 'empty'}, 'No papers match these filters. ',
    el('button', {class: 'link', onclick: () => $('clear').click()}, 'Clear filters')));
  $('count').textContent = list.length === live ? plural(live, 'paper') : list.length + ' of ' + plural(live, 'paper');
  for (const node of fresh) lazyMath.observe(node);
  syncSel();
}

function chip(label, kind, onclick, onremove, tip, name) {
  // a colour of its own if one is set (23-colours.js)
  const c = el('span', {class: 'chip' + (kind === 'project' ? ' project' : ''), title: tip || null,
    style: tagStyle(kind, name === undefined ? label : name)}, label);
  if (onclick) c.addEventListener('click', e => { e.stopPropagation(); onclick(); });
  if (onremove) c.append(el('button', {class: 'x', title: 'Remove', onclick: e => { e.stopPropagation(); onremove(); }}, '×'));
  return c;
}
function statusPill(s) { return s ? el('span', {class: 'status ' + s, title: 'Reading status', style: tagStyle('status', s)}, STATUS_LABEL[s]) : null; }

// One paper that cannot be drawn must never blank the whole list: show a row saying so instead.
function safeBuild(build, p) {
  try { const out = build(p); return Array.isArray(out) ? out : [out]; }
  catch (err) {
    console.error('Could not show', p.key || p.id, err);
    return [el('tr', {class: 'paper broken'}, el('td', {colspan: 8, class: 'muted small'},
      'This paper (' + (p.key || p.title || 'untitled') + ') could not be shown: ' + err.message +
      '. The other papers are not affected; please report this with the message.'))];
  }
}

function buildRow(p) {
  const tr = el('tr', {class: 'paper' + (S.open.has(p.id) ? ' open' : '')});
  const star = el('button', {class: 'star' + (p.starred ? ' on' : ''), disabled: !APP,
    title: APP ? (p.starred ? 'Starred: click to unstar' : 'Star this paper') : (p.starred ? 'Starred' : 'Not starred')},
    p.starred ? '★' : '☆');
  if (APP) star.addEventListener('click', e => { e.stopPropagation(); update(p, {starred: !p.starred}); });
  // In the app, a new tab (Ctrl+click, middle click) opens the app's own reader there, so
  // annotations and notes are still saved; the read-only page links the PDF itself.
  const inReader = APP && (p.files.length || p.arxiv);
  const title = el('a', {class: 'title', href: (inReader ? readerHref(p, 0) : paperHref(p)) || null, target: '_blank', rel: 'noopener',
    title: APP ? 'Open in the reader (Ctrl+click: in a new tab)' : null,
    onclick: e => {
      e.stopPropagation();
      if (APP && !e.ctrlKey && !e.metaKey && !e.shiftKey && (p.files.length || p.arxiv)) { e.preventDefault(); openReader(p); }
    }}, p.title || '(untitled)');
  title.addEventListener('mouseenter', e => schedulePop(p, e));
  title.addEventListener('mouseleave', hidePop);
  const meta = el('div', {class: 'meta'},
    statusPill(p.reading_status),
    projectsOf(p).map(pr => chip(pr, 'project', () => { S.project = pr; renderAll(); }, null,
      p.folder_projects.includes(pr) ? 'Project (PDF is in papers/' + pr + '). Click to show this project.' : 'Project. Click to show this project.')),
    p.tags.map(t => chip(t, 'topic', () => { S.topic = t; renderAll(); }, null, 'Topic. Click to show this topic.')),
    p.files.some(f => f.damaged && !isAttachment(f)) ? el('span', {class: 'badge warn',
      title: 'This PDF is damaged: ' + p.files.find(f => f.damaged).damaged + '. Download it again and put it in place of this one.'}, 'damaged PDF') : null,
    p.files.some(f => f.password && !isAttachment(f)) ? passwordBadge() : null,
    p.state === 'unidentified' && !p.not_paper && !p.files.some(f => f.damaged) ? el('span', {class: 'badge warn', title: 'Add its DOI or arXiv ID in Details'}, 'unidentified') : null,
    p.state === 'ok' && !p.published ? el('span', {class: 'badge', title: 'No published version found yet'}, 'preprint') : null,
    // a newer arXiv version than the PDF here, or a published paper kept only as its arXiv version
    p.state === 'ok' && p.versions && p.versions.newer ? el('span', {class: 'badge warn',
      title: 'Your PDF is arXiv v' + p.versions.have + '; arXiv now has v' + p.versions.latest + '. Details has a button to get it.'}, 'newer arXiv v' + p.versions.latest) : null,
    p.state === 'ok' && p.versions && p.versions.arxiv_only && !p.versions.newer ? el('span', {class: 'badge',
      title: 'Published' + (p.venue ? ' in ' + p.venue : '') + ', but the PDF here is the arXiv version. The published version opens from the DOI link in Details.'}, 'arXiv PDF') : null,
    p.state === 'ok' && p.volume_pending ? el('span', {class: 'badge', title: 'The journal has not given this paper a volume and page (article) number yet, so its citation has only the journal and DOI. The library checks again every week.'}, 'volume pending') : null,
    p.incomplete ? el('span', {class: 'badge', title: 'Crossref or arXiv did not answer when this paper was looked up, so its details may lack the journal. Rescan folder asks again.'}, 'not complete') : null,
    noticeBadge(p), doubtBadge(p),
    p.link_only ? el('span', {class: 'badge', title: 'No PDF stored: the title opens the online version'}, 'no PDF') : null,
    APP && p.new && S.tab !== 'new' ? el('span', {class: 'badge', title: 'In the New tab until you give it a topic or press Done there'}, 'new') : null,
    mainCount(p) > 1 ? el('span', {class: 'badge', title: 'This paper has ' + mainCount(p) + ' PDFs'}, mainCount(p) + ' PDFs') : null,
    attachedBadge(p));
  const main = el('td', {}, title, el('div', {class: 'narrow-auth small muted'}, p.authors || ''), meta);   // in a narrow window, for its column
  if (S.ft && p.id in S.ft) {
    main.append(el('p', {class: 'snippet nomath'}, markTerms(S.ft[p.id], searchTerms(S.ftQuery))));
  } else if (p.summary) {
    main.append(summaryLines(p));
  }
  main.append(el('div', {class: 'more'}, el('button', {class: 'link', onclick: e => { e.stopPropagation(); toggleDetails(p); }},
    S.open.has(p.id) ? 'Hide details' : (APP ? 'Details, notes & tags' : 'Details & notes')),
    p.notes ? el('span', {class: 'muted small'}, '  ·  has notes') : null,
    S.status === 'recent' ? el('span', {class: 'muted small'}, '  ·  ' + whenRead(p)) : null));
  const jour = el('td', {class: 'c-jour'}, el('div', {}, p.venue || '—'),
    el('div', {class: 'links'},
      p.doi ? el('a', {href: doiHref(p.doi), target: '_blank', rel: 'noopener', title: 'Journal page'}, 'DOI') : null,
      p.arxiv ? el('a', {href: 'https://arxiv.org/abs/' + p.arxiv, target: '_blank', rel: 'noopener', title: 'arXiv page'}, 'arXiv') : null,
      !p.doi && !p.arxiv && p.url ? el('a', {href: p.url, target: '_blank', rel: 'noopener'}, 'Link') : null));
  if (p.journal && p.published) jour.title = p.journal;
  const box = el('input', {type: 'checkbox', class: 'sel', 'data-id': p.id, checked: S.sel.has(p.id),
    title: 'Tick to copy BibTeX of several papers' + (APP ? ', or give them a topic or status' : '') + ' (Shift+click: a range)'});
  const selCell = el('td', {class: 'c-sel', onmousedown: e => { if (e.shiftKey) e.preventDefault(); }, onclick: e => {
    e.stopPropagation();
    tickPaper(p.id, e.target === box ? box.checked : !S.sel.has(p.id), e.shiftKey);
  }}, box);
  if (S.sel.has(p.id)) tr.classList.add('sel');
  tr.append(selCell, el('td', {class: 'c-star'}, star), el('td', {class: 'c-year'}, String(p.year || '')),
    el('td', {class: 'c-auth', title: p.authors_full}, p.authors || '—'), main, jour,
    el('td', {class: 'c-added'}, p.added || ''),
    el('td', {class: 'c-cite'}, p.bibtex ? el('button', {title: 'Show and copy the BibTeX entry (' + p.key + ')',
      onclick: e => { e.stopPropagation(); showBib(p.bibtex, p.key, [p]); }}, 'BibTeX') : null,
      S.tab === 'new' ? el('button', {class: 'done', title: 'Looked at: take it out of the New tab (giving it a topic does this too)',
        onclick: e => { e.stopPropagation(); markDone([p.id]); }}, 'Done') : null));
  tr.addEventListener('click', e => { if (!window.getSelection().toString()) toggleDetails(p); });
  return [tr, null];
}
// ↓ in the search box goes to the first title, ↑ and ↓ on a title to the next one; Enter opens it, as for any link.
function stepRows(e) {
  if (!/^Arrow(Up|Down)$/.test(e.key) || e.ctrlKey || e.altKey || e.metaKey || e.shiftKey || e.defaultPrevented) return;
  const at = document.activeElement, titles = Array.from(document.querySelectorAll('#main a.title')), i = titles.indexOf(at);
  if (i < 0 && !(at === $('q') && e.key === 'ArrowDown')) return;
  const next = i < 0 ? titles[0] : titles[i + (e.key === 'ArrowDown' ? 1 : -1)];
  if (!next && !(i === 0 && e.key === 'ArrowUp')) return;
  e.preventDefault();
  if (!next) { $('q').focus(); return; }
  next.focus({preventScroll: true});
  const box = next.closest('tr').getBoundingClientRect(), head = document.querySelector('header').getBoundingClientRect().bottom + 40;
  if (box.top < head) window.scrollBy(0, box.top - head); else if (box.bottom > innerHeight - 20) window.scrollBy(0, box.bottom - innerHeight + 20);
}
function toggleDetails(p) {
  if (S.open.has(p.id)) S.open.delete(p.id); else S.open.add(p.id);
  rowCache.delete(p.id); renderAll();
  if (S.open.has(p.id)) showRow(p.id, true);
}
// Bring a paper's row into view: with its details when those would open (almost) below the window
// (never otherwise: the page must not jump), or marked for a moment when it was just added.
function showRow(id, details) {
  let pair = rowCache.get(id);
  if (!details && (!pair || !pair[0].isConnected)) {
    const at = shownIds.indexOf(id);
    if (at < 0) return false;                   // the filters hide it
    if (at >= S.limit) { S.limit = at + 20; renderLibrary(); }
    pair = rowCache.get(id);
  }
  if (!pair || !pair[0].isConnected) return false;
  const row = pair[0], head = document.querySelector('header').getBoundingClientRect().bottom;
  const top = row.getBoundingClientRect().top;
  if (details) {
    const d = pair[1] && pair[1].getBoundingClientRect();
    if (d && d.top > window.innerHeight - 120) window.scrollBy({top: Math.max(0, Math.min(top - head - 8, d.top - 200)), behavior: 'smooth'});
    return true;
  }
  if (top < head || top > window.innerHeight - 120) window.scrollBy({top: top - head - 60, behavior: 'smooth'});
  row.classList.add('added'); setTimeout(() => row.classList.remove('added'), 2500);
  return true;
}

// "+ SI", "+ SI, notes": what is kept with the paper besides the paper itself
function attachedBadge(p) {
  const kinds = [...new Set(p.files.filter(isAttachment).map(f => f.role))];
  if (!kinds.length) return null;
  const words = kinds.map(k => k === 'si' ? 'SI' : KIND_BADGE[k]);
  if (!mainCount(p)) return el('span', {class: 'badge', title: 'Only ' + words.join(' and ') + ' is stored: the paper itself joins it when its PDF is added'}, words.join(', ') + ' only');
  return el('span', {class: 'badge', title: 'Kept with this paper (see Details): ' + words.join(', ')}, '+ ' + words.join(', '));
}

// A row's summary: at most three lines, with "more" to show the rest (remembered while the page is open).
const SUMMARY_LONG = 300;  // characters: shorter summaries are never cut
// Its words without the marks of headings, lists, links and emphasis; maths stays as it is.
const withoutMarkdown = text => text.split(/(\$\$?(?:\\.|[^$\\])+\$\$?)/).map((part, i) => i % 2 ? part : part
  .replace(/(^|\n)[ \t]*(?:#{1,6}|[-*+]|>)[ \t]+/g, '$1').replace(/!?\[((?:[^\[\]\n]|\[[^\[\]\n]*\])+)\]\([^)\s]+\)/g, '$1').replace(/\*\*(.+?)\*\*|~~(.+?)~~|`([^`\n]+)`/g, '$1$2$3')
  .replace(/(^|[\s(])([*_])([^*_\n]+)\2(?=[\s).,;:!?]|$)/g, '$1$3')).join('');
function summaryLines(p) {
  const text = el('p', {class: 'summary'}, p.summary_auto ? el('span', {class: 'auto', title: 'First sentences of the abstract; write your own or let Gemini or Claude write one in Details'}, 'from abstract')
    : p.summary_by ? el('span', {class: 'auto', title: 'Written by ' + p.summary_by + ' from the paper; you can edit it in Details'}, 'by ' + p.summary_by) : null, withoutMarkdown(p.summary));
  if (p.summary.length < SUMMARY_LONG) return text;
  const wide = () => S.wide.has(p.id);
  const btn = el('button', {class: 'link small summore'});
  const show = () => { text.classList.toggle('clamp', !wide()); btn.textContent = wide() ? 'less' : 'more'; };
  btn.addEventListener('click', e => { e.stopPropagation(); wide() ? S.wide.delete(p.id) : S.wide.add(p.id); show(); });
  show();
  // a summary that fits in three lines anyway needs no button
  requestAnimationFrame(() => { if (!wide() && text.isConnected && text.scrollHeight <= text.clientHeight + 2) { text.classList.remove('clamp'); btn.remove(); } });
  return el('div', {}, text, btn);
}
