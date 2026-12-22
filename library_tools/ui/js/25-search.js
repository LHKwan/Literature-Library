// ---------- what the search box finds ----------
// Only functions here: the list is drawn before this file runs.

// The text a paper is searched by: without LaTeX commands ("Z2" finds $\mathbb{Z}_2$) and, where
// there are any, also as typed (so that \chi or W^{II} is found). White space is one space, and
// parts are kept on lines of their own so that a phrase never runs from one into the next.
function searchKey(parts) {
  const tidy = s => fold(s).replace(/\s+/g, ' ').trim();
  const out = [];
  for (const s of parts) {
    if (!s) continue;
    out.push(tidy(plain(s)));
    if (/[\\$^_{]/.test(s)) out.push(tidy(s));
  }
  return out.join('\n');
}
// The words and "quoted phrases" of a query, folded. Curly quotation marks count as straight
// ones; a phrase whose second mark is still to be typed runs to the end.
function searchTerms(query) {
  const terms = [];
  for (const m of fold(query).matchAll(/"([^"]*)"?|([^\s"]+)/g)) {
    const t = (m[1] !== undefined ? m[1] : m[2]).replace(/\s+/g, ' ').trim();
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
