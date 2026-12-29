// ---------- app lifetime: the app stops by itself when its last page is closed ----------
if (APP) {
  const pageId = Math.random().toString(36).slice(2) + Date.now().toString(36);
  let stopped = false;
  const alive = async () => {
    try {
      const j = await api('/api/alive?page=' + pageId);
      if ((j.unsaved || '') !== (DATA.unsaved || '')) await reload();   // written by now, or no longer
      if (stopped) { stopped = false; showOutside(); }   // started again
    }
    catch (e) {
      if (/started again/.test(e.message)) {   // it runs, but with a new key
        stopped = true;
        const b = $('banner'); b.hidden = false; put(b, e.message);
      }
      if (stopped || !/not running/.test(e.message)) return;
      stopped = true;
      const b = $('banner'); b.hidden = false;
      put(b, 'The library app has stopped, so changes cannot be saved. To start it again, ' + CFG.startHint + '.');
    }
  };
  alive(); setInterval(alive, 10000);
  window.addEventListener('pageshow', e => { if (e.persisted) alive(); });
  // notes changed elsewhere, or in a file that cannot be written, cannot be saved while the page closes: the browser asks first
  window.addEventListener('beforeunload', e => { if (unsavedNotes().some(nb => nb.inConflict() || nb.isRefused())) { e.preventDefault(); e.returnValue = ''; } });
  window.addEventListener('pagehide', () => {
    for (const nb of unsavedNotes()) nb.lastChance();
    try { fetch('/api/bye', {method: 'POST', keepalive: true, headers: {'X-Token': CFG.token, 'Content-Type': 'application/json'},
      body: JSON.stringify({page: pageId})}); } catch (e) {}
  });
}
