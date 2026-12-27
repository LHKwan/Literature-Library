// ---------- import from Zotero, Mendeley or a .bib file ----------
// The file is read by litlib/bibfile.py; PDFs beside it are sent to the app from here, those it
// names by a full path are copied by the app itself.
function bibChooser() {
  const pick = (label, attrs) => {
    const input = el('input', {type: 'file', hidden: true, ...attrs});
    input.addEventListener('change', () => { if (input.files.length) openBibFiles([...input.files]); });
    return [input, el('button', {onclick: () => { input.value = ''; input.click(); }}, label)];
  };
  return el('div', {id: 'bibchooser'}, el('div', {class: 'section-title'}, 'From Zotero, Mendeley or a .bib file'),
    el('p', {class: 'intro'}, 'In Zotero: File → Export Library, format BibTeX, tick Export Files, and choose here the folder it makes. ' +
      'In Mendeley Desktop: File → Export, and choose the .bib file. The browser may speak of an upload: nothing leaves this computer.'),
    el('div', {class: 'row'}, pick('Choose the exported folder…', {webkitdirectory: true, id: 'bibfolder'}), pick('Choose a .bib file…', {accept: '.bib,.bibtex,.txt', id: 'bibfile'})));
}
const filePath = f => (f.webkitRelativePath || f.name).normalize('NFC');
// The .bib nearest to the top of the folder (all of them, if several are there).
async function openBibFiles(files) {
  const depth = f => filePath(f).split('/').length;
  const bibs = files.length === 1 && !files[0].webkitRelativePath ? files : files.filter(f => /\.bib(tex)?$/i.test(f.name));
  if (!bibs.length) { alert('There is no .bib file in this folder. Export from Zotero or Mendeley in the format BibTeX.'); return; }
  const top = Math.min(...bibs.map(depth)), parts = [];
  for (const f of bibs.filter(f => depth(f) === top)) {
    const data = await f.arrayBuffer();
    try { parts.push(new TextDecoder('utf-8', {fatal: true}).decode(data)); } catch (e) { parts.push(new TextDecoder('windows-1252').decode(data)); }
  }
  const home = filePath(bibs.find(f => depth(f) === top)).replace(/[^/]*$/, ''), pdfs = files.filter(f => /\.pdf$/i.test(f.name));
  await previewBib(parts.join('\n\n'), files[0].webkitRelativePath ? findPdf(pdfs, home) : null);
}
// (paths) -> the chosen folder's PDF that they mean: at that place beside the .bib, or else the only
// one with the same name in a folder of the same name (the folder was moved since the export).
function findPdf(pdfs, home) {
  const at = new Map(), end = new Map(), tail = s => s.split(/[\\/]/).slice(-2).join('/').toLowerCase();
  for (const f of pdfs) {
    at.set(filePath(f), f);
    const t = tail(filePath(f)); end.set(t, end.has(t) ? null : f);
  }
  return paths => {
    const all = paths.map(p => p.normalize('NFC').replace(/^\.[\\/]/, ''));
    for (const p of all) { const f = at.get(home + p) || at.get(home + p.replace(/\\/g, '/')); if (f) return f; }
    for (const p of all) { const f = /[\\/]/.test(p) && end.get(tail(p)); if (f) return f; }
    return null;
  };
}
async function previewBib(text, beside = null) {   // beside: findPdf of the chosen folder
  let res;
  try { res = await api('/api/bib_preview', {text}); } catch (e) { alert(e.message); return; }
  if (!res.items.length) { alert('No paper was found in this file.' + (res.unread.length ? ' It cannot be read at: ' + res.unread[0] : '')); return; }
  showBibPreview(text, res, beside);
}
function showBibPreview(text, {items, unread}, beside) {
  const was = (store.get('bibimport') || 'rename own groups').split(' ');
  for (const it of items) {
    it.include = true;
    for (const f of it.files) f.mine = f.here || !beside ? null : beside(f.paths);
    it.got = it.files.filter(f => f.here || f.mine).length;
  }
  const count = new Map(), topics = new Set(items.flatMap(it => it.own));
  for (const it of items) for (const t of it.topics) count.set(t, (count.get(t) || 0) + 1);
  const words = [...count].sort((a, b) => topics.has(b[0]) - topics.has(a[0]) || b[1] - a[1]);
  const groups = [...new Set(items.flatMap(it => it.projects))];
  let projects = [], shown = 24;
  const choice = (value, options) => { const s = el('select', {}, options.map(([v, label]) => el('option', {value: v}, label))); s.value = value; return s; };
  const example = items.find(it => it.got) || items[0], pdf = example.files.find(f => f.here || f.mine);
  const names = choice(was.includes('keep') ? 'keep' : 'rename', [['rename', 'Rename, like ' + example.name + '.pdf'],
    ['keep', 'Keep their names' + (pdf ? ', like ' + pdf.paths[0].split(/[\\/]/).pop() : '')]]);
  const policy = CFG.renaming || 'keep_mine';
  if (policy !== 'keep_mine') { names.value = policy === 'off' ? 'keep' : 'rename'; names.disabled = true; names.title = 'Settings → File names decides this for every PDF'; }
  const withKey = items.find(it => it.key && it.key !== it.usual) || example;
  const keys = choice(was.includes('usual') ? 'usual' : 'own', [['own', 'Keep those of the file' + (withKey.key ? ', like ' + withKey.key : '')], ['usual', 'New ones, like ' + withKey.usual]]);
  // papers of the library that the file has under another key
  const differ = items.filter(it => it.existing && it.key && it.existing.key && it.key !== it.existing.key), knownKeys = el('input', {type: 'checkbox', id: 'knownkeys'});
  const knownKeysToo = differ.length ? el('label', {class: 'toggle', title: 'The keys they have now are kept for them, so links in your notes still work'}, knownKeys,
    ' also for ' + plural(differ.length, 'paper') + ' already here: ' + differ[0].existing.key + ' becomes ' + differ[0].key) : null;
  const showKnownKeys = () => { if (knownKeysToo) knownKeysToo.hidden = keys.value !== 'own'; };
  keys.addEventListener('change', showKnownKeys); showKnownKeys();
  const asProjects = el('input', {type: 'checkbox', checked: was.includes('groups')});
  const chips = el('div', {class: 'pickchips'});
  const drawChips = () => put(chips, words.slice(0, shown).map(([t, n]) => el('button', {class: 'chip', 'aria-pressed': String(topics.has(t)),
    onclick: () => { topics.has(t) ? topics.delete(t) : topics.add(t); drawChips(); }}, t, ' ', el('span', {class: 'muted'}, n))),
  words.length > shown ? el('button', {class: 'link', onclick: () => { shown = Infinity; drawChips(); }}, plural(words.length - shown, 'more', 'more')) : null,
  words.length > 1 ? el('button', {class: 'link', onclick: () => { const all = topics.size < words.length; for (const [t] of words) all ? topics.add(t) : topics.delete(t); drawChips(); }},
    topics.size < words.length ? 'All' : 'None') : null);
  drawChips();
  const commit = el('button', {class: 'primary'}), all = el('input', {type: 'checkbox', checked: true, title: 'All or none'});
  const redraw = () => {
    const n = items.filter(it => it.include).length;
    commit.textContent = 'Import ' + plural(n, 'paper'); commit.disabled = !n;
    all.checked = n === items.length; all.indeterminate = n > 0 && n < items.length;
  };
  const boxes = items.map(it => el('input', {type: 'checkbox', checked: true, 'aria-label': it.title}));
  const rows = items.map((it, i) => {
    boxes[i].addEventListener('change', () => { it.include = boxes[i].checked; rows[i].classList.toggle('excluded', !it.include); redraw(); });
    const lost = it.files.length - it.got, badge = t => el('span', {class: 'badge', style: 'margin-left:6px'}, t);
    return el('tr', {}, el('td', {}, boxes[i]),
      el('td', {}, el('div', {style: 'font-weight:600'}, it.title), el('div', {class: 'small muted'}, dots(it.authors, it.year, it.venue),
        it.existing ? badge('in library: ' + it.existing.key) : null, it.notes ? badge('notes') : null, it.times > 1 ? badge('listed ' + it.times + '×') : null)),
      el('td', {class: 'small'}, it.existing && it.existing.pdf ? el('span', {class: 'muted'}, 'has one')
        : [it.got ? '✓' + (it.got > 1 ? ' ' + it.got : '') : '', lost ? el('span', {class: 'warn', title: it.files.filter(f => !f.here && !f.mine).map(f => f.paths[0]).join('\n')}, (it.got ? ', ' : '') + 'not found') : null]));
  });
  all.addEventListener('change', () => { const on = all.checked; boxes.forEach((b, i) => { b.checked = items[i].include = on; rows[i].classList.toggle('excluded', !on); }); redraw(); });
  const known = items.filter(it => it.existing).length, got = items.filter(it => !(it.existing && it.existing.pdf)).reduce((n, it) => n + it.got, 0);
  const lost = items.flatMap(it => it.existing && it.existing.pdf ? [] : it.files.filter(f => !f.here && !f.mine));
  const line = (label, ...what) => el('tr', {}, el('td', {style: 'width:130px'}, label), el('td', {}, ...what));
  const body = el('div', {id: 'bibpreview'},
    el('p', {class: 'intro'}, plural(items.length, 'paper') + ' found, ' + plural(got, 'PDF') + ' to copy' + (known ? '. ' + known + ' already in your library: ' + (known > 1 ? 'they' : 'it') + ' only ' + (known > 1 ? 'get' : 'gets') + ' the topics, projects, notes and PDF still missing' : '') + '.'),
    lost.length ? el('div', {class: 'jnotice'}, plural(lost.length, 'PDF') + ' cannot be found, ' + (lost.length > 1 ? 'e.g. ' : '') + lost[0].paths[0] + '. ' + (beside ? 'You can import now and attach ' + (lost.length > 1 ? 'them' : 'it') + ' later in Details.'
      : 'Go back and choose the whole folder that has the .bib file and the PDFs, or import now without.')) : null,
    unread.length ? [el('div', {class: 'section-title'}, 'Entries that cannot be read: check their braces, quotation marks and commas'), el('table', {class: 'plain'}, el('tbody', {}, unread.map(u => el('tr', {}, el('td', {}, u)))))] : null,
    el('table', {class: 'plain', id: 'bibchoices'}, el('tbody', {},
      line('PDF names', names), line('Citation keys', keys, knownKeysToo),
      line('Project', tagPicker({kind: 'project', value: [], placeholder: 'for all of them…', onChange: v => { projects = v; }}).node),
      groups.length ? line('Groups', el('label', {class: 'toggle'}, asProjects, ' become projects: ' + groups.slice(0, 8).join(', ') + (groups.length > 8 ? '…' : ''))) : null,
      words.length ? line('Topics', chips) : null)),
    el('div', {class: 'section-title'}, 'Papers'),
    el('table', {class: 'plain'}, el('thead', {}, el('tr', {}, el('th', {style: 'width:24px'}, all), el('th', {}, 'Paper'), el('th', {style: 'width:90px'}, 'PDF'))), el('tbody', {}, rows)));
  commit.addEventListener('click', () => {
    if (!names.disabled) store.set('bibimport', [names.value, keys.value, asProjects.checked ? 'groups' : ''].join(' '));
    importBib(text, beside, names.value === 'keep' && !(names.disabled && policy === 'all'), {
      skip: items.flatMap((it, i) => it.include ? [] : [i]), topics: [...topics], projects, groups: asProjects.checked, own_keys: keys.value === 'own', known_keys: knownKeys.checked});
  });
  redraw();
  openModal('Import from a .bib file', body, [el('button', {onclick: openImport}, 'Back'), commit], true);
}
async function importBib(text, beside, keep, choices) {
  const status = el('p', {}, 'Adding the papers…'), foot = el('button', {class: 'primary', disabled: true, onclick: closeModal}, 'Close');
  openModal('Importing', status, [foot]);
  let res;
  try { res = await api('/api/bib_import', {text, choices}); } catch (e) { status.textContent = e.message; foot.disabled = false; return; }
  await reload();
  importText = '';
  const failed = [], mine = res.files.filter(f => !f.here).map(f => [f, beside && beside(f.paths)]).filter(([, file]) => file);
  let n = 0;
  for (const [f, file] of mine) {
    status.textContent = 'Copying PDFs: ' + ++n + ' of ' + mine.length + '. Please keep this page open.';
    try {
      const r = await fetch('/api/attach_imported?' + new URLSearchParams({id: f.id, name: file.name, about: f.about, ...(keep ? {keep: 1} : {})}),
        {method: 'POST', headers: {'X-Token': CFG.token}, body: file});
      const j = await r.json().catch(() => ({}));
      if (!r.ok) failed.push(f.paper + ', ' + file.name + ': ' + (j.error || 'could not be copied'));
    } catch (e) { failed.push(f.paper + ', ' + file.name + ': could not be read, or the library app is not running.'); }
  }
  const here = res.files.filter(f => f.here), list = (title, all) => all.length ? [el('div', {class: 'section-title'}, title), el('ul', {class: 'small'}, all.map(x => el('li', {}, x)))] : null;
  const report = el('div', {}, el('p', {}, plural(res.added, 'paper') + ' added' + (res.known ? ', ' + res.known + ' already in the library' : '') + (mine.length ? ', ' + plural(mine.length - failed.length, 'PDF') + ' copied' : '') + '. ' +
    (res.added || here.length ? 'Now ' + (here.length ? 'the other PDFs are copied and ' : '') + 'arXiv and Crossref are asked about the new papers, a few seconds each. You can go on working; what is not done when you close the app goes on at the next Rescan folder.' : '')),
  list('Papers already here, whose details differ from the file (marked “check details”)', res.differ), list('PDFs not copied', failed), list('Notes not saved', res.unsaved), list('Papers with another citation key here than in the file', res.rekeyed.map(([file, here]) => file + ' is ' + here)));
  if (!$('modal').hidden && $('mbox').contains(status)) { status.replaceWith(report); foot.disabled = false; }
  else if (failed.length) alert('PDFs not copied:\n\n' + failed.join('\n'));
  await reload();
  if (res.added || here.length) startJob({type: 'complete_import', files: here, keep_names: keep}, 'Completing the imported papers');
}
