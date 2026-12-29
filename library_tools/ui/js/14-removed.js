// ---------- removed & duplicates ----------
function renderRemoved() {
  const gone = DATA.papers.filter(p => p.state === 'missing');
  const main = $('main');
  const parts = [el('p', {class: 'intro'}, 'When a PDF disappears from the papers folder, its entry waits here with its notes, tags and summary. Nothing is lost until you choose.')];
  parts.push(el('div', {class: 'section-title'}, 'Papers whose PDF is gone (' + gone.length + ')'));
  if (!gone.length) parts.push(el('p', {class: 'muted small'}, 'None.'));
  for (const p of gone) {
    const inTrash = DATA.trash.filter(t => t.record === p.id);
    parts.push(el('div', {class: 'card'},
      el('h3', {}, p.title),
      el('div', {class: 'small muted'}, dots(p.authors, p.year, p.venue),
        p.removed_on ? '  ·  PDF gone since ' + p.removed_on : '', inTrash.length ? '  ·  PDF is in the trash' : ''),
      p.notes ? el('div', {class: 'small', style: 'margin-top:4px'}, 'Has notes.') : null,
      APP ? el('div', {class: 'row', style: 'margin-top:9px'},
        inTrash.length ? el('button', {onclick: () => restore(inTrash[0].file), title: 'Put the PDF back where it was'}, 'Restore PDF') : null,
        el('button', {onclick: async () => { if (await act('/api/keep_link', {id: p.id}, 'Kept without a PDF')) reload(); },
          title: 'Keep the entry, notes and BibTeX; the title will open the online version'}, 'Keep entry without PDF'),
        el('button', {class: 'danger', onclick: () => forget(p), title: 'Delete the entry (and its PDF in the trash) for good'}, 'Delete entry')) :
        el('div', {class: 'hint'}, 'Open the app to restore, keep or delete it.')));
  }
  const loose = DATA.trash.filter(t => !gone.some(p => p.id === t.record));
  parts.push(el('div', {class: 'section-title row'}, 'Other PDFs in the trash (' + loose.length + ')', el('span', {class: 'spacer'}),
    APP && loose.length ? el('button', {class: 'danger small', onclick: () => emptyTrash(loose),
      title: 'Delete the ' + plural(loose.length, 'PDF') + ' of this list for good'}, 'Empty trash') : null));
  parts.push(el('p', {class: 'muted small', style: 'margin-top:-4px'}, 'Extra copies you removed, and earlier versions of PDFs you edited in the reader.'));
  if (!loose.length) parts.push(el('p', {class: 'muted small'}, 'None.'));
  for (const t of loose) {
    parts.push(el('div', {class: 'card'},
      el('div', {}, el('code', {class: 'nomath'}, 'papers/' + inPapers(t))),
      el('div', {class: 'small muted'}, t.note ? t.note + ' of ' : 'from ', (byId(t.record) || t).key || t.title, ' · ', t.note ? 'saved on ' : 'moved to the trash on ', t.date),
      APP ? el('div', {class: 'row', style: 'margin-top:9px'},
        el('button', {onclick: () => restore(t.file)}, 'Restore'),
        el('button', {class: 'danger', onclick: () => purge(t)}, 'Delete for good')) : null));
  }
  put(main, ...parts);
  typeset(main);
}
async function restore(file) {
  const t = DATA.trash.find(x => x.file === file), j = await act('/api/restore', {file});
  if (!j) return;
  toast(t && j.name !== t.name ? 'Restored as ' + j.name + ': another PDF has its old name' : 'Restored');
  reload();
}
async function purge(t) {
  if (!confirm('Delete "' + t.name + '" for good? This cannot be undone.')) return;
  if (await act('/api/purge', {file: t.file}, 'Deleted')) reload();
}
async function emptyTrash(list) {
  const own = list.filter(t => t.note).length;
  if (!confirm('Delete ' + (list.length > 1 ? 'these ' + list.length + ' PDFs' : 'this PDF') + ' for good? This cannot be undone.' +
    (own ? '\n\n' + own + ' of them ' + (own === 1 ? 'is an earlier version' : 'are earlier versions') + ' of a PDF you annotated: without it, “Remove my annotations” no longer works there.' : ''))) return;
  if (await act('/api/purge', {files: list.map(t => t.file)}, 'Trash emptied')) reload();
}
async function forget(p) {
  if (!confirm('Delete the entry "' + p.title + '" for good?\n\n' + (DATA.trash.some(t => t.record === p.id) ? 'Its PDF in the trash is deleted too: restore it first if you want to keep it.\n\n' : '') +
    'Its topics and summary are deleted' + (p.notes ? '; the file with its notes moves to library_tools/trash' : '') + '. This cannot be undone.')) return;
  if (reader && !(await closeReader())) return;
  if (await act('/api/forget', {id: p.id}, 'Deleted')) { S.sel.delete(p.id); reload(); }
}
const annotated = f => f.edited || f.marks > 0;
function fileFacts(f) {
  const mb = f.size / 1e6;
  return dots(f.size ? (mb >= 0.1 ? mb.toFixed(1) + ' MB' : Math.max(1, Math.round(f.size / 1e3)) + ' kB') : '',
    f.mtime ? new Date(f.mtime * 1000).toLocaleDateString(undefined, {year: 'numeric', month: 'short', day: 'numeric'}) : '');
}
function renderDups() {
  const dups = livePapers().filter(p => p.duplicate);
  const parts = [el('p', {class: 'intro'}, 'These papers have more than one PDF in the papers folder (identical copies, or e.g. the arXiv and journal versions). Keep them, or move the copy you do not need to the trash. The first one opens when you click the paper: the copy with annotations, else the journal version, else the newest arXiv version. Supplementary material is not a duplicate: mark it as such and it stays with the paper. To file one paper under two projects, a project tag is usually better than a second copy.')];
  if (!dups.length) parts.push(el('div', {class: 'empty'}, 'No duplicates.'));
  for (const p of dups) {
    const shas = p.files.map(f => f.sha1);
    parts.push(el('div', {class: 'card'},
      el('h3', {}, p.title), el('div', {class: 'small muted'}, dots(p.authors, p.year, p.venue)),
      el('div', {style: 'margin-top:8px'}, p.files.filter(f => !isAttachment(f)).map((f, i) => el('div', {class: 'file', style: 'margin:3px 0'},
        el('a', {href: pdfHref(f), target: '_blank', rel: 'noopener'}, 'Open'),
        el('code', {class: 'nomath'}, 'papers/' + inPapers(f)),
        i === 0 ? el('span', {class: 'badge', title: 'This copy opens when you click the paper'}, 'opens first') : null,
        annotated(f) ? el('span', {class: 'badge warn', title: 'Highlights, comments, text boxes or drawings in this PDF'}, 'has annotations' + (f.marks ? ' (' + f.marks + ')' : '')) : null,
        shas.filter(s => s === f.sha1).length > 1 ? el('span', {class: 'badge', title: 'Exactly the same file as another copy here'}, 'identical copy') : null,
        f.damaged ? el('span', {class: 'badge warn', title: 'Download it again and put it in place of this one'}, 'damaged: ' + f.damaged) :
        f.password ? passwordBadge() :
        f.version === 'arxiv' ? arxivBadge(p, f) : f.version === 'published' ? el('span', {class: 'badge'}, 'journal version') : null,
        el('span', {class: 'small muted', title: 'Size, and when the file was last changed'}, fileFacts(f)),
        fileActions(p, f),
        APP ? el('button', {class: 'link danger small', onclick: () => trashFile(p, f)}, 'Move to trash') : null))),
      APP ? el('div', {class: 'row', style: 'margin-top:9px'}, el('button', {onclick: async () => {
        if (await act('/api/keep_both', {id: p.id}, 'Kept all copies')) reload(); }}, 'Keep all copies')) : null));
  }
  put($('main'), ...parts);
  typeset($('main'));
}
