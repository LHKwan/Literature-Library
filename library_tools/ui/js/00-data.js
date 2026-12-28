// ---------- the library data and the page state ----------
const CFG = JSON.parse(document.getElementById('cfg').textContent);
let DATA = JSON.parse(document.getElementById('data').textContent);
// search and sort keys (see 25-search.js), built here rather than sent with the data
const TAG = /<\/?[A-Za-z][\w:.-]*(?:\s+[\w:.-]+\s*=\s*(?:"[^"]*"|'[^']*'|[^\s>]+))*\s*\/?>/g;   // not "U<0 and U>0"
const plain = s => String(s || '').replace(TAG, ' ').replace(/\\[A-Za-z]+\*?\s*/g, '').replace(/[{}$_^\\]/g, '');
function prepare(data) {
  for (const p of data.papers) prepareOne(p);
  return data;
}
function prepareOne(p) {
  {
    p._t = searchKey([p.title]); p._a = searchKey([p.authors_full]); p._f = fold(p.first_author);
    p._j = searchKey([p.journal, p.journal_abbr, p.venue, apsShort(p)]);
    p._i = searchKey([p.arxiv && 'arXiv:' + p.arxiv, p.doi, bareIsbn((p.form || {}).isbn)]);
    p._x = searchKey([p.summary, p.abstract, (p.notes || '').replace(/!\[((?:[^\[\]\n]|\[[^\[\]\n]*\])*)\]\([^)\s]+\)/g, '$1'), p.comments]);  // not the names of images
    p._k = searchKey([p.key, ...p.tags, ...p.folder_projects, ...p.projects, noticeWords(p)]);
    p._all = [p._t, p._a, p._j, p.year, p._x, p._k, p._i].join('\n');
  }
}
const APP = CFG.mode === 'app';
if (APP) window.LIBRARY_TOKEN = CFG.token;
const STATUS_LABEL = {someday: 'Someday', next: 'Next', reading: 'Reading', read: 'Read'};
const store = {
  get(k) { try { return localStorage.getItem('library:' + k); } catch (e) { return null; } },
  set(k, v) { try { localStorage.setItem('library:' + k, v); } catch (e) {} }
};
const S = {
  tab: 'library', q: '', field: 'all', project: '', topic: '', status: '', starred: false,
  sort: store.get('sort') || 'year', dir: Number(store.get('dir')) || -1,
  open: new Set(), wide: new Set(), ft: null, ftQuery: '', limit: 150,
  sel: new Set(), selAnchor: null  // ticked papers (kept across filters) and the last one clicked
};
const PAGE = 150;  // rows drawn at a time; more are added when you scroll to the end
