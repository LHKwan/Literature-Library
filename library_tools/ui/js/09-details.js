// ---------- details panel ----------
const NO_TEXT = {none: 'This PDF has no text (a scan?)', signs: 'The text of this PDF is signs instead of letters', letters: 'A letter is missing all through the text of this PDF'};
const textBadge = f => f.text ? el('span', {class: 'badge warn', title: NO_TEXT[f.text] + (f.text === 'letters' ? ', so a search or a quote can go wrong.' : ', so it cannot be searched, quoted, summarised or compared with its entry.')},
  f.text === 'letters' ? 'text has gaps' : 'no readable text') : null;
const passwordBadge = () => el('span', {class: 'badge', title: 'The reader asks for its password. A search inside PDFs, the preview and the AI cannot read this file.'}, 'password');
function editableChips(p, field, kind, inList) {
  const fixed = field === 'projects' ? p.folder_projects : [];
  if (!APP) {
    const wrap = el('div', {class: 'row'});
    for (const v of fixed) wrap.append(chip(v, 'project', null, null, 'From the folder papers/' + v));
    for (const v of p[field]) if (!fixed.includes(v)) wrap.append(chip(v, kind));
    if (!wrap.children.length) wrap.append(el('span', {class: 'muted small'}, 'none'));
    return wrap;
  }
  const keep = p[field].filter(v => fixed.includes(v));  // stored but shown as folder chips
  const offer = el('div', {class: 'hint'});
  const picker = tagPicker({kind, value: p[field].filter(v => !fixed.includes(v)), fixed,
    onChange: async list => {
      const saved = await updateQuiet(p, {[field]: [...keep, ...list]});
      if (saved && field === 'projects') offerMove(p, offer);
      return saved;
    }});
  if (field === 'projects') offerMove(p, offer);
  return field === 'projects' ? el('div', {}, picker.node, offer) : picker.node;
}
// Below the projects: what a project folder does or, for a paper whose PDF is in none, the offer to file it there.
function offerMove(p, where) {
  put(where, 'PDFs in papers/<project>/ belong to that project automatically.');
  const project = p.projects.at(-1), f = p.files.find(x => !isAttachment(x));   // the project added last
  if (!project || !f || reader || p.files.some(x => x.folder)) return;   // never while it is open in the reader
  put(where, 'The PDF is still in papers/. ', el('button', {class: 'link', onclick: async () => {
    for (const x of p.files) if (!(await act('/api/move_file', {id: p.id, sha1: x.sha1, folder: x.folder, project}))) break;
    await reload(); toast('Moved into papers/' + project + '/');
  }}, 'Move it into papers/' + project + '/'));
}
// A paper's summary, with its editor (the notes have their own: 10-notes.js).
function summaryBox(p) {
  const box = el('div', {class: 'field'});
  const value = p.summary_auto ? '' : (p.summary || '');
  const rendered = el('div', {class: 'rendered'});
  const show = text => {
    rendered.innerHTML = text ? renderNotes(text) : '<span class="muted small">No summary yet.</span>';
    typeset(rendered);
  };
  show(p.summary);
  const by = p.summary_auto ? '' : p.summary_by ? ' · by ' + p.summary_by : '';
  const head = el('div', {class: 'row', style: 'justify-content:space-between'}, el('span', {class: 'lbl'},
    'Summary' + (p.summary_auto && p.summary ? ' (currently the start of the abstract)' : ''), by ? el('span', {class: 'lbl-note'}, by) : null));
  box.append(head, rendered);
  if (!APP) return box;
  const editBtn = el('button', {class: 'link small'}, value ? 'Edit summary' : 'Write a summary');
  const who = summaryAI();
  // with no AI chosen (Settings) nothing here offers one
  const claudeBtn = !who && aiChosen() === 'none' ? null : el('button', {class: 'link small', title: who === 'Gemini'
      ? 'Gemini reads the paper and writes two or three sentences on what it does and finds (free, with your Gemini key)'
      : who ? 'Claude reads the paper and writes two or three sentences on what it does and finds (uses your Anthropic API key)'
      : 'Copies a prompt with the paper for a claude.ai chat; paste Claude’s reply back here',
    onclick: () => claudeSummary(p, false)}, who ? 'Summarize with ' + who : 'Summarize with claude.ai');
  head.append(el('span', {class: 'row', style: 'gap:12px'}, claudeBtn, editBtn));
  const waiting = DATA.papers.filter(q => q.state === 'ok' && q.summary_auto).length;
  if (claudeBtn && p.summary_auto && waiting > 1) box.append(el('div', {class: 'hint'},
    el('button', {class: 'link small', onclick: () => claudeSummary(p, true)},
      'Summarize all ' + waiting + ' papers with a summary “from abstract”' + (who ? '' : ' in one claude.ai chat'))));
  editBtn.addEventListener('click', () => {
    const ta = el('textarea', {rows: 3,
      placeholder: 'Two or three sentences: what the paper does and its key finding. Leave empty to use the start of the abstract.',
      'data-keep': 'summary:' + p.id});
    const draft = summaryDrafts.get(p.id);
    ta.value = draft === undefined ? value : draft;
    const save = el('button', {class: 'primary'}, 'Save');
    const cancel = el('button', {}, 'Cancel');
    let timer = null;
    if (!summaryFrom.has(p.id) || draft === undefined) summaryFrom.set(p.id, value);
    const other = summaryFrom.get(p.id) === value ? null : el('div', {class: 'small warn'}, 'This summary was changed outside this page meanwhile. It is now: “' + (value || 'none') + '”. Save puts yours in its place; Cancel keeps the new one.');
    summaryOpen.add(p.id);
    ta.addEventListener('input', () => {
      if (ta.value !== value) summaryDrafts.set(p.id, ta.value); else summaryDrafts.delete(p.id);   // kept when the page is redrawn
      clearTimeout(timer); timer = setTimeout(() => show(ta.value || p.summary), 250);
    });
    ta.addEventListener('keydown', e => {
      if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) { e.preventDefault(); save.click(); }
      // Esc never saves and never loses text: what was typed is back when the editor is opened again
      if (e.key === 'Escape') {
        e.stopPropagation();
        const typed = ta.value;
        cancel.click();
        if (typed !== value) { summaryDrafts.set(p.id, typed); toast('Not saved. “' + editBtn.textContent + '” brings your text back.'); }
      }
    });
    save.addEventListener('click', async () => {
      summaryOpen.delete(p.id);
      const typed = ta.value;
      if (!(await update(p, {summary: typed}, 'Saved'))) summaryOpen.add(p.id);
      else if (summaryDrafts.get(p.id) === typed) summaryDrafts.delete(p.id);
    });
    cancel.addEventListener('click', () => { clearTimeout(timer); summaryDrafts.delete(p.id); summaryOpen.delete(p.id); editor.remove(); editBtn.hidden = false; show(p.summary); });
    const editor = el('div', {}, other, ta, el('div', {class: 'row', style: 'margin:6px 0'}, save, cancel,
      el('span', {class: 'hint'}, (draft === undefined ? '' : 'Your text from before, not saved yet. ') + 'Ctrl+Enter saves. Esc closes without saving, and keeps your text for next time. Preview below.')));
    editBtn.hidden = true;
    box.insertBefore(editor, rendered);
    ta.focus();
    if (draft !== undefined) show(draft || p.summary);
  });
  if (summaryOpen.has(p.id)) editBtn.click();   // it was open before the page was drawn again
  return box;
}
const summaryOpen = new Set();     // papers whose summary is being written
const summaryFrom = new Map();    // paper id -> the summary that the open editor began with
const summaryDrafts = new Map();  // paper id -> summary typed but left with Esc (while the page is open)
function buildDetails(p) {
  const td = el('td', {colspan: 8}, detailsGrid(p, true));
  td.addEventListener('click', e => e.stopPropagation());
  return el('tr', {class: 'details'}, td);
}
function detailsGrid(p, withNotes) {
  const left = el('div', {});
  if (withNotes) left.append(notesBox(p, true).node);
  left.append(summaryBox(p));
  if (p.abstract) {
    const ab = el('details', {class: 'field'}, el('summary', {class: 'small', style: 'cursor:pointer;color:var(--accent)'}, 'Abstract'),
      el('p', {class: 'small', style: 'margin:6px 0 0'}, p.abstract));
    left.append(ab);
  }
  const mentions = mentionedIn(p);
  if (mentions) left.append(mentions);
  left.append(...citationLines(p));
  const right = el('div', {});
  const seg = el('div', {class: 'seg'});
  for (const s of ['', ...CFG.statuses]) {
    const b = el('button', {class: p.reading_status === s ? 'on' : '', disabled: !APP && p.reading_status !== s}, s ? STATUS_LABEL[s] : '—');
    if (APP) b.addEventListener('click', async () => {
      if (await update(p, {reading_status: s})) for (const x of seg.children) x.classList.toggle('on', x === b);  // the reader's Details stay
    });
    seg.append(b);
  }
  right.append(el('div', {class: 'field'}, el('div', {class: 'lbl'}, 'Reading status'), seg));
  right.append(el('div', {class: 'field'}, el('div', {class: 'lbl'}, 'Projects'), editableChips(p, 'projects', 'project', withNotes)));
  right.append(el('div', {class: 'field'}, el('div', {class: 'lbl'}, 'Topics'), editableChips(p, 'tags', 'topic', withNotes)));
  const files = el('div', {class: 'field'}, el('div', {class: 'lbl'}, p.files.length > 1 ? 'Files' : 'PDF'));
  if (!p.files.length) files.append(el('div', {class: 'small muted'}, 'No PDF stored. ', onlineHref(p) ? el('a', {href: onlineHref(p), target: '_blank', rel: 'noopener'}, 'Open online') : null,
    APP ? el('button', {class: 'link danger small', style: 'margin-left:8px', onclick: () => forget(p), title: 'Take this entry out of the library and of library.bib'}, 'Delete entry…') : null));
  for (const f of p.files) {
    files.append(el('div', {class: 'file'},
      el('a', {href: pdfHref(f), target: '_blank', rel: 'noopener'}, 'Open'),
      el('code', {class: 'nomath'}, 'papers/' + inPapers(f)),
      isAttachment(f) ? el('span', {class: 'badge', title: 'Kept with this paper; not the paper itself'}, KIND_BADGE[f.role]) : null,
      f.version === 'arxiv' && !isAttachment(f) ? arxivBadge(p, f) : null,
      f.same_as ? el('span', {class: 'badge warn', title: 'This paper already has ' + f.same_as + ', which looks the same. Move one to the trash if you do not need both.'}, 'same as ' + f.same_as.split('/').pop()) : null,
      annotated(f) ? el('span', {class: 'badge', title: 'Highlights, notes or drawings in this PDF'}, 'annotated') : null,
      f.damaged ? el('span', {class: 'badge warn', title: 'Download it again and put it in place of this one'}, 'damaged: ' + f.damaged) : null,
      f.password ? passwordBadge() : null, textBadge(f),
      APP && f.edited ? el('button', {class: 'link small', title: 'Restore the PDF exactly as it was before you annotated it',
        onclick: () => undoEdits(p, f)}, 'Remove my annotations')
        : APP && annotated(f) ? el('span', {class: 'hint', title: 'The app can restore only a PDF whose first highlights were made here and that no other program has changed since'}, 'annotated or changed in another program: remove annotations there') : null,
      fileActions(p, f),
      APP ? el('button', {class: 'link danger small', title: 'Move this PDF to the trash (you can undo it in the Removed tab)',
        onclick: () => trashFile(p, f)}, 'Move to trash') : null));
  }
  const vnote = versionNote(p);
  if (vnote) files.append(vnote);
  files.append(...[doubtLine(p)].filter(Boolean), ...noticeLines(p));
  if (APP && !p.files.length) files.append(el('div', {class: 'row', style: 'margin-top:6px'}, downloadPdf(p)));
  if (APP && (p.files.length || p.state === 'ok')) {
    files.append(el('div', {class: 'row', style: 'margin-top:6px'},
      el('button', {class: 'small', title: 'Add supplementary material, a correction, your notes or another PDF to this paper (or drop PDFs here)',
        onclick: () => attachDialog(p)}, 'Attach a PDF…')));
    attachDropZone(files, p);
  }
  right.append(files);
  if (APP) {
    const doi = el('input', {type: 'text', placeholder: 'DOI, e.g. 10.1103/PhysRevX.5.011022', value: p.doi || ''});
    const ax = el('input', {type: 'text', placeholder: 'arXiv ID, e.g. 2004.09812', value: p.arxiv || ''});
    const lookUp = () => reidentify(p, {doi: doi.value.trim(), arxiv: ax.value.trim()});
    for (const box of [doi, ax]) box.addEventListener('keydown', e => { if (e.key === 'Enter') lookUp(); });
    const form = el('div', {}, el('div', {class: 'form-grid', style: 'grid-template-columns:52px 1fr;margin-top:6px'},
        el('span', {class: 'small'}, 'DOI'), doi, el('span', {class: 'small'}, 'arXiv'), ax),
      el('div', {class: 'row', style: 'margin-top:6px'}, el('button', {class: 'primary',
        onclick: lookUp}, 'Look it up')));
    if (p.state === 'unidentified') {
      const words = el('input', {type: 'text', class: 'find', placeholder: 'or its title and author, or an ISBN', value: /\s/.test(p.title) ? p.title : ''});
      const find = () => findFor(p, words.value);
      words.addEventListener('keydown', e => { if (e.key === 'Enter') find(); });
      form.append(el('div', {class: 'row', style: 'margin-top:6px;flex-wrap:nowrap'}, words, el('button', {onclick: find}, 'Find it')));
    }
    if (p.state === 'unidentified' && p.not_paper) right.append(noIdControls(p));
    else if (p.state === 'unidentified') right.append(el('div', {class: 'field'}, el('div', {class: 'lbl'}, 'Identify this paper'), form, noIdControls(p)));
    else right.append(el('details', {class: 'field small'}, el('summary', {style: 'cursor:pointer;color:var(--accent)'}, 'Wrong paper? Correct its DOI or arXiv ID'), form));
  }
  const meta = metaControls(p);
  if (meta) right.append(meta);
  return el('div', {class: 'dgrid'}, left, right);
}

