// ---------- Settings: the version, and going back to a backup ----------
// Only functions here: the page is drawn before this file runs.
function backupSettings() {
  const list = el('div', {class: 'backups'});
  const box = el('details', {class: 'setting colourset'}, el('summary', {}, 'Backups of the library'),
    el('div', {class: 'small muted'}, 'The app keeps a copy of its database (entries, topics, summaries, settings of this library) at most once an hour. ' +
      'Going back to one leaves your PDFs, their names and your notes as they are, and backs up the present state first.'), list);
  box.addEventListener('toggle', async () => {
    if (!box.open) return;
    put(list, el('span', {class: 'small muted'}, 'Reading…'));
    let found;
    try { found = (await api('/api/backups')).backups; } catch (e) { put(list, e.message); return; }
    if (!found.length) { put(list, el('span', {class: 'small muted'}, 'None yet: the first one is made when something changes.')); return; }
    // of those that differ from now in nothing or in the same things, one after the other, the newest is enough
    const words = new Map(found.map(b => [b, b.papers === null ? '' : backupDiffers({...b, left: false})])), said = b => words.get(b);
    found = found.filter((b, i) => {
      const above = found.slice(0, i).reverse().find(o => !o.folded);
      if (!above || above.same || b.same || !said(b) || said(b) !== said(above) || (b.fields || []).length) return true;
      b.folded = true; above.alike = (above.alike || 0) + 1; return false;
    });
    const time = (b, timeStyle) => new Date(b.date).toLocaleString(undefined, {dateStyle: 'medium', timeStyle});
    put(list, found.map(b => {
      const when = time(b, found.some(o => o !== b && time(o, 'short') === time(b, 'short')) ? 'medium' : 'short');   // with seconds, if they tell two apart
      return el('div', {class: 'backup'}, el('span', {}, when),
        el('span', {class: 'small muted'}, b.papers === null ? 'cannot be read' : plural(b.papers, 'paper') + backupDiffers(b)),
        b.papers === null || b.same ? null : el('button', {class: 'link small', onclick: () => restoreBackup(b, when)}, 'Go back to this'));
    }));
  });
  return box;
}
// Tells backups of the same hour apart.
function backupDiffers(b) {
  if (b.same) return ' \u00b7 as it is now';
  const which = k => { const n = (b.names || {})[k] || []; return n.length ? ' (' + n.join(', ') + (b[k] > n.length ? '\u2026' : '') + ')' : ''; };
  const out = dots(b.gone ? b.gone + ' not here now' + which('gone') : '', b.newer ? 'without ' + b.newer + ' of now' + which('newer') : '',
    b.changed ? b.changed + ' with other ' + ((b.fields || []).join(', ') || 'details') + which('changed') : '');
  return ' · ' + (out || 'the same papers and details as now' + (b.alike ? ' (and ' + plural(b.alike, 'earlier backup') + ' like it)' : '')) + (b.left ? ' · before you went back' : '');
}
async function restoreBackup(b, when) {
  if (!confirm('Go back to the library as it was on ' + when + ' (' + plural(b.papers, 'paper') + ')?\n\n' +
    'Topics, projects of papers without a PDF, stars, reading status, summaries, corrections and papers identified since then are undone, and so are changes to this library\u2019s settings (name, colours, LaTeX macros, citations). Papers added since then stay if they have a PDF; those without a PDF leave the list.\n\nPDFs, their names and the text of your notes are not touched, and the present state is kept as a backup.')) return;
  if (!(await saveAllText('Go back'))) return;
  closeModal(); toast('Going back to ' + when + '\u2026', 60000);
  if (!(await act('/api/restore_backup', {name: b.name}))) { toast('Nothing was changed'); return; }
  toast('Back to ' + when); await reload();   // the entries of then, at once
  // PDFs added since then are found again; then the page starts afresh (name, colours, macros)
  await startJob({type: 'rescan', keep_names: true}, 'Going back, and looking for newer PDFs', () => location.reload());
}
