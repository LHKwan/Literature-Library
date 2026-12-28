// ---------- what the search box finds ----------
// Only functions here: the list is drawn before this file runs.

// The text a paper is searched by: without LaTeX commands ("Z2" finds $\mathbb{Z}_2$) and, where
// there are any, also as typed (so that \chi or W^{II} is found). White space is one space, and
// parts are kept on lines of their own so that a phrase never runs from one into the next.
const GREEK = {alpha: 'α', beta: 'β', gamma: 'γ', delta: 'δ', epsilon: 'ε', zeta: 'ζ', eta: 'η', theta: 'θ', iota: 'ι', kappa: 'κ', lambda: 'λ', mu: 'μ',
  nu: 'ν', xi: 'ξ', pi: 'π', rho: 'ρ', sigma: 'σ', tau: 'τ', upsilon: 'υ', phi: 'φ', chi: 'χ', psi: 'ψ', omega: 'ω'};
const GREEK_COMMAND = new RegExp('\\\\(?:var)?(' + Object.keys(GREEK).join('|') + ')(?![a-z])', 'gi');
function searchKey(parts) {
  const tidy = s => fold(s).replace(/\s+/g, ' ').trim();
  const out = [];
  for (const s of parts) {
    if (!s) continue;
    out.push(tidy(plain(s)));
    if (/[\\$^_{]/.test(s)) out.push(tidy(s));
    const greek = String(s).replace(GREEK_COMMAND, (_, name) => GREEK[name.toLowerCase()]);   // ψ finds \psi
    if (greek !== String(s)) out.push(tidy(plain(greek)));
    // a formula is one word, however it was typed: ${\rm Cu O}_2$ is found as CuO2
    if (/\$[^$]*\s[^$]*\$/.test(s)) out.push(tidy(plain(s.replace(/\$([^$]+)\$/g, (_, m) => plain(m).replace(/\s+/g, '')))));
  }
  // umlauts as they are written without them: Schollwoeck finds Schollwöck
  const all = out.join('\n');
  const german = parts.map(s => s && /[äöüøæåÄÖÜØÆÅ]/.test(s) ? tidy(plain(String(s).replace(/[äæÄÆ]/g, 'ae').replace(/[öøÖØ]/g, 'oe')
    .replace(/[üÜ]/g, 'ue').replace(/[åÅ]/g, 'aa'))) : '').filter(Boolean);
  return german.length ? all + '\n' + german.join('\n') : all;
}
// Initials: "S.", "S.R." or "X.-G." -> their letters, else null.
const initialsOf = term => /^(?:\p{L}\.-?)+$/u.test(term) ? term.match(/\p{L}/gu) : null;
// Whether a paper holds every word of the query. Initials belong to the name beside them:
// "White, S. R." and "S. R. White" find Steven R. White, also where the first name is written out.
function holdsAll(p, hay, terms, names) {
  return terms.every((t, i) => {
    if (holds(hay, t)) return true;
    if (!names || !initialsOf(t)) return false;
    let a = i, b = i;
    while (a > 0 && initialsOf(terms[a - 1])) a--;
    while (b < terms.length - 1 && initialsOf(terms[b + 1])) b++;
    const letters = terms.slice(a, b + 1).flatMap(initialsOf), beside = [terms[a - 1], terms[b + 1]].filter(Boolean);
    return (p.authors_list || []).some(person => {
      const family = searchKey([person.family]), given = fold(person.given || '').split(/[\s.\-]+/).filter(Boolean);
      return (!beside.length || beside.some(w => family.includes(w))) && letters.every((c, k) => given[k] && given[k][0] === c);
    });
  });
}
// The years meant by "2015-2018", "2015-", "-2015", ">2015", "<=2015": [first, last], else null.
function yearRange(query) {
  const q = query.replace(/\s+/g, '').replace(/[–—]/g, '-');
  let m = /^(\d{4})?-(\d{4})?$/.exec(q);
  if (m && (m[1] || m[2])) return [Number(m[1] || 0), Number(m[2] || 9999)];
  m = /^([<>≤≥])(=?)(\d{4})$/.exec(q);
  if (!m) return null;
  const y = Number(m[3]), only = m[2] || /[≤≥]/.test(m[1]) ? 0 : 1;
  return /[>≥]/.test(m[1]) ? [y + only, 9999] : [0, y - only];
}
// "PRB 37, 3759" for a paper of the American Physical Society, read from its DOI.
function apsShort(p) {
  const m = /^10\.1103\/(PhysRev|RevModPhys|PRXQuantum)([A-Za-z]*)\.(\d+)\.(\w+)$/i.exec(p.doi || '');
  if (!m) return '';
  const name = /^rev/i.test(m[1]) ? 'RMP' : /^prx/i.test(m[1]) ? 'PRXQuantum' : 'PR' + ({lett: 'L', research: 'R'}[m[2].toLowerCase()] || m[2]);
  return name + ' ' + m[3] + ', ' + m[4] + ' ' + name + '.' + m[3] + '.' + m[4];
}
// An address, "doi:" or a version number around a DOI or arXiv number typed in the box.
function bareId(term) {
  return term.replace(/^(?:https?:\/\/)?(?:www\.|dx\.|export\.)?(?:doi\.org\/|arxiv\.org\/(?:abs|pdf|html)\/)(?=.)/, '').replace(/^doi:(?=.)/, '').replace(/^10\.48550\/(?=arxiv\.)/, '').replace(/^arxiv\.(?=.)/, 'arxiv:')
    .replace(/^((?:arxiv:)?(?:\d{4}\.\d{4,5}|[a-z-]+(?:\.[a-z]{2})?\/\d{7}))(?:v\d+)?(?:\.pdf)?$/, '$1');
}
// An ISBN without its hyphens, and one of 10 characters as one of 13; "" for anything else.
function bareIsbn(text) {
  const code = String(text || '').replace(/[-\s]/g, '').toUpperCase();
  if (/^97[89]\d{10}$/.test(code)) return code;
  if (!/^\d{9}[\dX]$/.test(code)) return '';
  const start = '978' + code.slice(0, 9), sum = [...start].reduce((s, c, i) => s + c * (i % 2 ? 3 : 1), 0);
  return start + (10 - sum % 10) % 10;
}
// The words and "quoted phrases" of a query, folded. Curly quotation marks count as straight
// ones; a phrase whose second mark is still to be typed runs to the end.
function searchTerms(query) {
  const terms = [];
  for (const m of fold(query).matchAll(/"([^"]*)"?|([^\s"]+)/g)) {
    // outside quotes, a comma after a word is not part of it: Anderson, P
    const t = m[1] !== undefined ? m[1].replace(/\s+/g, ' ').trim() : bareId(m[2].replace(/(.)[,;]+$/, '$1'));
    const isbn = /^(?:97[89]-?)?\d[\d-]{8,12}[\dx]$/.test(t) && bareIsbn(t);
    if (isbn) { if (!terms.includes(isbn)) terms.push(isbn); continue; }
    if (t && !terms.includes(t)) terms.push(t);
  }
  return terms;
}
function holds(key, term) {
  if (key.includes(term)) return true;
  const bare = /[\\$^_{]/.test(term) ? plain(term).trim() : '';  // W^{II} typed for a title's W$^{II}$
  return bare.length > 1 && key.includes(bare);
}
// Text with the terms marked, whatever their accents, case or line breaks.
function markTerms(text, terms) {
  let folded = '';
  const at = [];  // position in text of each folded character
  for (let i = 0; i < text.length; i++) {
    const c = /\s/.test(text[i]) ? (folded.endsWith(' ') ? '' : ' ') : fold(text[i]);
    for (const ch of c) { folded += ch; at.push(i); }
  }
  const hit = new Array(text.length).fill(false);
  for (const t of terms) for (let i = folded.indexOf(t); i >= 0; i = folded.indexOf(t, i + t.length))
    for (let k = at[i]; k <= at[i + t.length - 1]; k++) hit[k] = true;
  const out = [];
  for (let i = 0, j; i < text.length; i = j) {
    for (j = i + 1; j < text.length && hit[j] === hit[i]; j++);
    out.push(hit[i] ? el('mark', {}, text.slice(i, j)) : text.slice(i, j));
  }
  return out;
}

async function renameProject() {
  const old = S.project;
  const name = (prompt('New name for the project "' + old + '" (its folder in ' + CFG.papersDir + '/ is renamed too):', old) || '').trim();
  if (!name || name === old) return;
  const j = await act('/api/rename_project', {name: old, to: name}, 'Project renamed');
  if (!j) return;
  S.project = j.name;
  await reload();
}
