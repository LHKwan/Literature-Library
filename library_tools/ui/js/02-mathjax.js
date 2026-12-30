// ---------- MathJax ----------
let mjReady = false; const mjQueue = [];
window.addEventListener('mathjax-ready', () => { defineMacros(CFG.macros); mjReady = true; typeset(mjQueue.splice(0)); });
// The app brings MathJax along; library.html takes it from the internet (cdn.jsdelivr.net). Without
// it, say once why LaTeX shows as typed, the first time there is maths to draw (a quiet note at
// the bottom left, not a toast)
let mjFailed = !!window.mathjaxFailed;
window.addEventListener('mathjax-failed', () => { mjFailed = true; if (mjQueue.length) mathjaxMissing(mjQueue); });
function mathjaxMissing(nodes) {
  if (mathjaxMissing.done || !nodes.some(n => /\$|\\\(|\\\[/.test(n.textContent || ''))) return;
  mathjaxMissing.done = true;
  const note = el('div', {id: 'mjnote', role: 'status'}, 'Maths shows as typed LaTeX: ' + (APP
    ? 'MathJax, which draws it, could not be loaded. Reload the page; if that does not help, copy the folder library_tools/mathjax from the repository again.'
    : 'in this read-only page MathJax, which draws it, is loaded from the internet (cdn.jsdelivr.net) and could not be reached. In the app, maths works offline.'));
  document.body.append(note);
  setTimeout(() => note.remove(), 15000);
}
let mjWork = Promise.resolve();  // one at a time, as MathJax asks for
function typeset(nodes) {
  nodes = (Array.isArray(nodes) ? nodes : [nodes]).filter(Boolean);
  if (!nodes.length) return;
  if (!mjReady) { mjQueue.push(...nodes); if (mjFailed) mathjaxMissing(nodes); return; }
  // Numbered equations: every text has its own numbers and labels. They are forgotten before it is
  // drawn (again), or MathJax calls the label of a text being edited "multiply defined".
  const numbered = nodes.filter(n => /\\label|\\begin\s*\{/.test(n.textContent || ''));
  const plain = nodes.filter(n => !numbered.includes(n));
  if (plain.length) mjWork = mjWork.then(() => MathJax.typesetPromise(plain)).catch(() => {});
  for (const n of numbered) mjWork = mjWork.then(() => { MathJax.texReset(); return MathJax.typesetPromise([n]); }).catch(() => {});
}
// Your own macros (Settings), written as in a LaTeX preamble. Comments and \usepackage lines are
// skipped, so a preamble can be pasted. Returns the definitions that MathJax cannot read.
function macroList(text) {
  return String(text || '').replace(/(^|[^\\])%.*$/gm, '$1').replace(/\\(usepackage|documentclass|RequirePackage)\s*(\[[^\]]*\])?\s*\{[^}]*\}/g, '')
    .split(/(?=\\(?:newcommand|providecommand|renewcommand|def|let|DeclareMathOperator|DeclarePairedDelimiter)(?![a-zA-Z]))/)
    .map(s => s.trim()).filter(Boolean)
    .map(s => s.replace(/^\\providecommand/, '\\newcommand').replace(/^(\\(?:re)?newcommand)\*/, '$1'));
}
function defineMacros(text) {
  const bad = [];
  for (const def of macroList(text)) {
    let ok = /^\\(?:newcommand|renewcommand|def|let|DeclareMathOperator|DeclarePairedDelimiter)/.test(def);
    // a definition draws nothing: anything drawn is an error, or text that is not a definition
    if (ok) try { ok = !/<m(error|i|o|n|text)\b/.test(MathJax.tex2mml(def)); } catch (e) { ok = false; }
    if (!ok) bad.push(def);
  }
  return bad;
}
// Notes: Markdown (headings, nested lists, tables, quotes, code, links, images, **bold**, *italic*, ~~struck~~) with $...$ and $$...$$ maths.
// A $ that is not maths stays a dollar sign: \$, one in `code`, and prices ($5 and $6: as in Pandoc,
// a closing $ is never followed by a digit, nor preceded by a space unless the opening one has one too).
function bracesMatch(text) {
  let depth = 0;
  for (const c of text.replace(/\\[\s\S]/g, '')) { depth += (c === '{') - (c === '}'); if (depth < 0) return false; }
  return !depth;
}
// The other ways to write an image or a link to notes (Obsidian's ![[my figure.png|300]], ![](<my figure.png>),
// [words](Key.md)) as those that renderNotes knows; the same as standard_links in litlib/tex.py.
function standardLinks(text) {
  const safe = path => path.trim().replace(/[ ()]/g, c => '%' + c.charCodeAt(0).toString(16).toUpperCase());
  return text.split(/(`[^`\n]+`)/).map((part, i) => i % 2 ? part : part
    .replace(/!\[\[([^\[\]|#\n]+\.(?:png|jpe?g|gif|webp))(?:\|([^\[\]\n]*))?\]\]/gi, (_, path, alt) => '![' + (/^[0-9x]*$/.test(alt || '') ? '' : alt) + '](' + safe(path) + ')')
    .replace(/(!\[(?:[^\[\]\n]|\[[^\[\]\n]*\])*\]\()(?:<([^<>\n]+)>|((?:[^()\n]|\([^()\n]*\))+?\.(?:png|jpe?g|gif|webp)))\)/gi, (_, start, a, b) => start + safe(a || b) + ')')
    .replace(/\[((?:[^\[\]\n]|\[[^\[\]\n]*\])+)\]\(<?([^()<>\n:]+)\.md>?\)/g, (all, words, name) => {
      try { name = decodeURIComponent(name); } catch (e) { return all; }
      return paperOfKey(name) ? '[[' + name + '|' + words + ']]' : all;
    })).join('');
}
const DOLLAR = '<span class="nomath">$</span>';
// p: the paper, for links to pages of its PDFs ([p. 5](#page=5), see 30-marks.js).
function renderNotes(text, p) {
  const math = [];
  const keep = m => {
    if (m[0] === '`') return m;
    if (/^(\$\$|\\\[)/.test(m) && /\\label\{/.test(m) && !/\\(tag|begin\{(align|alignat|gather|equation|multline|flalign|eqnarray|aligned|gathered)\*?\})/.test(m)) {
      m = '\\begin{equation}' + m.slice(2, -2) + '\\end{equation}';   // a label needs a number to refer to
    }
    if (m.length > 2 && !bracesMatch(m)) {   // MathJax would look for the end in the text that follows
      math.push('<span class="nomath macrobad" title="A brace { or } is missing in this formula">' + esc(m) + '</span>'); return '\u0000' + (math.length - 1) + '\u0000';
    }
    math.push(m === '\\$' || m === '$' ? DOLLAR : esc(m)); return '\u0000' + (math.length - 1) + '\u0000';
  };
  let src = String(text || '').replace(/\r\n/g, '\n')
    .replace(/^```[\s\S]*?^```|`[^`\n]+`|\\\$|\$\$[\s\S]+?\$\$|\\\[[\s\S]+?\\\]|\\\([\s\S]+?\\\)|\$(?!\d[^$\n\\^_={}<>+*\/]*\s[A-Za-z]{3,}\b[^$\n\\^_={}<>+*\/]*\$)(?:\s(?:\\.|[^$\\\n`])*\s|(?:\\.|[^$\\\n`])*(?:\\.|[^$\\\n`\s]))\$(?!\d)|\$(?=[-+=<>~^_\\{])(?:\\.|[^$\\\n`])*?(?:\\.|[^$\\\n`\s])\$(?=\d)|\$(?=[^$\n`]*[\\^_=])(?:\\.|[^$\\\n`])+\s\$(?![\w\\$])|\$/gm, keep);
  const stash = html => { math.push(html); return '\u0000' + (math.length - 1) + '\u0000'; };   // safe from the rules below
  // an image beside the notes (![caption](images/x.png)); a click opens it in full size
  const image = (all, alt, src) => {
    if (/^[a-z][\w+.-]*:|^[\\/]|\.\.|\\/i.test(src) || !/\.(png|jpe?g|gif|webp)$/i.test(src)) return all;
    const caption = alt.trim() ? '<span class="caption">' + alt + '</span>' : '';   // may hold maths
    alt = alt.replace(/\u0000\d+\u0000/g, '');
    return stash('<a class="noteimg" href="notes/' + src + '" target="_blank" rel="noopener" title="Open in full size"><img src="notes/' + src + '" alt="' + (alt || 'image') + '"></a>' + caption);
  };
  const anchor = url => stash('<a href="' + url + '" target="_blank" rel="noopener">');
  const inline = t => esc(standardLinks(t))
    .replace(/!\[((?:[^\[\]\n]|\[[^\[\]\n]*\])*)\]\(([^)\s]+)\)/g, image)
    .replace(/`([^`\n]+)`/g, (_, code) => stash('<code>' + code + '</code>'))
    .replace(LINK_RE, (all, no, name, part, words) => {   // a link to another paper (31-links.js)
      const a = no ? null : linkHtml(name, part, words, !!p);
      return a ? stash(a[0]) + (a[2] === null ? all : words ? words : stash(esc(a[2]))) + stash(a[1]) : all;
    })
    .replace(/\[((?:[^\[\]\n]|\[[^\[\]\n]*\])+)\]\((https?:\/\/(?:[^()\s]|\([^()\s]*\))+)\)/g, (_, words, url) => anchor(url) + words + '</a>')
    .replace(/\[((?:[^\[\]\n]|\[[^\[\]\n]*\])+)\]\((#page=\d+(?:&amp;[^()\s]+)?)\)/g, (_, words, ref) => (p ? stash('<a href="' + esc(pageHref(p, ref.replace(/&amp;/g, '&'))) +
      '" data-page="' + ref + '" title="' + (/&amp;at=/.test(ref) ? 'Show this highlight in the PDF' : 'Show this page of the PDF') + '">') + words + '</a>' : words))
    .replace(/&lt;(https?:\/\/[^\s\u0000]+?)&gt;/g, (_, url) => anchor(url) + stash(url) + '</a>')
    .replace(/(^|[\s(*_~|])(https?:\/\/[^\s\u0000]+)/g, (_, before, url) => {
      let end = /(?:&quot;|&gt;|&lt;|[.,;:!?*_~'])+$/.exec(url); end = end ? end[0] : '';   // punctuation after the address
      url = url.slice(0, url.length - end.length);
      while (url.endsWith(')') && url.split(')').length > url.split('(').length) { url = url.slice(0, -1); end = ')' + end; }
      return before + anchor(url) + stash(url) + '</a>' + end;
    })
    .replace(/~~([^~\n]+)~~/g, '<del>$1</del>')
    .replace(/\*\*([^*\n]+)\*\*/g, '<strong>$1</strong>')
    .replace(/(^|[\s(])\*([^*\n]+)\*(?=[\s).,;:!?<]|$)/g, '$1<em>$2</em>')
    .replace(/(^|[\s(])_([^_\n]+)_(?=[\s).,;:!?<]|$)/g, '$1<em>$2</em>');
  const ITEM = /^(\s*)([-*+]|\d+[.)])\s+(.*)$/, RULE = /^\s{0,3}(?:-\s*){3,}$|^\s{0,3}(?:\*\s*){3,}$/;
  const width = s => s.replace(/\t/g, '    ').length;
  // a list; more deeply indented items go into the item above them, other indented lines continue it
  const list = () => {
    const first = ITEM.exec(lines[i]), depth = width(first[1]), ordered = /\d/.test(first[2]);
    const items = [], from = parseInt(first[2], 10);
    while (i < lines.length) {
      let next = i;
      while (next < lines.length && !lines[next].trim()) next++;   // empty lines between items
      const m = next < lines.length && !RULE.test(lines[next]) && ITEM.exec(lines[next]);
      if (m && width(m[1]) > depth + 1 && items.length) { i = next; items[items.length - 1] += list(); continue; }
      if (m && width(m[1]) >= depth && /\d/.test(m[2]) === ordered) {
        i = next + 1;
        items.push(inline(m[3].replace(/^\[( |x|X)\]\s+/, (_, x) => x === ' ' ? '\u2610 ' : '\u2611 '))); continue;
      }
      if (next === i && !m && items.length && /^\s{2,}\S/.test(lines[i]) && width(/^\s*/.exec(lines[i])[0]) > depth) { items[items.length - 1] += '<br>' + inline(lines[i++].trim()); continue; }
      break;
    }
    const tag = ordered ? 'ol' : 'ul';
    return '<' + tag + (ordered && from !== 1 ? ' start="' + from + '"' : '') + '>' + items.map(t => '<li>' + t + '</li>').join('') + '</' + tag + '>';
  };
  // a table: a line of cells, then |---|:---:|, then more lines of cells
  const isTable = k => lines[k].includes('|') && k + 1 < lines.length && lines[k + 1].includes('|') && /^\s*\|?\s*:?-+:?\s*(\|\s*:?-+:?\s*)*\|?\s*$/.test(lines[k + 1]);
  const cells = line => line.replace(/`[^`]*`|\\\|/g, c => c.replace(/\\?\|/g, '\u0001')).trim().replace(/^\||\|$/g, '').split('|').map(c => c.replace(/\u0001/g, '|').trim());
  const table = () => {
    const head = cells(lines[i]), align = cells(lines[i + 1]).map(c => /^:.*:$/.test(c) ? 'center' : /:$/.test(c) ? 'right' : '');
    const row = (tag, texts) => '<tr>' + head.map((_, k) => '<' + tag + (align[k] ? ' style="text-align:' + align[k] + '"' : '') + '>' + inline(texts[k] || '') + '</' + tag + '>').join('') + '</tr>';
    const rows = [];
    for (i += 2; i < lines.length && lines[i].trim() && lines[i].includes('|'); i++) rows.push(row('td', cells(lines[i])));
    return '<div class="tablebox"><table><thead>' + row('th', head) + '</thead><tbody>' + rows.join('') + '</tbody></table></div>';
  };
  const out = []; const lines = src.split('\n'); let i = 0;
  while (i < lines.length) {
    const line = lines[i];
    if (!line.trim()) { i++; continue; }
    if (/^```/.test(line)) {
      const buf = []; i++;
      while (i < lines.length && !/^```/.test(lines[i])) buf.push(lines[i++]);
      i++; out.push('<pre class="nomath">' + esc(buf.join('\n')) + '</pre>'); continue;
    }
    let m = /^(#{1,4})\s+(.*)$/.exec(line);
    if (m) { out.push('<h' + m[1].length + '>' + inline(m[2]) + '</h' + m[1].length + '>'); i++; continue; }
    if (RULE.test(line)) { out.push('<hr>'); i++; continue; }
    if (ITEM.test(line)) { out.push(list()); continue; }
    if (isTable(i)) { out.push(table()); continue; }
    if (/^>\s?/.test(line)) {
      const buf = [];
      while (i < lines.length && /^>\s?/.test(lines[i])) buf.push(inline(lines[i++].replace(/^>\s?/, '')));
      out.push('<blockquote>' + buf.join('<br>') + '</blockquote>'); continue;
    }
    const buf = [];
    while (i < lines.length && lines[i].trim() && !/^(#{1,4}\s|```|\s*[-*+]\s|\s*\d+[.)]\s|>)/.test(lines[i]) && !(buf.length && (isTable(i) || RULE.test(lines[i])))) buf.push(inline(lines[i++]));
    out.push('<p>' + buf.join('<br>') + '</p>');
  }
  const fill = html => html.replace(/\u0000(\d+)\u0000/g, (_, n) => math[Number(n)]);
  return fill(fill(out.join('')));   // twice: a caption may hold maths
}
