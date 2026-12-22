// ---------- talking to the app ----------
async function api(path, body, more) {
  const opts = {headers: {'X-Token': CFG.token}, ...more};
  if (body !== undefined) {
    opts.method = 'POST'; opts.headers['Content-Type'] = 'application/json'; opts.body = JSON.stringify(body);
  }
  let r;
  try { r = await fetch(path, opts); }
  catch (e) { throw new Error('The library app is not running. Start it again with "Open library".'); }
  let j = {};
  try { j = await r.json(); } catch (e) {}
  if (!r.ok) { const err = new Error(j.error || 'Request failed (' + r.status + ')'); err.data = j; err.status = r.status; throw err; }
  return j;
}
async function act(path, body, okMsg) {
  try { const j = await api(path, body); if (okMsg) toast(okMsg); return j; }
  catch (e) { alert(e.message); return null; }
}
async function reload() {
  try { DATA = prepare(await api('/api/library')); } catch (e) { alert(e.message); return; }
  keepNoteDrafts();  // notes typed but not saved yet (e.g. during a rescan) survive the redraw
  if (APP) showOutside();
  rowCache.clear(); S.ft = null; renderAll();
  if (reader) {  // keep the reader's Details tab up to date (e.g. a new summary)
    const q = DATA.papers.find(x => x.id === reader.p.id);
    if (q) { reader.p = q; if (reader.tab === 'Details') reader.showTab('Details'); }
  }
  if (S.field === 'fulltext' && S.q.trim()) runFulltext();
}
async function update(p, fields, msg) {
  const j = await act('/api/update', {id: p.id, fields}, msg);
  if (!j) return false;
  if (j.job) { watchJob(j.job, 'Identifying the paper'); return true; }
  Object.assign(p, fields);
  if (fields.tags && fields.tags.length) p.new = false;  // the server takes it out of New too
  if ('summary' in fields) p.summary_auto = !fields.summary;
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
