// ---------- images in the notes (files in notes/images) ----------
const isImage = f => /^image\//.test(f.type);
// The images of a paste. Text wins when both are there (Word and Excel add a picture of what was copied).
function pastedImages(data) {
  if (!data || data.getData('text/plain').trim()) return [];
  return Array.from(data.files).filter(isImage);
}
function chooseImages(done) {
  const input = el('input', {type: 'file', accept: 'image/png,image/jpeg,image/gif,image/webp', multiple: true});
  input.addEventListener('change', () => { if (input.files.length) done(Array.from(input.files)); });
  input.click();
}
// Dropping image files on the notes; other files (PDFs) are left to what lies behind.
function dropImages(node, done) {
  const over = on => node.classList.toggle('dropping', on);
  node.addEventListener('dragover', e => {
    const items = Array.from((e.dataTransfer || {}).items || []);
    if (!items.some(i => i.kind === 'file' && isImage(i))) return;
    e.preventDefault(); e.stopPropagation(); over(true);
  });
  node.addEventListener('dragleave', e => { if (!node.contains(e.relatedTarget)) over(false); });
  node.addEventListener('drop', e => {
    over(false);
    const images = Array.from((e.dataTransfer || {}).files || []).filter(isImage);
    if (!images.length) return;
    e.preventDefault(); e.stopPropagation(); done(images);
  });
}
// Send images to the app; returns the Markdown that shows them.
async function saveNoteImages(p, files) {
  const links = [];
  for (const f of files) {
    try {
      const r = await fetch('/api/note_image?id=' + encodeURIComponent(p.id), {method: 'POST', headers: {'X-Token': CFG.token}, body: f});
      const j = await r.json();
      if (!r.ok) throw new Error(j.error);
      links.push('![](' + j.path + ')');
    } catch (e) { toast('The image was not added: ' + (e instanceof TypeError ? 'the library app does not answer' : e.message)); }
  }
  return links;
}
