// ---------- changes made outside the app: what was found, and questions the app does not answer itself ----------
// The yellow line above the list: questions first, then what else there is to know.
function showOutside() {
  const b = $('banner'), out = DATA.outside || [], asked = DATA.questions || [], c = DATA.changes || {};
  const lines = [];
  if (asked.length) lines.push(el('div', {class: 'asks'}, el('b', {}, plural(asked.length, 'change') + ' made outside the app ' +
    (asked.length === 1 ? 'needs' : 'need') + ' your answer. '), el('button', {onclick: openQuestions}, 'Look…')));
  const said = [[c.new, 'new'], [c.moved, 'moved or renamed'], [c.changed, 'changed'], [c.gone, 'gone (see Removed)'], [c.back, 'back']]
    .filter(([n]) => n).map(([n, what]) => n + ' ' + what);
  if (said.length) lines.push(el('div', {class: 'found-changes'}, 'PDFs since you last looked: ' + said.join(', ') + '. ',
    el('button', {class: 'link', onclick: e => { e.target.parentNode.remove(); seenChanges(); b.hidden = !b.children.length; }}, 'OK')));
  const arrived = DATA.arrived || [];
  if (arrived.length) lines.push(el('div', {class: 'arrived'}, arrived.map(line => el('div', {}, line)),
    el('button', {class: 'link', onclick: () => { DATA.arrived = []; api('/api/seen_arrived', {lines: arrived.length}).catch(() => {}); showOutside(); }}, 'OK'),
    arrived.some(line => /settings of the library/.test(line)) ? el('button', {class: 'link', style: 'margin-left:10px', onclick: async () => { if (await saveAllText('Reload the page')) location.reload(); }}, 'Reload the page to see the new settings') : null));
  if (out.length) {
    const n = out.reduce((a, o) => a + o[1], 0);
    lines.push(el('div', {}, plural(n, 'PDF') + ' in ' + out.map(o => o[0] + '/').join(', ') +
      ' ' + (n === 1 ? 'is' : 'are') + ' outside the ' + CFG.papersDir + ' folder, so not in the library. To add them, move them into ' +
      CFG.papersDir + '/ and press Rescan folder.'));
  }
  if (DATA.unsaved) lines.push(el('div', {class: 'unsaved'}, el('b', {}, 'Your last changes are not saved yet. '), DATA.unsaved.replace(/ Close it, or allow.*$/, ''),
    ' They are kept while the app is open, and it tries again every few seconds.'));
  lines.push(waitingLine());
  const locked = DATA.unwritten || [];
  if (locked.length) lines.push(el('div', {class: 'unwritten'}, locked.join(' and ') + ' could not be written: open in another program, or read-only? ' +
    'Your changes are saved in the app; ' + (locked.length > 1 ? 'these files follow' : 'this file follows') + ' at the next change once ' + (locked.length > 1 ? 'they are' : 'it is') + ' free.'));
  const all = lines.filter(Boolean);
  put(b, all); b.hidden = !all.length;
}
function seenChanges() { if (Object.keys(DATA.changes || {}).length) { DATA.changes = {}; api('/api/seen_changes', {}).catch(() => {}); showOutside(); } }
// All open questions in one dialog; each goes when it is answered.
function openQuestions() {
  const list = DATA.questions || [];
  if (!list.length) { closeModal(); return; }
  openModal('Changed outside the app', el('div', {class: 'questions'},
    el('p', {class: 'intro'}, 'The app does not decide these by itself. Until you answer, it leaves the files as they are.'),
    list.map(q => el('div', {class: 'found question'}, ...questionParts(q)))));
  typeset($('mbox'));
}
function questionParts(q) {
  const say = (...t) => el('p', {}, ...t), file = name => el('code', {}, name);
  const buttons = (...b) => el('div', {class: 'qbuttons'}, b);
  if (q.kind === 'pdf') {
    const open = el('a', {class: 'btnlink', href: pdfHref(q), target: '_blank', rel: 'noopener'}, 'Open the file');
    const answer = (what, label, primary) => el('button', {class: primary ? 'primary' : null, onclick: () => answerPdf(q, what)}, label);
    const head = [el('b', {}, q.paper), el('div', {class: 'small muted'}, file(q.file))];
    if (q.why === 'other') return [...head,
      say('This file no longer looks like “' + q.title + '”.' + (q.like ? ' It looks like ' + q.like + '.' : q.now ? ' It begins with “' + q.now + '”.' : '') +
        (q.lost ? ' The highlights or comments that were in the PDF are not in this one; to get them back, look in the version history that OneDrive, Google Drive or Dropbox keeps of this file.' : '')),
      buttons(open, answer('keep', 'It is still ' + q.paper), answer('other', q.like ? 'It is ' + q.like : 'It is another paper'),
        q.like ? answer('new', 'It is another paper') : null)];
    if (q.why === 'older') return [...head,
      say('Highlights or comments that were in this PDF are missing now: it was changed outside the app, maybe replaced by an older version. To get them back, look in the version history that OneDrive, Google Drive or Dropbox keeps of this file, put that version here and press Rescan folder.'),
      buttons(open, answer('keep', 'Keep this version'))];
    return [...head, say('The new file is damaged. Put a good copy in its place and press Rescan folder.'), buttons(answer('keep', 'Leave it as it is'))];
  }
  if (q.kind === 'note') {
    const answer = (what, label, name) => el('button', {onclick: () => answerNote(q, what, name || '')}, label);
    const head = [el('b', {}, 'Notes on ' + q.paper), el('div', {class: 'small muted'}, file(q.file))];
    if (q.why === 'second') return [...head, say('There is a second notes file for this paper: ', file(q.found), '.'),
      buttons(answer('join', 'Add its text to the notes', q.found), answer('leave', 'Leave it alone', q.found))];
    if (q.found) return [...head, say('This file is gone, but ', file(q.found), ' holds the same notes.'),
      buttons(answer('join', 'Use it as the notes again', q.found), answer('leave', 'Leave it alone', q.found))];
    return [...head, say('This file is gone from the notes folder. If you did not mean that, put it back (OneDrive keeps deleted files in its recycle bin).'),
      buttons(el('button', {onclick: async () => { await reload(); openQuestions(); }}, 'Look again'), answer('gone', 'I deleted it'))];
  }
  return [el('b', {}, 'Two copies of the library’s database'), el('div', {class: 'small muted'}, file('library_tools/library.json'), ' (in use): ' + q.now), el('div', {class: 'small muted'}, file(q.file), ': ' + q.other),
    say('The library was changed on two computers at once, so there are two versions; no change is lost, but each has some that the other lacks. Make the missing ones again here and delete the second file. Or close the app on both computers, give the right file the name library.json, and delete the other.')];
}
async function answerPdf(q, answer) {
  const j = await act('/api/answer_pdf', {id: q.id, folder: q.folder, name: q.name, answer});
  if (!j) return;
  closeModal();
  watchJob(j.job, answer !== 'keep' ? 'Filing the PDF anew' : 'Keeping the PDF', async (job, card) => {
    await reload(); seenChanges();
    if (job.state === 'done' && job.result) card.querySelector('.jhead span').textContent = '✓ The PDF is with ' + (job.result.key || '“' + job.result.title + '”');
    if ((DATA.questions || []).length && $('modal').hidden) openQuestions();
  });
}
async function answerNote(q, answer, name) {
  if (await act('/api/answer_note', {id: q.id, name, answer})) { await reload(); openQuestions(); }
}
