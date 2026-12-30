// ---------- citations: what a paper cites here, the map, and papers often cited but missing ----------
// Reference lists come from the app (litlib/library/citing.py), fetched when the Map tab is opened.
const citedBy = p => DATA.papers.filter(q => (q.cites || []).includes(p.id));
const shortName = p => p.first_author ? p.first_author + ' ' + p.year + ((p.key || '').match(/\d{4}([a-z]{1,2})$/) || ['', ''])[1] : p.key || p.title;   // "Berthier 2011b", as in its key
function paperLink(p, words) {
  return APP ? el('a', {class: 'paperlink', href: linkHref(p), 'data-link': p.id, title: p.title}, words || p.key || p.title) : el('b', {}, p.key || p.title);
}
// In Details: the papers of the library that this one cites, and those that cite it.
function citationLines(p) {
  const field = (label, tip, list, but) => {   // but: why papers may be missing here
    if (!list.length && !but) return null;
    const line = q => el('div', {class: 'mention'}, paperLink(q), el('span', {class: 'small muted nomath'}, ' ' + plain(q.title)));
    list = list.sort((a, b) => b.year - a.year);
    return el('div', {class: 'field'}, el('div', {class: 'lbl', title: tip}, label), list.slice(0, 6).map(line),
      list.length > 6 ? el('details', {}, el('summary', {class: 'small', style: 'cursor:pointer;color:var(--accent)'}, (list.length - 6) + ' more'), list.slice(6).map(line)) : null,
      but && el('div', {class: 'small muted'}, but));
  };
  const cited = citedBy(p), unasked = cited.length ? livePapers().filter(q => q.refs === 'unasked').length : 0;
  return [field('Cites', 'Papers of your library in its reference list', (p.cites || []).map(byId).filter(Boolean), p.refs === 'partial' && MAY_LACK),
    field('Cited by', 'Papers of your library whose reference list has this one', cited, unasked && plural(unasked, 'reference list') + ' not fetched yet: open the Map to get ' + (unasked > 1 ? 'them.' : 'it.'))].filter(Boolean);
}

