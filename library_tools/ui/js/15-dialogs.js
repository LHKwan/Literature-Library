// ---------- dialogs ----------
function openModal(title, body, foot, wide) {
  const box = $('mbox'); box.className = 'box' + (wide ? ' wide' : '');
  put(box, el('div', {class: 'mhead'}, el('span', {}, title), el('button', {class: 'close', title: 'Close (Esc)', onclick: closeModal}, '×')),
    el('div', {class: 'mbody'}, body), foot ? el('div', {class: 'mfoot'}, foot) : null);
  $('modal').hidden = false;
}
function closeModal() { $('modal').hidden = true; put($('mbox')); }
$('modal').addEventListener('mousedown', e => { if (e.target === $('modal')) closeModal(); });
async function showBib(text, label) {
  const status = el('span', {class: 'small muted'});
  const pre = el('pre', {class: 'bib'}, text);
  openModal('BibTeX · ' + label, pre, [status, el('button', {class: 'primary', onclick: async () => {
    status.textContent = (await copyText(text)) ? 'Copied ✓' : 'Select the text and press Ctrl+C'; }}, 'Copy')]);
  $('mbox').querySelector('.mbody').style.padding = '0';
  status.textContent = (await copyText(text)) ? 'Copied to the clipboard ✓' : 'Select the text and press Ctrl+C';
}
function statusSelect(value) {
  const s = el('select', {}, el('option', {value: ''}, '—'), CFG.statuses.map(v => el('option', {value: v}, STATUS_LABEL[v])));
  s.value = value || ''; return s;
}
// A title alone finds the closest match, which can be another paper: ask before adding it.
function confirmFound(found, typed) {
  openModal('Is this the paper?', el('div', {},
    el('p', {class: 'intro'}, 'You typed "' + typed.text + '". The closest match is:'),
    el('div', {class: 'found'}, el('b', {}, found.title),
      el('div', {class: 'small muted'}, [found.authors, found.year, found.venue].filter(Boolean).join(' · ')))),
  [el('button', {onclick: () => openAdd(typed)}, 'No, back'),
    el('button', {class: 'primary', onclick: async () => {
      closeModal();
      const {folderChoice, ...body} = typed;
      await startJob({...body, text: found.text}, 'Adding the paper', async job => {
        await reload();
        if (job.state !== 'done' && $('modal').hidden) openAdd(typed);
      });
    }}, 'Yes, add it')]);
  typeset($('mbox'));
}
// Look a paper up by another DOI or arXiv number. Nothing changes unless it is found; if it is
// another paper of the library, the person decides.
async function reidentify(p, fields, merge) {
  const j = await act('/api/update', {id: p.id, fields, merge});
  if (j) watchJob(j.job, 'Looking the paper up', async (job, card) => {
    if (job.state !== 'done') return;   // the boxes keep what was typed
    const twin = job.result && job.result.twin;
    const other = job.result && job.result.other;
    if (!twin && !other) { await reload(); return; }
    card.remove();
    if (other) {
      openModal('Is this the right paper?', el('div', {},
        el('p', {class: 'intro'}, 'That number belongs to:'),
        el('div', {class: 'found'}, el('b', {}, other.title),
          el('div', {class: 'small muted'}, [other.authors, other.year, other.venue].filter(Boolean).join(' · '))),
        el('p', {}, p.files.length ? 'Its title is not on the first pages of the PDF here, so the number may have a typing mistake.' :
          'The entry here is “' + p.title + '”.')),
      [el('button', {onclick: closeModal}, 'Change nothing'),
        el('button', {class: 'primary', onclick: () => { closeModal(); reidentify(p, fields, true); }}, 'It is this paper')]);
      typeset($('mbox'));
      return;
    }
    openModal('This paper is in the library already', el('div', {},
      el('p', {class: 'intro'}, 'That number belongs to:'),
      el('div', {class: 'found'}, el('b', {}, twin.title),
        el('div', {class: 'small muted'}, [twin.key, twin.authors, twin.year, twin.venue].filter(Boolean).join(' · '))),
      el('p', {}, 'Merge the two only if they are the same paper: the PDFs, notes and topics of “' + p.title + '” then move to ' + twin.key + ', and ' +
        (p.key ? 'its own key ' + p.key + ' leaves library.bib.' : 'its own entry goes.'))),
    [el('button', {onclick: closeModal}, 'Leave both as they are'),
      el('button', {class: 'primary', onclick: () => { closeModal(); reidentify(p, fields, true); }}, 'Merge them')]);
    typeset($('mbox'));
  });
}
function openAdd(before) {
  // before: what was typed last time, when adding did not work (the dialog comes back with it)
  const was = before || {};
  const text = el('input', {type: 'text', placeholder: 'e.g. https://arxiv.org/abs/2004.09812, 2004.09812, 10.1103/PhysRevB.102.014303'});
  text.value = was.text || '';
  const pdf = el('input', {type: 'checkbox', checked: was.pdf !== undefined ? was.pdf : true});
  const folder = folderSelect(was.folderChoice !== undefined ? was.folderChoice : S.project && S.project !== '(none)' ? S.project : '');
  const topics = tagPicker({kind: 'topic', value: was.tags || [], onChange: () => {}, placeholder: 'type or pick topics…'});
  const status = statusSelect(was.status || '');
  const note = el('div', {class: 'hint'});
  const sync = () => { note.textContent = pdf.checked ? 'The PDF is saved in the chosen folder, which also sets the project. Only arXiv papers can be downloaded; for journal-only papers, save the PDF yourself into the folder and press Rescan folder.'
    : 'No PDF: the entry links to the online version, and the folder is used as a project tag. Drop the PDF into papers/ later and it attaches automatically.'; };
  pdf.addEventListener('change', sync); sync();
  const go = el('button', {class: 'primary'}, 'Add');
  const submit = async () => {
    if (!text.value.trim()) { text.focus(); return; }
    const f = folder.value === '__new__' ? '' : folder.value;
    const body = {type: 'add', text: text.value.trim(), pdf: pdf.checked, folder: pdf.checked ? f : '',
      projects: !pdf.checked && f ? [f.split('/')[0]] : [], tags: topics.value, status: status.value};
    const again = {...body, folderChoice: folder.value};
    closeModal();
    const started = await startJob(body, 'Adding ' + body.text.slice(0, 60), async (job, card) => {
      await reload();
      if (job.state !== 'done') { if ($('modal').hidden) openAdd(again); return; }
      if (job.result && job.result.found) { card.remove(); confirmFound(job.result.found, again); return; }
      const p = DATA.papers.find(x => x.key && x.key === job.result);   // new, or in the library already
      if (p && listTab() && !showRow(p.id)) toast('Added ' + p.key + '. The filters hide it.');
    });
    if (!started) openAdd(again);   // refused: keep what was typed
  };
  go.addEventListener('click', submit);
  text.addEventListener('keydown', e => { if (e.key === 'Enter') submit(); });
  openModal('Add a paper', el('div', {},
    el('div', {class: 'form-grid'},
      el('label', {}, 'Link, arXiv ID or DOI'), text,
      el('label', {}, 'Download PDF'), el('label', {class: 'toggle'}, pdf, 'yes, from arXiv'),
      el('label', {}, 'Project folder'), folder,
      el('label', {}, 'Topics'), topics.node,
      el('label', {}, 'Reading status'), status),
    note), [go]);
  text.focus();
}
