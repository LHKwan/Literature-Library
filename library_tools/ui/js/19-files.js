// ---------- files of a paper: its PDF(s) and supplementary material ----------
function isSI(f) { return f.role === 'si'; }
function mainCount(p) { return p.files.filter(f => !isSI(f)).length; }
function fileLabel(f) { return (f.folder ? f.folder + '/' : '') + f.name + (isSI(f) ? '  (supplementary)' : ''); }
// Small actions on one file: mark it as supplementary material or as the paper itself, or
// make it a paper of its own (for a PDF that was filed under the wrong paper).
function fileActions(p, f) {
  if (!APP) return [];
  const mains = p.files.filter(g => !isSI(g)).length;
  const out = [];
  if (isSI(f)) out.push(el('button', {class: 'link small', title: 'This PDF is the paper itself, not supplementary material',
    onclick: () => setFileRole(p, f, 'main')}, 'Mark as main PDF'));
  else if (mains > 1) out.push(el('button', {class: 'link small', title: 'This PDF is supplementary material of the paper (renamed …_SI.pdf)',
    onclick: () => setFileRole(p, f, 'si')}, 'Mark as supplementary'));
  if (p.files.length > 1) out.push(el('button', {class: 'link small', title: 'This PDF is another paper: make it an entry of its own',
    onclick: () => separateFile(p, f)}, 'Separate'));
  return out;
}
async function setFileRole(p, f, role) {
  if (await act('/api/file_role', {id: p.id, sha1: f.sha1, folder: f.folder, role},
    role === 'si' ? 'Marked as supplementary material' : 'Marked as the main PDF')) reload();
}
async function separateFile(p, f) {
  if (!confirm('Make "' + f.name + '" an entry of its own?\n\nIt is then unidentified: give it its DOI or arXiv ID in its Details.')) return;
  if (await act('/api/separate_file', {id: p.id, sha1: f.sha1, folder: f.folder}, 'Now an entry of its own')) reload();
}
