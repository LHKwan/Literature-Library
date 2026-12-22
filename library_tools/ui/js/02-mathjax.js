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
  mjWork = mjWork.then(() => MathJax.typesetPromise(nodes)).catch(() => {});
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
// Notes: Markdown (headings, lists, quotes, code, links, **bold**, *italic*) with $...$ and $$...$$ maths.
// A $ that is not maths stays a dollar sign: \$, one in `code`, and prices ($5 and $6: as in Pandoc,
// a closing $ is never followed by a digit, nor preceded by a space unless the opening one has one too).
const DOLLAR = '<span class="nomath">$</span>';
function renderNotes(text) {
  const math = [];
  const keep = m => {
    if (m[0] === '`') return m;
    math.push(m === '\\$' || m === '$' ? DOLLAR : esc(m)); return '\u0000' + (math.length - 1) + '\u0000';
  };
  let src = String(text || '').replace(/\r\n/g, '\n')
    .replace(/^```[\s\S]*?^```|`[^`\n]+`|\\\$|\$\$[\s\S]+?\$\$|\\\[[\s\S]+?\\\]|\\\([\s\S]+?\\\)|\$(?:\s(?:\\.|[^$\\\n`])*\s|(?:\\.|[^$\\\n`])*(?:\\.|[^$\\\n`\s]))\$(?!\d)|\$/gm, keep);
  // an image beside the notes (![caption](images/x.png)); a click opens it in full size
  const image = (all, alt, src) => {
    if (/^[a-z][\w+.-]*:|^[\\/]|\.\.|\\/i.test(src) || !/\.(png|jpe?g|gif|webp)$/i.test(src)) return all;
    alt = alt.replace(/\u0000\d+\u0000/g, '');
    math.push('<a class="noteimg" href="notes/' + src + '" target="_blank" rel="noopener" title="Open in full size"><img src="notes/' + src + '" alt="' + (alt || 'image') + '"></a>');
    return '\u0000' + (math.length - 1) + '\u0000';
  };
  const inline = t => esc(t)
    .replace(/!\[([^\]\n]*)\]\(([^)\s]+)\)/g, image)
    .replace(/`([^`\n]+)`/g, '<code>$1</code>')
    .replace(/\[([^\]\n]+)\]\((https?:\/\/[^)\s]+)\)/g, '<a href="$2" target="_blank" rel="noopener">$1</a>')
    .replace(/\*\*([^*\n]+)\*\*/g, '<strong>$1</strong>')
    .replace(/(^|[\s(])\*([^*\n]+)\*(?=[\s).,;:!?]|$)/g, '$1<em>$2</em>')
    .replace(/(^|[\s(])_([^_\n]+)_(?=[\s).,;:!?]|$)/g, '$1<em>$2</em>');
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
    if (/^\s*[-*+]\s+/.test(line) || /^\s*\d+[.)]\s+/.test(line)) {
      const ordered = /^\s*\d+[.)]\s+/.test(line); const items = [];
      while (i < lines.length && (ordered ? /^\s*\d+[.)]\s+/ : /^\s*[-*+]\s+/).test(lines[i]))
        items.push('<li>' + inline(lines[i++].replace(/^\s*(?:[-*+]|\d+[.)])\s+/, '')) + '</li>');
      out.push((ordered ? '<ol>' : '<ul>') + items.join('') + (ordered ? '</ol>' : '</ul>')); continue;
    }
    if (/^>\s?/.test(line)) {
      const buf = [];
      while (i < lines.length && /^>\s?/.test(lines[i])) buf.push(inline(lines[i++].replace(/^>\s?/, '')));
      out.push('<blockquote>' + buf.join('<br>') + '</blockquote>'); continue;
    }
    const buf = [];
    while (i < lines.length && lines[i].trim() && !/^(#{1,4}\s|```|\s*[-*+]\s|\s*\d+[.)]\s|>)/.test(lines[i])) buf.push(inline(lines[i++]));
    out.push('<p>' + buf.join('<br>') + '</p>');
  }
  return out.join('').replace(/\u0000(\d+)\u0000/g, (_, n) => math[Number(n)]);
}
