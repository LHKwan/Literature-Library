// ---------- background tasks ----------
async function startJob(body, label, onDone) {
  const j = await act('/api/job', body);
  if (j && j.job) watchJob(j.job, label, onDone);
  return j;
}
// One card per task, the newest at the bottom; a task that waits for the one before it says so.
function watchJob(id, label, onDone) {
  const box = el('div', {class: 'jobcard'}); $('job').append(box);
  const what = el('span', {text: label + '…'});
  const head = el('div', {class: 'jhead'}, el('span', {class: 'spin'}), what);
  const log = el('pre'); put(box, head, log);
  const tick = async () => {
    let job;
    try { job = await api('/api/job/' + id); } catch (e) {
      put(head, el('span', {text: e.message}), el('button', {class: 'close', title: 'Close', onclick: () => box.remove()}, '×')); return;
    }
    log.textContent = job.log.slice(-60).join('\n'); log.scrollTop = log.scrollHeight;
    const p = job.progress;  // "Rescanning… 12 of 40 (identifying new PDFs)"
    what.textContent = job.state === 'waiting' ? label + ': next, after the task before it' : label + '…' + (p && p.total > 1 ? ' ' + p.done + ' of ' + p.total + ' (' + p.what + ')' : '');
    if (job.state === 'running' || job.state === 'waiting') { setTimeout(tick, 700); return; }
    const ok = job.state === 'done';
    put(head, el('span', {text: ok ? '✓ ' + label + ': done' : '✗ ' + label + ' did not work: ' + job.error}),
      el('button', {class: 'close', title: 'Close', onclick: () => box.remove()}, '×'));
    // a note to read (e.g. "Added, but no arXiv PDF exists") stays until closed, like an error
    if (job.notice) box.insertBefore(el('div', {class: 'jnotice'}, job.notice), log);
    if (ok && !job.notice) setTimeout(() => box.remove(), 4000);
    if (onDone) onDone(job, box); else await reload();
  };
  setTimeout(tick, 400);
}
// A page opened (or reloaded) while the app still works on something shows how far it is.
async function watchCurrent() {
  try {
    const job = await api('/api/job/current');
    if (job.id) watchJob(job.id, job.label === 'rescan' ? 'Looking for new papers' : 'Working (' + job.label + ')');
  } catch (e) { /* the page works without it */ }
}
