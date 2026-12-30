// ---------- files of a paper: its PDF(s) and its attachments ----------
// Each file is the paper itself or an attachment: supplementary material (found
// automatically), a correction, your notes or anything else (set by hand).
const KIND_LABEL = {main: 'Paper', si: 'Supplementary', correction: 'Correction or notice', notes: 'My notes', other: 'Other'};
const KIND_BADGE = {si: 'supplementary', correction: 'correction', notes: 'my notes', other: 'attachment'};
function isAttachment(f) { return !!f.role && f.role !== 'main'; }
function mainCount(p) { return p.files.filter(f => !isAttachment(f)).length; }
function fileLabel(f) { return inPapers(f) + (isAttachment(f) ? '  (' + KIND_BADGE[f.role] + ')' : ''); }
function kindSelect(value) {
  const s = el('select', {}, Object.entries(KIND_LABEL).map(([k, v]) => el('option', {value: k}, v)));
  s.value = value || 'main'; return s;
}
// Small actions on one file: what it is, move it to another paper, or make it an entry of
// its own (for a PDF that was filed under the wrong paper).
function fileActions(p, f) {
  if (!APP) return [];
  const mains = mainCount(p);
  const out = [];
  // the paper's only own PDF stays the paper (another PDF must be marked as the paper first)
  if (isAttachment(f) || mains > 1) {
    const sel = kindSelect(f.role);
    sel.title = 'What this PDF is';
    sel.classList.add('small');
    sel.addEventListener('change', () => setFileRole(p, f, sel.value));
    out.push(sel);
  }
  // (an identified paper's only PDF stays: it would be left without one)
  if (p.files.length > 1 || p.state === 'unidentified') out.push(el('button', {class: 'link small', title: 'This PDF belongs to another paper (e.g. its supplementary material): move it there',
    onclick: () => moveFileDialog(p, f)}, 'Attach to another paper…'));
  if (p.files.length > 1 && (isAttachment(f) || mains > 1)) out.push(el('button', {class: 'link small', title: 'This PDF is another paper: make it an entry of its own',
    onclick: () => separateFile(p, f)}, 'Separate'));
  return out;
}
// These rename or move the paper's PDFs: an open reader of this paper closes first (asking
// about unsaved highlights) and opens again afterwards.
async function withReaderClosed(p, run) {
  const open = reader && reader.p.id === p.id ? reader.fileIndex : -1;
  const wide = open >= 0 && reader.wide, sha1 = open >= 0 ? reader.p.files[open].sha1 : '';
  if (open >= 0 && !(await closeReader())) return;
  const done = await run();
  await reload();
  const q = byId(p.id);
  if (open >= 0 && q) {
    const i = q.files.findIndex(x => x.sha1 === sha1);
    if (i >= 0) openReader(q, i, {wide}); else if (q.files.length) openReader(q, 0, {wide});
  }
  return done;
}
function setFileRole(p, f, role) {
  return withReaderClosed(p, () => act('/api/file_role', {id: p.id, sha1: f.sha1, folder: f.folder, role},
    role === 'main' ? 'Marked as the paper itself' : 'Marked as ' + KIND_BADGE[role]));
}
function separateFile(p, f) {
  const quoted = annotated(f) && /\]\(#page=/.test(p.notes || '');
  if (!confirm('Make "' + f.name + '" an entry of its own?\n\nIt is then unidentified: give it its DOI or arXiv ID in its Details.' +
    (quoted ? '\n\nThis PDF has highlights. Your notes stay with ' + (p.key || 'this paper') + ': quotes in them that come from this PDF no longer lead to their highlights.' : ''))) return;
  return withReaderClosed(p, () => act('/api/separate_file', {id: p.id, sha1: f.sha1, folder: f.folder}, 'Now an entry of its own'));
}
const showNotice = j => { if (j && j.notice) alert(j.notice); };

