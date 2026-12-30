// Where a PDF was last left: page, position and zoom, kept with the library (places.json,
// litlib/library/places.py), so it is the same in every browser and on every computer.
// The page also goes into the address of the library page around the reader.
(function () {
  'use strict';
  const SAVE_AFTER = 2500;   // ms without moving

  // pdf.js kept places in this browser before the library did: used while the library has none
  function oldPlace(pdf) {
    try {
      const f = JSON.parse(localStorage.getItem('pdfjs.history')).files.find(x => x.fingerprint === pdf);
      return f && f.page ? {page: f.page, left: parseInt(f.scrollLeft, 10) || 0, top: parseInt(f.scrollTop, 10) || 0, scale: ''} : null;
    } catch (e) { return null; }
  }

  // ask = {id: record id, page: page in the address or 0, reopen: Settings, token: function}
  function attach(app, ask) {
    let pdf = '', now = null, saved = '', ready = false, timer = null, told = 0, sending = null;
    const headers = () => ({'X-Token': ask.token(), 'Content-Type': 'application/json'});

    let placed;   // settled once the PDF is at the place where it opens: only then can it go on to a highlight
    window.readerPlaced = new Promise(done => { placed = done; });
    app.eventBus.on('documentinit', async () => {
      const doc = app.pdfDocument, v = app.pdfViewer;
      pdf = doc.fingerprints[0];
      let place = null;
      if (ask.reopen) {
        try {
          const q = new URLSearchParams({id: ask.id, pdf});
          place = (await (await fetch('/api/place?' + q, {headers: headers()})).json()).place;
        } catch (e) {}
        place = place || oldPlace(pdf);
      }
      if (app.pdfDocument !== doc) return;
      if (place && place.page <= doc.numPages && (!ask.page || ask.page === place.page)) {
        if (place.scale) v.currentScaleValue = place.scale;
        v.scrollPageIntoView({pageNumber: place.page, destArray: [null, {name: 'XYZ'}, place.left, place.top, null],
                              allowNegativeOffset: true, ignoreDestinationZoom: true});
      } else if (ask.page > 1 && ask.page <= doc.numPages) v.currentPageNumber = ask.page;
      placed();
      setTimeout(() => { ready = true; tell(v.currentPageNumber); }, 300);
    });

    function tell(page) {
      if (!ready || page === told) return;
      told = page;
      try { parent.libraryReaderPage?.(window, page); } catch (e) {}
    }
    app.eventBus.on('updateviewarea', ({location}) => {
      if (!location || !pdf) return;
      const v = app.pdfViewer, name = v.currentScaleValue;
      now = {page: location.pageNumber, top: location.top, left: location.left,
             scale: isNaN(name) ? name : String(v.currentScale), pages: v.pagesCount};
      tell(v.currentPageNumber);
      clearTimeout(timer); timer = setTimeout(save, SAVE_AFTER);
    });

    // Returns a promise: the library page waits for it, as removing this frame cancels the request.
    function save() {
      clearTimeout(timer);
      if (!ready || !now || !pdf) return sending;
      const body = JSON.stringify({id: ask.id, pdf, place: now});
      if (body === saved) return sending;
      saved = body;
      sending = fetch('/api/place', {method: 'POST', keepalive: true, headers: headers(), body})
        .then(r => r.text()).catch(() => { saved = ''; });
      return sending;
    }
    window.readerLeaving = save;          // the library page is about to close this reader
    window.addEventListener('pagehide', save);
    document.addEventListener('visibilitychange', () => { if (document.visibilityState === 'hidden') save(); });
  }
  window.LibraryPlace = {attach};
})();
