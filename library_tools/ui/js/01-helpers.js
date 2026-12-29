// ---------- small helpers ----------
function el(tag, attrs, ...kids) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v === null || v === undefined || v === false) continue;
    if (k === 'class') e.className = v;
    else if (k === 'text') e.textContent = v;
    else if (k.startsWith('on')) e.addEventListener(k.slice(2), v);
    else e.setAttribute(k, v === true ? '' : v);
  }
  for (const kid of kids.flat(Infinity)) {
    if (kid === null || kid === undefined || kid === false) continue;
    e.append(kid instanceof Node ? kid : document.createTextNode(String(kid)));
  }
  return e;
}
const $ = id => document.getElementById(id);
// replaceChildren would insert the text "null" for empty slots: drop them first
const put = (node, ...kids) => node.replaceChildren(...kids.flat(Infinity).filter(k => k !== null && k !== undefined && k !== false));
function fold(s) { return (s || '').normalize('NFD').replace(/[ϕϵϑϱϖϰς]/g, c => ({ϕ: 'φ', ϵ: 'ε', ϑ: 'θ', ϱ: 'ρ', ϖ: 'π', ϰ: 'κ', ς: 'σ'}[c])).replace(/[\u0300-\u036f]/g, '')
  .replace(/[\u2100-\u214f\u{1d400}-\u{1d7ff}]/gu, c => c.normalize('NFKC'))   // ℤ is found as Z
  .replace(/[\u2018\u2019\u02bc\u2032\u00b4`]/g, "'").replace(/[\u201c\u201d\u201e\u00ab\u00bb]/g, '"').replace(/[\u2010-\u2014\u2212]/g, '-').toLowerCase()
  .replace(/[\u2070\u00b9\u00b2\u00b3\u2074-\u2079\u2080-\u2089]/g, c => c.normalize('NFKC'))   // CuO₂ is found as CuO2
  .replace(/[øłđıßæœðþħŋŧəƒ]/g, c => ({ø: 'o', ł: 'l', đ: 'd', ı: 'i', ß: 'ss', æ: 'ae', œ: 'oe', ð: 'd', þ: 'th', ħ: 'h', ŋ: 'n', ŧ: 't', ə: 'e', ƒ: 'f'}[c])); }
const cut = (s, n) => s.length > n ? s.slice(0, n - 1).trimEnd() + '…' : s;
const esc = s => String(s).replace(/[&<>"]/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'}[c]));
const enc = path => path.split('/').filter(Boolean).map(encodeURIComponent).join('/');
const inPapers = f => (f.folder ? f.folder + '/' : '') + f.name;   // a PDF's place in the papers folder
const pdfHref = f => enc(CFG.papersDir + '/' + inPapers(f));
const thumbHref = sha1 => enc(CFG.thumbDir) + '/' + sha1 + '.png';
const doiHref = doi => 'https://doi.org/' + encodeURI(doi).replace(/#/g, '%23').replace(/\?/g, '%3F');
const onlineHref = p => p.doi ? doiHref(p.doi) : p.arxiv ? 'https://arxiv.org/abs/' + p.arxiv : (p.url || '');
const paperHref = p => p.files.length ? pdfHref(p.files[0]) : onlineHref(p);
const projectsOf = p => [...new Set([...p.folder_projects, ...p.projects])];
const byId = id => DATA.papers.find(p => p.id === id);
const livePapers = () => DATA.papers.filter(p => p.state !== 'missing');   // all but those in the Removed tab
const plural = (n, one, many) => n + ' ' + (n === 1 ? one : many || one + 's');
const dots = (...parts) => parts.filter(Boolean).join(' · ');   // "Kitaev · 2003 · Ann. Phys.", without what is missing
function toast(msg, ms) {
  // long messages stay longer: about 60 ms a character, at least 2.2 s
  const t = $('toast'); t.textContent = msg; t.classList.add('show');
  clearTimeout(toast.t); toast.t = setTimeout(() => { t.classList.remove('show'); setTimeout(() => { if (!t.classList.contains('show')) t.textContent = ''; }, 300); }, ms || Math.max(2200, String(msg).length * 60));
}
async function copyText(text) {
  try { await navigator.clipboard.writeText(text); return true; } catch (e) {
    const ta = el('textarea', {style: 'position:fixed;opacity:0'}); ta.value = text;
    document.body.append(ta); ta.select(); let ok = false;
    try { ok = document.execCommand('copy'); } catch (e2) {}
    ta.remove(); return ok;
  }
}
