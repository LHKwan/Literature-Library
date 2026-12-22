// Comments made in other PDF programs. pdf.js lists only comments made the way it makes them,
// and shows "January 1, 1970" for those without a date. Here every comment is in the list,
// and one without a date shows none.
(function () {
  'use strict';
  const TYPES = new Set([1, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15]);   // all that can carry a comment
  const LIST_MODE = 16;      // pdf.js's AnnotationEditorType.POPUP: the list of comments is open
  const NO_DATE = new Intl.DateTimeFormat(undefined, {dateStyle: 'long'}).format(0);

  function attach(app) {
    const $ = id => document.getElementById(id);
    const manager = () => app.pdfViewer._layerProperties.annotationEditorUIManager;
    let old = null;          // the document's comments, read once

    app.eventBus.on('documentloaded', () => { old = null; });

    async function add() {
      const doc = app.pdfDocument, list = $('editorCommentsSidebarList');
      if (!doc || !list) return;
      old = old || doc.getAnnotationsByType(TYPES);
      const all = (await old).filter(a => a.contentsObj && a.contentsObj.str && a.contentsObj.str.trim());
      if (app.pdfViewer.annotationEditorMode !== LIST_MODE || app.pdfDocument !== doc) return;
      for (const item of list.querySelectorAll('.libraryOld')) item.remove();
      const ui = manager();
      // pdf.js lists comments that have a "popup" of their own: those are there already
      const listed = [...list.querySelectorAll('.sidebarCommentText')].map(x => x.textContent.trim());
      const extra = all.filter(a => !a.inReplyTo && !ui.isDeletedAnnotationElement(a.id)).filter(a => {
        const i = listed.indexOf(a.contentsObj.str.trim());
        if (i >= 0) listed.splice(i, 1);
        return i < 0;
      });
      if (!extra.length) return;
      list.querySelector('.noComments')?.remove();
      extra.sort((a, b) => a.pageIndex - b.pageIndex || b.rect[3] - a.rect[3]);
      for (const a of extra) list.append(entry(a));
      const n = list.children.length;
      $('editorCommentsSidebarTitle').setAttribute('data-l10n-args', JSON.stringify({count: n}));
      $('editorCommentsSidebarCount').textContent = n;
    }
    function entry(a) {
      const li = document.createElement('li'), top = document.createElement('div'), text = document.createElement('div');
      li.className = 'sidebarComment libraryOld'; li.setAttribute('role', 'button'); li.tabIndex = 0;
      const day = /^D:(\d{4})(\d\d)?(\d\d)?/.exec(a.modificationDate || a.creationDate || '');
      top.className = 'libraryOldTop';
      top.textContent = 'Page ' + (a.pageIndex + 1) + (day ? ' · ' + new Intl.DateTimeFormat(undefined, {dateStyle: 'long'})
        .format(new Date(+day[1], (+day[2] || 1) - 1, +day[3] || 1)) : '');
      text.className = 'sidebarCommentText'; text.textContent = a.contentsObj.str;
      li.append(top, text);
      const go = () => {
        for (const x of li.parentElement.children) x.classList.toggle('selected', x === li);
        app.pdfLinkService.goToXY(a.pageIndex + 1, a.rect[0], a.rect[3], {center: 'both'});
      };
      li.addEventListener('click', go);
      li.addEventListener('keydown', e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); go(); } });
      return li;
    }
    app.eventBus.on('annotationeditormodechanged', ({mode}) => { if (mode === LIST_MODE) add(); });

    // a comment without a date: no date, instead of the first day of computer time
    const clear = () => { for (const t of document.querySelectorAll('.commentPopupTime, .popupDate, .sidebarComment > time'))
      if (t.textContent === NO_DATE) t.textContent = ''; };
    new MutationObserver(clear).observe($('viewerContainer'), {childList: true, subtree: true, characterData: true});
  }
  window.LibraryOldNotes = {attach};
})();
