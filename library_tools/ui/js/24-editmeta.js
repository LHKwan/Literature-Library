// ---------- correcting a paper's details by hand ----------
// When Crossref or arXiv has them wrong, or for what they do not know: a thesis, a talk, lecture
// notes. The entry is then locked: rescans keep what you typed.
function authorLines(p) {
  // a surname of several words is written first, so that it is read back as one; a group of
  // people is in braces, as in BibTeX: {LIGO Scientific Collaboration}
  return (p.authors_list || []).map(a => !a.given && a.family.includes(' ') ? '{' + a.family + '}' : a.given && a.family.includes(' ') ? a.family + ', ' + a.given
    : [a.given, a.family].filter(Boolean).join(' ')).join('\n');
}
// The kinds of entries and the fields of each (see litlib/itemtypes.py).
const KINDS_OF_ENTRY = {article: 'Journal article', book: 'Book', chapter: 'Book chapter', conference: 'Conference paper', thesis: 'Thesis',
  lecture: 'Lecture notes', talk: 'Talk', dataset: 'Data set', software: 'Software', preprint: 'Preprint', other: 'Other'};
const FIELDS_OF = {
  article: ['journal', 'journal_abbr', 'volume', 'issue', 'pages'], book: ['editors_only', 'publisher', 'edition', 'isbn'],
  chapter: ['book', 'editors', 'publisher', 'volume', 'pages', 'isbn'], conference: ['proceedings', 'volume', 'pages'],
  thesis: ['degree', 'school'], lecture: ['course'], talk: ['event', 'place'], dataset: ['repository', 'version'], software: ['repository', 'version'],
  preprint: ['arxiv'], other: ['howpublished', 'org', 'note'],
};
const DEGREE_WORDS = {phd: 'PhD', master: 'Master', bachelor: 'Bachelor', habilitation: 'Habilitation', other: 'Other'};
// One dialog for three uses: correct an entry (p), describe an unidentified PDF (p, with what was
// found or typed in start), or type a new entry without a PDF (no p; start and more: see newEntryDialog).
function editMetaDialog(p, start, more) {
  const named = !!p && p.state === 'ok';
  const was = named ? {...p.form, title: p.title} : {kind: '', ...start}, there = named && more && more.appeared;   // there: published, not only a preprint
  const as = {...was, ...(there ? Object.fromEntries(Object.entries(there).filter(([, v]) => v)) : {})};
  const people = list => authorLines({authors_list: list || []});
  const box = (v, ph) => { const i = el('input', {type: 'text', placeholder: ph || ''}); i.value = v || ''; return i; };
  const area = (list, ph) => { const t = el('textarea', {rows: Math.min(8, Math.max(2, (list || []).length + 1)), placeholder: ph}); t.value = people(list); return t; };
  const kind = el('select', {}, named || was.kind ? null : el('option', {value: ''}, 'choose…'), Object.entries(KINDS_OF_ENTRY).map(([k, v]) => el('option', {value: k}, v)));
  kind.value = as.kind || '';
  const title = box(was.title, named ? '' : 'e.g. My notes on matrix product states');
  const authors = area(was.authors, 'One author per line: Alexei Kitaev, or Daley, A. J. A group: {LIGO Scientific Collaboration}. For “et al.”: others');
  const year = box(as.year, 'e.g. 2009');
  const degree = el('select', {}, Object.entries(DEGREE_WORDS).map(([k, v]) => el('option', {value: k}, v)));
  degree.value = was.degree || 'phd';
  const editorsOnly = el('input', {type: 'checkbox', checked: !!was.editors_only});
  // label, the field it is stored in, its box; two labels can share a box (a chapter's book is its "journal")
  const journal = box(as.journal), publisher = box(was.publisher), institution = box(was.institution);
  const hint = {journal: 'e.g. Physical Review B', book: 'e.g. Topological Insulators', proceedings: 'e.g. Proceedings of SPIE',
    publisher: 'e.g. Springer', repository: 'e.g. Zenodo', school: 'e.g. ETH Zurich', course: 'e.g. Les Houches summer school', place: 'e.g. Denver', org: 'e.g. CERN'};
  const F = {
    journal: ['Journal', 'journal', journal], book: ['Book', 'journal', journal], proceedings: ['Proceedings', 'journal', journal],
    journal_abbr: ['Abbreviation', 'journal_abbr', box(was.journal_abbr, 'e.g. Phys. Rev. B')],
    arxiv: ['arXiv number', 'arxiv', box(was.arxiv, 'e.g. 2004.09812')],
    volume: ['Volume', 'volume', box(as.volume)], issue: ['Issue', 'issue', box(was.issue)],
    pages: ['Pages or article no.', 'pages', box(as.pages)],
    publisher: ['Publisher', 'publisher', publisher], repository: ['Kept at', 'publisher', publisher],
    edition: ['Edition', 'edition', box(was.edition, 'e.g. 2nd')], isbn: ['ISBN', 'isbn', box(was.isbn)],
    editors: ['Editors', 'editors', area(was.editors, 'One per line')],
    editors_only: ['', 'editors_only', editorsOnly], degree: ['Degree', 'degree', degree],
    school: ['University', 'institution', institution], course: ['Course or school', 'institution', institution],
    event: ['Conference or seminar', 'event', box(was.event, 'e.g. APS March Meeting')], place: ['Place', 'institution', institution],
    version: ['Version', 'version', box(was.version)],
    howpublished: ['Published as', 'howpublished', box(was.howpublished, 'e.g. Technical report CERN-95-01')],
    org: ['Institution', 'institution', institution], note: ['Note', 'note', box(was.note, 'e.g. in preparation')],
  };
  const doi = box(was.doi, 'e.g. 10.1103/PhysRevB.102.014303'), url = box(was.url, 'https://…'), key = box(named ? p.key : '');
  const own = el('div', {class: 'form-grid'});
  const fieldsOf = k => [...FIELDS_OF[k] || [], ...was.note && !(FIELDS_OF[k] || []).includes('note') ? ['note'] : []];
  const draw = () => {
    const rows = [el('label', {}, 'Kind'), kind, el('label', {}, 'Title'), title, el('label', {}, 'Authors'), authors, el('label', {}, 'Year'), year];
    for (const f of fieldsOf(kind.value)) {
      const [label, , input] = F[f];
      if (hint[f]) input.placeholder = hint[f];
      rows.push(el('label', {}, label), f === 'editors_only' ? el('label', {class: 'toggle'}, input, 'the names above are the editors') : input);
    }
    if (kind.value) rows.push(el('label', {}, 'DOI'), doi, el('label', {}, 'Link'), url);
    if (named) rows.push(el('label', {}, 'BibTeX key'), key);
    for (let i = 0; i < rows.length; i += 2) rows[i + 1].setAttribute('aria-label', rows[i].textContent);   // for screen readers
    put(own, rows);
  };
  kind.addEventListener('change', draw); draw();
  const status = el('span', {class: 'small muted'});
  const save = el('button', {class: 'primary'}, p ? 'Save' : 'Add');
  save.addEventListener('click', async () => {
    if (!title.value.trim()) { status.textContent = 'It needs a title.'; title.focus(); return; }
    const fields = {title: title.value, year: year.value, kind: kind.value || 'other'};
    const put1 = (name, input, list) => {   // people left as they are are not read again
      if (list && named && input.value === people(was[name])) return;
      fields[name] = list && input.value === people(was[name]) ? was[name] || [] : input.value;
    };
    put1('authors', authors, true);
    for (const f of fieldsOf(kind.value)) {
      const [, name, input] = F[f];
      if (f === 'editors_only') fields.editors_only = input.checked; else put1(name, input, f === 'editors');
    }
    if (kind.value) Object.assign(fields, {doi: doi.value, url: url.value});
    if (named) fields.key = key.value;
    if (!p && was.unsure && typed() === before) fields.unsure = was.unsure;   // taken over without a change
    if (kind.value === 'preprint' && named && was.kind === 'preprint') delete fields.kind;   // unchanged
    const guard = unsaved;
    save.disabled = true; unsaved = null; status.textContent = p ? 'Saving…' : 'Adding…';
    const j = p ? await act('/api/edit_meta', {id: p.id, fields}, 'Saved') : await act('/api/new_entry', {fields, ...more.body}, 'Added');
    save.disabled = false; status.textContent = '';
    if (!j) { if (status.isConnected) unsaved = guard; return; }
    if (status.isConnected) closeModal();
    await reload();
    if (!p) { showNotice(j); if (listTab() && !showRow(j.id)) toast('Added ' + j.key + '. The filters hide it.'); }
  });
  const unsure = !p && (was.unsure || []).length ? el('p', {class: 'small warn'}, 'Compare with the title page of the book: ' + was.unsure.join('; ') + '.')
    : there ? el('p', {class: 'small warn'}, 'Kind, year, ' + (there.kind === 'conference' ? 'proceedings' : 'journal') + (there.pages ? ' and pages' : '') + ' are filled in from Semantic Scholar. Compare them with the ' + (there.kind === 'conference' ? 'conference' : 'journal') + '\'s page, then save' + (there.pages ? '.' : '; the pages are missing.')) : null;
  openModal(named ? 'Correct the details of ' + (p.key || p.title) : p ? 'Describe this PDF' : was.unsure && was.unsure.length ? 'Compare, then add' : 'Enter it by hand', el('div', {}, unsure, own,
    el('p', {class: 'hint'}, named
      ? 'Rescans keep what you type here (the entry is locked). A new DOI is only stored: to look the paper up by another DOI, use Wrong paper? in Details. A new key renames its notes file, and its PDF unless you named that yourself; the old key stays reserved for this paper, so it never names another one.'
      : p ? 'It then gets a BibTeX key and an entry of its own. A paper with a DOI or arXiv ID is better identified with Look it up.'
        : 'The entry gets a BibTeX key. To add its PDF, use Attach a PDF… in its Details and choose “Paper”.')),
    [status, more && more.back ? el('button', {onclick: more.back}, 'Back') : null, save], true);
  const typed = () => JSON.stringify([kind, title, year, authors, doi, url, key, ...Object.values(F).map(f => f[2])].map(i => i.type === 'checkbox' ? i.checked : i.value)), before = typed();
  unsaved = () => typed() !== before || !!there;
  own.addEventListener('keydown', e => { if (e.key === 'Enter' && e.target.tagName === 'INPUT') { e.preventDefault(); save.click(); } });
  (kind.value ? title : kind).focus();
}
// was: the Add dialog as it stood (folder, topics, status), to go back to and to give to the entry.
function newEntryDialog(start, was) {
  const f = was.folderChoice === '__new__' ? '' : was.folderChoice;
  editMetaDialog(null, start, {back: () => openAdd(was),
    body: {tags: was.tags || [], status: was.status || '', projects: f ? [f.split('/')[0]] : []}});
}
function notPaper(p, value) {
  return act('/api/edit_meta', {id: p.id, fields: {not_paper: value}}, value ? 'Marked as not a paper' : 'Saved').then(j => j && reload());
}
// The lines in Details: who wrote the data, and the buttons to change it.
function metaControls(p) {
  if (!APP) return p.key ? el('div', {class: 'field small muted'}, 'BibTeX key: ', el('code', {class: 'nomath'}, p.key)) : null;
  const out = el('div', {class: 'field small'});
  if (p.key) out.append(el('div', {class: 'muted'}, 'BibTeX key: ', el('code', {class: 'nomath'}, p.key), ' ',
    el('button', {class: 'link small', title: 'Correct what kind of entry it is, its title, authors, year, journal, DOI, key…',
      onclick: () => editMetaDialog(p)}, 'Correct details…')));
  if (p.locked && p.state === 'ok') out.append(el('div', {class: 'muted'}, 'Locked: rescans leave its details as they are. ',
    el('button', {class: 'link small', title: 'Rescans and update checks may change its details again',
      onclick: () => update(p, {locked: false}, 'Unlocked. Your details stay until something newer is found; “Wrong paper?” fetches the registered ones')}, 'Unlock')));
  return out.children.length ? out : null;
}
// For an unidentified PDF: a title by hand, or "not a paper" (your notes, a thesis...).
function noIdControls(p) {
  if (p.not_paper) return el('div', {class: 'field small muted'}, 'Marked as not a paper: it stays in the library without a BibTeX entry. ',
    el('button', {class: 'link small', onclick: () => notPaper(p, false)}, 'Undo'));
  return el('div', {class: 'hint'}, 'No DOI or arXiv ID (your own notes, a thesis…)? ',
    el('button', {class: 'link small', onclick: () => editMetaDialog(p)}, 'Describe it by hand'), ' or ',
    el('button', {class: 'link small', title: 'Keep it without a BibTeX entry and stop calling it unidentified',
      onclick: () => notPaper(p, true)}, 'mark it as not a paper'), '.');
}
