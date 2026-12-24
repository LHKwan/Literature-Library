// ---------- hover preview ----------
let popTimer = null;
function schedulePop(p, e) {
  clearTimeout(popTimer);
  const x = e.clientX, y = e.clientY;
  popTimer = setTimeout(() => showPop(p, x, y), 380);
}
function showPop(p, x, y) {
  const pop = $('pop');
  const text = p.summary || p.abstract;   // a paper that is not in the library has only an abstract, shown in full
  put(pop, 
    el('div', {class: 'ptitle'}, p.title),
    p.outside ? el('div', {class: 'small muted'}, p.outside) : null,
    p.thumb ? el('img', {src: thumbHref(p.thumb), alt: 'First page'}) : null,
    text ? el('div', {class: 'ptext' + (p.outside ? ' whole' : '')}, text) : null,
    !p.thumb && !text ? el('div', {class: 'small muted'}, p.outside ? 'No abstract found.' : 'No preview available.') : null);
  pop.style.display = 'block';
  const place = () => {
    const w = pop.offsetWidth, h = Math.min(pop.offsetHeight, window.innerHeight - 20);
    let left = x + 18, top = y + 14;
    if (left + w > window.innerWidth - 10) left = Math.max(10, x - w - 18);
    if (top + h > window.innerHeight - 10) top = Math.max(10, window.innerHeight - h - 10);
    pop.style.left = left + 'px'; pop.style.top = top + 'px';
  };
  place();
  const img = pop.querySelector('img'); if (img && !img.complete) img.addEventListener('load', place, {once: true});
  typeset(pop);
}
function hidePop() { clearTimeout(popTimer); $('pop').style.display = 'none'; }