// ---------- a PDF for a paper without one: from arXiv, or a free one (litlib/openaccess.py) ----------
function downloadPdf(p, before) {
  if (!p.arxiv && !p.doi) return [];
  const sel = folderSelect(projectsOf(p)[0] || '');
  const start = (type, label) => () => { if (before) before(); startJob({type, id: p.id, folder: sel.value}, label); };
  return [p.arxiv ? el('button', {onclick: start('get_pdf', 'Downloading the PDF')}, 'Download PDF from arXiv')
    : el('button', {onclick: start('get_free_pdf', 'Looking for a free PDF'),
        title: 'Looks for an open-access copy at the journal, on arXiv and in other archives'}, 'Find a free PDF'),
    el('span', {class: 'small muted'}, ' into '), sel];
}

// ---------- is the PDF the newest version? ----------
// arXiv prints the version in the margin of page 1 ("arXiv:2004.09812v2"); the app reads it
// and asks arXiv for its newest version now and then (see litlib/library/versions.py).
function arxivBadge(p, f) {
  const v = f.arxiv_v, latest = (p.versions || {}).latest || 0;
  if (!v) return el('span', {class: 'badge'}, 'arXiv version');
  return latest > v ? el('span', {class: 'badge warn', title: 'arXiv now has v' + latest}, 'arXiv v' + v + ' (older)')
                    : el('span', {class: 'badge', title: latest ? 'The newest version on arXiv' : ''}, 'arXiv v' + v);
}
function versionNote(p) {
  const v = p.versions || {};
  if (v.newer) {
    const f = p.files.find(x => x.version === 'arxiv' && x.arxiv_v === v.have) || p.files[0];
    // the old version can go in the same step, unless it holds annotations
    const swap = APP && f && f.version === 'arxiv' && !annotated(f) ? el('input', {type: 'checkbox'}) : null;
    return el('div', {class: 'vnote small'}, 'arXiv has a newer version of this paper (v' + v.latest + '; your PDF is v' + v.have + '). ',
      APP ? el('button', {class: 'small', title: 'Saved next to your PDF, which stays (with any annotations) until you move it to the trash',
        onclick: () => startJob({type: 'get_pdf', id: p.id, folder: f ? f.folder : '',
          replaces: swap && swap.checked ? f.sha1 : ''}, 'Downloading arXiv v' + v.latest)}, 'Get v' + v.latest) : null,
      swap ? el('label', {style: 'margin-left:6px', title: 'You can restore it in the Removed tab'}, swap, ' and move v' + v.have + ' to the trash') : null,
      ' ', el('a', {href: 'https://arxiv.org/abs/' + p.arxiv, target: '_blank', rel: 'noopener'}, 'What changed (arXiv)'));
  }
  if (v.arxiv_only) {
    return el('div', {class: 'vnote small'}, 'Published' + (p.venue ? ' in ' + p.venue : '') + '; your PDF is the arXiv version. ',
      p.doi ? el('a', {href: doiHref(p.doi), target: '_blank', rel: 'noopener'}, 'Open the published version') : null);
  }
  return null;
}
