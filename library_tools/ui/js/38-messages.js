// ---------- messages: what the app warned about, or changed by itself ----------
// Kept by the app (litlib/library/telling.py), since a card or the window behind the page is soon gone.
const BAD_LINE = /^\s*! /;
// The warnings of a finished task, for its card, which then stays until it is closed.
function jobWarnings(job) {
  const lines = [...new Set(job.log.join('\n').split('\n').filter(l => BAD_LINE.test(l)).map(l => l.replace(BAD_LINE, '')))]
    .filter(l => !(job.notice || '').includes(l) && !(job.error || '').includes(l));
  if (!lines.length) return null;
  return el('div', {class: 'jnotice jwarn'}, lines.slice(0, 4).map(l => el('div', {}, l)),
    lines.length > 4 ? el('button', {class: 'link small', onclick: openMessages}, (lines.length - 4) + ' more under Messages') : null);
}
// The button in the header is there only while there is a warning you have not seen.
function showUntold() {
  const n = DATA.unseen || 0;
  put($('untold'), n ? ' ' : null, n ? el('button', {title: 'What the app warned about since you last looked', onclick: openMessages}, 'Messages (' + n + ')') : null);
}
async function openMessages() {
  let j; try { j = await api('/api/messages'); } catch (e) { alert(e.message); return; }
  DATA.unseen = 0; showUntold();
  const list = el('div', {class: 'messages'}), all = el('input', {type: 'checkbox'});
  const draw = () => {
    const shown = j.messages.filter(m => m.warn || all.checked);
    put(list, shown.length ? shown.map(m => el('div', {class: 'message' + (m.new ? ' new' : '')},
      el('span', {class: 'small muted'}, m.at), el('span', {}, m.text))) : el('div', {class: 'empty'}, 'No warnings.'));
    typeset(list);
  };
  all.addEventListener('change', draw); 
  openModal('Messages', [el('div', {class: 'small muted'}, 'What the app warned about, the newest first.'),
    el('label', {class: 'toggle small'}, all, ' Also what it changed by itself, such as file names'), list]);
  draw();
}
// A mistake of the page itself is said and noted, instead of a button that does nothing.
let pageErrors = 0;
function pageError(what) {
  const text = String((what && (what.stack || what.message)) || what || '').slice(0, 300);
  if (!APP || !text || /ResizeObserver loop/.test(text) || ++pageErrors > 5) return;
  toast('Something in the page went wrong, so the last action may not have worked. Reload the page (F5) if it looks odd.', 9000);
  api('/api/page_error', {text}).catch(() => {});
}
window.addEventListener('error', e => { if (e.error || e.message) pageError(e.error || e.message); });
window.addEventListener('unhandledrejection', e => pageError(e.reason));
