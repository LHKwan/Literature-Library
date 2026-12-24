// ---------- ticking several papers ----------
let shownIds = [];  // ids in the library list as currently filtered and sorted
function tickPaper(id, on, range) {
  const a = shownIds.indexOf(S.selAnchor), b = shownIds.indexOf(id);
  if (range && a >= 0 && b >= 0) setSel(shownIds.slice(Math.min(a, b), Math.max(a, b) + 1), on);
  else setSel([id], on);
  S.selAnchor = id;
}
function setSel(ids, on) {
  for (const id of ids) { if (on) S.sel.add(id); else S.sel.delete(id); }
  syncSel();
}
function clearSel() { S.sel.clear(); S.selAnchor = null; syncSel(); }
const selPapers = () => DATA.papers.filter(p => S.sel.has(p.id)).sort(cmp);
// Bring the ticks, the header box and the selection bar in line with S.sel.
function syncSel() {
  const live = new Set(livePapers().map(p => p.id));
  for (const id of [...S.sel]) if (!live.has(id)) S.sel.delete(id);  // removed since
  if (S.tab === 'new') for (const p of DATA.papers) if (!p.new) S.sel.delete(p.id);  // left the tab
  for (const box of document.querySelectorAll('input.sel')) {
    const on = S.sel.has(box.dataset.id);
    box.checked = on; box.closest('tr').classList.toggle('sel', on);
  }
  const all = $('selall');
  if (all) {
    const n = shownIds.filter(id => S.sel.has(id)).length;
    all.checked = n > 0 && n === shownIds.length; all.indeterminate = n > 0 && n < shownIds.length;
    all.title = all.checked ? 'Untick all shown papers' : 'Tick all ' + shownIds.length + ' shown papers';
  }
  const bar = $('selbar'), on = listTab() && S.sel.size > 0;
  bar.hidden = !on;
  // a full-text search still on its way shows every paper: never offer "all shown" then
  const ftPending = S.field === 'fulltext' && S.q.trim() && (!S.ft || S.ftQuery !== S.q.trim());
  $('doneall').hidden = on || S.tab !== 'new' || !shownIds.length || ftPending;
  const fresh = DATA.papers.filter(p => p.new).length;
  $('doneall').textContent = shownIds.length === 1 ? 'Done with the one shown' : 'Done with all ' + shownIds.length + ' shown';
  $('doneall').title = 'Take ' + (shownIds.length === fresh ? 'every new paper' : 'the ' + shownIds.length + ' papers shown (of ' + fresh + ' new; filters hide the others)') + ' out of the New tab';
  // a quiet hint in the corner where "Copy BibTeX of shown" used to be: the tick boxes do that now
  const hint = $('selhint');
  hint.hidden = on || !listTab() || !shownIds.length || !$('doneall').hidden;
  hint.querySelectorAll('.apponly').forEach(e => { e.hidden = !APP; });
  if (on) renderSelBar(bar);
}
function renderSelBar(bar) {
  const shown = new Set(shownIds);
  const hidden = [...S.sel].filter(id => !shown.has(id)).length;
  const n = S.sel.size;
  const label = el('span', {class: 'muted', title: hidden ? 'Ticked papers that the current filters hide still count' : null},
    n + ' selected' + (hidden ? ' (' + hidden + ' hidden by filters)' : ''));
  const parts = [label, el('button', {class: 'primary', onclick: copySel, title: 'Copy the BibTeX of the ticked papers'}, 'Copy BibTeX')];
  if (APP) {
    const papers = selPapers();
    const status = el('select', {title: 'Set the reading status of the ticked papers'},
      el('option', {value: '-'}, 'Set status…'), CFG.statuses.map(v => el('option', {value: v}, STATUS_LABEL[v])),
      el('option', {value: ''}, 'No status'));
    status.addEventListener('change', () => { const v = status.value; status.value = '-'; if (v !== '-') bulk({reading_status: v}); });
    const allStarred = papers.every(p => p.starred);
    parts.push(el('button', {onclick: openSelTopics, title: 'Add or remove topics on the ticked papers'}, 'Topics…'), status,
      el('button', {onclick: () => bulk({starred: !allStarred}), title: allStarred ? 'Unstar the ticked papers' : 'Star the ticked papers'},
        allStarred ? '☆ Unstar' : '★ Star'),
      el('button', {onclick: () => openAnnotated(selPapers()), title: 'The ticked papers with their summaries and notes, as Markdown or LaTeX'}, 'Bibliography…'));
  }
  if (APP && S.tab === 'new') parts.push(el('button', {onclick: () => markDone([...S.sel]), title: 'Take the ticked papers out of the New tab'}, 'Done'));
  parts.push(el('button', {class: 'link small', onclick: clearSel, title: 'Untick all (Esc)'}, 'Clear'));
  put(bar, parts);
}
async function copySel() {
  const papers = selPapers(), list = papers.filter(p => p.bibtex).map(p => p.bibtex);
  const skipped = papers.length - list.length;
  const note = skipped ? ' (' + skipped + ' without BibTeX: identify ' + (skipped > 1 ? 'them' : 'it') + ' first)' : '';
  if (!list.length) { toast('None of the ticked papers has BibTeX yet'); return; }
  const text = list.join('\n\n') + '\n';
  const what = list.length + ' BibTeX entr' + (list.length > 1 ? 'ies' : 'y');
  const listed = papers.filter(p => p.bibtex), warning = [retractedWarning(listed), listed.some(p => p.unchecked) ? 'Some are not checked for retractions yet.' : ''].filter(Boolean).join(' ');
  if (await copyText(text)) toast('Copied ' + what + note + (warning ? '. ' + warning : ''), warning ? 12000 : undefined);
  else showBib(text, what + note, listed);
}
async function markDone(ids) {
  const j = await act('/api/update_many', {ids, changes: {inbox: false}});
  if (!j) return;
  toast(ids.length > 1 ? 'Done with ' + ids.length + ' papers' : 'Done: it is in the Library');
  for (const id of ids) S.sel.delete(id);
  await reload();
}
async function bulk(changes) {
  const j = await act('/api/update_many', {ids: [...S.sel], changes});
  if (!j) return false;
  toast(j.changed ? 'Changed ' + plural(j.changed, 'paper') : 'Nothing to change');
  if (j.changed) await reload();
  return true;
}
function openSelTopics() {
  const papers = selPapers();
  const have = new Map();
  for (const p of papers) for (const t of p.tags) { const k = t.toLowerCase(); const e = have.get(k); if (e) e.n++; else have.set(k, {name: t, n: 1}); }
  const remove = new Set();
  const add = tagPicker({kind: 'topic', value: [], onChange: () => {}, placeholder: 'type or pick topics to add…'});
  const list = el('div', {class: 'meta'});
  const drawRemove = () => put(list, have.size ? [...have.values()].sort((a, b) => a.name.localeCompare(b.name)).map(t => {
    const gone = remove.has(t.name);
    const c = chip(t.name + ' (' + t.n + ')', 'topic', null, gone ? null : () => { remove.add(t.name); drawRemove(); },
      gone ? 'Will be removed' : 'On ' + t.n + ' of the ticked papers', t.name);
    if (gone) { c.style.textDecoration = 'line-through'; c.append(el('button', {class: 'x', title: 'Keep', onclick: e => { e.stopPropagation(); remove.delete(t.name); drawRemove(); }}, '↺')); }
    return c;
  }) : el('span', {class: 'muted small'}, 'None of them has a topic yet.'));
  drawRemove();
  const go = el('button', {class: 'primary', onclick: async () => {
    const changes = {};
    if (add.value.length) changes.add_tags = add.value;
    if (remove.size) changes.remove_tags = [...remove];
    if (!changes.add_tags && !changes.remove_tags) { closeModal(); return; }
    go.disabled = true;
    if (await bulk(changes)) closeModal(); else go.disabled = false;
  }}, 'Apply');
  openModal('Topics of ' + plural(papers.length, 'paper'), el('div', {},
    // current topics first: the suggestion menu of the add box opens below it and would cover them
    el('div', {class: 'small muted', style: 'margin-bottom:5px'}, 'Topics they have now (× removes it from all of them)'), list,
    el('div', {class: 'small muted', style: 'margin:14px 0 5px'}, 'Add to all of them'), add.node),
    [go]);
  add.focus();  // now, not after a timer: typing straight away must land here
}
