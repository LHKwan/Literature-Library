// ---------- annotated bibliography: papers with their summaries and notes, as a file ----------
// Written by litlib/annotated.py; the choices are remembered in this browser.
async function openAnnotated(papers, project) {
  if (!papers.length) { toast('This project has no papers yet'); return; }
  const was = (store.get('annotated') || 'markdown summary notes').split(' ');
  const title = 'Annotated bibliography' + (project ? ': ' + project : ''), ids = papers.map(p => p.id);
  const form = el('select', {'aria-label': 'Format'}, el('option', {value: 'markdown'}, 'Markdown'), el('option', {value: 'latex'}, 'LaTeX'));
  form.value = was[0];
  const parts = Object.entries({summary: 'Summaries', notes: 'Notes', abstract: 'Abstracts'}).map(([name, label]) => {
    const box = el('input', {type: 'checkbox', value: name, checked: was.includes(name)});
    return {box, node: el('label', {class: 'toggle'}, box, ' ' + label)};
  });
  const text = el('pre', {class: 'bib', 'aria-label': 'Preview'}), about = el('div', {class: 'small muted', style: 'padding:8px 16px'});
  const status = el('span', {class: 'small muted'});
  const chosen = () => parts.filter(p => p.box.checked).map(p => p.box.value);
  const ask = whole => api('/api/annotated', {ids, title, form: form.value, parts: chosen(), whole});
  const copy = el('button', {onclick: async () => { status.textContent = (await copyText(text.textContent)) ? 'Copied ✓' : 'Select the text and press Ctrl+C'; }}, 'Copy');
  const save = el('button', {class: 'primary', onclick: async () => {
    save.disabled = true;
    try {
      const j = await ask(true), url = URL.createObjectURL(new Blob([Uint8Array.from(atob(j.data), c => c.charCodeAt(0))]));
      el('a', {href: url, download: j.name}).click();
      setTimeout(() => URL.revokeObjectURL(url), 60000);
      status.textContent = 'Downloaded ' + j.name;
    } catch (e) { status.textContent = e.message; }
    save.disabled = false;
  }}, 'Download');
  let turn = 0;
  const draw = async () => {
    const mine = ++turn;
    store.set('annotated', [form.value, ...chosen()].join(' '));
    status.textContent = ''; copy.disabled = save.disabled = true;
    let j;
    try { j = await ask(false); } catch (e) { if (mine === turn) status.textContent = e.message; return; }
    if (mine !== turn) return;   // another choice was made meanwhile
    text.textContent = j.text; text.scrollTop = 0; copy.disabled = save.disabled = false;
    put(about, [j.bare && chosen().length ? plural(j.bare, 'paper has', 'papers have') + ' none of these yet.' : '',
      j.images ? 'Download gives a ZIP file with ' + plural(j.images, 'image') + ' of the notes.' : ''].filter(Boolean).join(' '),
    j.unread.length ? el('div', {class: 'warn', role: 'alert'}, 'The notes of ' + j.unread.join(', ') + ' cannot be read now, so they are missing here (open in another program, or not downloaded by OneDrive yet?).') : null);
    about.hidden = !about.textContent;
  };
  for (const box of [form, ...parts.map(p => p.box)]) box.addEventListener('change', draw);
  await Promise.all([...noteBoxes].map(nb => nb.flush()));   // what was typed a moment ago belongs in it
  openModal(title + ' · ' + plural(papers.length, 'paper'), el('div', {},
    el('div', {class: 'row', style: 'padding:12px 16px;gap:14px'}, form, parts.map(p => p.node)), about, text), [status, copy, save]);
  $('mbox').querySelector('.mbody').style.padding = '0';
  draw();
}
