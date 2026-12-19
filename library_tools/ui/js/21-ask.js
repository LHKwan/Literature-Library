// ---------- the reader's Ask tab: questions about the paper ----------
// Answers come from Google's Gemini with a free key (Settings, or pasted here once). When
// Gemini cannot answer (no key, key no longer accepted, free limit used up, no longer free),
// the question and the paper's text can be copied for ChatGPT, Gemini or Claude instead.
const AI_SITES = [
  {name: 'ChatGPT', url: 'https://chatgpt.com/'},
  {name: 'Gemini', url: 'https://gemini.google.com/app'},
  {name: 'Claude', url: 'https://claude.ai/new'},
];
const KEY_PAGE = 'https://aistudio.google.com/apikey';
const geminiKey = () => store.get('geminiKey') || '';
const askHistory = new Map();   // paper id -> [{q, a, model}] while the page is open

function askPane(p, f, notes) {
  const turns = askHistory.get(p.id) || [];
  askHistory.set(p.id, turns);
  const log = el('div', {class: 'asklog'});
  const box = el('textarea', {rows: 3, placeholder: 'Ask about this paper, e.g. "What is the main assumption behind Eq. (3)?"  (Ctrl+Enter)'});
  const sendBtn = el('button', {class: 'primary'}, 'Ask');
  const problem = el('div', {class: 'askproblem', hidden: true});
  const setup = el('div', {class: 'asksetup'});
  const node = el('div', {class: 'ask'}, setup, log, problem,
    el('div', {class: 'askform'}, box, el('div', {class: 'row'}, sendBtn, el('span', {class: 'spacer'}), copyRow())));
  let busy = false;

  function copyRow(lead) {
    return el('span', {class: 'small muted askcopy'}, lead || 'Or ask on: ',
      AI_SITES.map((s, i) => [i ? ' · ' : '', el('button', {class: 'link small', title: 'Copy your question and the paper\u2019s text, then open ' + s.name + ' to paste them (Ctrl+V)',
        onclick: () => copyFor(s)}, s.name)]));
  }
  async function copyFor(site) {
    let text;
    try { text = (await api('/api/ask_prompt', {id: p.id, sha1: f ? f.sha1 : '', question: box.value})).text; }
    catch (e) { toast(e.message); return; }
    const copied = await copyText(text);
    const win = window.open(site.url, '_blank');
    if (win) { try { win.opener = null; } catch (e) {} }
    toast(!copied ? 'Copying was blocked by the browser' :
          win ? 'Copied: paste it into ' + site.name + ' with Ctrl+V' : 'Copied: open ' + site.name + ' and paste it with Ctrl+V');
  }
  function showSetup() {
    if (geminiKey()) { put(setup); return; }
    const input = el('input', {type: 'password', placeholder: 'Paste your Gemini key here', autocomplete: 'off', style: 'flex:1'});
    const save = el('button', {onclick: () => { if (input.value.trim()) { store.set('geminiKey', input.value.trim()); toast('Key saved in this browser'); showSetup(); box.focus(); } }}, 'Save');
    input.addEventListener('keydown', e => { if (e.key === 'Enter') save.click(); });
    put(setup, el('div', {class: 'small'},
      el('p', {}, 'Answers here come from Google\u2019s Gemini, free with a key of your own:'),
      el('ol', {},
        el('li', {}, 'Open ', el('a', {href: KEY_PAGE, target: '_blank', rel: 'noopener'}, 'aistudio.google.com/apikey'), ' and sign in with a Google account.'),
        el('li', {}, 'Press ', el('b', {}, 'Create API key'), ' and copy it (no payment needed).'),
        el('li', {}, 'Paste it here:')),
      el('div', {class: 'row'}, input, save),
      el('p', {class: 'muted'}, 'With a free key, Google may keep your questions and the paper\u2019s text and use them to improve its products: don\u2019t ask about confidential drafts. Without a key, the links below copy your question for ChatGPT, Gemini or Claude.')));
  }
  function addTurn(t) {
    const answer = el('div', {class: 'rendered'});
    answer.innerHTML = renderNotes(t.a);
    const toNotes = el('button', {class: 'link small', title: 'Add this question and answer at the end of your notes'}, 'Add to notes');
    toNotes.addEventListener('click', async () => {
      if (await notes.add('**Q:** ' + t.q + '\n\n**A** (' + t.model + '): ' + t.a)) { toNotes.disabled = true; toNotes.textContent = 'Added to notes ✓'; }
    });
    const item = el('div', {class: 'askturn'}, el('div', {class: 'askq'}, t.q), answer,
      el('div', {class: 'row small muted'}, el('span', {}, t.model), el('span', {class: 'spacer'}), toNotes));
    log.append(item);
    typeset(answer);
    return item;
  }
  async function send() {
    const q = box.value.trim();
    if (!q || busy) return;
    if (!geminiKey()) { showProblem('No Gemini key yet: add one above, or ask on another site.'); return; }
    busy = true; sendBtn.disabled = true; sendBtn.textContent = 'Thinking…'; problem.hidden = true;
    try {
      const j = await api('/api/ask', {id: p.id, sha1: f ? f.sha1 : '', question: q, key: geminiKey(),
        model: store.get('geminiModel') || 'auto', history: turns.map(t => ({q: t.q, a: t.a}))});
      const t = {q, a: j.answer, model: j.model};
      turns.push(t); box.value = '';
      addTurn(t).scrollIntoView({block: 'start', behavior: 'smooth'});
    } catch (e) {
      const kind = e.data && e.data.kind;
      showProblem(e.message, kind);
    } finally { busy = false; sendBtn.disabled = false; sendBtn.textContent = 'Ask'; }
  }
  function showProblem(msg, kind) {
    problem.hidden = false;
    put(problem, el('div', {}, msg), kind === 'key' ? el('div', {class: 'small'}, el('button', {class: 'link small', onclick: () => { store.set('geminiKey', ''); showSetup(); problem.hidden = true; }}, 'Enter another key')) : null,
      el('div', {}, copyRow('Ask the same question on: ')));
  }
  sendBtn.addEventListener('click', send);
  box.addEventListener('keydown', e => { if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) { e.preventDefault(); send(); } });
  showSetup();
  turns.forEach(addTurn);
  return {node, focus: () => { showSetup(); if (geminiKey()) box.focus(); }};
}
