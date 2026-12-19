// ---------- colours of projects, topics and reading statuses ----------
// Each can have a colour of its own (Settings → Colours), kept in library.json; without one it
// keeps the default look. The three kinds also differ in shape: a reading status is a solid
// pill, a project a square-cornered tag, a topic an outlined pill. The word on a coloured tag
// is white or near-black, whichever reads better on that colour.
// Only functions here: the list is drawn before this file runs.
function tagColor(kind, name) { return ((DATA && DATA.colors) || {})[kind + ':' + name] || ''; }
// WCAG relative luminance of "#rrggbb"
function luminance(hex) {
  const c = [1, 3, 5].map(i => parseInt(hex.slice(i, i + 2), 16) / 255)
    .map(v => v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4));
  return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2];
}
function inkOn(hex) {
  const l = luminance(hex);
  return (1.05 / (l + 0.05)) >= ((l + 0.05) / 0.0607) ? '#ffffff' : '#111418';  // contrast with white vs near-black
}
function tagStyle(kind, name) {
  const c = tagColor(kind, name);
  return c ? 'background:' + c + ';border-color:' + c + ';color:' + inkOn(c) : null;
}
function tagPalette() {
  return ['#2b5f8e', '#1f8a8a', '#2e7d4f', '#7a8c1c', '#b26b00', '#b03a2e', '#c2185b', '#7b4fa0', '#5f6b7a', '#d9c36a', '#9fc5e8', '#f4b6c2'];
}
// Settings: every status, project and topic with a row of colours to pick from.
function colourSettings() {
  const projects = new Set(), topics = new Set();
  for (const p of DATA.papers) { projectsOf(p).forEach(x => projects.add(x)); p.tags.forEach(x => topics.add(x)); }
  const sorted = s => [...s].sort((a, b) => a.localeCompare(b, undefined, {sensitivity: 'base'}));
  const list = el('div', {class: 'colours'});
  const row = (kind, name, label) => {
    const preview = el('span', {});
    const draw = () => put(preview, kind === 'status' ? statusPill(name) : chip(label, kind, null, null, null, name));
    const setTo = async color => {
      const j = await act('/api/set_color', {kind, name, color});
      if (!j) return;
      DATA.colors = j.colors; rowCache.clear(); renderAll(); draw(); reset.hidden = !color;
    };
    const custom = el('input', {type: 'color', title: 'Any colour', value: tagColor(kind, name) || '#2b5f8e'});
    custom.addEventListener('change', () => setTo(custom.value));
    const reset = el('button', {class: 'link small', title: 'Back to the default look', onclick: () => setTo('')}, 'Default');
    reset.hidden = !tagColor(kind, name);
    draw();
    return el('div', {class: 'colourrow'}, el('span', {class: 'cname'}, preview),
      el('span', {class: 'swatches'}, tagPalette().map(c => el('button', {class: 'swatch', style: 'background:' + c, title: c,
        'aria-label': 'Colour ' + c, onclick: () => setTo(c)})), custom), reset);
  };
  const group = (title, items) => items.length ? [el('div', {class: 'tp-head'}, title), items] : null;
  put(list,
    group('Reading statuses', CFG.statuses.map(s => row('status', s, STATUS_LABEL[s]))),
    group('Projects', sorted(projects).map(x => row('project', x, x))),
    group('Topics', sorted(topics).map(x => row('topic', x, x))));
  return el('details', {class: 'setting colourset'},
    el('summary', {}, 'Colours of reading statuses, projects and topics'),
    el('div', {class: 'small muted'}, 'Pick a colour for any of them; the word on it is made readable automatically. Untouched ones keep the default look.'),
    list);
}
