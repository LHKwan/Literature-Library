// Highlighting that follows the lines of text. pdf.js draws a freehand band when a drag starts
// beside the letters (between two lines, or just before a line). Near text, the drag now
// selects the text instead, as if it had started on the letters; elsewhere (on a figure) the
// freehand band is still there.
(function () {
  'use strict';
  const HIGHLIGHT = 9;       // pdf.js's AnnotationEditorType.HIGHLIGHT

  // The letters of a page's text layer: one box for each piece of text.
  function pieces(layer) {
    const out = [], walk = document.createTreeWalker(layer, NodeFilter.SHOW_TEXT);
    for (let n = walk.nextNode(); n; n = walk.nextNode()) {
      if (!n.data.trim()) continue;
      const r = n.parentElement.getBoundingClientRect();
      if (r.width && r.height) out.push({node: n, r});
    }
    return out;
  }
  const outside = (v, a, b) => v < a ? a - v : v > b ? v - b : 0;
  // The piece nearest to a point: the line first, then the place on it.
  function nearest(all, x, y) {
    let best = null, least = Infinity;
    for (const p of all) {
      const d = 4 * outside(y, p.r.top, p.r.bottom) + outside(x, p.r.left, p.r.right);
      if (d < least) { least = d; best = p; }
    }
    return best;
  }
  // The position between two letters of a piece that is nearest to x.
  function offsetAt(p, x) {
    const range = document.createRange(), n = p.node.data.length;
    let lo = 0, hi = n;
    while (lo < hi) {        // the first letter whose middle is to the right of x
      const mid = (lo + hi) >> 1;
      range.setStart(p.node, mid); range.setEnd(p.node, mid + 1);
      const r = range.getBoundingClientRect();
      if ((r.left + r.right) / 2 < x) lo = mid + 1; else hi = mid;
    }
    return lo;
  }

  // pdf.js highlights a selection only within one page. Over a page break, each page's part
  // of the selection becomes a highlight of its own.
  // What a page break puts between two halves of a sentence is left out: footnotes (in smaller letters) and page
  // numbers at the foot of the first page, the running head of the next one.
  function sentence(all, box, first, last) {
    const size = all.map(p => p.r.height).sort((a, b) => a - b)[all.length >> 1], out = [...all];
    while (!last && out.length > 1) {
      const p = out.at(-1), above = out.slice(0, -1).filter(q => q.r.bottom <= p.r.top + 2 && q.r.right > p.r.left && q.r.left < p.r.right).map(q => q.r.bottom);
      const alone = p.r.top > box.top + 0.85 * box.height && above.length && p.r.top - Math.max(...above) > 0.8 * size;
      if (p.r.height > 0.9 * size && !alone) break;
      out.pop();
    }
    while (!first && out.length > 1) {
      const p = out[0], line = out.filter(q => Math.abs(q.r.bottom - p.r.bottom) < 0.5 * size), below = out.filter(q => q.r.top >= p.r.bottom - 2);
      if (p.r.top > box.top + 0.15 * box.height || !below.length || Math.min(...below.map(q => q.r.top)) - p.r.bottom < 0.8 * size) break;
      out.splice(0, out.length, ...out.filter(q => !line.includes(q)));
    }
    return out;
  }
  function pageParts() {
    const sel = getSelection();
    if (!sel || sel.isCollapsed || !sel.rangeCount) return [];
    const all = sel.getRangeAt(0), out = [];
    const layers = [...document.querySelectorAll('.textLayer')].filter(l => all.intersectsNode(l));
    for (const layer of layers) {
      const here = pieces(layer).filter(p => all.intersectsNode(p.node));
      const texts = (here.length ? sentence(here, layer.getBoundingClientRect(), layer === layers[0], layer === layers.at(-1)) : here).map(p => p.node);
      if (!texts.length) continue;
      const first = texts[0], last = texts.at(-1), part = document.createRange();
      part.setStart(first, first === all.startContainer ? all.startOffset : 0);
      part.setEnd(last, last === all.endContainer ? all.endOffset : last.data.length);
      if (part.toString().trim()) out.push({layer, part});
    }
    return out;
  }
  const choose = r => getSelection().setBaseAndExtent(r.startContainer, r.startOffset, r.endContainer, r.endOffset);
  function overPages(ui) {
    const one = ui.highlightSelection.bind(ui), boxes = ui.getSelectionBoxes.bind(ui);
    const each = (parts, how, comment) => parts.forEach(({part}, i) => { choose(part); one(how, comment && i === parts.length - 1); });
    ui.highlightSelection = (how = '', comment = false) => {
      const parts = pageParts();
      if (parts.length < 2) { if (parts.length) choose(parts[0].part); one(how, comment); return; }
      if (ui.getMode() === HIGHLIGHT) each(parts, how, comment);
      else ui.switchToMode(HIGHLIGHT, () => { ui.showAllEditors('highlight', true, true); each(parts, how, comment); });
    };
    // where the floating "highlight" button goes: at the part on the page where the selection began
    ui.getSelectionBoxes = layer => {
      const found = boxes(layer), parts = found || !layer ? [] : pageParts();
      const here = parts.find(p => p.layer === layer);
      if (!here) return found;
      const sel = getSelection(), was = [sel.anchorNode, sel.anchorOffset, sel.focusNode, sel.focusOffset];
      choose(here.part);
      const some = boxes(layer);
      sel.setBaseAndExtent(...was);
      return some;
    };
  }

  function attach(app) {
    app.eventBus.on('annotationeditoruimanager', e => { if (e.uiManager) overPages(e.uiManager); });
    // a drag that ends over the colours of the highlighter ends on the text below them
    document.addEventListener('pointerdown', e => {
      if (!e.target.closest || !e.target.closest('.textLayer') || !app.pdfViewer || app.pdfViewer.annotationEditorMode !== HIGHLIGHT) return;
      document.body.classList.add('libraryDragging');
      const done = new AbortController();
      for (const end of ['pointerup', 'pointercancel', 'blur']) window.addEventListener(end, ev => { if (ev.type === 'blur' && ev.target !== window) return; done.abort(); setTimeout(() => document.body.classList.remove('libraryDragging')); },
        {capture: true, signal: done.signal});
    }, true);
    document.addEventListener('pointerdown', e => {
      if (e.button !== 0 || e.ctrlKey || !app.pdfViewer || app.pdfViewer.annotationEditorMode !== HIGHLIGHT) return;
      const t = e.target, layer = t.closest && t.closest('.textLayer');
      if (!layer || (t !== layer && !t.classList.contains('endOfContent'))) return;   // on a letter: pdf.js does it
      const all = pieces(layer), from = nearest(all, e.clientX, e.clientY);
      if (!from) return;
      const line = from.r.height;
      if (outside(e.clientY, from.r.top, from.r.bottom) > 0.8 * line || outside(e.clientX, from.r.left, from.r.right) > 2.5 * line) return;
      e.stopPropagation();   // no freehand band
      const at = offsetAt(from, e.clientX), stop = new AbortController(), on = {capture: true, signal: stop.signal};
      window.addEventListener('mousedown', ev => ev.preventDefault(), {...on, once: true});
      window.addEventListener('pointermove', ev => {
        const to = nearest(all, ev.clientX, ev.clientY);
        getSelection().setBaseAndExtent(from.node, at, to.node, offsetAt(to, ev.clientX));
      }, on);
      // pdf.js turns the selection into a highlight when the button is released
      for (const end of ['pointerup', 'pointercancel', 'blur']) window.addEventListener(end, () => stop.abort(), on);
    }, true);
  }
  window.LibraryHighlighter = {attach};
})();
