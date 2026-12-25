// ---------- the reader's Ask tab: questions about the paper ----------
// Answers come from the AI chosen in Settings (Gemini with a free key, or Claude with an API key;
// a key can also be pasted here once). With no AI, or when it cannot answer (key no longer
// accepted, free limit used up, no credit), "Generate prompt" copies the question and the
// paper's text for ChatGPT, Gemini or Claude instead.
const askHistory = new Map();   // paper id -> [{q, a, model}] while the page is open

function askPane(p, f, notes) {
  const turns = askHistory.get(p.id) || [];
  askHistory.set(p.id, turns);
  const log = el('div', {class: 'asklog'});
  const box = el('textarea', {rows: 3, placeholder: 'Ask about this paper, e.g. "What is the main assumption behind Eq. (3)?"  (Ctrl+Enter)'});
  const sendBtn = el('button', {class: 'primary'}, 'Ask');
  const problem = el('div', {class: 'askproblem', hidden: true});
  const part = el('div', {class: 'askpart small', hidden: true});   // which pages of a long paper were copied
  const setup = el('div', {class: 'asksetup'});
  const node = el('div', {class: 'ask'}, setup, log, problem, part,
    el('div', {class: 'askform'}, box, el('div', {class: 'row'}, sendBtn, el('span', {class: 'spacer'}), copyRow())));
  let busy = false;

  // Without Gemini: one button copies the question with the paper's text, to paste into any AI chat.
  function copyRow() {
    return el('button', {class: 'link small askcopy', title: 'Copy your question with the paper\u2019s text, to paste into ChatGPT, Gemini, Claude or another AI chat',
      onclick: () => generate()}, 'Generate prompt');
  }
  async function generate(first) {
    let j;
    try { j = await api('/api/ask_prompt', {id: p.id, sha1: f ? f.sha1 : '', question: box.value, first: first || 1}); }
    catch (e) { toast(e.message); return; }
    const done = await copyText(j.text);
    // a paper too long for the websites goes in parts: say which pages, and offer the others
    part.hidden = !done || !j.pages || (j.first === 1 && j.last === j.pages);
    if (!part.hidden) {
      const from = el('input', {type: 'number', min: 1, max: j.pages, value: j.last < j.pages ? j.last + 1 : 1, 'aria-label': 'First page'});
      const again = () => generate(Math.min(j.pages, Math.max(1, Math.round(Number(from.value)) || 1)));
      from.addEventListener('keydown', e => { if (e.key === 'Enter') again(); });
      put(part, el('div', {}, 'This paper is too long for one message: the prompt holds ', el('b', {}, 'pages ' + j.first + ' to ' + j.last), ' of ' + j.pages + '.'),
        el('div', {class: 'row'}, 'Start from page ', from, el('button', {class: 'small', onclick: again}, 'Copy again')));
    }
    toast(done ? 'Prompt copied: paste it into ChatGPT, Gemini or Claude (Ctrl+V)' : 'Copying was blocked by the browser');
  }
  // What the tab needs first: nothing when an AI is ready; a key when one is chosen (or none
  // was ever chosen: Gemini is free); a short note when AI answers are turned off.
  function showSetup(replacing) {
    const a = aiInfo(), ready = aiReady();
    const off = ['none', 'chat'].includes(aiChosen());
    sendBtn.hidden = off;
    if (ready && !replacing) { put(setup); return; }
    if (off) {
      const settings = el('button', {class: 'link', onclick: openSettings}, 'Settings'), press = 'press \u201cGenerate prompt\u201d to paste it, with the paper, into ';
      put(setup, el('p', {class: 'small muted'}, ...(aiChosen() === 'chat' ? ['Answers come from claude.ai, by copy and paste (', settings, '): type a question and ' + press + 'a chat there.']
        : ['AI answers are off (', settings, '). Type a question and ' + press + 'ChatGPT, Gemini or Claude.'])));
      return;
    }
    const name = aiChosen();
    const done = () => { problem.hidden = true; showSetup(); box.focus(); };
    put(setup, el('div', {class: 'small'},
      replacing ? null : el('p', {}, name === 'claude' ? 'Answers here come from Claude, with an Anthropic API key of your own:'
                                                       : 'Answers here come from Google\u2019s Gemini, free with a key of your own:'),
      replacing ? null : aiKeySteps(name),
      aiKeyRow(name, done, replacing),
      replacing ? null : el('p', {class: 'muted'}, (name === 'gemini' ? 'With a free key, Google may keep your questions and the paper\u2019s text and use them to improve its products: don\u2019t ask about confidential drafts. ' : '') +
        'The key stays on this computer, outside the library and the browser. Settings can switch to ' + (name === 'claude' ? 'Gemini (free)' : 'Claude') + ' or turn AI answers off; without a key, \u201cGenerate prompt\u201d below copies your question and the paper for any AI chat.')));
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
    if (sendBtn.hidden) { generate(); return; }
    if (!aiReady()) { showProblem('No key yet: add one above, or press \u201cGenerate prompt\u201d to ask elsewhere.'); return; }
    busy = true; sendBtn.disabled = true; sendBtn.textContent = 'Thinking…'; problem.hidden = true;
    try {
      // the app adds the AI and its key: the key never passes through the page
      const j = await api('/api/ask', {id: p.id, sha1: f ? f.sha1 : '', question: q, history: turns.map(t => ({q: t.q, a: t.a}))});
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
    put(problem, el('div', {}, msg), kind === 'key' && aiReady() ? el('div', {class: 'small'}, el('button', {class: 'link small', onclick: () => { showSetup(true); problem.hidden = true; }}, 'Enter another key')) : null,
      el('div', {class: 'small'}, 'To ask elsewhere: ', copyRow()));
  }
  sendBtn.addEventListener('click', send);
  box.addEventListener('keydown', e => { if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) { e.preventDefault(); send(); } });
  showSetup();
  const follow = () => { if (node.isConnected) showSetup(); };   // the AI was changed in Settings
  window.addEventListener('ai-changed', follow);
  turns.forEach(addTurn);
  return {node, focus: () => { showSetup(); if (aiReady() || sendBtn.hidden) box.focus(); }};
}
