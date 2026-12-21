// ---------- background tasks ----------
async function startJob(body, label) {
  const j = await act('/api/job', body);
  if (j && j.job) watchJob(j.job, label);
  return j;
}
function watchJob(id, label, onDone) {
  const box = $('job'); box.style.display = 'block';
  const what = el('span', {text: label + '…'});
  const head = el('div', {class: 'jhead'}, el('span', {class: 'spin'}), what);
  const log = el('pre'); put(box, head, log);
  const tick = async () => {
    let job;
    try { job = await api('/api/job/' + id); } catch (e) { put(head, el('span', {text: e.message})); return; }
    log.textContent = job.log.slice(-60).join('\n'); log.scrollTop = log.scrollHeight;
    const p = job.progress;  // "Rescanning… 12 of 40 (identifying new PDFs)"
    what.textContent = label + '…' + (p && p.total > 1 ? ' ' + p.done + ' of ' + p.total + ' (' + p.what + ')' : '');
    if (job.state === 'running') { setTimeout(tick, 700); return; }
    const ok = job.state === 'done';
    put(head, el('span', {text: ok ? '✓ ' + label + ': done' : '✗ ' + label + ' failed: ' + job.error}),
      el('button', {class: 'close', title: 'Close', onclick: () => { box.style.display = 'none'; }}, '×'));
    if (ok) setTimeout(() => { if (head.isConnected) box.style.display = 'none'; }, 4000);
    if (onDone) onDone(job); else await reload();
  };
  setTimeout(tick, 400);
}
