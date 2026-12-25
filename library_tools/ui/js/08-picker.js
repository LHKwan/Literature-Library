// ---------- tag picker ----------
// Existing project or topic names with the number of papers using each.
function tagPool(kind, extra) {
  const n = new Map();
  const add = v => { const k = v.toLowerCase(); const e = n.get(k); if (e) e.n++; else n.set(k, {name: v, n: 1}); };
  for (const q of DATA.papers) for (const v of (kind === 'project' ? projectsOf(q) : q.tags)) add(v);
  if (kind === 'project') for (const f of DATA.folders) { const v = f.split('/')[0]; if (!n.has(v.toLowerCase())) n.set(v.toLowerCase(), {name: v, n: 0}); }
  for (const v of extra || []) if (!n.has(v.toLowerCase())) n.set(v.toLowerCase(), {name: v, n: 0});
  return [...n.values()];
}
let tpOpen = null;  // the one suggestion menu that may be open
// In a suggestion menu: the item that an arrow key goes to (round at the ends), and showing which one is chosen.
const nextItem = (key, i, n) => key === 'ArrowDown' ? (i + 1) % n : i <= 0 ? n - 1 : i - 1;
function markItem(menu, chosen) {
  if (!menu) return;
  menu.querySelectorAll('.tp-item').forEach((r, i) => {
    r.classList.toggle('active', i === chosen);
    if (i === chosen) r.scrollIntoView({block: 'nearest'});
  });
}
// A field of chips plus a text box; typing or focusing shows matching names to pick.
function tagPicker({kind, value, fixed, onChange, placeholder, extra, autofocus}) {
  let tags = (value || []).slice();
  const locked = fixed || [];
  const noun = kind === 'project' ? 'project' : 'topic';
  const chips = el('span', {class: 'tp-chips'});  // redrawn alone: the text box never moves
  const box = el('div', {class: 'tp'});
  const inp = el('input', {type: 'text', placeholder: placeholder || 'add ' + noun + '…', autocomplete: 'off', spellcheck: 'false',
    'aria-label': 'Add a ' + noun, role: 'combobox', 'aria-expanded': 'false'});
  let menu = null, items = [], active = -1;
  // a topic is one word (spaces become hyphens); a project is named like its folder
  const norm = v => v.trim().replace(/\s+/g, kind === 'project' ? ' ' : '-');
  const same = (a, b) => a.toLowerCase().replace(/\s+/g, '-') === b.toLowerCase().replace(/\s+/g, '-');
  const taken = v => [...tags, ...locked].some(t => t.toLowerCase() === v.toLowerCase());
  // change: show it at once; a name that the app refuses (onChange answers false) goes away again
  async function set(next) {
    const before = tags;
    tags = next; draw();
    if (await onChange(tags) === false) {
      tags = [...before.filter(t => tags.includes(t) || !next.includes(t)), ...tags.filter(t => !next.includes(t) && !before.includes(t))];
      draw();
    }
  }
  function draw() {
    put(chips, locked.map(v => chip(v, kind, null, null, 'From the folder papers/' + v + ' (move the PDF to change it)')),
      tags.map(v => chip(v, kind, null, () => { set(tags.filter(t => t !== v)); inp.focus(); })));
  }
  // picked: the choice was made with Enter or a click, so the menu closes (typing opens it again)
  // several at once are one change: each change is saved, and draws the page anew
  function add(names, picked) {
    inp.value = '';
    const pool = tagPool(kind, extra), fresh = [];
    for (let v of [names].flat()) {
      v = norm(v);
      const known = pool.find(x => x.name.toLowerCase() === v.toLowerCase()) || pool.find(x => same(x.name, v));
      if (known) v = known.name;
      if (v && !taken(v) && !fresh.some(t => same(t, v))) fresh.push(v);
    }
    if (fresh.length) set([...tags, ...fresh]);
    inp.value = ''; inp.focus(); if (picked) close(); else refresh();
  }
  function close() {
    if (menu) { menu.remove(); menu = null; }
    if (tpOpen && tpOpen.box === box) tpOpen = null;
    inp.setAttribute('aria-expanded', 'false'); window.removeEventListener('scroll', place, true);
  }
  function place() {
    if (!menu || !box.isConnected) { close(); return; }
    const r = box.getBoundingClientRect();
    menu.style.left = Math.min(r.left, window.innerWidth - 270) + 'px'; menu.style.width = Math.max(r.width, 260) + 'px';
    // in a dialog the menu ends above its buttons (Apply, Add): they stay in reach
    // (the dialog grows once to make room, and stays so: a button never moves under a click)
    const foot = box.closest('#mbox') && $('mbox').querySelector('.mfoot');
    const lack = foot ? 190 - (foot.getBoundingClientRect().top - r.bottom) : 0;
    if (lack > 0) { const b = $('mbox').querySelector('.mbody'); b.style.paddingBottom = parseFloat(getComputedStyle(b).paddingBottom) + lack + 'px'; }
    const below = (foot ? Math.min(foot.getBoundingClientRect().top, window.innerHeight) : window.innerHeight) - r.bottom;
    const up = below < (foot ? 120 : 200) && r.top > below;
    menu.style.maxHeight = Math.min(288, Math.max(80, (up ? r.top : below) - 12)) + 'px';
    if (up) { menu.style.top = ''; menu.style.bottom = (window.innerHeight - r.top + 4) + 'px'; }
    else { menu.style.bottom = ''; menu.style.top = (r.bottom + 4) + 'px'; }
  }
  function refresh() {
    if (document.activeElement !== inp) { close(); return; }
    const raw = inp.value.trim(), q = norm(raw).toLowerCase();
    let list = tagPool(kind, extra).filter(x => !taken(x.name) && (!q || x.name.toLowerCase().includes(q) || same(x.name, q)));
    list.sort((a, b) => (q ? (b.name.toLowerCase().startsWith(q) - a.name.toLowerCase().startsWith(q)) : 0) || b.n - a.n || a.name.localeCompare(b.name));
    items = list.slice(0, 60).map(x => ({...x, type: 'pick'}));
    if (q && !taken(q) && !tagPool(kind, extra).some(x => same(x.name, q))) items.push({type: 'create', name: norm(raw)});
    active = q && items.length ? 0 : -1;
    if (!menu) {
      if (tpOpen) tpOpen.close();
      menu = el('div', {class: 'tp-menu', role: 'listbox'}); document.body.append(menu);
      tpOpen = {box, close}; window.addEventListener('scroll', place, true);
    }
    inp.setAttribute('aria-expanded', 'true');
    const hl = name => {
      const i = q ? name.toLowerCase().indexOf(q) : -1;
      return i < 0 ? name : [name.slice(0, i), el('b', {}, name.slice(i, i + q.length)), name.slice(i + q.length)];
    };
    const rows = items.map((it, i) => {
      const row = el('div', {class: 'tp-item ' + kind + (it.type === 'create' ? ' create' : '') + (i === active ? ' active' : ''), role: 'option'},
        el('span', {class: 'dot', style: it.type === 'pick' && tagColor(kind, it.name)
          ? 'background:' + tagColor(kind, it.name) + ';border-color:' + tagColor(kind, it.name) + ';opacity:1' : null}),
        el('span', {class: 'name'}, it.type === 'create' ? ['Create “', it.name, '”'] : hl(it.name)),
        it.type === 'pick' ? el('span', {class: 'cnt'}, it.n ? plural(it.n, 'paper') : 'folder') : null);
      row.addEventListener('mousedown', e => { e.preventDefault(); add(it.name, true); });
      row.addEventListener('mousemove', () => { if (active !== i) { active = i; markItem(menu, i); } });
      return row;
    });
    const head = !q ? el('div', {class: 'tp-head'}, (kind === 'project' ? 'Projects' : 'Topics') + ' in your library') : null;
    put(menu, head, rows.length ? rows : el('div', {class: 'tp-empty'}, q ? 'Already added.' : 'No ' + noun + 's yet: type a name to create one.'));
    place();
  }
  inp.addEventListener('focus', refresh);
  inp.addEventListener('click', () => { if (!menu) refresh(); });
  inp.addEventListener('input', e => {
    const parts = inp.value.split(/[,;]/);
    if (parts.length > 1) {   // a list that was pasted is complete; of what is typed, the last name is not
      const rest = e.inputType === 'insertFromPaste' ? '' : parts.pop();
      add(parts); inp.value = rest;
    }
    refresh();
  });
  inp.addEventListener('blur', () => { if (inp.value.trim()) add(inp.value); close(); });
  inp.addEventListener('keydown', e => {
    if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
      e.preventDefault(); if (!menu) refresh(); if (!items.length) return;
      active = nextItem(e.key, active, items.length); markItem(menu, active);
    } else if (e.key === 'Enter') {
      e.preventDefault(); e.stopPropagation();
      if (active >= 0 && items[active]) add(items[active].name, true); else if (inp.value.trim()) add(inp.value, true);
    } else if (e.key === '/' && !inp.value && $('modal').hidden && !reader) {
      e.preventDefault(); e.stopPropagation(); $('q').focus();   // no topic starts with / : search, as elsewhere
    } else if (e.key === 'Escape' && menu) {
      e.stopPropagation(); close();
    } else if (e.key === 'Backspace' && !inp.value && tags.length) {
      set(tags.slice(0, -1)); inp.focus(); refresh();
    } else if (e.key === 'Tab' && inp.value.trim()) {
      if (active >= 0 && items[active]) { e.preventDefault(); add(items[active].name, true); }
    }
  });
  box.addEventListener('mousedown', e => { if (e.target === box) { e.preventDefault(); inp.focus(); } });
  box.append(chips, inp);
  draw();
  if (autofocus) setTimeout(() => inp.focus(), 0);
  return {node: box, get value() { return [...tags, ...(inp.value.trim() ? [norm(inp.value)] : [])]; }, focus: () => inp.focus()};
}
