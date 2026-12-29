// ---------- header, tabs, filters ----------
// Rescan the folder, then say what changed.
function rescan() {
  const before = new Map(DATA.papers.map(p => [p.id, p.state]));
  return startJob({type: 'rescan'}, 'Rescanning the papers folder', async (job, card) => {
    await reload();
    if (job.state !== 'done') return;
    const now = new Map(DATA.papers.map(p => [p.id, p.state])), changes = DATA.changes || {};
    seenChanges();   // told here
    const count = test => DATA.papers.filter(test).length, many = (n, what) => n ? n + ' ' + what : '';
    const said = [many(count(p => !before.has(p.id) && p.state !== 'missing'), 'new'),
      many(count(p => before.get(p.id) === 'unidentified' && p.state === 'ok'), 'identified'),
      many(count(p => p.state === 'missing' && before.has(p.id) && before.get(p.id) !== 'missing'), 'without its PDF (see Removed)'),
      many(count(p => before.get(p.id) === 'missing' && p.state !== 'missing'), 'back'),
      many(Math.max(0, (changes.new || 0) - DATA.papers.reduce((n, p) => n + (before.has(p.id) ? 0 : p.files.length), 0)), 'more PDF for papers here'),
      many(changes.moved, 'moved or renamed'), many(changes.changed, 'changed by another program'),
      many(Array.from(before.keys()).filter(id => !now.has(id)).length, 'joined with another entry')].filter(Boolean);
    card.querySelector('.jhead span').textContent = '✓ Rescanned: ' + (said.length ? said.join(', ') : 'nothing new');
  });
}
// A file dropped beside the places that take one would replace this page: say where it goes instead.
function catchDrops() {
  const files = e => Array.from((e.dataTransfer || {}).types || []).includes('Files');
  document.addEventListener('dragover', e => { if (files(e) && !e.defaultPrevented) e.preventDefault(); });
  document.addEventListener('drop', e => {
    if (!files(e) || e.defaultPrevented) return;
    e.preventDefault();
    if (APP) toast('A file cannot be dropped here. Put new PDFs into the ' + CFG.papersDir + ' folder and press Rescan folder; to add a file to a paper, drop it on “Attach a PDF…” in its details.');
  });
}
function setupHeader() {
  catchDrops();
  const bar = $('appbuttons');
  if (APP) {
    bar.append(
      el('button', {class: 'primary', onclick: openAdd, title: 'Add a paper from an arXiv link or ID, a DOI or a journal link'}, '+ Add paper'),
      ' ', el('button', {onclick: openImport, title: 'Add many papers at once: from a pasted reading list, or from Zotero, Mendeley or a .bib file'}, 'Import list'),
      ' ', el('button', {onclick: rescan,
        title: 'Look for PDFs you added, moved or deleted in the papers folder'}, 'Rescan folder'),
      el('span', {id: 'untold'}),
      ' ', el('button', {onclick: openSettings, title: 'Settings'}, 'Settings'),
      ' ', el('button', {onclick: quit, title: 'Stop the library app'}, 'Quit'));
    showOutside(); showUntold();
  } else {
    const b = $('banner'); b.hidden = false;
    b.textContent = 'Read-only copy (generated ' + CFG.generated + '). To star, tag, add notes or add papers, open the app: ' + CFG.startHint + '.';
    $('field').querySelector('[value=fulltext]').disabled = true;
  }
  const q = $('q'), field = $('field');
  const fresh = () => { S.limit = PAGE; window.scrollTo(0, 0); renderAll(); };
  q.addEventListener('input', () => { S.q = q.value; if (S.field === 'fulltext') runFulltext(); fresh(); });
  field.addEventListener('change', () => { S.field = field.value; S.ft = null; if (S.field === 'fulltext') runFulltext(); fresh(); });
  $('f-project').addEventListener('change', e => { S.project = e.target.value; fresh(); });
  $('f-topic').addEventListener('change', e => { S.topic = e.target.value; fresh(); });
  $('f-status').addEventListener('change', e => { S.status = e.target.value; fresh(); });
  $('f-star').addEventListener('change', e => { S.starred = e.target.checked; fresh(); });
  $('clear').addEventListener('click', () => {
    Object.assign(S, {q: '', field: 'all', project: '', topic: '', status: '', starred: false, ft: null});
    q.value = ''; field.value = 'all'; $('f-star').checked = false; renderAll();
  });
  $('renameproject').addEventListener('click', renameProject);
  $('annotateproject').addEventListener('click', () => openAnnotated(livePapers().filter(p => projectsOf(p).includes(S.project)).sort(cmp), S.project));
  // in a text box or menu (a ticked checkbox keeps the focus but takes no typing)
  const isTyping = () => {
    const a = document.activeElement;
    return /TEXTAREA|SELECT/.test(a.tagName) || (a.tagName === 'INPUT' && !/^(checkbox|radio|button)$/.test(a.type));
  };
  $('doneall').addEventListener('click', () => { if (shownIds.length && !$('doneall').hidden) markDone(shownIds.slice()); });
  document.addEventListener('keydown', e => {
    const typing = isTyping();
    if (e.key === 'Escape') {
      if (!$('modal').hidden) leaveModal();
      else if (reader && !typing) { if (!readerEscape()) closeReader(); }
      else if (S.sel.size && listTab() && !typing) clearSel();
      hidePop();
    }
    if (listTab() && !reader && $('modal').hidden) stepRows(e);
    if (e.key === '/' && !typing) { e.preventDefault(); q.focus(); }
    if (e.key === '?' && !typing && $('modal').hidden) { e.preventDefault(); openShortcuts(); }
  });
}
let ftTimer = null;
function runFulltext() {
  clearTimeout(ftTimer);
  const query = S.q.trim();
  if (!query) { S.ft = null; renderAll(); return; }
  ftTimer = setTimeout(async () => {
    try { const hits = await api('/api/search?q=' + encodeURIComponent(query)); if (S.q.trim() === query) { S.ft = hits; S.ftQuery = query; renderAll(); } }
    catch (e) { toast(e.message); }
  }, 280);
}
function fillSelect(sel, first, options, value) {
  put(sel, el('option', {value: ''}, first),
    ...options.map(([v, label]) => el('option', {value: v}, label)));
  sel.value = options.some(([v]) => v === value) ? value : '';
  return sel.value;
}
function renderFilters() {
  const live = livePapers();
  const projects = new Map(), topics = new Map();
  for (const f of DATA.folders) { const top = f.split('/')[0]; if (!projects.has(top)) projects.set(top, 0); }
  for (const p of live) {
    for (const pr of projectsOf(p)) projects.set(pr, (projects.get(pr) || 0) + 1);
    for (const t of p.tags) topics.set(t, (topics.get(t) || 0) + 1);
  }
  const sorted = m => [...m.entries()].sort((a, b) => a[0].localeCompare(b[0], undefined, {sensitivity: 'base'}));
  S.project = fillSelect($('f-project'), 'All projects',
    [...sorted(projects).map(([k, n]) => [k, k + ' (' + n + ')']), ['(none)', 'No project']], S.project);
  S.topic = fillSelect($('f-topic'), 'All topics', sorted(topics).map(([k, n]) => [k, k + ' (' + n + ')']), S.topic);
  const counts = {}; for (const p of live) counts[p.reading_status || 'none'] = (counts[p.reading_status || 'none'] || 0) + 1;
  S.status = fillSelect($('f-status'), 'Any reading status',
    [...CFG.statuses.map(s => [s, STATUS_LABEL[s] + ' (' + (counts[s] || 0) + ')']), ['none', 'No status (' + (counts.none || 0) + ')'],
    ...recentOption(live)], S.status);
  sortRecent();
  $('clear').hidden = !(S.q || S.project || S.topic || S.status || S.starred || S.field !== 'all');
  $('renameproject').hidden = $('annotateproject').hidden = !APP || !S.project || S.project === '(none)';
}
function renderTabs() {
  // as the tab lists them: papers whose PDF is gone, and PDFs in the trash not of those papers
  const goneIds = new Set(DATA.papers.filter(p => p.state === 'missing').map(p => p.id));
  const removed = goneIds.size + DATA.trash.filter(t => !goneIds.has(t.record)).length;
  const dups = livePapers().filter(p => p.duplicate).length;
  const live = livePapers().length;
  const fresh = APP ? DATA.papers.filter(p => p.new).length : 0;
  if (S.tab === 'new' && !APP) S.tab = 'library';
  const tab = (id, label, n, alert, tip) => el('button', {class: 'tab' + (S.tab === id ? ' on' : ''), title: tip,
    onclick: () => {
      if (S.tab !== id) {
        // ticks belong to the Library or to the New tab: actions never reach papers the tab cannot show
        if (S.tab === 'new' || id === 'new') { S.sel.clear(); S.selAnchor = null; }
        S.tab = id; S.limit = PAGE; rowCache.clear();
      }
      renderAll();
    }}, label, n === null ? null : el('span', {class: 'n' + (alert && n ? ' alert' : '')}, String(n)));
  put($('tabs'), 
    tab('library', 'Library', live, false, 'All your papers'),
    fresh || S.tab === 'new' ? tab('new', 'New', fresh, false, 'Papers added since you last looked: they stay here until you give them a topic or press Done') : null,
    APP ? tab('map', 'Map', null, false, 'How your papers cite each other, and papers many of them cite that you do not have') : null,
    APP && DATA.watch.on ? tab('arxiv', 'arXiv', DATA.watch.new.length, false, 'New papers on arXiv for your keywords and authors: add or dismiss them') : null,
    tab('removed', 'Removed', removed, false, 'Papers whose PDF was deleted, and PDFs in the trash: confirm or undo here'),
    tab('dups', 'Duplicates', dups, true, 'Papers with more than one PDF: keep both or remove one'));
  $('filters').style.display = listTab() || S.tab === 'map' ? '' : 'none';
  syncSel();
  $('count').textContent = plural(live, 'paper');
}
function renderAll() {
  hidePop();
  setTimeout(() => { if (tpOpen && !tpOpen.box.isConnected) tpOpen.close(); }, 0);
  // Redrawing empties parts of the page for a moment, and the browser then scrolls up: keep the
  // place (opening details, starring, saving), unless the caller scrolled on purpose first.
  const y = window.scrollY;
  keepNotes(() => {
    renderFilters(); renderTabs();
    if (listTab()) renderLibrary();
    else if (S.tab === 'map') renderMap();
    else if (S.tab === 'arxiv') renderWatch();
    else if (S.tab === 'removed') renderRemoved();
    else renderDups();
  });
  if (window.scrollY !== y) window.scrollTo(0, y);
}