const MAY_LACK = 'May be incomplete: a service with reference lists did not answer. It is asked again when you open the Map another day.';
const MAP = {data: null, of: null, asked: false, at: new Map(), home: new Map(), whole: '', shape: '', on: null, view: null, more: 0};
async function loadMap() {
  const now = DATA;
  let data;
  try { data = await api('/api/map'); } catch (e) { if (S.tab === 'map') put($('main'), el('div', {class: 'empty'}, e.message)); return; }
  MAP.data = data; MAP.of = now;
  if (S.tab === 'map') renderMap();
  if ((data.due || data.untitled) && !data.offline && !MAP.asked) {   // once per opened page; what no service answers waits for the next time
    MAP.asked = true;
    startJob({type: 'references'}, data.due ? 'Getting the reference lists of ' + plural(data.due, 'paper') : 'Looking up ' + plural(data.untitled, 'title'));
  }
}
function renderMap() {
  const main = $('main');
  if (MAP.of !== DATA) loadMap();
  if (!MAP.data) { put(main, el('div', {class: 'empty'}, 'Drawing the map…')); return; }
  hidePop();
  const live = livePapers(), shown = live.filter(matches), all = shown.length === live.length;
  $('count').textContent = (all ? '' : shown.length + ' of ') + plural(live.length, 'paper');
  main.style.setProperty('--above', Math.round(main.getBoundingClientRect().top + window.scrollY + 38) + 'px');   // the filters can take two lines
  const g = mapGraph(MAP.data, shown);
  if (!all && !g.nodes.length) g.nodes = shown;   // what you chose is drawn, also without any line
  if (MAP.on && !byId(MAP.on)) MAP.on = null;
  const side = el('div', {class: 'mapside'});
  if (!g.nodes.length) {
    put(main, el('div', {class: 'map'}, el('div', {class: 'mapview'}, el('div', {class: 'empty'}, !all ? 'No paper matches.' : MAP.data.due ? 'The map appears here once the reference lists of your papers are fetched' + (MAP.data.offline ? ', which needs the internet.' : ' (some minutes, when the services that have them are busy).') :
      'None of your papers cite each other or share references yet.')), side));
  } else {
    const shape = g.nodes.map(p => p.id).join() + '|' + g.links.length + '|' + g.near.length;
    if (shape !== MAP.shape) {
      if (all && shape === MAP.whole) MAP.at = MAP.home; else placeNodes(g, all);
      if (all) MAP.whole = shape;
      MAP.shape = shape; MAP.view = null;
      if (MAP.on && !g.nodes.some(p => p.id === MAP.on)) MAP.on = null;   // left out by the filters now
    }
    const view = el('div', {class: 'mapview'});
    put(main, el('div', {class: 'map'}, view, side));
    drawMap(view, g, id => { MAP.on = MAP.on === id ? null : id; renderMap(); });
  }
  if (MAP.on) paperSide(side, byId(MAP.on)); else classicsSide(side, g);
}
// The papers shown that have a link (a citation, or references in common); the others are only counted.
function mapGraph(data, shown) {
  const live = new Map(shown.map(p => [p.id, p]));
  const links = [];
  for (const p of live.values()) for (const id of p.cites || []) if (live.has(id)) links.push([p.id, id]);
  const near = data.near.filter(([a, b]) => live.has(a) && live.has(b));
  const joined = new Set([...links, ...near].flatMap(x => x.slice(0, 2)));
  const cited = new Map();
  for (const [, to] of links) cited.set(to, (cited.get(to) || 0) + 1);
  return {nodes: [...live.values()].filter(p => joined.has(p.id)), alone: [...live.values()].filter(p => !joined.has(p.id)), links, near, cited};
}
// Places by forces: all papers push each other away; a citation, or shared references, pull two
// together (more the more they share). Papers start where they are on the map of the whole library,
// so that a part of it looks alike, and a new paper moves the others little.
function placeNodes(g, all) {
  const n = g.nodes.length, index = new Map(g.nodes.map((p, i) => [p.id, i]));
  const x = new Float64Array(n), y = new Float64Array(n), fx = new Float64Array(n), fy = new Float64Array(n);
  let known = 0;
  g.nodes.forEach((p, i) => {
    const was = MAP.home.get(p.id), r = Math.sqrt(i + 1), a = i * 2.39996;   // a sunflower: evenly spread, the same each time
    known += !!was;
    [x[i], y[i]] = was || [r * Math.cos(a), r * Math.sin(a)];
  });
  const pulls = g.links.map(([a, b]) => [index.get(a), index.get(b), 0.5]).concat(g.near.map(([a, b, s]) => [index.get(a), index.get(b), 0.4 + 4 * s]));
  const joined = new Float64Array(n);   // a paper pulled by many is pulled less by each, or its group is one heap
  for (const [a, b] of pulls) { joined[a]++; joined[b]++; }
  for (const pull of pulls) pull[2] /= Math.sqrt(Math.min(joined[pull[0]], joined[pull[1]]));
  const rounds = Math.max(40, Math.min(300, Math.round(6e7 / (n * n))));
  for (let k = 0, hot = all && known > n / 2 ? 0.3 : 1.5; k < rounds; k++, hot *= Math.pow(0.02, 1 / rounds)) {
    fx.fill(0); fy.fill(0);
    for (let i = 0; i < n; i++) {
      for (let j = i + 1; j < n; j++) {
        const dx = x[i] - x[j] || 1e-3 * (i - j), dy = y[i] - y[j] || 1e-3, f = 1 / (dx * dx + dy * dy + 0.01);
        fx[i] += dx * f; fy[i] += dy * f; fx[j] -= dx * f; fy[j] -= dy * f;
      }
      fx[i] -= 0.04 * x[i]; fy[i] -= 0.04 * y[i];   // keeps separate groups in view
    }
    for (const [a, b, w] of pulls) {
      const dx = x[a] - x[b], dy = y[a] - y[b], f = w * Math.hypot(dx, dy) * 0.5;
      fx[a] -= dx * f; fy[a] -= dy * f; fx[b] += dx * f; fy[b] += dy * f;
    }
    for (let i = 0; i < n; i++) {
      const f = Math.hypot(fx[i], fy[i]) || 1, step = Math.min(f, hot) / f;
      x[i] += fx[i] * step; y[i] += fy[i] * step;
    }
  }
  MAP.at = new Map(g.nodes.map((p, i) => [p.id, [x[i], y[i]]]));
  if (all) MAP.home = MAP.at;
}
const svg = (tag, attrs) => { const e = document.createElementNS('http://www.w3.org/2000/svg', tag); for (const k in attrs || {}) e.setAttribute(k, attrs[k]); return e; };
function drawMap(box, g, pick) {
  const root = svg('svg', {role: 'img', 'aria-label': 'Map of citations between your papers'}), wires = svg('g'), disks = svg('g'), words = svg('g');
  root.append(wires, disks, words); box.append(root);
  const on = g.nodes.some(p => p.id === MAP.on) ? MAP.on : null, linked = new Set(on ? [on] : []);
  for (const [a, b] of g.links) { if (a === on) linked.add(b); if (b === on) linked.add(a); }
  const dim = id => on && !linked.has(id);
  const lines = new Map(g.nodes.map(p => [p.id, []]));
  const faint = Math.max(0.08, Math.min(0.35, 40 / g.links.length));   // many lines are drawn fainter; point at a paper to see its own
  for (const [a, b] of g.links) {
    const [x1, y1] = MAP.at.get(a), [x2, y2] = MAP.at.get(b);
    const line = svg('line', {x1, y1, x2, y2, class: a === on ? 'to' : b === on ? 'from' : on ? 'dim' : ''});
    if (!on) line.style.strokeOpacity = faint;
    wires.append(line); lines.get(a).push([line, 'to']); lines.get(b).push([line, 'from']);
  }
  const small = Math.max(0.5, Math.min(1, Math.sqrt(150 / g.nodes.length)));   // smaller dots for a full map
  const size = p => small * (5 + 2.2 * Math.sqrt(g.cited.get(p.id) || 0));
  const marks = g.nodes.slice().sort((a, b) => (b.id === on) - (a.id === on) || (g.cited.get(b.id) || 0) - (g.cited.get(a.id) || 0) || a.id.localeCompare(b.id)).map(p => {
    const c = svg('circle', {r: size(p), 'data-id': p.id, class: (p.id === on ? 'on ' : '') + (dim(p.id) ? 'dim' : '')});
    const colour = projectsOf(p).map(x => tagColor('project', x)).find(Boolean);
    if (colour) c.style.fill = colour;
    const point = now => { for (const [line, cls] of on ? [] : lines.get(p.id)) { line.classList.toggle(cls, now); line.style.strokeOpacity = now ? '' : faint; } };
    c.addEventListener('mouseenter', () => point(true)); c.addEventListener('mouseleave', () => point(false));
    const tip = svg('title'); tip.textContent = plain(p.title) + '\n' + aboutLine(p); c.append(tip);
    const t = svg('text', {'data-id': p.id}); t.textContent = shortName(p);
    disks.prepend(c); words.append(t);   // the most cited on top
    return {p, c, t, r: size(p), w: t.textContent.length * 6.3};
  });
  const show = () => {
    const v = MAP.view, at = marks.map(m => { const [x, y] = MAP.at.get(m.p.id); return [x * v.k + v.x, y * v.k + v.y]; });
    const taken = marks.map((m, i) => [at[i][0] - m.r, at[i][1] - m.r, at[i][0] + m.r, at[i][1] + m.r]);
    wires.setAttribute('transform', `translate(${v.x} ${v.y}) scale(${v.k})`);
    marks.forEach((m, i) => {
      const [x, y] = at[i];
      m.c.setAttribute('cx', x); m.c.setAttribute('cy', y);
      // a name is written to the right or left of its dot where it covers nothing; closer up there is room for more
      const free = s => taken.every(o => s[2] < o[0] || s[0] > o[2] || s[3] < o[1] || s[1] > o[3]);
      const spot = !dim(m.p.id) && [x + m.r + 3, x - m.r - 3 - m.w].map(left => [left, y - 7, left + m.w, y + 7]).find(free);
      m.t.style.display = spot ? '' : 'none';
      if (spot) { taken.push(spot); m.t.setAttribute('x', spot[0]); m.t.setAttribute('y', y + 4); }
    });
  };
  const fit = () => {
    const w = box.clientWidth || 700, h = box.clientHeight || 500, all = g.nodes.map(p => MAP.at.get(p.id));
    const span = i => [Math.min(...all.map(a => a[i])), Math.max(...all.map(a => a[i]))], [x0, x1] = span(0), [y0, y1] = span(1);
    const k = Math.min((w - 150) / (x1 - x0 || 1), (h - 70) / (y1 - y0 || 1), 160);
    MAP.view = {k, x: (w - 60) / 2 - k * (x0 + x1) / 2, y: h / 2 - k * (y0 + y1) / 2};
  };
  const zoom = (f, x, y) => {
    const v = MAP.view, k = Math.max(3, Math.min(900, v.k * f)); f = k / v.k;
    MAP.view = {k, x: x - (x - v.x) * f, y: y - (y - v.y) * f}; show();
  };
  root.addEventListener('wheel', e => {
    e.preventDefault(); const r = root.getBoundingClientRect(); zoom(Math.exp(-e.deltaY * (e.deltaMode ? 0.05 : 0.0015)), e.clientX - r.left, e.clientY - r.top);
  }, {passive: false});
  let grip = null;
  root.addEventListener('pointerdown', e => { if (e.button === 0) grip = {x: e.clientX, y: e.clientY, v: MAP.view, moved: false}; });
  root.addEventListener('pointermove', e => {
    if (!grip) return;
    const dx = e.clientX - grip.x, dy = e.clientY - grip.y;
    if (!grip.moved && Math.hypot(dx, dy) < 4) return;
    if (!grip.moved) { grip.moved = true; root.setPointerCapture(e.pointerId); root.classList.add('moving'); }
    MAP.view = {k: grip.v.k, x: grip.v.x + dx, y: grip.v.y + dy}; show();
  });
  const drop = e => {
    const was = grip; grip = null; root.classList.remove('moving');
    if (e.type !== 'pointerup' || !was || was.moved) return;
    const id = e.target.dataset && e.target.dataset.id;
    if (id) pick(id); else if (MAP.on) pick(MAP.on);
  };
  root.addEventListener('pointerup', drop); root.addEventListener('pointercancel', drop);
  const middle = f => zoom(f, box.clientWidth / 2, box.clientHeight / 2);
  box.append(el('div', {class: 'mapzoom'}, el('button', {title: 'Closer (or turn the mouse wheel)', 'aria-label': 'Closer', onclick: () => middle(1.4)}, '+'),
    el('button', {title: 'Further away', 'aria-label': 'Further away', onclick: () => middle(1 / 1.4)}, '−'), el('button', {title: 'Show the whole map', onclick: () => { fit(); show(); }}, 'Fit')));
  if (!MAP.view) fit();
  show();
}
const aboutLine = p => dots(p.authors, p.year, p.venue);
// The panel beside the map for the paper picked on it.
function paperSide(side, p) {
  const go = q => el('div', {class: 'mention'}, el('button', {class: 'link', title: plain(q.title), onclick: () => { MAP.on = q.id; renderMap(); }}, q.key || q.title), el('span', {class: 'small muted nomath'}, ' ' + plain(q.title)));
  const part = (title, list, cls) => [el('div', {class: 'section-title ' + (cls || '')}, title + ' (' + list.length + ')'),
    list.length ? list.map(go) : el('p', {class: 'muted small'}, 'None of your papers.')];
  const near = MAP.data.near.filter(x => x[0] === p.id || x[1] === p.id).sort((a, b) => b[2] - a[2]).map(x => byId(x[0] === p.id ? x[1] : x[0])).filter(q => q && q.state !== 'missing');
  put(side, el('button', {class: 'link small', onclick: () => { MAP.on = null; renderMap(); }}, '← Back'),
    el('div', {style: 'font-weight:650;margin-top:8px'}, p.title), el('div', {class: 'small muted'}, aboutLine(p)),
    el('div', {class: 'row', style: 'margin-top:8px'}, el('button', {class: 'primary', onclick: () => openPaper(p)}, 'Open')),
    MAP.data.unlisted.includes(p.id) ? el('p', {class: 'muted small'}, 'There is no reference list for this paper, so what it cites is not known.')
      : MAP.data.unasked.includes(p.id) ? el('p', {class: 'muted small'}, 'Its reference list is not fetched yet.')
      : MAP.data.partial.includes(p.id) ? el('p', {class: 'muted small'}, MAY_LACK) : null,
    part('Cites', (p.cites || []).map(byId).filter(q => q && q.state !== 'missing'), 'cto'), part('Cited by', citedBy(p).filter(q => q.state !== 'missing'), 'cfrom'),
    near.length ? part('Closest by shared references', near) : null);
  typeset(side);
}
// The panel when no paper is picked: how to read the map, and what many papers cite but the
// library does not have. Only suggestions: nothing is added unless you press Add.
function classicsSide(side, g) {
  const shown = new Set(livePapers().filter(matches).map(p => p.id));   // only what these cite
  const list = MAP.data.outside.map(c => ({...c, by: c.by.filter(id => shown.has(id))})).filter(c => c.by.length >= 3).sort((a, b) => b.by.length - a.by.length);
  const some = list.slice(0, 15 + MAP.more), names = ids => ids.map(byId).filter(Boolean).map(p => p.key || p.title).join(', ');
  const [unlisted, unasked, partial] = ['unlisted', 'unasked', 'partial'].map(k => MAP.data[k].map(byId).filter(p => p && shown.has(p.id)));
  const alone = g.alone.filter(p => shown.has(p.id) && !unlisted.includes(p) && !unasked.includes(p));
  const few = (text, papers) => papers.length ? el('details', {class: 'small muted'}, el('summary', {style: 'cursor:pointer'}, text), papers.map(p => el('div', {class: 'mention'}, paperLink(p)))) : null;
  put(side, few(plural(partial.length, 'reference list') + ' may be incomplete, so lines may be missing: a service did not answer', partial),
    el('div', {class: 'section-title'}, 'Often cited, not in your library'),
    list.length ? null : el('p', {class: 'muted small'}, 'Papers that at least 3 of ' + (shown.size < livePapers().length ? 'the papers shown' : 'your papers') + ' cite appear here.'),
    some.map(c => {
      const number = c.doi || c.arxiv, where = [[c.venue, c.volume].filter(Boolean).join(' '), c.page].filter(Boolean).join(', '), name = c.title ? plain(c.title) : where || number;
      const about = {title: c.title ? plain(c.title) : name, abstract: c.abstract, outside: dots(c.author, c.year, c.title && where) || number};
      return el('div', {class: 'classic', onmouseenter: e => schedulePop(about, {clientX: side.getBoundingClientRect().left, clientY: e.clientY}), onmouseleave: hidePop}, number ? el('a', {class: 'nomath', href: c.doi ? doiHref(c.doi) : 'https://arxiv.org/abs/' + c.arxiv, target: '_blank', rel: 'noopener'}, name) : el('span', {class: 'nomath'}, name),
        el('div', {class: 'row small muted'}, dots(c.author, c.year), el('span', {title: names(c.by)}, 'cited by ' + c.by.length + ' of yours'), el('span', {class: 'spacer'}),
          el('button', {class: 'link small', title: 'Add this paper to your library', onclick: () => openAdd({text: number || name + ' ' + (c.author || '')})}, 'Add…')));
    }),
    list.length > some.length ? el('button', {class: 'link small', onclick: () => { MAP.more += 30; renderMap(); }}, 'Show more') : null,
    el('div', {class: 'section-title'}, 'How to read the map'),
    el('p', {class: 'small muted', style: 'margin-top:0'}, 'A line joins two papers when one cites the other. Papers that share many references lie close together. The larger a dot, the more of your papers cite it. Click one to see its citations.'),
    few(plural(alone.length, 'paper has', 'papers have') + ' no link to the others', alone),
    few(plural(unasked.length, 'reference list') + ' not fetched yet', unasked),
    few('No reference list for ' + plural(unlisted.length, 'paper'), unlisted));
}
