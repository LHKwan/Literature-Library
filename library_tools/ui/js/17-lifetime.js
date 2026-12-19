// ---------- app lifetime: the app stops by itself when its last page is closed ----------
if (APP) {
  const pageId = Math.random().toString(36).slice(2) + Date.now().toString(36);
  let stopped = false;
  const alive = async () => {
    try { await api('/api/alive?page=' + pageId); }
    catch (e) {
      if (stopped || !/not running/.test(e.message)) return;
      stopped = true;
      const b = $('banner'); b.hidden = false;
      put(b, 'The library app has stopped, so changes cannot be saved. Double-click "Open library" to start it again.');
    }
  };
  alive(); setInterval(alive, 10000);
  window.addEventListener('pageshow', e => { if (e.persisted) alive(); });
  window.addEventListener('pagehide', () => {
    for (const nb of noteBoxes) if (nb.node.isConnected) nb.lastChance();
    try { fetch('/api/bye', {method: 'POST', keepalive: true, headers: {'X-Token': CFG.token, 'Content-Type': 'application/json'},
      body: JSON.stringify({page: pageId})}); } catch (e) {}
  });
}
