// ---------- correcting a paper's details by hand ----------
// Title, authors, year, journal, volume, pages, DOI and BibTeX key, when Crossref or arXiv has
// them wrong. The entry is then locked: rescans keep what you typed.
function authorLines(p) {
  // a surname of several words is written first, so that it is read back as one; a group of
  // people is in braces, as in BibTeX: {LIGO Scientific Collaboration}
  return (p.authors_list || []).map(a => !a.given && a.family.includes(' ') ? '{' + a.family + '}' : a.given && a.family.includes(' ') ? a.family + ', ' + a.given
    : [a.given, a.family].filter(Boolean).join(' ')).join('\n');
}
function editMetaDialog(p) {
  const named = p.state === 'ok';
  const box = (v, ph) => { const i = el('input', {type: 'text', placeholder: ph || ''}); i.value = v || ''; return i; };
  const title = box(named ? p.title : '', named ? '' : 'e.g. My notes on matrix product states');
  const authors = el('textarea', {rows: Math.min(8, Math.max(2, (p.authors_list || []).length + 1)),
    placeholder: 'One author per line: Alexei Kitaev, or Daley, A. J. A group: {LIGO Scientific Collaboration}'});
  authors.value = named ? authorLines(p) : '';
  const year = box(p.year, 'e.g. 2009');
  const journal = box(p.journal, 'e.g. Physical Review B');
  const abbr = box(p.journal_abbr, 'e.g. Phys. Rev. B');
  const volume = box(p.volume), pages = box(p.pages);
  const doi = box(p.doi, 'e.g. 10.1103/PhysRevB.102.014303');
  const key = box(p.key);
  const rows = [el('label', {}, 'Title'), title, el('label', {}, 'Authors'), authors, el('label', {}, 'Year'), year];
  if (named) rows.push(el('label', {}, 'Journal'), journal, el('label', {}, 'Abbreviation'), abbr,
    el('label', {}, 'Volume'), volume, el('label', {}, 'Pages or article no.'), pages, el('label', {}, 'DOI'), doi,
    el('label', {}, 'BibTeX key'), key);
  const save = el('button', {class: 'primary'}, 'Save');
  save.addEventListener('click', async () => {
    if (!title.value.trim()) { title.focus(); return; }
    const fields = {title: title.value, year: year.value};
    if (!named || authors.value !== authorLines(p)) fields.authors = authors.value;  // else as they are
    if (named) Object.assign(fields, {journal: journal.value, journal_abbr: abbr.value,
      volume: volume.value, pages: pages.value, doi: doi.value, key: key.value});
    const j = await act('/api/edit_meta', {id: p.id, fields}, 'Saved');
    if (j) { closeModal(); await reload(); }
  });
  openModal(named ? 'Correct the details of ' + (p.key || p.title) : 'Give this PDF a title', el('div', {},
    el('div', {class: 'form-grid'}, rows),
    el('p', {class: 'hint'}, named
      ? 'Rescans keep what you type here (the entry is locked). A new DOI is only stored: to look the paper up by another DOI, use Wrong paper? in Details. A new key renames its notes file, and its PDF unless you named that yourself; the old key stays reserved for this paper, so it never names another one.'
      : 'It then gets a BibTeX key and an entry of its own. A paper with a DOI or arXiv ID is better identified with Look it up.')),
    [save], true);
  title.focus();
}
function notPaper(p, value) {
  return act('/api/edit_meta', {id: p.id, fields: {not_paper: value}}, value ? 'Marked as not a paper' : 'Saved').then(j => j && reload());
}
// The lines in Details: who wrote the data, and the buttons to change it.
function metaControls(p) {
  if (!APP) return p.key ? el('div', {class: 'field small muted'}, 'BibTeX key: ', el('code', {class: 'nomath'}, p.key)) : null;
  const out = el('div', {class: 'field small'});
  if (p.key) out.append(el('div', {class: 'muted'}, 'BibTeX key: ', el('code', {class: 'nomath'}, p.key), ' ',
    el('button', {class: 'link small', title: 'Correct the title, authors, year, journal, volume, pages, DOI or key',
      onclick: () => editMetaDialog(p)}, 'Correct details…')));
  if (p.locked && p.state === 'ok') out.append(el('div', {class: 'muted'}, 'Locked: rescans leave its details as they are. ',
    el('button', {class: 'link small', title: 'Rescans and update checks may change its details again',
      onclick: () => update(p, {locked: false}, 'Rescans may update it again')}, 'Unlock')));
  return out.children.length ? out : null;
}
// For an unidentified PDF: a title by hand, or "not a paper" (your notes, a thesis...).
function noIdControls(p) {
  if (p.not_paper) return el('div', {class: 'field small muted'}, 'Marked as not a paper: it stays in the library without a BibTeX entry. ',
    el('button', {class: 'link small', onclick: () => notPaper(p, false)}, 'Undo'));
  return el('div', {class: 'hint'}, 'No DOI or arXiv ID (your own notes, a thesis…)? ',
    el('button', {class: 'link small', onclick: () => editMetaDialog(p)}, 'Give it a title'), ' or ',
    el('button', {class: 'link small', title: 'Keep it without a BibTeX entry and stop calling it unidentified',
      onclick: () => notPaper(p, true)}, 'mark it as not a paper'), '.');
}
