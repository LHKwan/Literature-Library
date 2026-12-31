// ---------- dialogs ----------
// A form that you typed in gives ``unsaved``: Esc, × and a click beside it then ask first.
let unsaved = null;
let formSeen = '';   // the version of the library that the open form was filled from (see litlib/library/elsewhere.py)
function openModal(title, body, foot, wide) {
  unsaved = null; formSeen = formSeen || DATA.seen || '';
  const box = $('mbox'); box.className = 'box' + (wide ? ' wide' : '');
  put(box, el('div', {class: 'mhead'}, el('span', {}, title), el('button', {class: 'close', title: 'Close (Esc)', onclick: leaveModal}, '×')),
    el('div', {class: 'mbody'}, body), foot ? el('div', {class: 'mfoot'}, foot) : null);
  box.setAttribute('role', 'dialog'); box.setAttribute('aria-label', title);
  $('modal').hidden = false;
}
function closeModal() { unsaved = null; formSeen = ''; $('modal').hidden = true; put($('mbox')); }
function leaveModal() { if (!unsaved || !unsaved() || confirm('Close without saving what you typed here?')) closeModal(); }
$('modal').addEventListener('mousedown', e => { if (e.target === $('modal')) leaveModal(); });
// Papers that should not be cited unawares, for the moment their BibTeX is copied.
function retractedWarning(papers) {
  const grave = p => (p.notices || []).some(n => GRAVE[n.type]), bad = papers.filter(p => grave(p) || (p.doubts || []).length).sort((a, b) => grave(b) - grave(a));
  if (!bad.length) return '';
  const words = p => grave(p) ? NOTICE[Object.keys(NOTICE).find(t => p.notices.some(n => n.type === t))][0] : 'may be wrong: ' + p.doubts.join('; ');
  return 'Before you cite: ' + bad.slice(0, 5).map(p => p.key + ' (' + words(p) + ')').join(', ') + (bad.length > 5 ? ' and ' + (bad.length - 5) + ' more' : '') + '.';
}
async function showBib(text, label, papers = []) {
  const status = el('span', {class: 'small muted'});
  const pre = el('pre', {class: 'bib'}, text);
  const warning = retractedWarning(papers), later = !warning && papers.some(p => p.unchecked), preprints = papers.filter(p => p.no_venue);
  openModal('BibTeX · ' + label, el('div', {}, warning ? el('p', {class: 'bibwarn', role: 'alert'}, warning) : null,
    later ? el('p', {class: 'small muted', style: 'margin:0;padding:8px 16px'}, 'Not checked for retractions yet.') : null,
    preprints.length ? el('p', {class: 'small muted', style: 'margin:0;padding:8px 16px'}, 'Cited as preprints, but not looked for in conferences yet: ' + preprints.map(p => p.key).slice(0, 8).join(', ') + (preprints.length > 8 ? ' and ' + (preprints.length - 8) + ' more' : '') + '.') : null, pre), [status, el('button', {class: 'primary', onclick: async () => {
    status.textContent = (await copyText(text)) ? 'Copied ✓' : 'Select the text and press Ctrl+C'; }}, 'Copy')]);
  $('mbox').querySelector('.mbody').style.padding = '0';
  status.textContent = (await copyText(text)) ? 'Copied to the clipboard ✓' : 'Select the text and press Ctrl+C';
}
function statusSelect(value) {
  const s = el('select', {}, el('option', {value: ''}, '—'), CFG.statuses.map(v => el('option', {value: v}, STATUS_LABEL[v])));
  s.value = value || ''; return s;
}
// What fits a title, an author's name or an ISBN: pick one, or type the entry yourself.
// then: {pick(hit), byHand(fields), back()}. A hit without a number fills in the form.
function foundDialog({hits, missed}, typed, then) {
  const silent = missed.length ? el('p', {class: 'small warn'}, missed.join('. ') + ', so ' + (hits.length ? 'some papers may be missing here' : 'this says little') +
    '. Try again in a minute.') : null;
  const row = hit => el('button', {class: 'pick', onclick: () => hit.number ? then.pick(hit) : then.byHand(hit.fields)},
    el('b', {}, hit.title), hit.key ? el('span', {class: 'badge', style: 'margin-left:6px'}, 'in your library: ' + hit.key) : null,
    el('div', {class: 'small muted'}, dots(hit.authors, hit.year, hit.venue)));
  openModal(hits.length ? 'Which one is it?' : missed.length ? 'Nothing found yet' : 'Nothing found', el('div', {},
    el('p', {class: 'intro'}, hits.length ? 'Found for “' + typed + '”:' :
      'Nothing fits “' + typed + '”. Try fewer words with an author\'s name, or enter it by hand.'),
    hits.length ? el('div', {class: 'pick-list found-list'}, hits.map(row)) : null, silent),
  [el('button', {class: 'link', style: 'margin-right:auto', onclick: () => then.byHand({title: /^[\d\s-]+[xX]?$/.test(typed) ? '' : typed})},
    hits.length ? 'None of these: enter it by hand…' : 'Enter it by hand…'),
    then.back ? el('button', {onclick: then.back}, 'Back') : null], true);
  typeset($('mbox'));
}
// The same for an entry the app could not identify.
async function findFor(p, text) {
  if (!text.trim()) { toast('Type a title, an author\'s name or an ISBN first.'); return; }
  await startJob({type: 'find', text: text.trim()}, 'Looking for ' + cut(text.trim(), 60), (job, card) => {
    if (job.state !== 'done') return;
    askWhenFree(card, 'Show what was found…', () => foundDialog(job.result, text.trim(), {
      pick: hit => { closeModal(); reidentify(p, {doi: hit.doi, arxiv: hit.arxiv}); },
      byHand: fields => editMetaDialog(p, fields)}));
  });
}
// Look a paper up by another DOI or arXiv number. Nothing changes unless it is found; if it is
// another paper of the library, the person decides.
async function reidentify(p, fields, merge, corrected) {
  const j = await act('/api/update', {id: p.id, fields, merge, corrected});
  if (j) watchJob(j.job, 'Looking the paper up', async (job, card) => {
    if (job.state !== 'done') return;   // the boxes keep what was typed
    const twin = job.result && job.result.twin;
    const other = job.result && job.result.other;
    const mine = job.result && job.result.corrected;
    if (!twin && !other && !mine) {
      await reload();
      const q = byId((job.result || {}).id || p.id) || byId(p.id);
      if (q) toast('Found: ' + dots(q.key, plain(q.title), q.venue), 6000);
      return;
    }
    askWhenFree(card, 'Answer a question…', () => {
      if (mine) {
        openModal('You corrected this entry by hand', el('div', {},
          el('p', {class: 'intro'}, 'The paper was found, but some of its details differ from yours:'),
          el('table', {class: 'plain'}, el('thead', {}, el('tr', {}, el('th', {}, ''), el('th', {}, 'Yours'), el('th', {}, 'Found'))),
            el('tbody', {}, mine.map(c => el('tr', {}, el('td', {class: 'muted'}, c.field), el('td', {class: 'nomath'}, c.mine || '\u2013'), el('td', {class: 'nomath'}, c.found || '\u2013')))))),
        [el('button', {onclick: () => { closeModal(); reidentify(p, fields, merge, 'replace'); }}, 'Take those found'),
          el('button', {class: 'primary', onclick: () => { closeModal(); reidentify(p, fields, merge, 'keep'); }}, 'Keep mine')]);
        return;
      }
      if (other) {
        openModal('Is this the right paper?', el('div', {},
          el('p', {class: 'intro'}, 'That number belongs to:'),
          el('div', {class: 'found'}, el('b', {}, other.title),
            el('div', {class: 'small muted'}, dots(other.authors, other.year, other.venue))),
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
          el('div', {class: 'small muted'}, dots(twin.key, twin.authors, twin.year, twin.venue))),
        el('p', {}, 'Merge the two only if they are the same paper: the PDFs, notes and topics of “' + p.title + '” then move to ' + twin.key + ', and ' +
          (p.key ? 'its own key ' + p.key + ' leaves library.bib.' : 'its own entry goes.'))),
      [el('button', {onclick: closeModal}, 'Leave both as they are'),
        el('button', {class: 'primary', onclick: () => { closeModal(); reidentify(p, fields, true); }}, 'Merge them')]);
      typeset($('mbox'));
    });
  });
}
// "Add to library…" in the small window over a reference of a PDF: by its number, or else by all its words.
window.libraryAddReference = (frame, text) => {
  if (!fromReader(frame)) return;
  const number = /\b(?:arxiv\s*:?\s*|arxiv\.org\/(?:abs|pdf)\/)((?:\d{4}\.\d{4,5}|[a-z-]+(?:\.[A-Z]{2})?\/\d{7}))/i.exec(text)
    || /(?<![\w/.])((?:[a-z]{2,5}-[a-z]{2,4}|[a-z]{4,8})(?:\.[A-Z]{2})?\/\d{7})(?!\d)/.exec(text),   // "[hep-th/0201158]"
    doi = /\b10\.\d{4,9}\/[^\s,;]+/.exec(text);
  const typed = number ? number[1] : doi ? doi[0].replace(/[.)\]]+$/, '') : text;
  const here = DATA.papers.find(p => p.key && (number && p.arxiv === number[1] || doi && (p.doi || '').toLowerCase() === typed.toLowerCase()));
  const own = here || (typed === text && ownReference(text));
  if (own) { toast('In your library already: ' + own.key); return; }
  openAdd({text: typed, reference: text});
};
// The paper of the library that a reference names: its first author, with its title or its volume and first page.
function ownReference(text) {
  const plain = s => fold(s).toLowerCase().replace(/[^a-z0-9]+/g, ' ').trim(), said = ' ' + plain(text) + ' ';
  const has = s => !!plain(s) && said.includes(' ' + plain(s) + ' ');
  return DATA.papers.find(p => {
    const first = p.key && (p.authors_list || [])[0];
    if (!first || !has(first.family)) return false;
    const title = plain(p.title), page = String(p.pages || '').split(/[-\u2013]/)[0];
    return title.length > 20 && has(title) || p.volume && page.length > 1 && has(p.volume) && has(page) && has(String(p.year));
  });
}
function openAdd(before) {
  // before: what was typed last time, when adding did not work (the dialog comes back with it)
  const was = before || {};
  const text = el('input', {type: 'text', placeholder: 'e.g. 2004.09812, 10.1103/PhysRevB.102.014303, a link, or a title and author'});
  text.value = was.text || '';
  const pdf = el('input', {type: 'checkbox', checked: was.pdf !== undefined ? was.pdf : true});
  const folder = folderSelect(was.folderChoice !== undefined ? was.folderChoice : S.project && S.project !== '(none)' ? S.project : '');
  const topics = tagPicker({kind: 'topic', value: was.tags || [], onChange: () => {}, placeholder: 'type or pick topics…'});
  const status = statusSelect(was.status || '');
  const note = el('div', {class: 'hint'});
  const sync = () => { note.textContent = pdf.checked ? 'The PDF is saved in the chosen folder, which also sets the project. It comes from arXiv or, for a paper not there, from an open-access journal; for others, save the PDF yourself into the folder and press Rescan folder.'
    : 'No PDF: the entry links to the online version, and the folder is used as a project tag. Drop the PDF into papers/ later and it attaches automatically.'; };
  pdf.addEventListener('change', sync); sync();
  const go = el('button', {class: 'primary'}, 'Add');
  const submit = async () => {
    if (!text.value.trim()) { text.focus(); return; }
    const f = folder.value === '__new__' ? '' : folder.value;
    const body = {type: 'add', text: text.value.trim(), pdf: pdf.checked, folder: pdf.checked ? f : '',
      projects: !pdf.checked && f ? [f.split('/')[0]] : [], tags: topics.value, status: status.value, reference: was.reference || ''};
    const again = {...body, folderChoice: folder.value};
    closeModal();
    const started = await startJob(body, 'Adding ' + cut(body.text, 60), async (job, card) => {
      await reload();
      if (job.state !== 'done') { if ($('modal').hidden) openAdd(again); return; }
      if (job.result && job.result.found) {
        askWhenFree(card, 'Show what was found…', () => foundDialog(job.result.found, again.text, {
          pick: hit => { closeModal(); startJob({...body, text: hit.number, arxiv: hit.arxiv}, 'Adding the paper', async done => {
            await reload();
            if (done.state !== 'done' && $('modal').hidden) openAdd(again);
          }); },
          byHand: fields => newEntryDialog(fields, again), back: () => openAdd(again)}));
        return;
      }
      const p = DATA.papers.find(x => x.key && x.key === job.result);   // new, or in the library already
      if (p && reader) toast('Added ' + p.key);
      else if (p && listTab() && !showRow(p.id)) toast('Added ' + p.key + '. The filters hide it.');
    });
    if (!started) openAdd(again);   // refused: keep what was typed
  };
  go.addEventListener('click', submit);
  text.addEventListener('keydown', e => { if (e.key === 'Enter') submit(); });
  openModal('Add a paper', el('div', {},
    el('div', {class: 'form-grid'},
      el('label', {}, 'Link, arXiv ID, DOI, ISBN or title'), text,
      el('label', {}, 'Download PDF'), el('label', {class: 'toggle'}, pdf, 'yes, if there is a free one'),
      el('label', {}, 'Project folder'), folder,
      el('label', {}, 'Topics'), topics.node,
      el('label', {}, 'Reading status'), status),
    note), [el('button', {class: 'link', title: 'A thesis, talk, lecture notes, data set… that no service knows', style: 'margin-right:auto',
      onclick: () => newEntryDialog({title: text.value.trim()}, {text: text.value, pdf: pdf.checked, folderChoice: folder.value, tags: topics.value, status: status.value})}, 'Enter it by hand…'), go]);
  unsaved = () => !!text.value.trim() && text.value !== (was.text || '');
  text.focus();
}
