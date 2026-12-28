// ---------- errata, retractions and other notices about a paper ----------
// Looked up by the app when a paper is added and every month (see litlib/library/notices.py).
const NOTICE = {  // from the gravest: words in the list, and the sentence in Details
  retraction: ['retracted', 'This paper was retracted'],
  partial: ['partly retracted', 'Part of this paper was retracted'],
  concern: ['expression of concern', 'The journal published an expression of concern'],
  erratum: ['erratum', 'This paper has an erratum'],
  correction: ['correction', 'This paper has a correction'],
  addendum: ['addendum', 'This paper has an addendum'],
};
const GRAVE = {retraction: 'bad', partial: 'bad', concern: 'warn'};
function noticeWords(p) { return (p.notices || []).map(n => (NOTICE[n.type] || ['corrected'])[0]).concat((p.doubts || []).length ? 'check details' : [], p.incomplete ? 'not complete' : []).join(' '); }  // to search for
// The one word for the list: the gravest. An erratum whose PDF is attached shows as "+ correction".
function noticeBadge(p) {
  const types = (p.notices || []).map(n => n.type);
  const worst = Object.keys(NOTICE).find(t => types.includes(t));
  if (!worst || (!GRAVE[worst] && mainCount(p) && p.files.some(f => f.role === 'correction'))) return null;
  return el('span', {class: 'badge ' + (GRAVE[worst] || ''), title: NOTICE[worst][1] + '. Details has the link.'}, NOTICE[worst][0]);
}
// Crossref, INSPIRE, arXiv, the PDF or an imported file say different things (see litlib/crosscheck.py), or
// something looks wrong by itself (see litlib/suspicions.py and litlib/selfcheck.py).
function doubtBadge(p) {
  return (p.doubts || []).length ? el('span', {class: 'badge warn', title: 'May be wrong: ' + p.doubts.join('; ') + '. Compare with the paper; Details has more.'}, 'check details') : null;
}
function doubtLine(p) {
  if (!(p.doubts || []).length) return null;
  return el('div', {class: 'vnote small doubts'}, 'May be wrong: ' + p.doubts.join('; ') + '. Compare with the paper. ',
    APP && p.appeared && p.appeared.doi ? el('button', {class: 'link small', title: 'Take the details that the DOI ' + p.appeared.doi + ' is registered with', onclick: () => reidentify(p, {doi: p.appeared.doi, arxiv: p.arxiv})}, 'Look it up by that DOI')
      : APP && p.appeared ? el('button', {class: 'link small', title: 'Opens the details with what Semantic Scholar knows filled in, to compare and save', onclick: () => editMetaDialog(p, null, {appeared: p.appeared})}, 'Fill in the ' + (p.appeared.kind === 'conference' ? 'conference…' : 'journal…')) : null,
    APP ? el('button', {class: 'link small', onclick: () => editMetaDialog(p)}, 'Correct details…') : null,
    APP ? el('button', {class: 'link small', title: 'The entry is right as it is: do not say this again', onclick: async () => {
      if (await act('/api/accept_details', {id: p.id})) { await reload(); toast('Taken as right'); }
    }}, 'It is right') : null);
}
function noticeLines(p) {
  const later = APP && p.unchecked ? [el('div', {class: 'small muted'}, 'Not checked for errata and retractions yet: Crossref did not answer. The app asks again by itself.')] : [];
  if (APP && p.no_venue) later.push(el('div', {class: 'small muted'}, 'Not known yet whether it appeared at a conference: Semantic Scholar did not answer. The app asks again by itself.'));
  return later.concat((p.notices || []).map(n => {
    const when = n.date ? ' (' + n.date + ')' : '';
    if (n.type === 'online') return el('div', {class: 'vnote small'},
      'The journal corrected this paper online' + when + ': a PDF downloaded before then has the old text.');
    const own = DATA.papers.find(x => x.id !== p.id && x.state !== 'missing' && (x.doi || '').toLowerCase() === n.doi);
    const itself = n.doi === (p.doi || '').toLowerCase();
    return el('div', {class: 'vnote small' + (GRAVE[n.type] === 'bad' ? ' bad' : '')}, NOTICE[n.type][1] + when + '. ',
      itself ? null : el('a', {href: doiHref(n.doi), target: '_blank', rel: 'noopener'}, 'Open the notice'),
      own ? el('button', {class: 'link small', title: own.title, onclick: () => openPaper(own)}, 'It is in your library as ' + (own.key || 'an unidentified PDF')) : null,
      APP && !itself && !own && !p.files.some(f => f.role === 'correction') ? el('button', {class: 'link small',
        title: 'Save its PDF from the journal first, then choose it here: it is kept with this paper',
        onclick: () => attachDialog(p, null, 'correction')}, 'Attach its PDF…') : null);
  }));
}