// Attach PDFs from this computer: chosen with the button, or dropped on the paper's Files.
function attachDialog(p, dropped, kindOf) {
  const input = el('input', {type: 'file', accept: 'application/pdf,.pdf', multiple: true});
  const kind = kindSelect(kindOf || (mainCount(p) ? 'si' : 'main'));
  const chosen = el('div', {class: 'small muted'});
  let files = dropped ? Array.from(dropped) : [];
  const show = () => { chosen.textContent = files.length ? files.map(f => f.name).join(', ') : 'No file chosen yet.'; };
  input.addEventListener('change', () => { files = Array.from(input.files); show(); });
  show();
  const status = el('span', {class: 'small muted'});
  const go = el('button', {class: 'primary', onclick: async () => {
    const pdfs = files.filter(f => /\.pdf$/i.test(f.name) || f.type === 'application/pdf');
    if (!pdfs.length) { status.textContent = files.length ? 'That is not a PDF.' : 'Choose a PDF first.'; return; }
    go.disabled = true;
    const others = files.filter(f => !pdfs.includes(f)).map(f => f.name);
    const notices = others.length ? ['Not attached, since only PDFs can be: ' + others.join(', ') + '.'] : [];
    let ran = false;
    await withReaderClosed(p, async () => {
      ran = true;
      for (const f of pdfs) {
        status.textContent = 'Attaching ' + f.name + '…';
        try {
          const q = new URLSearchParams({id: p.id, kind: kind.value, name: f.name});
          const r = await fetch('/api/attach_pdf?' + q, {method: 'POST', headers: {'X-Token': CFG.token}, body: f});
          const j = await r.json().catch(() => ({}));
          if (!r.ok) notices.push(f.name + ': ' + (j.error || 'could not attach it'));
          else if (j.notice) notices.push(j.notice);
        } catch (e) { notices.push(f.name + ': the library app is not running.'); }
      }
    });
    if (!ran) { go.disabled = false; status.textContent = ''; return; }  // the reader stayed open
    closeModal();
    if (notices.length) alert(notices.join('\n\n')); else toast(pdfs.length > 1 ? pdfs.length + ' PDFs attached' : 'Attached');
  }}, 'Attach');
  openModal('Attach a PDF to this paper', [
    el('p', {class: 'small muted'}, 'A copy is kept with the paper, in its folder, and named after it (e.g. …_SI.pdf).'),
    el('div', {class: 'row'}, input), chosen,
    el('div', {class: 'row', style: 'margin-top:10px'}, el('span', {}, 'It is'), kind)],
    [status, go]);
}
function attachDropZone(node, p) {
  if (!APP) return;
  node.addEventListener('dragover', e => {
    if (!e.dataTransfer || !Array.from(e.dataTransfer.types || []).includes('Files')) return;
    e.preventDefault(); node.classList.add('dropping');
  });
  node.addEventListener('dragleave', () => node.classList.remove('dropping'));
  node.addEventListener('drop', e => {
    node.classList.remove('dropping');
    if (!e.dataTransfer || !e.dataTransfer.files.length) return;
    e.preventDefault(); attachDialog(p, e.dataTransfer.files);
  });
}

// Move one PDF to another paper: type a few letters of its title, author or key.
function moveFileDialog(p, f) {
  const q = el('input', {type: 'search', placeholder: 'Title, author or key of the paper it belongs to', autocomplete: 'off'});
  const kind = kindSelect(isAttachment(f) ? f.role : 'si');
  const list = el('div', {class: 'pick-list'});
  const others = livePapers().filter(x => x.id !== p.id);
  const draw = () => {
    const words = fold(q.value).split(/\s+/).filter(Boolean);
    const hits = words.length ? others.filter(x => {
      const hay = fold([x.title, x.key, x.authors_full || x.authors, x.year].join(' '));
      return words.every(w => hay.includes(w));
    }).slice(0, 12) : [];
    put(list, hits.length ? hits.map(x => el('button', {class: 'pick', onclick: () => move(x)},
      el('b', {}, x.key || 'unidentified'), ' ', x.title)) :
      el('div', {class: 'small muted'}, words.length ? 'No paper matches.' : 'Type to find the paper.'));
    typeset(list);
  };
  const move = async x => {
    closeModal();
    let j = null;
    await withReaderClosed(p, async () => {
      j = await act('/api/attach_to', {id: p.id, sha1: f.sha1, folder: f.folder, target: x.id, kind: kind.value},
        'Now with ' + (x.key || x.title.slice(0, 40)));
    });
    showNotice(j);
  };
  q.addEventListener('input', draw);
  openModal('Attach "' + f.name + '" to another paper', [
    el('div', {class: 'row'}, el('span', {}, 'It is'), kind),
    el('div', {class: 'row', style: 'margin-top:8px'}, q), list]);
  draw(); q.focus();
}
