// ---------- talking to the app ----------
// The app was stopped and started again while this page stayed open: its requests need the new
// app's token. True when they have it now (only for the same library and program version).
let renewing = null;
function renewToken() {
  const ask = async () => {
    try {
      const page = await (await fetch('/')).text();
      const now = JSON.parse(new DOMParser().parseFromString(page, 'text/html').getElementById('cfg').textContent);
      if (now.token === CFG.token || now.library !== CFG.library || now.version !== CFG.version) return false;
      window.LIBRARY_TOKEN = CFG.token = now.token;
      return true;
    } catch (e) { return false; }
  };
  return renewing = renewing || ask().finally(() => { renewing = null; });
}
window.libraryRenew = renewToken;
async function api(path, body, more, again) {
  const opts = {headers: {'X-Token': CFG.token, 'X-Seen': formSeen || DATA.seen || ''}, ...more};
  if (body !== undefined) {
    opts.method = 'POST'; opts.headers['Content-Type'] = 'application/json'; opts.body = JSON.stringify(body);
  }
  let r;
  try { r = await fetch(path, opts); }
  catch (e) { throw new Error('The library app is not running. Start it again with "Open library".'); }
  if (r.status === 403 && !again) {
    const used = opts.headers['X-Token'];
    if (used !== CFG.token || await renewToken() || used !== CFG.token) return api(path, body, more, true);
    throw new Error('The library app was started again, so this page is out of date. Copy any text not saved yet, then reload the page (F5).');
  }
  let j = {};
  try { j = await r.json(); } catch (e) {}
  if (j.elsewhere) {   // changed on another computer meanwhile: shown first, then said
    await reload();
    if (formSeen) formSeen = DATA.seen;
  }
  if (!r.ok) { const err = new Error(j.error || 'Request failed (' + r.status + ')'); err.data = j; err.status = r.status; throw err; }
  return j;
}
async function act(path, body, okMsg) {
  try { const j = await api(path, body); if (okMsg) toast(okMsg); return j; }
  catch (e) { alert(e.message); if (APP && e.status === 500) await reload(); return null; }   // what is in the app now, saved or not
}
async function reload() {
  try { DATA = prepare(await api('/api/library')); } catch (e) { alert(e.message); return; }
  if (APP) { showOutside(); showUntold(); }
  rowCache.clear(); S.ft = null; renderAll();
  if (reader) {  // keep the reader's Details tab up to date (e.g. a new summary)
    const q = byId(reader.p.id);
    if (q) { reader.p = q; if (reader.tab === 'Details') keepCursor(() => reader.showTab('Details')); }
  }
  if (S.field === 'fulltext' && S.q.trim()) runFulltext();
}
async function update(p, fields, msg) {
  const j = await act('/api/update', {id: p.id, fields}, msg);
  if (!j) return false;
  Object.assign(p, fields);
  if (fields.tags && fields.tags.length) p.new = false;  // the server takes it out of New too
  if ('summary' in fields) { p.summary_auto = !fields.summary; p.summary_by = ''; p.summary_by_claude = false; }   // your words now
  prepareOne(p);
  rowCache.delete(p.id); renderAll(); return true;
}

// Save a change without redrawing the open details (keeps the cursor where it is):
// only the paper's own row in the list is replaced.
async function updateQuiet(p, fields) {
  const j = await act('/api/update', {id: p.id, fields});
  if (!j) return false;
  Object.assign(p, fields); prepareOne(p);
  if (fields.tags && fields.tags.length) p.new = false;  // stays on screen until the list is redrawn
  const pair = rowCache.get(p.id);
  if (pair && pair[0].isConnected) { const tr = safeBuild(buildRow, p)[0]; pair[0].replaceWith(tr); pair[0] = tr; lazyMath.observe(tr); }
  renderFilters();
  return true;
}
