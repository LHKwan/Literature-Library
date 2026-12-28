// ---------- papers that wait to be added, and checks that wait, as a service did not answer (see litlib/library/waiting.py) ----------
// Only functions run before the page is drawn: showOutside() asks for the line.
const WAIT = {first: !!(DATA.waiting || []).length, timer: null, after: 60, trying: false};   // seconds to the next try: doubled each time, at most half an hour
function waitingLine() {
  const list = DATA.waiting || [];
  if (!list.length && !DATA.unfinished) { clearTimeout(WAIT.timer); WAIT.timer = null; WAIT.after = 60; return null; }
  if (!WAIT.timer && !WAIT.trying) { WAIT.timer = setTimeout(tryWaiting, (WAIT.first ? 5 : WAIT.after) * 1000); WAIT.first = false; }
  if (!list.length) return null;   // only checks of papers that are here: said in their Details
  return el('div', {class: 'waiting'}, 'Waiting to be added: ', list.map((w, i) => [i ? ', ' : null, el('span', {class: 'nomath'}, w.text), ' ',
    el('span', {class: 'muted'}, '(' + w.why + ')'), el('button', {class: 'link', title: 'Do not add it', 'aria-label': 'Do not add ' + w.text, onclick: async () => {
      if (await act('/api/stop_waiting', {text: w.text}, 'Not added')) reload(); }}, '×')]),
    '. The app tries again by itself. ', el('button', {onclick: () => { WAIT.after = 60; tryWaiting(true); }}, 'Try now'));
}
// Whether another waiting paper is through since the last look: the list then shows it at once.
function oneMore(job) {
  const p = job.progress, at = p && p.what === 'waiting papers' ? p.done : 0, more = at > 1 && at !== WAIT.at;
  WAIT.at = at;
  return more;
}
// asked: with a card to watch; else quietly, and only a result is told.
async function tryWaiting(asked) {
  clearTimeout(WAIT.timer); WAIT.timer = null;
  if (WAIT.trying) return;
  WAIT.trying = true; WAIT.after = Math.min(1800, WAIT.after * 2);
  const done = async job => {
    WAIT.trying = false;
    await reload();
    const keys = job && job.result && job.result.added || [];
    if (keys.length) toast('Added ' + keys.join(', ') + (keys.length > 1 ? ', which were waiting' : ', which was waiting') + (job.notice ? '. ' + job.notice : ''), 9000);
    else if (asked === true && job && job.state === 'done' && job.result.left) toast('No answer yet: the app tries again later.');
  };
  if (asked === true) { if (!await startJob({type: 'add_waiting'}, 'Adding what waits', done)) WAIT.trying = false; return; }
  const j = await api('/api/job', {type: 'add_waiting'}).catch(() => null);
  if (!j) { WAIT.trying = false; showOutside(); return; }
  const look = async () => {
    const job = await api('/api/job/' + j.job).catch(() => null);
    if (job && (job.state === 'running' || job.state === 'waiting')) { if (oneMore(job)) reload(); setTimeout(look, 1500); return; }
    done(job);
  };
  setTimeout(look, 1500);
}
