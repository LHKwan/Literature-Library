// ---------- background tasks ----------
// ``quiet``: started by the page itself, so nothing is said if the app is busy.
async function startJob(body, label, onDone, quiet) {
  const j = quiet ? await api('/api/job', body).catch(() => null) : await act('/api/job', body);
  if (j && j.job) watchJob(j.job, label, onDone, () => startJob(body, label, onDone));
  return j;
}
// The cards stay below the page's header, so that its buttons can always be reached: more of them
// scroll. Two or more finished ones can be closed together.
function fitCards() {
  const all = $('job'), done = all.querySelectorAll('.jobcard.done');
  all.style.maxHeight = Math.max(140, (innerWidth < 800 ? .4 : .6) * innerHeight - 26 - Math.max(60, document.querySelector('header').getBoundingClientRect().bottom)) + 'px';
  let bar = all.querySelector('.closeall');
  if (done.length < 2) { if (bar) bar.remove(); return; }
  if (!bar) {
    bar = el('div', {class: 'closeall'}, el('button', {onclick: () => { all.querySelectorAll('.jobcard.done').forEach(c => c.remove()); fitCards(); }}, 'Close all'));
    all.prepend(bar);
  }
}
window.addEventListener('resize', () => { if ($('job').children.length) fitCards(); });
// One card per task, the newest at the bottom; a task that waits for the one before it says so.
function watchJob(id, label, onDone, again) {
  const box = el('div', {class: 'jobcard'}); $('job').append(box); fitCards();
  const close = () => { box.remove(); fitCards(); };
  const what = el('span', {text: label + '…'});
  // its lines can be folded away (also for the tasks after it), so that it covers little of the page
  const fold = el('button', {class: 'link small', onclick: () => { const on = !box.classList.contains('folded'); store.set('jobfold', on ? '1' : '0'); showFold(on); }});
  const showFold = on => { box.classList.toggle('folded', on); fold.textContent = on ? 'Show steps' : 'Hide steps'; fitCards(); };
  const head = el('div', {class: 'jhead'}, el('span', {class: 'spin'}), what, el('span', {class: 'spacer'}), fold);
  const bar = el('progress', {hidden: true}), log = el('pre'); put(box, head, bar, log); showFold(store.get('jobfold') === '1');
  $('job').scrollTop = $('job').scrollHeight;
  const tick = async () => {
    let job;
    try { job = await api('/api/job/' + id); } catch (e) {
      put(head, el('span', {text: e.message}), el('button', {class: 'close', title: 'Close', onclick: close}, '×')); box.classList.add('done'); fitCards(); return;
    }
    log.textContent = job.log.slice(-60).join('\n'); log.scrollTop = log.scrollHeight;
    const p = job.progress;  // "Rescanning… 12 of 40 (identifying new PDFs)"
    what.textContent = job.state === 'waiting' ? label + ': next, after the task before it' : label + '…' + (p && p.total > 1 ? ' ' + p.done + ' of ' + p.total + ' (' + p.what + ')' : '');
    bar.hidden = !(job.state === 'running' && p && p.total > 1);
    if (!bar.hidden) { bar.max = p.total; bar.value = p.done - 1; }
    if (job.state === 'running' || job.state === 'waiting') { if (oneMore(job)) reload(); setTimeout(tick, 700); return; }
    const ok = job.state === 'done', waits = ok && job.result && job.result.waiting;
    put(head, el('span', {text: ok ? (waits ? '… ' + label + ': not yet, it waits' : '✓ ' + label + ': done') : '✗ ' + label + ' did not work: ' + job.error}),
      !ok && again && job.again !== false ? el('button', {class: 'link small', onclick: () => { close(); again(); }}, 'Try again') : null,
      el('button', {class: 'close', title: 'Close', onclick: close}, '×'));
    box.classList.add('done');
    // the same task tried again: its earlier failure is old news
    if (!ok) for (const old of $('job').querySelectorAll('.jobcard.done')) if (old !== box && old.dataset.failed === label) old.remove();
    if (!ok) box.dataset.failed = label;
    if (job.notice) {   // said already by a task before it: once is enough
      for (const old of $('job').querySelectorAll('.jobcard.done')) if (old !== box && (old.querySelector('.jnotice') || {}).textContent === job.notice) old.remove();
    }
    fitCards();
    // a note to read (e.g. "Added, but no arXiv PDF exists") stays until closed, like an error
    if (job.notice) box.insertBefore(el('div', {class: 'jnotice'}, job.notice), log);
    const told = jobWarnings(job);
    if (told) box.insertBefore(told, log);
    if (box === $('job').lastElementChild) $('job').scrollTop = $('job').scrollHeight;
    if (ok && !job.notice && !told) setTimeout(() => { if (!box.dataset.asks) close(); }, 4000);
    if (onDone) onDone(job, box); else await reload();
  };
  setTimeout(tick, 400);
}
// A finished task has a question: it is asked at once, or, while another window is open (you may be typing there), waits in the task's card.
function askWhenFree(card, words, ask) {
  if ($('modal').hidden) { card.remove(); fitCards(); ask(); return; }
  if (!card.isConnected) $('job').append(card);
  const open = el('button', {class: 'primary small', onclick: () => { card.remove(); fitCards(); ask(); }}, words);   // the card is below an open window
  card.querySelector('.jhead').after(el('div', {class: 'jnotice'}, open)); card.dataset.asks = '1'; fitCards();
}
// A page opened (or reloaded) while the app still works on something shows how far it is.
async function watchCurrent() {
  try {
    const job = await api('/api/job/current');
    if (job.id) watchJob(job.id, job.label === 'rescan' ? 'Looking for new papers' : 'Working (' + job.label + ')');
  } catch (e) { /* the page works without it */ }
}
