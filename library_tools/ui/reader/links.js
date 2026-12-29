// Guessed links for PDFs that have none of their own (the authors did not use LaTeX's
// hyperref, or the publisher left links out). From the text of the pages, it finds
//   - equation numbers set to the right of displayed equations, "(3)", "(2.4)", "(A1)";
//   - the numbered reference list, "[12] A. Author, ...";
//   - figure and table captions, "FIG. 3.", "Figure 3:", "TABLE II.";
//   - headings of sections and appendices, "II. METHODS", "2.1 Setup", "Appendix A";
//   - theorems, lemmas, definitions... where they are stated, "Lemma 3.1." (in bold or the like);
// and makes "Eq. (3)", "expression (2.4)", "Eqs. (3)-(5)", "[4, 7-9]", "[12, Theorem 2]",
// "Fig. 3(b)", "Table II", "Sec. III", "Appendix B" and "Lemma 3.1" in the text clickable. Only places it is confident about are linked: a wrong link is worse than none.
//
// Loaded by the reader (library_reader.html) as /reader-links.js; tests: tests/test_reader_links.py.
// Works on pdf.js's text content: guess(pages) with pages = [{view, items}], where each
// item is {s: text, t: transform, w: width, h: height, eol: hasEOL, f: font name}. Returns
// [{page, rect: [x0, y0, x1, y1], to: {page, x, y}, kind, label}] in PDF units (pages from 1).
(function (root) {
  'use strict';

  const LABEL = String.raw`(?:\d{1,3}[a-z]?|\d{1,2}\.\d{1,3}[a-z]?|[A-Z]\.?\d{1,3}[a-z]?|S\d{1,3}[a-z]?)`;
  const LABEL_RUN = new RegExp(String.raw`^\((${LABEL})\)$`);
  const REF_RUN = /^\[(\d{1,4})\]$/;
  // statements numbered in mathematics papers: the words, their abbreviations and plurals
  const THEOREMS = {theorem: /^(theorems?|thms?\.?)$/, lemma: /^(lemmas?|lemmata|lems?\.)$/,
    proposition: /^(propositions?|props?\.)$/, corollary: /^(corollar(y|ies)|cors?\.)$/,
    definition: /^(definitions?|defs?\.|defns?\.)$/, remark: /^(remarks?|rems?\.)$/,
    example: /^examples?$/, conjecture: /^conjectures?$/, assumption: /^assumptions?$/,
    hypothesis: /^hypothes[ie]s$/, claim: /^claims?$/, problem: /^problems?$/,
    question: /^questions?$/, algorithm: /^algorithms?$/, condition: /^conditions?$/};
  const THM_WORD = String.raw`(?:Theorems?|Thms?\.|Lemmas?|Lemmata|Lems?\.|Propositions?|Props?\.|Corollar(?:y|ies)|Cors?\.|Definitions?|Defs?\.|Defns?\.|Remarks?|Rems?\.|Examples?|Conjectures?|Assumptions?|Hypothes[ie]s|Claims?|Problems?|Questions?|Algorithms?|Conditions?)`;
  const THM_NUMBER = String.raw`(?:\d{1,2}(?:\.\d{1,3}){0,2}|[A-Z]\.\d{1,3}(?:\.\d{1,3})?)`;
  const thmKind = word => Object.keys(THEOREMS).find(k => THEOREMS[k].test(word.toLowerCase()));

  // Widths of the printable ASCII characters in Times (in 1/1000 em): where a few characters
  // sit inside a longer piece of text is estimated from them (other characters: 500).
  const WIDTHS = [250,333,408,500,500,833,778,180,333,333,500,564,250,333,250,278,500,500,500,500,500,500,500,500,500,500,278,278,564,564,564,444,921,722,667,667,722,611,556,722,722,333,389,722,611,889,722,722,556,722,667,556,611,722,722,944,722,722,611,333,278,333,469,500,333,444,500,444,500,444,333,500,500,278,278,500,278,778,500,500,500,500,333,389,278,500,500,722,500,500,444,480,200,480,541];
  const charWidth = ch => { const c = ch.charCodeAt(0); return c >= 32 && c < 127 ? WIDTHS[c - 32] : 500; };

  function fontSize(t) { return Math.hypot(t[2], t[3]) || Math.hypot(t[0], t[1]) || 10; }

  // Items of one page as boxes in PDF units; text that is not horizontal is left out.
  function boxes(page) {
    const out = [];
    page.items.forEach((it, i) => {
      const t = it.t;
      if (!it.s || Math.abs(t[1]) > 1e-3 || Math.abs(t[2]) > 1e-3 || t[0] <= 0) return;
      const fs = fontSize(t);
      out.push({i, s: it.s, x0: t[4], x1: t[4] + it.w, y: t[5], fs, eol: it.eol, f: it.f});
    });
    return out;
  }

  // Runs: neighbouring pieces of text on one baseline with (almost) no gap between them.
  function runs(bx) {
    const sorted = bx.filter(b => b.s.trim()).sort((a, b) => (b.y - a.y) || (a.x0 - b.x0));
    const bands = [];
    for (const b of sorted) {
      const band = bands.find(l => Math.abs(l.y - b.y) < 0.3 * Math.min(l.fs, b.fs));
      if (band) band.items.push(b); else bands.push({y: b.y, fs: b.fs, items: [b]});
    }
    const out = [];
    for (const band of bands) {
      band.items.sort((a, b) => a.x0 - b.x0);
      let cur = null;
      for (const b of band.items) {
        if (cur && b.x0 - cur.x1 < 0.25 * b.fs && b.x0 >= cur.x0) {
          cur.s += b.s; cur.x1 = Math.max(cur.x1, b.x1); cur.parts.push(b.i);
        } else {
          cur = {s: b.s, x0: b.x0, x1: b.x1, y: b.y, fs: b.fs, parts: [b.i]};
          out.push(cur);
        }
      }
    }
    return out;
  }

  // Free space to the left and right of a run, among text near its baseline (equations
  // reach above and below their number, so the band is wider than one line).
  function gaps(run, all) {
    let left = Infinity, right = Infinity;
    for (const b of all) {
      if (run.parts.includes(b.i) || !b.s.trim()) continue;
      if (Math.abs(b.y - run.y) > 1.2 * run.fs) continue;
      if (b.x1 <= run.x0 + 0.5) left = Math.min(left, run.x0 - b.x1);
      else if (b.x0 >= run.x1 - 0.5) right = Math.min(right, b.x0 - run.x1);
      else return null;                       // something overlaps the number
    }
    return {left, right};
  }

  // The page's text in reading order, with a map from each character back to its item.
  function pageText(page) {
    let text = '';
    const at = [];                          // at[k] = [item index, character index]
    let prev = null;
    page.items.forEach((it, i) => {
      if (!it.s) { if (it.eol) { text += '\n'; at.push(null); } return; }
      const t = it.t;
      if (prev) {
        const fs = fontSize(t);
        const sameLine = Math.abs(t[5] - prev.t[5]) < 0.3 * fs;
        const gap = t[4] - (prev.t[4] + prev.w);
        if (!prev.eol && (!sameLine || gap > 0.15 * fs) && !/\s$/.test(prev.s) && !/^\s/.test(it.s)) {
          text += sameLine ? ' ' : '\n'; at.push(null);
        }
      }
      for (let c = 0; c < it.s.length; c++) { text += it.s[c]; at.push([i, c]); }
      if (it.eol) { text += '\n'; at.push(null); }
      prev = it;
    });
    return {text, at};
  }

  // Box (PDF units) of characters [a, b) of the page text; null across lines.
  function spanRect(page, pt, a, b) {
    const first = pt.at[a], last = pt.at[b - 1];
    if (!first || !last || first[0] !== last[0] && Math.abs(page.items[first[0]].t[5] - page.items[last[0]].t[5]) > 1) return null;
    const pos = ([i, c], end) => {
      const it = page.items[i];
      let before = 0, all = 0;
      for (let k = 0; k < it.s.length; k++) { const cw = charWidth(it.s[k]); all += cw; if (k < c + (end ? 1 : 0)) before += cw; }
      return it.t[4] + (all ? it.w * before / all : 0);
    };
    const it = page.items[first[0]], fs = fontSize(it.t);
    return [pos(first, false), it.t[5] - 0.25 * fs, pos(last, true), it.t[5] + 0.85 * fs];
  }

  function itemsOf(pt, a, b) {
    const s = new Set();
    for (let k = a; k < b; k++) if (pt.at[k]) s.add(pt.at[k][0]);
    return s;
  }

  // Numbers of a citation such as "4, 7-9, 12" (all of them, ranges filled in).
  function citeNumbers(body) {
    const out = [];
    for (const part of body.split(',')) {
      const m = part.trim().match(/^(\d{1,4})(?:\s*[-–−]\s*(\d{1,4}))?$/);
      if (!m) return null;
      out.push({n: +m[1], at: body.indexOf(part) + part.indexOf(m[1]), len: m[1].length});
      if (m[2]) {
        if (+m[2] <= +m[1] || +m[2] - +m[1] > 60) return null;
        out.push({n: +m[2], at: body.indexOf(part) + part.lastIndexOf(m[2]), len: m[2].length});
      }
    }
    return out;
  }

  function guess(pages) {
    const info = pages.map(p => {
      const bx = boxes(p);
      return {bx, runs: runs(bx), pt: pageText(p), width: p.view[2] - p.view[0], x0: p.view[0]};
    });

    // the usual size of the text (equation numbers have it; those in figures are smaller)
    const sizes = info.flatMap(pg => pg.bx.filter(b => b.s.trim().length > 3).map(b => Math.round(b.fs * 2) / 2)).sort((a, b) => a - b);
    const body = sizes.length ? sizes[Math.floor(sizes.length / 2)] : 10;

    // the font of most of the text (headings and theorem names are in another one)
    const fontChars = new Map();
    for (const pg of info) for (const b of pg.bx) if (b.f) fontChars.set(b.f, (fontChars.get(b.f) || 0) + b.s.length);
    const bodyFont = [...fontChars].sort((a, b) => b[1] - a[1]).map(x => x[0])[0] || null;

    // 1. Equation numbers: "(3)" alone, with wide free space on its left (the equation) and
    //    nothing or a column gap on its right; or (as in many mathematics papers) at the left
    //    edge, with nothing before it and wide free space between it and the equation.
    const eqs = new Map(), labelItems = pages.map(() => new Set());
    info.forEach((pg, p) => {
      for (const r of pg.runs) {
        const m = r.s.trim().match(LABEL_RUN);
        if (!m) continue;
        const g = gaps(r, pg.bx);
        if (!g || r.fs < 0.8 * body) continue;
        const right = g.left >= 1.0 * r.fs && g.right >= 0.8 * r.fs && r.x1 > pg.x0 + 0.3 * pg.width;
        const left = g.left >= 0.8 * r.fs && g.right >= 2 * r.fs && g.right < Infinity;
        if (!right && !left) continue;
        r.parts.forEach(i => labelItems[p].add(i));
        if (!eqs.has(m[1])) eqs.set(m[1], {page: p + 1, x: r.x0, y: r.y + 4 * r.fs});   // tall equations
      }
    });

    // 2. Reference list: "[n]" starting lines, in a run of (nearly) consecutive numbers.
    const cands = [];
    info.forEach((pg, p) => {
      for (const r of pg.runs) {
        const m = r.s.trim().match(/^\[(\d{1,4})\]/);
        if (!m) continue;
        // starts a line (or a column): no text just before it on its baseline
        if (pg.bx.some(b => b.s.trim() && !r.parts.includes(b.i) && Math.abs(b.y - r.y) < 0.3 * r.fs &&
                            b.x1 <= r.x0 + 0.5 && r.x0 - b.x1 < 0.8 * r.fs)) continue;
        const col = r.x0 > pg.x0 + 0.45 * pg.width ? 1 : 0;
        cands.push({n: +m[1], page: p, col, y: r.y, x: r.x0, fs: r.fs, run: r, whole: REF_RUN.test(r.s.trim())});
      }
    });
    cands.sort((a, b) => (a.page - b.page) || (a.col - b.col) || (b.y - a.y));
    const best = cands.map(() => 1), from = cands.map(() => -1);
    for (let i = 0; i < cands.length; i++) {
      for (let j = 0; j < i; j++) {
        const d = cands[i].n - cands[j].n;
        if (d >= 1 && d <= 3 && cands[i].page - cands[j].page <= 1 && best[j] + 1 > best[i]) { best[i] = best[j] + 1; from[i] = j; }
      }
    }
    const refs = new Map(), refItems = pages.map(() => new Set()), entryStarts = pages.map(() => new Set());
    let end = -1;
    best.forEach((v, i) => { if (end < 0 || v > best[end]) end = i; });
    if (end >= 0 && best[end] >= 3) {
      for (let i = end; i >= 0; i = from[i]) {
        const c = cands[i];
        refs.set(c.n, {page: c.page + 1, x: c.x, y: c.y + 2.5 * c.fs});
        if (c.whole) c.run.parts.forEach(k => refItems[c.page].add(k));
        else entryStarts[c.page].add(c.run.parts[0]);
      }
    }
    const lastRef = refs.size ? Math.max(...refs.keys()) : 0;

    // 3. Captions: "FIG. 3." / "FIG. 3 The" / "Figure 3:" / "TABLE II" at the start of a line.
    const figs = new Map(), tabs = new Map();
    info.forEach((pg, p) => {
      const re = /(^|\n)[ \t]*(FIG\.|Fig\.|FIGURE|Figure|TABLE|Table)[ \t\u00a0]*([0-9]{1,2}|[IVX]{1,6})(?:[.:|]|[ \t]*[-–—][ \t]|(?=([ \t]+[(\p{Lu}])))/gu;
      let m;
      while ((m = re.exec(pg.pt.text))) {
        if (m[4] && !/^[A-Z]+\.?$/.test(m[2])) continue;   // without a full stop only in capitals: "FIG. 1 The circuit"
        const a = m.index + m[1].length;
        const r = spanRect(pages[p], pg.pt, a, a + 1);
        if (!r) continue;
        const table = /^t/i.test(m[2]), upper = /^[A-Z]+\.?$/.test(m[2]) && m[2] !== 'Fig.';
        // A figure's caption has the figure, not text, above it ("Fig. 2." can also begin a line
        // of text); captions in capitals (FIG., TABLE) are clear enough.
        const above = pg.bx.some(b => b.s.trim() && b.y > r[1] + 0.9 * (r[3] - r[1]) && b.y < r[3] + 1.6 * (r[3] - r[1]) &&
                                      b.x1 > r[0] && b.x0 < r[0] + 0.3 * pg.width);
        const score = (upper ? 2 : 0) + (above ? 0 : 1);
        if (!table && score === 0) continue;
        const map = table ? tabs : figs, old = map.get(m[3]);
        if (!old || score > old.score) map.set(m[3], {page: p + 1, x: r[0], y: r[3] + 4, score});
      }
    });

    // 4. Headings of sections and appendices, and theorems where they are stated: at the start
    //    of a line and in another font than the text ("Lemma 3.1." in bold), or in capitals.
    //    Without fonts (a PDF that hides them) only headings in capitals count.
    const secs = new Map(), thms = new Map();
    let section = null;
    // the headings listed under "Contents" (without page numbers beside them) give way to the real ones
    const contents = info.findIndex(pg => /(^|\n)[ \t]*(CONTENTS|(Table of )?Contents)[ \t]*(\n|$)/.test(pg.pt.text));
    const addSection = (key, at) => {
      const old = secs.get(key);
      if (old && !(contents >= 0 && old.page > contents && old.page <= contents + 2)) return;
      secs.delete(key); secs.set(key, at);
    };
    // nothing printed just above (headings have extra space before them)
    const spaceAbove = (p, at) => {
      const k = info[p].pt.at[at];
      if (!k) return false;
      const it = pages[p].items[k[0]], fs = fontSize(it.t), x = it.t[4], y = it.t[5];
      return !info[p].bx.some(b => b.s.trim() && b.y > y + 0.5 * fs && b.y < y + 1.9 * fs &&
                                  b.x1 > x && b.x0 < x + 0.3 * info[p].width);
    };
    // running heads and page numbers ("2  J. DOE AND A. ROE") sit in the top and bottom margins
    const inMargin = (p, at) => {
      const k = info[p].pt.at[at], [, y0, , y1] = pages[p].view;
      const y = k ? pages[p].items[k[0]].t[5] : 0;
      return y > y1 - 0.1 * (y1 - y0) || y < y0 + 0.06 * (y1 - y0);
    };
    // a line as wide as the text column (a heading is usually shorter)
    const lineWidth = (p, a, b) => { const r1 = spanRect(pages[p], info[p].pt, a, a + 1), k = info[p].pt.at[b - 1];
      if (!r1 || !k) return 0; const it = pages[p].items[k[0]]; return it.t[4] + it.w - r1[0]; };
    const fullLines = info.map((pg, p) => {
      const ws = [];
      let start = 0;
      for (let i = 0; i <= pg.pt.text.length; i++) if (i === pg.pt.text.length || pg.pt.text[i] === '\n') {
        if (i - start > 30) ws.push(lineWidth(p, start, i));
        start = i + 1;
      }
      ws.sort((x, y) => x - y);
      return ws.length ? ws[Math.floor(ws.length * 0.8)] : Infinity;
    });
    const fullLine = (p, a, b) => lineWidth(p, a, b) > 0.85 * fullLines[p];
    const otherFont = (p, at) => { const k = info[p].pt.at[at]; const f = k && pages[p].items[k[0]].f; return !!(f && bodyFont && f !== bodyFont); };
    info.forEach((pg, p) => {
      const text = pg.pt.text;
      const place = (a, b) => { const r = spanRect(pages[p], pg.pt, a, b); return r && {page: p + 1, x: r[0], y: r[3] + 1.5 * (r[3] - r[1]), order: a}; };
      let m;
      const secRe = /(^|\n)[ \t]*(?:(Appendix|APPENDIX)[ \t]+([A-Z])\b|([IVX]{1,5}|\d{1,2}(?:\.\d{1,2}){0,2}|[A-Z](?:\.\d{1,2}){1,2})\.?[ \t]+(?=[A-Z][A-Za-z]))/g;
      while ((m = secRe.exec(text))) {
        const a = m.index + m[1].length, key = m[3] || m[4], t0 = m.index + m[0].length;
        const end = text.indexOf('\n', t0), rest = text.slice(t0, end < 0 ? undefined : end).trim();
        // a heading: a short line in capitals or in a font of its own, with space above it
        const caps = /^[A-Z][A-Z\s\-:,'’&]{3,}$/.test(rest) || !!m[2] && /^APPENDIX/.test(m[2]);
        const font = otherFont(p, t0) || otherFont(p, a);
        if (key === String(p + 1) && caps) continue;              // "2  J. DOE": a running head
        if (/(\s|\.)\d{1,4}$/.test(rest) || /\.\s?\.\s?\./.test(rest)) continue;   // "2 Methods . . . 5": contents
        if (!(caps || font) || rest.length > 90 || /[.;,-]$/.test(rest) || !spaceAbove(p, a) || inMargin(p, a)) continue;
        if (!caps && !m[2] && fullLine(p, a, end < 0 ? text.length : end)) continue;   // "3. There is..." in a list
        addSection((m[2] ? 'app:' : '') + key, place(a, a + 1));
        if (!m[2]) section = key;
      }
      // subsections lettered within a section ("A. The model" in section II is "II A")
      const subRe = /(^|\n)[ \t]*([A-H])\.[ \t]+(?=[A-Z][a-z])/g;
      while (section && (m = subRe.exec(text))) {
        const a = m.index + m[1].length, t0 = m.index + m[0].length;
        const end = text.indexOf('\n', t0), rest = text.slice(t0, end < 0 ? undefined : end).trim();
        if (!otherFont(p, t0) || rest.length > 90 || /[.;,]$/.test(rest) || !spaceAbove(p, a) || inMargin(p, a)) continue;
        const sectionAt = [...secs].filter(([k, v]) => !k.startsWith('app:') && !k.includes(' ') && v &&
          (v.page < p + 1 || v.page === p + 1 && v.order < a)).pop();
        const key = sectionAt && sectionAt[0] + ' ' + m[2];
        if (key) addSection(key, place(a, a + 1));
      }
      const thmRe = new RegExp(String.raw`(^|\n)[ \t]*(${THM_WORD.replace(/s\?/g, '')}|[A-Z]{4,13})[ \t]+(${THM_NUMBER})(?=[ \t]*(?:[.:]|\(|\n))`, 'g');
      while ((m = thmRe.exec(text))) {
        const kind = thmKind(m[2]);
        if (!kind || /\.$/.test(m[2])) continue;                   // "Lem." is not how one is stated
        const a = m.index + m[1].length;
        if (!otherFont(p, a) && !/^[A-Z]{4,}$/.test(m[2])) continue;
        const key = kind + ' ' + m[3];
        if (!thms.has(key)) thms.set(key, place(a, a + 1));
      }
    });

    // 5. Places in the text that point to them.
    const links = [];
    const add = (p, pg, a, b, to, kind, label) => {
      if (!to) return;
      const r = spanRect(pages[p], pg.pt, a, b);
      if (!r) return;
      if (to.page === p + 1 && Math.abs(to.y - r[3]) < 30 && kind !== 'ref') return;   // the target itself
      links.push({page: p + 1, rect: r, to, kind, label});
    };
    info.forEach((pg, p) => {
      const text = pg.pt.text;
      const skip = (a, b, set) => { for (const i of itemsOf(pg.pt, a, b)) if (set.has(i)) return true; return false; };
      let m;
      // equations: Eq. (3), Eqs. (3) and (4), Eqs. (3)-(5), Equation (2.1); a bare (2.1)
      const eqRe = new RegExp(String.raw`(\b(?:Eqs?|eqs?|Eqns?|eqns?)\.?|\b(?:[Ee]quations?|[Ee]xpressions?|[Rr]elations?|[Ff]ormula[es]?|[Ii]nequalit(?:y|ies)|[Ii]dentit(?:y|ies)))\s*((?:\(${LABEL}\)(?:\s*(?:,|and|or|&|to|[-–—])\s*)?)+)`, 'g');
      // "[24, Eq. (4)]" is an equation of reference 24
      const elsewhere = at => /\[\s*\d{1,4}\s*,[^\]\[]{0,40}$/.test(text.slice(Math.max(0, at - 50), at));
      while ((m = eqRe.exec(text))) {
        // ... or "Eqs. (13)-(15) of Ref. [22]", "Eq. (4) in [7]"
        if (elsewhere(m.index) || /^\s*(of|in|from)\s+(Refs?\.|[Rr]eferences?|\[)/.test(text.slice(m.index + m[0].length, m.index + m[0].length + 20))) continue;
        const start = m.index + m[1].length + (m[0].length - m[1].length - m[2].length);
        const inner = new RegExp(String.raw`\((${LABEL})\)`, 'g');
        let k;
        while ((k = inner.exec(m[2]))) {
          const a = start + k.index;
          if (!skip(a, a + k[0].length, labelItems[p])) add(p, pg, a, a + k[0].length, eqs.get(k[1]), 'eq', k[1]);
        }
      }
      const bare = /\((\d{1,2}\.\d{1,3}[a-z]?)\)/g;
      while ((m = bare.exec(text))) {
        const before = text.slice(Math.max(0, m.index - 20), m.index);
        if (/(Eqs?|eqs?|Eqns?|[Ee]quations?|[Ee]xpressions?|[Rr]elations?|[Ff]ormula[es]?|[Ii]nequalit(y|ies)|[Ii]dentit(y|ies))\.?\s*$|[-–—,]\s*$|(and|or|to)\s*$/.test(before)) continue;   // done above
        if (!skip(m.index, m.index + m[0].length, labelItems[p])) add(p, pg, m.index, m.index + m[0].length, eqs.get(m[1]), 'eq', m[1]);
      }
      // references: [4], [4, 7-9]
      if (refs.size) {
        const citeRe = /\[([\d\s,\-–−]{1,80})\]/g;
        while ((m = citeRe.exec(text))) {
          const nums = citeNumbers(m[1]);
          if (!nums || !nums.length || nums.some(x => !refs.has(x.n) || x.n > lastRef)) continue;
          if (new Set(nums.map(x => x.n)).size < nums.length) continue;       // [3, 2, 2]: not a citation
          // codes [[4, 2, 2]] and [7, 4, 3] codes, intervals [1, 2]... in formulas
          if (text[m.index - 1] === '[' || /[∈=⊂⊆×<>≤≥:]\s*$/.test(text.slice(Math.max(0, m.index - 3), m.index)) || text[m.index + m[0].length] === ']' ||
              /[A-Za-z0-9]/.test(text[m.index + m[0].length] || '') ||            // [1]x: a formula
              /^\s*(codes?\b|-?code)/.test(text.slice(m.index + m[0].length, m.index + m[0].length + 8))) continue;
          if (skip(m.index, m.index + m[0].length, refItems[p])) continue;
          const first = pg.pt.at[m.index];                  // "[12] A. Author" opening an entry
          if (first && first[1] < 3 && entryStarts[p].has(first[0])) continue;
          for (const x of nums) {
            const a = m.index + 1 + x.at;
            add(p, pg, a, a + x.len, refs.get(x.n), 'ref', String(x.n));
          }
        }
      }
      // a place in a reference: [14, Lemma 3.1], [7, Sec. 2], [9, p. 12], [5, (4.1)]
      if (refs.size) {
        const noteRe = /\[(\d{1,4})\s*,\s*(?=[A-Za-z§(])[^\[\]\n]{1,60}\]/g;
        while ((m = noteRe.exec(text))) {
          if (!refs.has(+m[1]) || text[m.index - 1] === '[') continue;
          add(p, pg, m.index + 1, m.index + 1 + m[1].length, refs.get(+m[1]), 'ref', m[1]);
        }
      }
      // sections and appendices: Sec. III, Sections 2 and 3.1, § 4, Appendix B, Apps. A and C
      const after = (k, n) => text.slice(k, k + n);
      const fromRef = k => /^\s*(of|in|from)\s+(Refs?\.|[Rr]eferences?|\[)/.test(after(k, 20));
      if (secs.size) {
        const secRe = /\b(Secs?\.|Sects?\.|Sections?|SECS?\.|SECTIONS?|§§?)\s*((?:(?:[IVX]{1,5}|\d{1,2}(?:\.\d{1,2}){0,2})(?:\s*[A-Z](?![a-z]))?(?:\s*(?:,|and|&|[-–])\s*)?)+)/g;
        while ((m = secRe.exec(text))) {
          if (elsewhere(m.index) || fromRef(m.index + m[0].length)) continue;
          const start = m.index + m[0].length - m[2].length;
          const inner = /([IVX]{1,5}|\d{1,2}(?:\.\d{1,2}){0,2})(?:\s*([A-H])(?![a-z]))?(?![\w.]\d)/g;
          let k;
          while ((k = inner.exec(m[2]))) {
            const sub = k[2] && secs.get(k[1] + ' ' + k[2]);
            add(p, pg, start + k.index, start + k.index + (sub ? k[0].length : k[1].length), sub || secs.get(k[1]), 'section', sub ? k[1] + ' ' + k[2] : k[1]);
          }
        }
        const appRe = /\b(Appendix|Appendices|App\.|Apps\.|APPENDIX)\s*((?:[A-Z](?:\.\d{1,2}){0,2}(?![A-Za-z])(?:\s*(?:,|and|&|[-–])\s*)?)+)/g;
        while ((m = appRe.exec(text))) {
          if (elsewhere(m.index) || fromRef(m.index + m[0].length)) continue;
          const start = m.index + m[0].length - m[2].length;
          const inner = /([A-Z])((?:\.\d{1,2}){0,2})/g;
          let k;
          while ((k = inner.exec(m[2]))) {
            const to = k[2] ? secs.get(k[1] + k[2]) || secs.get('app:' + k[1]) : secs.get('app:' + k[1]);
            add(p, pg, start + k.index, start + k.index + k[0].length, to, 'appendix', k[0]);
          }
        }
      }
      // theorems and the like: Theorem 1.1, Lemmas 3.1 and 3.2, Prop. 4(b)
      if (thms.size) {
        const tRe = new RegExp(String.raw`\b(${THM_WORD})\s*((?:${THM_NUMBER}(?:\([a-z0-9]{1,4}\))?(?:\s*(?:,|and|&|or|[-–])\s*)?)+)`, 'g');
        while ((m = tRe.exec(text))) {
          const kind = thmKind(m[1]);
          if (!kind || elsewhere(m.index) || fromRef(m.index + m[0].length)) continue;
          const start = m.index + m[0].length - m[2].length;
          const inner = new RegExp(String.raw`(${THM_NUMBER})`, 'g');
          let k;
          while ((k = inner.exec(m[2]))) add(p, pg, start + k.index, start + k.index + k[1].length, thms.get(kind + ' ' + k[1]), kind, k[1]);
        }
      }
      // figures and tables: Fig. 3, Figs. 2 and 3(b), Figure 4, Table II
      const figRe = /\b(Figs?\.?|figs?\.|[Ff]igures?|FIGS?\.|[Tt]ables?|TABLES?)\s*((?:(?:\d{1,2}|[IVX]{1,6})(?:\([a-z]\))?(?:\s*(?:,|and|&|[-–])\s*)?)+)/g;
      while ((m = figRe.exec(text))) {
        const map = /^t/i.test(m[1]) ? tabs : figs;
        const start = m.index + m[0].length - m[2].length;
        const inner = /(\d{1,2}|[IVX]{1,6})(?:\([a-z]\))?/g;
        let k;
        while ((k = inner.exec(m[2]))) {
          const a = start + k.index;
          if (/^[a-z]/.test(m[1]) && /^[IVX]/.test(k[1])) continue;    // "a table I made"
          // the caption itself starts a line: leave it alone
          if (/(^|\n)[ \t]*$/.test(text.slice(Math.max(0, m.index - 3), m.index)) && k.index === 0 &&
              /^[.:|]/.test(text.slice(a + k[0].length))) continue;
          add(p, pg, a, a + k[0].length, map.get(k[1]), map === tabs ? 'table' : 'fig', k[1]);
        }
      }
    });
    links.places = {eq: eqs, ref: refs, fig: figs, table: tabs};   // what stands where, by its number
    return links;
  }

  // Where, on these pages, the thing with this number stands: {page, x, y}, or undefined.
  function placeOf(pages, {kind, label}) {
    const found = guess(pages).places[kind];
    return found && (found.get(kind === 'ref' ? +label : label) || found.get(label.replace(/[a-z]$/, '')));
  }

  // Does the PDF already link to places in itself? Then leave it alone (links to web pages,
  // such as arXiv's stamp in the margin, do not count).
  function hasOwnLinks(annotationsPerPage) {
    return annotationsPerPage.some(list => list.some(a => a.subtype === 'Link' && a.dest));
  }

  // What the text under a PDF's own link names, {kind, label}, e.g. {kind: 'eq', label: '3'} for the "3" of "Eq. (3)";
  // null if it is something else. Old PDFs give their targets no names and aim some lines too high.
  function nameAt(page, rect) {
    const pt = pageText(page), [x0, y0, x1, y1] = rect;
    let a = -1, b = -1;
    for (let k = 0; k < pt.at.length; k++) {
      const r = pt.at[k] && /\S/.test(pt.text[k]) && spanRect(page, pt, k, k + 1);
      if (!r || r[1] + r[3] < 2 * y0 || r[1] + r[3] > 2 * y1 || r[0] + r[2] < 2 * x0 || r[0] + r[2] > 2 * x1) continue;
      if (a < 0) a = k;
      b = k + 1;
    }
    if (a < 0) return null;
    const m = [...pt.text.slice(a, b).matchAll(/[\w.]*\w/g)].reverse().find(w => /\d|^[IVXLC]+$/.test(w[0]));   // the whole "Eq. (3)" can be the link
    if (!m) return null;
    a += m.index; b = a + m[0].length;
    while (/[\w.]/.test(pt.text[a - 1] || '')) a--;
    while (/\w/.test(pt.text[b] || '')) b++;
    const label = pt.text.slice(a, b), before = pt.text.slice(Math.max(0, a - 40), a), after = pt.text.slice(b, b + 40);
    const kind = /\[[\d\s,\-\u2010-\u2014]*$/.test(before) && /^[\d\s,\-\u2010-\u2014]*\]/.test(after) && /^\d+$/.test(label) ? 'ref'
      : !new RegExp('^' + LABEL + '$').test(label) ? null
      : /\b(?:Eq|Eqs|Eqn|Eqns|Equations?)\b\.?[\s(),\w.\-\u2010-\u2014]{0,14}\($/i.test(before) && after[0] === ')' ? 'eq'
      : /\b(?:Figs?|Figures?)\b\.?\s*$/i.test(before) ? 'fig' : /\bTables?\s*$/i.test(before) ? 'table' : null;
    return kind && {kind, label};
  }

  const api = {guess, hasOwnLinks, nameAt, placeOf};
  if (typeof module === 'object' && module.exports) module.exports = api;
  else root.LibraryGuessedLinks = api;
})(typeof window !== 'undefined' ? window : globalThis);
