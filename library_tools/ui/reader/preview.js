// Hovering over a link inside the PDF shows what it leads to (a reference, an equation, a whole
// figure or table with its caption) in a small window, for the PDF's own links and for guessed ones alike.
(function () {
  'use strict';
  const WAIT = 350, WIDTH = 560, HEIGHT = 420, LARGEST = 1.7;   // ms; CSS pixels; times the printed size
  const TEXT_WIDTH = 480, LETTERS = 12, SMALLEST = 10.5;   // for text and equations: CSS pixels; the letters' size

  // Where a PDF's own link leads: {page, x, y} (page from 1, PDF units), or null.
  async function target(doc, dest) {
    const d = typeof dest === 'string' ? await doc.getDestination(dest) : dest;
    if (!Array.isArray(d)) return null;
    const page = Number.isInteger(d[0]) ? d[0] + 1 : (await doc.getPageIndex(d[0])) + 1;
    const kind = d[1] && d[1].name;
    return {page, x: kind === 'XYZ' ? d[2] : kind === 'FitR' ? d[2] : null,
            y: kind === 'XYZ' ? d[3] : kind === 'FitR' ? d[5] : /^FitB?H$/.test(kind) ? d[2] : null};
  }

  // The lines of a page: text on one baseline without wide gaps, so a line of a table, or two
  // columns side by side, are several. [{s, x0, x1, y, fs}] in PDF units, from the top.
  async function linesOf(page) {
    const items = (await page.getTextContent()).items.filter(i => i.str && i.str.trim() && i.width > 0)
      .map(i => ({s: i.str, x0: i.transform[4], x1: i.transform[4] + i.width, y: i.transform[5], fs: Math.hypot(i.transform[2], i.transform[3]) || 10, up: Math.abs(i.transform[1]) < 0.01}))
      .filter(i => i.up);
    const out = [];
    for (const i of items) {   // in reading order: a piece mostly continues the line before
      const l = [out[out.length - 1], out[out.length - 2]].find(c => c && Math.abs(c.y - i.y) < 0.6 * c.fs && i.x0 > c.x1 - 2 && i.x0 - c.x1 < 1.2 * Math.max(c.fs, i.fs));
      if (l) { l.s += (i.x0 - l.x1 > 0.15 * i.fs ? ' ' : '') + i.s; l.x1 = Math.max(l.x1, i.x1); if (i.fs > l.fs) { l.fs = i.fs; l.y = i.y; } }
      else out.push({s: i.s, x0: i.x0, x1: i.x1, y: i.y, fs: i.fs});
    }
    return out.sort((a, b) => b.y - a.y || a.x0 - b.x0);
  }
  const mid = (list, q) => list.slice().sort((a, b) => a - b)[Math.floor(q * (list.length - 1))];

  // Where the text stands: {full: [x0, x1], columns: [[x0, x1], ...], c: the middle}.
  function layout(lines, view) {
    const long = lines.filter(l => l.s.length >= 25);
    if (long.length < 5) {   // hardly any text, as on a page with one figure
      const m = 0.12 * (view[2] - view[0]), full = [Math.min(view[0] + m, ...long.map(l => l.x0)), Math.max(view[2] - m, ...long.map(l => l.x1))];
      return {full, columns: [full], c: (full[0] + full[1]) / 2};
    }
    const full = [mid(long.map(l => l.x0), 0.04), mid(long.map(l => l.x1), 0.96)], c = (full[0] + full[1]) / 2;
    const left = long.filter(l => l.x1 < c + 6), right = long.filter(l => l.x0 > c - 6);
    if (!left.length || !right.length || left.length + right.length < 0.6 * long.length) return {full, columns: [full], c};
    return {full, c, columns: [left, right].map(part => [mid(part.map(l => l.x0), 0.04), mid(part.map(l => l.x1), 0.96)])};
  }

  const CAPTION = /^\s*(fig|table|tab\.)/i;
  const topOf = l => l.y + 0.85 * l.fs, bottomOf = l => l.y - 0.3 * l.fs;
  // Lines that follow each other without a larger gap, from list[i] on.
  function block(list, i) {
    let end = i, step = 0;
    while (list[end + 1]) {
      const gap = list[end].y - list[end + 1].y;
      if (gap > 1.75 * list[i].fs || step && gap > 1.35 * step) break;
      if (!step && gap > 0.8 * list[i].fs) step = gap;   // less: an index, a root
      end++;
    }
    return end;
  }

  // The part of the page to show, {left, right, top, bottom}: the figure or table with its caption,
  // the whole width of an equation, the one reference; else some lines from the target on.
  function region(view, to, kind, lines, label) {   // label: its number, if known
    const [x0, y0, x1, y1] = view, at = layout(lines, view);
    let y = to.y == null ? y1 : Math.min(y1, to.y);
    const cut = (span, top, bottom) => ({left: Math.max(x0, span[0] - 10), right: Math.min(x1, span[1] + 10), top: Math.min(y1, top), bottom: Math.max(y0, bottom)});
    const plain = span => { const top = Math.max(y0 + 60, y + 4); return cut(span, top, top - 130); };
    const first = span => lines.filter(l => l.x1 > span[0] - 4 && l.x0 < span[1] + 4).find(l => topOf(l) <= y + 0.6 * l.fs);
    let span = at.columns[0];
    if (to.x != null && at.columns[1]) {
      // the column whose left edge is nearest (old PDFs give targets an inch too far left); but an
      // equation's target can be its number, at the right end of the left column
      const number = kind === 'eq' && lines.some(l => l.x1 > to.x && l.x1 < at.c + 6 && Math.abs(l.y - y) < 40 && /\(\D{0,3}\d[\w.]*\)\s*$/.test(l.s));
      if (!number && Math.abs(to.x - at.columns[1][0]) < Math.abs(to.x - at.columns[0][0])) span = at.columns[1];
    }
    if (kind === 'eq' && label) {   // where that number stands beside its equation
      const end = new RegExp('(^|\\s)\\(' + label.replace(/\./g, '\\.') + '\\)\\s*$');
      const n = lines.filter(l => l.y < y + 40 && l.y > y - 180 && end.test(l.s) && (l.s.length < 60 || l.x1 - l.x0 < 0.88 * (at.columns[0][1] - at.columns[0][0])))
        .sort((a, b) => Math.abs(a.y - y) - Math.abs(b.y - y))[0];
      if (n) y = n.y + 10;
    }
    const crosses = l => l && l.x0 < at.c - 12 && l.x1 > at.c + 12;
    if (crosses(first(span))) span = at.full;
    const width = at.columns[0][1] - at.columns[0][0];
    const own = lines.filter(l => l.x1 > span[0] - 4 && l.x0 < span[1] + 4);
    let start = own.indexOf(first(span));
    const whole = (r, keep) => {   // no lines of text cut in half at its edges
      for (const l of own) {
        if (l.y < keep + 12 && l.y > keep - 12) continue;
        if (topOf(l) > r.top && bottomOf(l) < r.top) r.top = bottomOf(l); else if (topOf(l) > r.bottom && bottomOf(l) < r.bottom) r.bottom = topOf(l);
      }
      return r;
    };
    if (kind === 'eq') {   // its anchor can be at its number, half-way down
      const r = cut(span, y + 24, y - 80), text = l => l.x1 - l.x0 > 0.88 * width && l.s.length > 25;
      // one full line of text before it and one after it are enough
      const n = own.findIndex(l => l.y < y + 10 && l.y > y - 75 && !text(l) && /\([^()\s]{0,3}\d[^()\s]*\)\s*$/.test(l.s));
      if (n >= 0) {
        const before = own.slice(0, n).reverse().find(l => text(l) && l.y > own[n].y + l.fs), after = own.slice(n).find(l => text(l) && l.y < own[n].y - l.fs);
        if (before) r.top = Math.min(r.top, topOf(before) + 1);
        if (after) r.bottom = Math.max(r.bottom, bottomOf(after) - 1);
      }
      return whole(r, n >= 0 ? own[n].y : y - 10);
    }
    if (start < 0) return plain(span);
    if ((kind === 'ref' || kind == null) && !CAPTION.test(own[start].s)) {
      // some old PDFs aim at the last line of the entry before, in a list where all have a [number]
      const numbered = l => /^\s*\[[\w+.-]{1,12}\]/.test(l.s) && l.x0 < span[0] + 0.2 * width;
      const n = own.findIndex((l, i) => i >= start && numbered(l));
      if (n > start && y - own[n].y < 3 * own[n].fs && own[start].y - own[n].y > 2 && own.filter(numbered).length > 2) start = n;
    }
    if (kind === 'ref' && label) {   // a guessed target lies some lines above; its number is known
      const n = own.findIndex((l, i) => i >= start && y - l.y < 5 * l.fs && new RegExp('^\\s*[\\[(]?' + label + '\\b').test(l.s));
      if (n >= 0) start = n;
    }
    if (kind === 'ref' || kind == null && /^\s*\[\d+\]/.test(own[start].s)) {
      const head = own[start], part = own.filter(l => l.x0 >= span[0] - 4);
      let n = part.indexOf(head), end = n;
      const label = /^\s*(\[|\(?\d+[.)\]\s])/.test(head.s);
      while (part[end + 1] && end - n < 9) {
        const next = part[end + 1];
        if (part[end].y - next.y > 2.2 * head.fs) break;
        if (head.y - next.y > 2 && next.x0 < head.x0 + 3 && (label ? /^\s*(\[|\(?\d+[.)\]\s])/.test(next.s) : true)) break;
        end++;
      }
      return cut(span, topOf(head) + 0.5, Math.max(bottomOf(part[end]), part[end + 1] ? topOf(part[end + 1]) + 0.5 : 0));
    }
    // a caption at the target, or below the picture whose top is the target
    let cap = own.findIndex((l, i) => i >= start - 2 && i <= start + 1 && Math.abs(topOf(l) - y) < 2.5 * l.fs && CAPTION.test(l.s));
    if (cap < 0 && kind === 'fig') cap = own.findIndex((l, i) => i > start && y - l.y < 0.8 * (y1 - y0) && CAPTION.test(l.s));
    if (cap < 0) return whole(plain(span), y - 6);
    if (crosses(own[cap])) span = at.full;
    const near = lines.filter(l => l.x1 > span[0] - 4 && l.x0 < span[1] + 4 && !(l.y === own[cap].y && l.x0 < own[cap].x0 - 1));
    cap = near.indexOf(own[cap]);
    const last = block(near, cap), isText = l => l.x1 - l.x0 > 0.88 * width && l.s.length > 25 || l === header;
    const header = near[1] && near[0].y > y1 - 0.1 * (y1 - y0) && near[0].y - near[1].y > 1.8 * near[0].fs ? near[0] : null;
    // free space above the caption, and below it, up to the running text
    let up = cap - 1; while (up >= 0 && !isText(near[up])) up--;
    if (up >= 0) up = Math.min(cap - 1, block(near, up));
    let down = last + 1; while (near[down] && !isText(near[down])) down++;
    const margin = 0.09 * (y1 - y0);
    const above = (up >= 0 ? bottomOf(near[up]) : y1 - margin) - topOf(near[cap]);
    const below = bottomOf(near[last]) - (near[down] ? topOf(near[down]) : y0 + margin);
    const table = /^\s*tab/i.test(near[cap].s);
    // rows of a table: several pieces of text side by side
    const rows = (from, to) => { let n = 0; for (let i = from + 1; i < to; i++) if (Math.abs(near[i].y - near[i - 1].y) < 1 && (near[i].x0 > near[i - 1].x1 + 4 || near[i].x1 < near[i - 1].x0 - 4)) n++; return n; };
    const rowsUp = rows(up + 1, cap), rowsDown = rows(last + 1, down), nearer = near[cap - 1] && near[last + 1] && near[cap - 1].y - near[cap].y < near[last].y - near[last + 1].y;
    const goesUp = table ? below < 25 || above >= 25 && rowsUp && (nearer || rowsUp > rowsDown) : above >= 25 || below < 25;
    if (Math.max(above, below) < 25) return cut(span, topOf(near[cap]) + 3, bottomOf(near[last]) - 2);
    return {picture: true, ...(goesUp ? cut(span, up >= 0 ? bottomOf(near[up]) - 1 : y1, bottomOf(near[last]) - 2)
      : cut(span, topOf(near[cap]) + 3, near[down] ? topOf(near[down]) + 1 : y0))};
  }

  // What a PDF's own link leads to, from the name of its target (as LaTeX gives it).
  function kindOf(dest) {
    const name = typeof dest === 'string' ? dest : '';
    return /^(cite|bib)/i.test(name) ? 'ref' : /^(equation|eq|align|gather|ams)/i.test(name) ? 'eq' : /^(sub)?fig/i.test(name) ? 'fig' : /^tab/i.test(name) ? 'table' : null;
  }

  // The words of one entry of a reference list, without its number; "" for what does not look like one.
  function referenceText(lines, r) {
    const own = lines.filter(l => l.y < r.top && l.y > r.bottom && l.x1 > r.left && l.x0 < r.right);
    const text = own.reduce((s, l) => /[a-z]-$/.test(s) && /^[a-z]/.test(l.s) ? s.slice(0, -1) + l.s : s + ' ' + l.s, '').replace(/\s+/g, ' ').trim();
    return own.length < 10 && /\b(1[89]|20)\d\d\b|\b10\.\d{4,}\/|\barxiv\b/i.test(text) ? text.replace(/^(\[[^\]]{1,12}\]|\(?\d{1,3}[.)]|\d{1,3}(?=\s[A-Z]))\s*/, '') : '';
  }

  // The canvas without its white edges.
  function trimmed(work, pad) {
    const w = work.width, h = work.height, d = new Uint32Array(work.getContext('2d').getImageData(0, 0, w, h).data.buffer);
    let l = w, r = -1, t = h, b = -1;
    for (let y = 0; y < h; y++) for (let x = 0, i = y * w; x < w; x++, i++) if (d[i] !== 0xffffffff) { if (x < l) l = x; if (x > r) r = x; if (y < t) t = y; b = y; }
    if (r < 0) return {x: 0, y: 0, w, h};
    l = Math.max(0, l - pad); t = Math.max(0, t - pad);
    return {x: l, y: t, w: Math.min(w, r + pad + 1) - l, h: Math.min(h, b + pad + 1) - t};
  }

  function attach(app, guessedLink) {   // guessedLink(a): the guessed link of an <a>, if it is one
    const box = document.createElement('div'), head = document.createElement('div'), canvas = document.createElement('canvas');
    box.id = 'libraryPreview'; box.hidden = true; head.className = 'libraryPreviewHead';
    box.append(head, canvas); document.body.append(box);
    const add = document.createElement('button'); add.type = 'button'; add.textContent = 'Add to library…';
    add.title = 'Look this reference up and add the paper';
    add.addEventListener('click', () => { const text = add.dataset.text; hide(); try { parent.libraryAddReference?.(window, text); } catch (e) {} });
    let leaving = null, timer = null, turn = 0, over = null, dests = new Map(), texts = new Map();
    app.eventBus.on('documentloaded', () => { dests = new Map(); texts = new Map(); hide(); });

    function hide() { clearTimeout(timer); clearTimeout(leaving); leaving = null; turn++; over = null; box.hidden = true; }
    async function destOf(a) {
      const page = Number(a.closest('.page').dataset.pageNumber), id = a.closest('section').dataset.annotationId;
      if (!dests.has(page)) dests.set(page, app.pdfDocument.getPage(page).then(p => p.getAnnotations()));
      const link = (await dests.get(page)).find(x => x.id === id);
      return link && {dest: link.dest, page, rect: link.rect};
    }
    async function textOf(n) {
      const page = await app.pdfDocument.getPage(n), text = await page.getTextContent();
      return {view: page.view, items: text.items.filter(i => i.str !== undefined)
        .map(i => ({s: i.str, t: i.transform, w: i.width, h: i.height, eol: i.hasEOL, f: i.fontName}))};
    }
    // Old PDFs aim their links up to a page beside the thing: what the text calls it ("Eq. (3)") is
    // looked for near the target. A target with a name ("equation.3") is right to a few lines.
    async function corrected(link, to, kind) {
      const named = window.LibraryGuessedLinks.nameAt(await textOf(link.page), link.rect);
      if (kind === 'ref' && named && named.kind === 'ref') return {to, kind, label: named.label};
      if (!named || kind && (kind !== 'eq' || named.kind !== kind)) return {to, kind};
      const first = Math.max(1, to.page - 1), last = Math.min(app.pdfDocument.numPages, to.page + 1);
      const pages = await Promise.all(Array.from({length: last - first + 1}, (_, i) => textOf(first + i)));
      const at = window.LibraryGuessedLinks.placeOf(pages, named);
      if (!at) return {to, kind: kind || named.kind};
      const place = {...at, page: at.page + first - 1}, view = pages[at.page - 1].view;
      const below = (place.page - to.page) * (view[3] - view[1]) + (to.y == null ? view[3] : to.y) - place.y;
      return kind && (below < -80 || below > 250) ? {to, kind} : {to: place, kind: named.kind, label: named.label};
    }
    async function show(a) {
      const mine = ++turn, doc = app.pdfDocument, guess = guessedLink(a);
      try {
        const link = guess ? null : await destOf(a), dest = link && link.dest;
        let to = guess ? guess.to : dest && await target(doc, dest);
        if (!to || mine !== turn) return;
        let kind = guess ? guess.kind : kindOf(dest), label = guess && guess.label;
        if (!guess) ({to, kind, label} = await corrected(link, to, kind).catch(() => ({to, kind})));
        if (mine !== turn) return;
        const page = await doc.getPage(to.page);
        if (!texts.has(to.page)) texts.set(to.page, linesOf(page).catch(() => []));
        const lines = await texts.get(to.page), r = region(page.view, to, kind, lines, label);
        const sizes = lines.filter(l => l.y < r.top && l.y > r.bottom && l.x1 > r.left && l.x0 < r.right && l.s.length > 15).map(l => l.fs);
        const wide = r.right - r.left, fs = mid(sizes, 0.5) || 10;
        const most = r.picture ? LARGEST : Math.min(LARGEST, Math.max(Math.min(LETTERS / fs, TEXT_WIDTH / wide), SMALLEST / fs));
        const dpr = window.devicePixelRatio || 1;
        const at = a.getBoundingClientRect(), bar = document.querySelector('.toolbar').getBoundingClientRect().bottom;
        const room = at.top - bar, under = innerHeight - at.bottom;   // free space on the screen
        const scale = Math.min(most, Math.min(WIDTH, innerWidth - 20) / wide, Math.min(HEIGHT, Math.max(room, under, 200) - 50) / (r.top - r.bottom));
        const v = page.getViewport({scale: scale * dpr, rotation: 0});
        const [x, y] = v.convertToViewportPoint(r.left, r.top);
        const work = document.createElement('canvas');
        work.width = Math.round((r.right - r.left) * scale * dpr); work.height = Math.round((r.top - r.bottom) * scale * dpr);
        await page.render({canvas: work, viewport: page.getViewport({scale: scale * dpr, rotation: 0, offsetX: -x, offsetY: -y}),
                           annotationMode: 0}).promise;
        if (mine !== turn || !a.isConnected) return;
        const c = trimmed(work, Math.round(8 * dpr));
        canvas.width = c.w; canvas.height = c.h;
        canvas.style.width = c.w / dpr + 'px'; canvas.style.height = c.h / dpr + 'px';
        canvas.getContext('2d').drawImage(work, -c.x, -c.y);
        head.textContent = 'Page ' + to.page + (guess ? ' · ' + guess.name + ' (link guessed from the text)' : '');
        const words = kind === 'ref' || kind == null && !r.picture ? referenceText(lines, r) : '';
        box.classList.toggle('canAdd', !!words);
        if (words) { add.dataset.text = words; head.append(' ', add); }
        box.dataset.region = JSON.stringify({page: to.page, ...r});   // for tests
        box.hidden = false;
        const b = box.getBoundingClientRect();
        box.style.left = Math.max(8, Math.min(at.left - 30, innerWidth - b.width - 8)) + 'px';
        box.style.top = (b.height + 10 < under || under > room
          ? at.bottom + 10 : at.top - b.height - 10) + 'px';
      } catch (e) { /* no preview; the link still works */ }
    }
    document.addEventListener('mouseover', e => {
      const a = e.target.closest && e.target.closest('.annotationLayer .linkAnnotation a');
      if (a === over || box.contains(e.target)) { clearTimeout(leaving); leaving = null; if (a || !box.hidden) return; }
      if (!a && !box.hidden) {   // time to get from the link to the window
        if (!leaving) leaving = setTimeout(hide, 350);
        return;
      }
      hide();
      if (!a || (!guessedLink(a) && !a.closest('[data-internal-link]'))) return;
      over = a;
      a.removeAttribute('title');       // the small window replaces the browser's own label
      timer = setTimeout(() => show(a), WAIT);
    });
    for (const type of ['pointerdown', 'wheel', 'keydown']) document.addEventListener(type, e => { if (e.key !== 'Escape' && !box.contains(e.target)) hide(); }, {capture: true, passive: true});
    window.LibraryPreview.close = () => { const shown = !box.hidden; hide(); return shown; };   // for Esc
    document.addEventListener('mouseleave', hide);
  }
  window.LibraryPreview = {attach, close: () => false};
})();
