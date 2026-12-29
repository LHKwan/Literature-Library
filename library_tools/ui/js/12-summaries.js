// ---------- summaries by Gemini or Claude ----------
// The AI chosen in Settings writes them (Gemini with a free key, Claude with an API key); with
// none, the app prepares a prompt for a claude.ai chat and saves the reply pasted back.
const summaryAI = () => aiReady() ? aiLabel(aiReady()) : '';
function claudeSummary(p, all) {
  const who = summaryAI();
  if (!who) { chatSummary(p, all); return; }   // nothing is replaced before Save is pressed there
  if (!all && p.summary && !p.summary_auto && !confirm('Replace this summary with one written by ' + who + '?')) return;
  if (all) {
    const n = DATA.papers.filter(q => q.state === 'ok' && q.summary_auto).length;
    if (!confirm('Have ' + who + ' write the summaries of all ' + n + ' papers whose summary is the start of their abstract?\n\n' +
      (who === 'Gemini' ? 'This is free with your Gemini key. It takes a few seconds per paper, and waits a minute whenever the free limit per minute is reached.'
                        : 'This uses your Anthropic API credits (well under 1 US cent per paper) and takes a few seconds per paper.'))) return;
  }
  const job = {type: 'summarize', ids: all ? 'placeholders' : [p.id]};
  startJob(job, who + ' is writing ' + (all ? 'the summaries' : 'the summary'));
}
// Split a reply for several papers ("=== key" before each summary) into summaries.
function splitReply(text, papers) {
  const byKey = new Map(papers.map(x => [x.key.toLowerCase(), x.id]));
  const found = new Map(), unknown = []; let id = null, lines = [];
  const flush = () => { const t = lines.join('\n').trim(); if (id && t) found.set(id, bareSummary(t)); };
  for (const line of text.replace(/\r/g, '').split('\n')) {
    const m = line.match(/^\s*[#*_\s]*={3,}\s*[*_]*\s*([^\s=*_][^*_]*?)\s*[*_]*\s*$/);
    if (m) {
      flush(); lines = [];
      const key = m[1].replace(/\s*:$/, '');   // "=== Bloch2008:"
      id = byKey.get(key.toLowerCase()) || null; if (!id) unknown.push(key);
    }
    else if (!/^\s*```/.test(line)) lines.push(line);
  }
  flush();
  return Object.assign([...found].map(([pid, summary]) => ({id: pid, summary})), {unknown});
}
// The reply without what a chat puts around the summary: "Sure! Here is the summary:", "**Summary:**",
// the > of a quotation, and "I hope this helps! Would you like a longer one?" at the end.
function bareSummary(text) {
  const inner = bareStart(noRules(bareStart(text)));
  const quoted = /^>/.test(inner) ? bareStart(inner.replace(/^[ \t]*>[ \t]?/gm, '')) : inner;
  const end = /(?:^|\n|[.!?:)*”"]\s)\s*[*_]*(?:(?:i\s+)?hope\s+(?:this|that)\s+helps|let me know (?:if|whether|what)|would you like\b|do you want me to\b|want (?:me to|a|an|it)\b[^\n?]*\?\s*$|feel free to\b|if you(?:['\u2019]d| would)? (?:like|want|prefer|need)\b[^\n]*\b(?:i can|i could|let me|just))/i.exec(quoted);
  if (!end || quoted.length - end.index > 400 || !quoted.slice(0, end.index + 1).trim()) return noRules(quoted);
  return noRules(quoted.slice(0, end.index + (/^\n/.test(end[0]) ? 0 : 1)));
}
// without the --- lines before and after it
const noRules = text => text.replace(/^(?:\s*[-*_]{3,}[ \t]*(?:\n|$))+|(?:(?:^|\s)\s*[-*_]{3,}\s*)+$/g, '').trim();
function bareStart(text) {
  return text.trim().replace(/^(?:(?:sure|certainly|of course|absolutely)\b[^\n:]*?[!.,]\s*)?(?:here(?:['\u2019]s| is)\b[^\n:]*\bsummary\b[^\n:]*:\s*)/i, '')
    .replace(/^(?:sure|certainly|of course|absolutely)\b[^\n:]{0,60}:[ \t]*\n/i, '').replace(/^(?:sure|certainly|of course|absolutely)[!.]\s*/i, '')
    .replace(/^[#*_\s]*summary[*_\s]*:[*_]*\s*/i, '').replace(/^#+\s*summary\s*\n+/i, '').trim();
}
const chatReplies = new Map();   // what was pasted into a summary window closed before saving
async function chatSummary(p, all) {
  const j = await act('/api/summary_prompt', {ids: all ? 'placeholders' : [p.id]});
  if (!j) return;
  const many = j.papers.length > 1;
  const size = Math.round(j.prompt.length / 1000) + 'k characters';
  const status = el('span', {class: 'small muted'});
  const copy = async () => { status.textContent = (await copyText(j.prompt)) ? 'Copied ✓' : 'Could not copy: try again'; };
  const ta = el('textarea', {rows: many ? 12 : 6, placeholder: many
    ? 'Paste Claude’s whole reply here (a line “=== key” comes before each summary)' : 'Paste Claude’s reply here'});
  const preview = el('div', {class: many ? 'small' : 'rendered'});
  // how the pasted summary will look: shown once there is one
  const shown = el('div', {style: 'margin-top:8px', hidden: true}, many ? null : el('div', {class: 'lbl'}, 'Preview'), preview);
  const save = el('button', {class: 'primary', disabled: true}, many ? 'Save summaries' : 'Save summary');
  const start = text => text.replace(/\s+/g, ' ').trim().slice(0, 200);
  const isPrompt = () => !!ta.value.trim() && start(ta.value) === start(j.prompt);   // pasted before Claude's reply was copied
  const own = () => bareSummary(ta.value.replace(/^\s*[#*_\s]*={3,}[^\n]*(?:\n|$)/, ''));   // without a line "=== key"
  const parse = () => isPrompt() ? [] : many ? splitReply(ta.value, j.papers) : own() ? [{id: j.papers[0].id, summary: own()}] : [];
  // the end of a reply that was cut off: a sentence without its full stop
  const cutOff = found => !!found.length && /[\p{L}\d,;:(-]$/u.test(found.at(-1).summary.trim());
  const CUT = 'The last summary stops in the middle of a sentence: check that the whole reply was copied.';
  let timer = null;
  const which = many ? 'all' : p.id;
  ta.addEventListener('input', () => {
    if (ta.value.trim()) chatReplies.set(which, ta.value); else chatReplies.delete(which);
    clearTimeout(timer);
    timer = setTimeout(() => {
      const found = parse(); save.disabled = !found.length; shown.hidden = !ta.value.trim();
      if (isPrompt()) {
        put(preview, 'This is the prompt, not Claude’s reply. Send it to Claude first, then copy the reply and paste it here.');
      } else if (many) {
        const got = new Set(found.map(x => x.id)), missing = j.papers.filter(x => !got.has(x.id)).map(x => x.key);
        save.textContent = 'Save ' + plural(found.length, 'summary', 'summaries');
        put(preview, ta.value.trim() ? found.length + ' of ' + j.papers.length + ' summaries found' +
          (missing.length ? '; missing: ' + missing.slice(0, 8).join(', ') + (missing.length > 8 ? ', …' : '') + ' (ask Claude for these, then save again)' : '.') +
          ((found.unknown || []).length ? ' Left out, as no paper here has this key: ' + found.unknown.slice(0, 8).join(', ') + '.' : '') + (cutOff(found) ? ' ' + CUT : '') : '');
      } else {
        preview.innerHTML = renderNotes(own()); typeset(preview);
        const other = [...ta.value.matchAll(/^[\s#*_]*={3,}\s*([^\s=*]+)/gm)].map(m => m[1].replace(/:$/, '')).find(k => k.toLowerCase() !== String(j.papers[0].key).toLowerCase());
        if (cutOff(found)) preview.prepend(el('p', {class: 'small', style: 'color:var(--danger)'}, CUT));
        if (other) preview.prepend(el('p', {class: 'small', style: 'color:var(--danger)'}, 'This reply has a line for another paper (' + other + '). Check that it is about ' + j.papers[0].key + '.'));
      }
    }, 200);
  });
  save.addEventListener('click', async () => {
    const found = parse(); if (!found.length) return;
    const r = await act('/api/set_summaries', {items: found}, 'Saved ' + plural(found.length, 'summary', 'summaries'));
    if (r) { chatReplies.delete(which); closeModal(); await reload(); }
  });
  openModal(many ? 'Summaries from claude.ai' : 'Summary from claude.ai', el('div', {},
    many ? null : el('p', {class: 'forpaper'}, el('b', {}, p.title), el('span', {class: 'muted'}, ' (' + [p.authors, p.year].filter(Boolean).join(', ') + ')')),
    el('ol', {class: 'steps'},
      el('li', {}, 'The prompt ', many ? '(' + j.papers.length + ' papers, ' + size + ')' : '(' + size + ')',
        ' is on your clipboard. ', el('button', {class: 'link', onclick: copy}, 'Copy again'), ' ', status),
      el('li', {}, 'Paste it into a new chat on ', el('a', {href: 'https://claude.ai/new', target: '_blank', rel: 'noopener'}, 'claude.ai'), ' and send it.'),
      el('li', {}, 'Copy Claude’s reply (the copy button under it) and paste it below.')),
    ta, shown,
    el('p', {class: 'hint'}, (!many && p.summary && !p.summary_auto ? 'Saving replaces the present summary. ' : '') + 'With a Gemini key (free) or an Anthropic API key the app does this in one click: see Settings.')),
    [el('button', {onclick: closeModal}, 'Cancel'), save], many);
  if (chatReplies.has(which)) { ta.value = chatReplies.get(which); ta.dispatchEvent(new Event('input')); }
  await copy();
  ta.focus();
}

async function trashFile(p, f) {
  const n = f.marks || 0;
  const marked = !annotated(f) ? '' : 'This copy has ' + (n ? plural(n, 'annotation') : 'annotations') +
    ' (highlights, comments or drawings). They go to the trash with it.\n\n';
  const only = p.files.length > 1 ? '' : p.stays ? 'The paper stays in your library, without a PDF.\n\n'
    : 'It is the only PDF of this paper, so the paper leaves the list with it. In the Removed tab, "Keep entry without PDF" brings the paper back.\n\n';
  if (!confirm('Move "papers/' + inPapers(f) + '" to the trash?\n\n' + marked + only + 'Nothing is deleted yet: you can restore it or delete it for good in the Removed tab.')) return;
  if (await act('/api/trash', {id: p.id, sha1: f.sha1, folder: f.folder, name: f.name}, 'Moved to the trash')) reload();
}
