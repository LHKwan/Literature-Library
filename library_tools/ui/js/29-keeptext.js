// ---------- typed text is never lost: redraws, hidden details, Quit, closing the tab ----------
// Draw part of the page again and put the cursor back into the text box it was in.
function keepCursor(draw) {
  const was = document.activeElement, id = was && was.dataset && was.dataset.keep;
  if (!id) return draw();
  const inReader = !!was.closest('#reader'), at = [was.selectionStart, was.selectionEnd], top = was.scrollTop;
  draw();
  if (was.isConnected && document.activeElement === was) return;
  const now = Array.from(document.querySelectorAll('textarea[data-keep]'))
    .find(t => t.dataset.keep === id && !!t.closest('#reader') === inReader);
  if (!now) return;
  now.focus({preventScroll: true}); now.setSelectionRange(...at); now.scrollTop = top;
}
// The notes open in the list are drawn again with it: their text goes along (see notesBox), and
// notes that are no longer shown (details hidden, filtered out) are saved.
function keepNotes(draw) {
  const open = Array.from(noteBoxes).filter(nb => nb.compact && nb.node.isConnected && nb.editing());
  for (const nb of open) noteDrafts.set(nb.id, nb.draft());
  keepCursor(draw);
  for (const nb of open) {
    if (nb.node.isConnected) noteDrafts.delete(nb.id);                        // the same box is back
    else if ((noteDrafts.get(nb.id) || {}).from === nb) leaveNotes(nb);       // no other box took the text
  }
}
// Save notes whose box goes away. Text that cannot be saved waits in noteDrafts: the box saves it
// when the app is free again, and opening the paper's notes brings it back.
async function leaveNotes(nb) {
  if (nb.isDirty()) noteDrafts.set(nb.id, nb.draft()); else noteDrafts.delete(nb.id);
  const saved = await nb.flush();
  if (saved) { if ((noteDrafts.get(nb.id) || {}).from === nb) noteDrafts.delete(nb.id); }
  else if (nb.inConflict()) toast('Not saved yet: “' + nb.title + '” has notes changed in another program. Open them to choose which to keep.', 9000);
  return saved;
}
// Every box with text not saved yet, shown or not.
function unsavedNotes() {
  const all = new Set(Array.from(noteBoxes).filter(nb => nb.node.isConnected));
  for (const d of noteDrafts.values()) all.add(d.from);
  return Array.from(all).filter(nb => nb.isDirty());
}
// Before the app stops or the page starts afresh: save all notes; false if the person wants to stay.
async function saveAllText(what) {
  await Promise.all(unsavedNotes().map(nb => nb.flush()));
  const left = unsavedNotes().map(nb => 'notes on “' + nb.title + '”');
  for (const id of summaryDrafts.keys()) {
    const p = DATA.papers.find(q => q.id === id);
    if (p) left.push('summary of “' + p.title + '”');
  }
  if (!left.length) return true;
  return confirm('Not saved yet:\n- ' + left.join('\n- ') + '\n\n' + what + ' anyway? This text is then lost.') && 'asked';
}
