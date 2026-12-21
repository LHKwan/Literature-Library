// ---------- start: draw the page ----------
prepare(DATA);
setupHeader();
renderAll();
openFromAddress();
window.addEventListener('hashchange', () => { if (!reader) openFromAddress(); });
