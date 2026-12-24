// ---------- recently read: what was open in the reader lately, the latest first ----------
// When and at which page is kept with the last place of each PDF (litlib/library/places.py). It is
// the last choice of the reading status menu, and sorts the list while it is chosen.
const RECENT_DAYS = 30;
const dayBefore = n => { const d = new Date(); d.setDate(d.getDate() - n); return d.toLocaleDateString('sv'); };   // 2026-12-24
const recentlyRead = p => !!p.read && p.read.at.slice(0, 10) >= dayBefore(RECENT_DAYS);
function recentOption(papers) {
  const n = papers.filter(recentlyRead).length;
  return n ? [['recent', 'Recently read (' + n + ')']] : [];
}
// "opened today at 16:40, page 3 of 12"
function whenRead(p) {
  const [day, time] = p.read.at.split(' '), name = day === dayBefore(0) ? 'today' : day === dayBefore(1) ? 'yesterday' : day;
  return 'opened ' + name + (time ? ' at ' + time : '') + ', page ' + p.read.page + (p.read.pages ? ' of ' + p.read.pages : '');
}
let wasRecent = false;
function sortRecent() {
  const now = S.status === 'recent';
  if (now === wasRecent) return;
  wasRecent = now; rowCache.clear();
  if (now) { S.sort = 'read'; S.dir = -1; }
  else if (S.sort === 'read') { S.sort = store.get('sort') || 'year'; S.dir = Number(store.get('dir')) || -1; }
}
