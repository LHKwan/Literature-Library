// The highlights and comments in the PDF, for copying them into the notes one at a time: the list
// that the library page shows (ui/js/30-marks.js), and "To notes" beside a selected highlight.
(function () {
  'use strict';
  const TYPES = new Set([1, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15]);   // all that can carry a comment
  const ON_TEXT = new Set([9, 10, 11, 12]);                                 // highlight, underline, squiggly, strike-out
  const LIGATURES = {'\ufb00': 'ff', '\ufb01': 'fi', '\ufb02': 'fl', '\ufb03': 'ffi', '\ufb04': 'ffl', '\ufb05': 'st', '\ufb06': 'st'};
  // old TeX files hold an accent as a letter of its own, before the letter it belongs to
  const ACCENTS = {'\u00a8': '\u0308', '\u00b4': '\u0301', '\u02c6': '\u0302', '\u02dc': '\u0303', '\u02c7': '\u030c'};
  // and joined letters as their places in the font (OT1 and T1), where the PDF does not say what they mean
  const IN_FONT = ['ff', 'fi', 'fl', 'ffi', 'ffl'];
  const written = s => s.replace(/(?<=\p{L})[\x0b-\x0f\x1b-\x1f]|[\x0b-\x0f\x1b-\x1f](?=\p{L})/gu, c => IN_FONT[(c.charCodeAt(0) - 11) % 16])
    .replace(/[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]/g, '');
  const plain = s => String(s || '').replace(/\s+/g, ' ').trim();

  function compound(a, b, page) {
    const p = page.toLowerCase(), two = (a + ' ' + b).toLowerCase();
    return p.includes((a + '-' + b).toLowerCase()) || Math.min(a.length, b.length) > 3 && new RegExp('(?<![\\p{L}\\d])' + two + '(?!\\p{L})', 'u').test(p);
  }
  // The marked words as one line. A word broken at the end of a line is joined again; the hyphen
  // stays when the page also has the word with one ("late-time"), or as two words ("black hole").
  function oneLine(text, page) {
    return plain(written(text).replace(/[\ufb00-\ufb06]/g, c => LIGATURES[c])
      .replace(/([\u00a8\u00b4\u02c6\u02dc\u02c7])(\p{L})/gu, (all, a, l) => { const one = (l + ACCENTS[a]).normalize('NFC'); return one.length === 1 ? one : all; })
      .replace(/([\p{L}\d]+)[-\u2010\u00ad]\n\s*(\p{Ll}+)/gu, (_, a, b) => compound(a, b, page) ? a + '-' + b : a + b)
      .replace(/(\p{L}\u2013)\n\s*(?=\p{L})/gu, '$1')
      .replace(/(\p{L}[-\u2010])\n\s*(?=[\p{Lu}\d])/gu, '$1'));   // "Bose-" over "Einstein"
  }
  // The words under a mark, from the pieces of text on the page: for PDFs whose text is inside a
  // form, where pdf.js finds none. Within a piece, letters are taken to be equally wide.
  const quads = a => a.quadPoints ? [...Array(a.quadPoints.length / 8).keys()].map(i => Array.from(a.quadPoints.slice(8 * i, 8 * i + 8)))
      .map(v => [Math.min(v[0], v[2], v[4], v[6]), Math.min(v[1], v[3], v[5], v[7]), Math.max(v[0], v[2], v[4], v[6]), Math.max(v[1], v[3], v[5], v[7])]) : [a.rect];
  function under(a, items) {
    const q = quads(a);
    let out = '', gap = '';
    for (const t of items) {
      if (!t.str && !t.hasEOL) continue;
      const x = t.transform[4], y = t.transform[5] + 0.2 * Math.abs(t.transform[3]), letters = [...(t.str || '')], step = t.width / (letters.length || 1);
      const box = q.filter(b => b[1] < y && y < b[3]);
      const here = letters.filter((_, k) => box.some(b => b[0] < x + (k + 0.5) * step && x + (k + 0.5) * step < b[2])).join('');
      if (here) { out += gap + here; gap = ''; }
      if (out && t.hasEOL) gap = '\n';
    }
    return out;
  }
  // pdf.js also gives the words of a line that a tall mark only touches: keep the lines whose letters it covers.
  function touched(words, a, items) {
    if (!words.includes('\n')) return words;
    // letters and digits only: one of the two texts has "\ufb01" where the other has "fi"
    const squash = s => written(s).normalize('NFKD').replace(/[^\p{L}\p{N}]/gu, ''), lines = [];
    let line = [];
    for (const t of items) { line.push(t); if (t.hasEOL) { lines.push(line); line = []; } }
    const on = [...lines, line].filter(l => under(a, l)).map(l => squash(l.map(t => t.str || '').join('')));
    const kept = words.split('\n').filter(w => on.some(l => l.includes(squash(w)) || (l && squash(w).includes(l))));
    return kept.length ? kept.join('\n') : words;
  }
  // pdf.js leaves out the last letter of a line, and the end of the line with it, when the mark is a hair narrower than
  // the line ("a particula" + "challenge"). They are put back where the words on both sides are those of the page.
  function mended(words, a, items) {
    const lines = [], boxes = quads(a);
    let line = [];
    for (const t of items) { line.push(t); if (t.hasEOL) { lines.push(line); line = []; } }
    const rows = [...lines, line].map(l => l.filter(t => t.str && t.transform)).filter(l => l.length).map(l => {
      const last = l[l.length - 1], size = Math.abs(last.transform[3]), y = last.transform[5] + 0.2 * size, box = boxes.filter(b => b[1] < y && y < b[3]);
      return {text: l.map(t => t.str).join('').trimEnd(), on: box.length > 0, toEnd: box.some(b => Math.abs(b[2] - last.transform[4] - last.width) < 0.6 * size)};
    });
    rows.forEach(({text, on, toEnd}, i) => {
      const next = rows[i + 1];
      if (!on || !toEnd || text.length < 12) return;
      for (let k = 0; k < 4; k++) {
        const left = text.slice(-10 - k, text.length - k), lost = text.slice(text.length - k);
        if (next && next.on) {
          const right = next.text.slice(0, 8);
          if (words.includes(left + right)) { words = words.replace(left + right, () => left + lost + '\n' + right); return; }
        } else if (k && words.endsWith(left)) { words += lost; return; }
      }
    });
    return words;
  }
  // The number of a reference or footnote stands small and high behind a word: it is not part of the
  // sentence. After a single letter or a digit it is an exponent, and stays.
  function withoutNotes(words, items) {
    for (let i = 1; i < items.length; i++) {
      const [t, before] = [items[i], items[i - 1]], size = x => Math.abs(x.transform ? x.transform[3] : 0), number = (t.str || '').trim();
      let line = '';   // what stands before it: the number of a reference, "[252]", is in pieces
      for (let k = i - 1; k >= 0 && k > i - 6 && !items[k].hasEOL; k--) line = (items[k].str || '') + line;
      const cited = /\[[\d,\s\u2013-]+\][.,;:]?$/.test(line);
      const end = cited || (/(?:\p{Ll}{3}|\p{Ll}{2}[.,;:)])$/u.exec(before.str || '') || [])[0];
      if (!end || before.hasEOL || !/^\d{1,3}(?:[,\u2013-]\s?\d{1,3})*$/.test(number) || size(t) > 0.8 * size(before) || t.transform[5] < before.transform[5] + 0.2 * size(before)) continue;
      const lead = (cited ? line : before.str).slice(-12);
      words = words.replace(lead + number, () => lead);
    }
    return words;
  }
  // A highlight over a page break takes the page number with it: a line of its own at the edge of the page.
  function withoutPageNumber(words, items) {
    const height = t => t.transform ? t.transform[5] : 0, solid = items.filter(t => (t.str || '').trim());
    const low = Math.min(...solid.map(height)), high = Math.max(...solid.map(height)), lines = words.split('\n');
    const edge = line => /^\s*\d{1,4}\s*$/.test(line) && solid.some(t => t.str.trim() === line.trim() && (height(t) < low + 3 || height(t) > high - 3));
    while (lines.length > 1 && edge(lines[lines.length - 1])) lines.pop();
    while (lines.length > 1 && edge(lines[0])) lines.shift();
    return lines.join('\n');
  }
  // Whether a mark reaches the end of the page's text, and its beginning: only then can its sentence go on in a mark
  // on the next page. Small print and a lone line at the edge (a running head, a page number) do not count.
  function reaches(a, items, view) {
    const boxes = quads(a), size = t => Math.abs(t.transform[3]), y = t => t.transform[5], x = t => t.transform[4];
    const solid = items.filter(t => t.transform && /\p{L}/u.test(t.str || '')).sort((s, t) => y(t) - y(s));
    let half = solid.reduce((n, t) => n + t.str.length, 0) / 2;
    const usual = ([...solid].sort((s, t) => size(s) - size(t)).find(t => (half -= t.str.length) <= 0) || {transform: [0, 0, 0, 10]}).transform[3];
    const lines = solid.filter(t => size(t) > 0.93 * Math.abs(usual) && Math.abs(t.transform[1]) < 0.1 * size(t)), gap = 1.6 * Math.abs(usual);
    const edge = from => {   // the lines without a lone one at that edge
      const [first, next] = [...new Set(from.map(y))];
      return next !== undefined && Math.abs(first - next) > gap ? from.filter(t => y(t) !== first) : from;
    };
    const body = edge(edge(lines).reverse()), middle = (view[0] + view[2]) / 2, wide = body.filter(t => t.width > 0.25 * (view[2] - view[0]));
    const two = wide.length && wide.filter(t => x(t) < middle - gap && x(t) + t.width > middle + gap).length < 0.2 * wide.length;
    const right = b => two && (b[0] + b[2]) / 2 > middle, side = t => two && x(t) + t.width / 2 > middle;
    const order = [...boxes].sort((b, c) => right(b) - right(c) || c[1] - b[1]), first = order[0], last = order.at(-1);
    return {first, top: first[3],
      toEnd: !body.some(t => side(t) > right(last) || side(t) === right(last) && (y(t) < last[1] - 0.4 * Math.abs(usual) || y(t) < last[3] && x(t) > last[2] + usual)),
      fromStart: !body.some(t => side(t) < right(first) || side(t) === right(first) && (y(t) > first[3] || y(t) > first[1] && x(t) + t.width < first[0] - usual))};
  }
  // How high a mark begins: one that goes from the foot of a column to the top of the next begins at the foot.
  function startsAt(a, middle) {
    const boxes = quads(a), left = boxes.filter(b => b[2] < middle + 20), right = boxes.filter(b => b[0] > middle - 20);
    const crosses = left.length && right.length && left.length + right.length === boxes.length
      && Math.max(...left.map(b => b[3])) < Math.min(...right.map(b => b[1])) - 2 * (left[0][3] - left[0][1]);
    return crosses ? Math.max(...left.map(b => b[3])) : a.rect[3];
  }
  async function read(doc) {
    const all = (await doc.getAnnotationsByType(TYPES)).filter(a => a.rect), marks = [], byId = new Map();
    const text = a => String((a.contentsObj && a.contentsObj.str) || (a.textContent || []).join('\n')).replace(/\r\n?/g, '\n').trim();
    for (const number of [...new Set(all.map(a => a.pageIndex + 1))].sort((a, b) => a - b)) {
      const here = all.filter(a => a.pageIndex + 1 === number), words = new Map();
      const page = await doc.getPage(number), middle = (page.view[0] + page.view[2]) / 2;
      if (here.some(a => ON_TEXT.has(a.annotationType))) {
        for (const a of await page.getAnnotations()) if (a.overlaidText) words.set(a.id, a.overlaidText);
      }
      const bare = here.filter(a => ON_TEXT.has(a.annotationType) && !words.has(a.id));
      let whole = '', items = [];
      if (words.size || bare.length) {
        ({items} = await page.getTextContent());
        for (const a of bare) words.set(a.id, under(a, items));
        for (const a of here) if (words.has(a.id) && !bare.includes(a)) words.set(a.id, touched(mended(words.get(a.id), a, items), a, items));
        for (const [id, w] of words) words.set(id, withoutPageNumber(withoutNotes(w, items), items));
        whole = items.map(t => (t.str || '') + (t.hasEOL ? '\n' : '')).join('');
      }
      const found = [];
      for (const a of here.filter(a => !a.inReplyTo)) {
        const quote = oneLine(words.get(a.id) || '', whole), note = text(a);
        // some programs put the marked words themselves into the comment
        const mark = {page: number, rect: a.rect, quote, note: plain(note) === quote ? '' : note, boxes: quads(a), right: a.rect[0] > middle, top: startsAt(a, middle)};
        if (quote) Object.assign(mark, reaches(a, items, page.view));
        byId.set(a.id, mark); found.push(mark);
      }
      for (const a of here.filter(a => a.inReplyTo)) {   // an answer to a comment goes with it
        const to = byId.get(a.inReplyTo), note = text(a);
        if (to && note) { to.note += (to.note ? '\n' : '') + note; byId.set(a.id, to); }
      }
      found.sort((a, b) => a.right - b.right || b.top - a.top);   // the left column first
      marks.push(...found);
    }
    return marks.filter(m => m.quote || m.note);
  }

  // file: which file is shown; save: writes finished marks into it and leaves the tool on;
  // closeMenus: closes the open menu of a tool
  function attach(app, file, save, closeMenus) {
    const O = window.PDFViewerApplicationOptions, viewer = document.getElementById('viewerContainer');
    let pressed = null;     // the first press of a double-click: when, on what, and the marks before it
    let saved = null;       // the marks of the file as last saved from here (a promise)
    const tell = () => { try { parent.libraryMarksChanged?.(window); } catch (e) {} };
    // What is in the file: pdf.js's open document is still the one from before the last save.
    const fromFile = ({folder, name, sha1} = file()) =>
      open({url: '/papers/' + [...folder.split('/'), name].filter(Boolean).map(encodeURIComponent).join('/') + '?v=' + sha1});
    async function open(what) {
      const task = window.pdfjsLib.getDocument({...what, cMapUrl: O.get('cMapUrl'), cMapPacked: true,
        standardFontDataUrl: O.get('standardFontDataUrl'), wasmUrl: O.get('wasmUrl')});
      try { return await read(await task.promise); } finally { task.destroy(); }
    }
    window.readerMarks = () => {
      if (!app.pdfDocument) return Promise.resolve([]);
      // with automatic saving off: also those not saved yet, which stay out of the file
      if (!window.readerAutoSave() && window.readerFile().dirty) return app.pdfDocument.saveDocument().then(data => open({data}));
      return (saved = saved || read(app.pdfDocument));
    };
    window.readerMarksOf = f => fromFile(f);   // of another PDF of the paper
    app.eventBus.on('documentloaded', () => { saved = null; tell(); });

    // "To notes" beside a selected highlight, text box or drawing
    async function copy(button, id) {
      const editor = app.pdfViewer._layerProperties.annotationEditorUIManager.getEditor(id);
      if (!editor || button.disabled) return;
      button.disabled = true;
      try {
        const page = editor.pageIndex + 1, rect = editor.getPDFRect();
        if (window.readerAutoSave() && !(await save())) return;   // the status in the toolbar says why
        const far = m => m.rect.reduce((sum, v, i) => sum + Math.abs(v - rect[i]), 0);
        const mark = (await window.readerMarks()).filter(m => m.page === page).sort((a, b) => far(a) - far(b))[0];
        await parent.libraryMarkToNotes?.(window, mark && far(mark) < 16 ? mark : null);
      } finally { button.disabled = false; }
    }
    // A double-click on a highlight goes to its quote in the notes. If it has none, the highlight is selected as pdf.js
    // does it, with "To notes" beside it. Text boxes and drawings are opened for editing by a double-click, as before.
    const at = e => {   // the mark under the mouse, the smallest if there are several
      const div = e.target.closest('.page'), view = div && app.pdfViewer.getPageView(Number(div.dataset.pageNumber) - 1);
      if (!view) return () => null;
      const r = div.getBoundingClientRect(), [x, y] = view.viewport.convertToPdfPoint(e.clientX - r.left - div.clientLeft, e.clientY - r.top - div.clientTop);
      const size = m => m.boxes.reduce((sum, b) => sum + (b[2] - b[0]) * (b[3] - b[1]), 0);
      return list => list.filter(m => m.page === view.id && m.boxes.some(b => b[0] - 1 < x && x < b[2] + 1 && b[1] - 1 < y && y < b[3] + 1)).sort((a, b) => size(a) - size(b))[0];
    };
    const highlightAt = e => {   // with the tools off, those made just now can be found only as pdf.js does it, by this class
      const layers = viewer.querySelectorAll('.annotationEditorLayer.nonEditing');
      for (const l of layers) l.classList.add('getElements');
      const found = [e.target, ...document.elementsFromPoint(e.clientX, e.clientY)].map(n => n.closest('.highlightAnnotation, .highlightEditor')).find(Boolean);
      for (const l of layers) l.classList.remove('getElements');
      return found;
    };
    viewer.addEventListener('pointerdown', e => {
      if (!pressed || e.timeStamp - pressed.at > 500) pressed = {at: e.timeStamp, on: !!highlightAt(e), find: at(e), tool: app.pdfViewer.annotationEditorMode > 0, marks: window.readerMarks()};
      else if (!pressed.tool && !e.target.closest('.editToolbar') && highlightAt(e)) e.stopPropagation();   // else pdf.js edits it, see below
    }, true);
    viewer.addEventListener('dblclick', async e => {
      if (e.button || !e.target.closest || e.target.closest('a, button, .editToolbar, #commentPopup, dialog, .freeTextEditor, .inkEditor, .stampEditor, .freeTextAnnotation, .inkAnnotation, .stampAnnotation')) return;
      const under = highlightAt(e), find = at(e), tool = pressed ? pressed.tool : app.pdfViewer.annotationEditorMode > 0;
      if (tool && !(pressed && (pressed.on || pressed.find(await pressed.marks)))) return;   // with the highlighter on, a double-click on plain text highlights that word
      if (under && !tool) e.stopPropagation();   // not into pdf.js's editing yet
      if (window.readerAutoSave() && !(await save())) return;   // a highlight made just now; the status says why not
      const mark = find(await window.readerMarks());
      if (mark && await parent.libraryMarkFind?.(window, mark, !under)) return;
      if (!under || tool) return;
      app.eventBus.on('annotationeditormodechanged', () => setTimeout(closeMenus), {once: true});   // the highlighter's colours could cover "To notes"
      app.eventBus.dispatch('switchannotationeditormode', {source: window, mode: 9, editId: under.dataset.annotationId || under.id, mustEnterInEditMode: true});
    }, true);
    // The buttons beside a mark near the edge of the window would be cut off: moved until they are inside.
    const keepInside = () => {
      const box = viewer.getBoundingClientRect(), right = box.left + viewer.clientWidth;
      for (const bar of viewer.querySelectorAll('[data-main-rotation="0"] .editToolbar')) {
        bar.style.translate = '';
        const r = bar.getBoundingClientRect(), by = r.left < box.left + 4 ? box.left + 4 - r.left : Math.min(0, right - 4 - r.right);
        if (r.width && by) bar.style.translate = by + 'px 0';
      }
    };
    for (const what of ['pointerup', 'focusin']) viewer.addEventListener(what, () => setTimeout(keepInside));
    app.eventBus.on('scalechanging', () => setTimeout(keepInside, 300));
    new MutationObserver(() => {
      for (const buttons of viewer.querySelectorAll('.editToolbar > .buttons')) {
        const editor = buttons.closest('[id^="pdfjs_internal_editor_"]'), bin = buttons.querySelector('.deleteButton');
        if (!editor || !bin || buttons.querySelector('.libraryToNotes')) continue;
        const button = document.createElement('button'), line = document.createElement('div');
        button.type = 'button'; button.className = 'libraryToNotes'; button.tabIndex = 0; button.textContent = 'To notes';
        button.title = 'Copy these words and your comment into your notes, with a link to this page';
        button.addEventListener('click', e => { e.stopPropagation(); copy(button, editor.id); });
        line.className = 'divider';
        bin.before(button, line);
      }
      setTimeout(keepInside);
    }).observe(viewer, {childList: true, subtree: true});

    return {saved: () => { saved = fromFile(); saved.catch(() => { saved = null; }); tell(); }};
  }
  window.LibraryMarks = {attach};
})();
