// ---------- start: draw the page ----------
prepare(DATA);
setupHeader();
renderAll();
openFromAddress();
if (APP) { watchCurrent(); watchDaily(); }
