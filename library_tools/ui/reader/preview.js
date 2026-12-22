// Hovering over a link inside the PDF shows the place it leads to (a reference, an equation, a
// figure caption) in a small window, for the PDF's own links and for guessed ones alike.
(function () {
  'use strict';
  const WAIT = 350, WIDTH = 460, HEIGHT = 150;   // ms; CSS pixels

  // Where a PDF's own link leads: {page, x, y} (page from 1, PDF units), or null.
  async function target(doc, dest) {
    const d = typeof dest === 'string' ? await doc.getDestination(dest) : dest;
    if (!Array.isArray(d)) return null;
    const page = Number.isInteger(d[0]) ? d[0] + 1 : (await doc.getPageIndex(d[0])) + 1;
    const kind = d[1] && d[1].name;
    return {page, x: kind === 'XYZ' ? d[2] : kind === 'FitR' ? d[2] : null,
            y: kind === 'XYZ' ? d[3] : kind === 'FitR' ? d[5] : /^FitB?H$/.test(kind) ? d[2] : null};
  }

  // The part of the page to show: from the target down, a column or the page wide.
  function region(view, to, kind) {
    const [x0, y0, x1, y1] = view, w = x1 - x0;
    const top = to.y == null ? y1 : Math.min(y1, Math.max(y0 + 60, to.y + 4));
    let left = to.x == null || kind === 'eq' ? x0 : Math.max(x0, Math.min(to.x - 6, x1 - 60));
    // a target in the right column, or at the start of a line: from there; else the page's width
    const wide = left < x0 + 0.05 * w;
    if (wide) left = x0 + 0.07 * w;
    const width = Math.min(x1 - left, wide ? 0.86 * w : left > x0 + 0.45 * w ? 0.45 * w : 0.62 * w);
    return {left, top, width};
  }

  function attach(app, guessedLink) {   // guessedLink(a): the guessed link of an <a>, if it is one
    const box = document.createElement('div'), head = document.createElement('div'), canvas = document.createElement('canvas');
    box.id = 'libraryPreview'; box.hidden = true; head.className = 'libraryPreviewHead';
    box.append(head, canvas); document.body.append(box);
    let timer = null, turn = 0, over = null, dests = new Map();
    app.eventBus.on('documentloaded', () => { dests = new Map(); hide(); });

    function hide() { clearTimeout(timer); turn++; over = null; box.hidden = true; }
    async function destOf(a) {
      const page = Number(a.closest('.page').dataset.pageNumber), id = a.closest('section').dataset.annotationId;
      if (!dests.has(page)) dests.set(page, app.pdfDocument.getPage(page).then(p => p.getAnnotations()));
      const link = (await dests.get(page)).find(x => x.id === id);
      return link && link.dest;
    }
    async function show(a) {
      const mine = ++turn, doc = app.pdfDocument, guess = guessedLink(a);
      try {
        const dest = guess ? null : await destOf(a);
        const to = guess ? guess.to : dest && await target(doc, dest);
        if (!to || mine !== turn) return;
        const page = await doc.getPage(to.page), r = region(page.view, to, guess && guess.kind);
        const scale = WIDTH / r.width, dpr = window.devicePixelRatio || 1;
        const v = page.getViewport({scale: scale * dpr, rotation: 0});
        const [x, y] = v.convertToViewportPoint(r.left, r.top);
        const work = document.createElement('canvas');
        work.width = Math.round(WIDTH * dpr); work.height = Math.round(HEIGHT * dpr);
        await page.render({canvas: work, viewport: page.getViewport({scale: scale * dpr, rotation: 0, offsetX: -x, offsetY: -y}),
                           annotationMode: 0}).promise;
        if (mine !== turn || !a.isConnected) return;
        canvas.width = work.width; canvas.height = work.height;
        canvas.getContext('2d').drawImage(work, 0, 0);
        head.textContent = 'Page ' + to.page + (guess ? ' · ' + guess.name + ' (link guessed from the text)' : '');
        box.hidden = false;
        const at = a.getBoundingClientRect(), b = box.getBoundingClientRect();
        const bar = document.querySelector('.toolbar').getBoundingClientRect().bottom;
        box.style.left = Math.max(8, Math.min(at.left - 30, innerWidth - b.width - 8)) + 'px';
        box.style.top = (at.bottom + 10 + b.height < innerHeight || at.top - b.height - 10 < bar
          ? at.bottom + 10 : at.top - b.height - 10) + 'px';
      } catch (e) { /* no preview; the link still works */ }
    }
    document.addEventListener('mouseover', e => {
      const a = e.target.closest && e.target.closest('.annotationLayer .linkAnnotation a');
      if (a === over) return;
      hide();
      if (!a || (!guessedLink(a) && !a.closest('[data-internal-link]'))) return;
      over = a;
      a.removeAttribute('title');       // the small window replaces the browser's own label
      timer = setTimeout(() => show(a), WAIT);
    });
    for (const type of ['pointerdown', 'wheel', 'keydown']) document.addEventListener(type, hide, {capture: true, passive: true});
    document.addEventListener('mouseleave', hide);
  }
  window.LibraryPreview = {attach};
})();
