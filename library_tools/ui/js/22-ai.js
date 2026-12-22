// ---------- the AI for questions and summaries: none, Gemini (free key) or Claude (paid key) ----------
// Chosen in Settings (or by pasting a key in the reader's Ask tab). The app keeps the key on
// this computer, outside the library folder and the browser (encrypted on Windows); the page
// only learns whether a key is set and its last four characters.
// Only functions here: a reader opened from the address runs before this file.
function aiInfo() { return CFG.ai || {provider: '', active: '', gemini: {}, claude: {}}; }
function aiLabel(name) { return name === 'claude' ? 'Claude' : 'Gemini'; }
// the AI that can answer now ("gemini" or "claude"), or "" (none chosen, or no key yet)
function aiChosen() { const a = aiInfo(); return a.provider || a.active || 'none'; }  // as Settings shows it
function aiReady() { const a = aiInfo(); return a.active && a[a.active] && a[a.active].set ? a.active : ''; }
async function saveAI(fields, msg) {
  // keepalive: a choice made just before the page is closed is still saved
  try {
    const j = await api('/api/ai', fields, {keepalive: true});
    CFG.ai = j.ai; if (msg) toast(msg);
    rowCache.clear(); renderAll();                       // the Summarize buttons follow the choice
    window.dispatchEvent(new Event('ai-changed'));       // and so does an open Ask tab
    return true;
  }
  catch (e) { alert(e.message); return false; }
}
function aiKeyPage(name) {
  return name === 'claude' ? 'https://platform.claude.com/keys/api-keys' : 'https://aistudio.google.com/apikey';
}
function aiLink(name) {
  const url = aiKeyPage(name);
  return el('a', {href: url, target: '_blank', rel: 'noopener'}, url.replace('https://', '').replace('/keys/api-keys', ''));
}
// How to get a key, step by step.
function aiKeySteps(name) {
  return name === 'claude'
    ? el('ol', {}, el('li', {}, 'Open ', aiLink('claude'), ' and sign in (the Claude Console: an API account, separate from a claude.ai plan).'),
        el('li', {}, 'Add some credit under ', el('b', {}, 'Billing'), ' (a question costs well under 1 US cent with the default model).'),
        el('li', {}, 'Press ', el('b', {}, 'Create Key'), ', copy it and paste it here:'))
    : el('ol', {}, el('li', {}, 'Open ', aiLink('gemini'), ' and sign in with a Google account.'),
        el('li', {}, 'Press ', el('b', {}, 'Create API key'), ' and copy it (no payment needed).'),
        el('li', {}, 'Paste it here:'));
}
// The key of one AI: "saved, ending …abcd" with Replace and Remove, or a box to paste one into.
// Saving a key also chooses that AI.
function aiKeyRow(name, onChange, replacing) {
  const info = aiInfo()[name] || {};
  const node = el('div', {class: 'aikey'});
  const draw = edit => {
    if (info.set && !edit) {
      put(node, el('div', {class: 'row small'},
        el('span', {}, info.env ? 'Key taken from the ' + (name === 'claude' ? 'ANTHROPIC_API_KEY' : 'GEMINI_API_KEY') + ' environment variable'
                                : 'Key saved' + (info.end ? ', ending \u2026' + info.end : '')),
        el('span', {class: 'spacer'}),
        el('button', {onclick: () => draw(true)}, 'Replace'),
        info.env ? null : el('button', {onclick: async () => {
          if (confirm('Remove the saved ' + aiLabel(name) + ' key from this computer?') && await saveAI({[name + '_key']: ''}, 'Key removed')) onChange();
        }}, 'Remove')));
      return;
    }
    const input = el('input', {type: 'password', placeholder: 'Paste your ' + (name === 'claude' ? 'Anthropic API' : 'Gemini') + ' key here',
      autocomplete: 'off', spellcheck: 'false', style: 'flex:1'});
    const save = el('button', {class: 'primary', onclick: async () => {
      const k = input.value.trim(); if (!k) return;
      if (await saveAI({[name + '_key']: k, provider: name}, 'Key saved on this computer')) onChange();
    }}, 'Save');
    input.addEventListener('keydown', e => { if (e.key === 'Enter') save.click(); });
    put(node, el('div', {class: 'row'}, input, save, info.set ? el('button', {onclick: () => draw(false)}, 'Cancel') : null));
    setTimeout(() => input.focus(), 0);
  };
  draw(!!replacing);
  return node;
}
// The block in Settings: None, Gemini or Claude, with the chosen one's key and model under it.
function aiSettings() {
  const node = el('div', {class: 'setting'});
  const draw = () => {
    const a = aiInfo(), chosen = aiChosen();
    const model = name => {
      const info = a[name] || {};
      const input = el('input', {type: 'text', placeholder: info.default || '', style: 'width:14em'});
      input.value = info.model || '';
      input.addEventListener('change', () => {
        const typed = input.value.trim();
        if (/^(AIza|AQ\.|sk-)/.test(typed)) {   // never shown or saved as a model's name
          input.value = info.model || ''; toast('That is a key, not the name of a model: paste it into the box for the key.'); return;
        }
        saveAI({[name + '_model']: typed}, 'Saved');
      });
      return el('div', {class: 'row small muted'}, 'Model: ', input,
        name === 'gemini' ? ' (auto: the newest free \u201cflash-lite\u201d, then \u201cflash\u201d)' : ' (empty: ' + info.default + ')');
    };
    const option = (value, label, note) => {
      const radio = el('input', {type: 'radio', name: 'aiprovider', value});
      radio.checked = chosen === value;
      radio.addEventListener('change', async () => { if (await saveAI({provider: value}, 'Saved')) draw(); });
      const row = el('label', {class: 'setting'}, radio, el('span', {}, label, el('div', {class: 'small muted'}, note)));
      return chosen === value && a[value]
        ? [row, el('div', {class: 'aidetail'}, a[value].set ? null : aiKeySteps(value), aiKeyRow(value, draw), model(value))] : row;
    };
    put(node,
      el('div', {}, 'AI for the reader\u2019s ', el('b', {}, 'Ask'), ' tab and for summaries'),
      option('none', 'None', 'No AI is asked, and no button offers one. The Ask tab\u2019s \u201cGenerate prompt\u201d still copies your question with the paper for any AI chat.'),
      option('chat', 'claude.ai, by copy and paste: free with your account', 'Adds \u201cSummarize with claude.ai\u201d: the app copies a prompt with the paper, you paste it into a chat and paste the reply back. No key needed.'),
      option('gemini', 'Gemini (Google): free', 'Needs a free key. Google may keep what you send and use it to improve its products: don\u2019t ask about confidential drafts.'),
      option('claude', 'Claude (Anthropic): paid per use', 'Needs an Anthropic API key with credit (a claude.ai subscription does not include it). Anthropic does not train on what you send through its API.'),
      el('div', {class: 'small muted'}, 'Keys stay on this computer, in your own user settings (encrypted on Windows), never in the library folder or the browser.'));
  };
  draw();
  return node;
}
// An earlier version kept the Gemini key in the browser: hand it to the app, then forget it here.
async function aiMoveBrowserKey() {
  let old = null;
  try { old = localStorage.getItem('library:geminiKey'); } catch (e) { return; }
  const model = store.get('geminiModel');
  if (!APP || (!old && !model)) return;
  const fields = {};
  if (old && !(aiInfo().gemini || {}).set) { fields.gemini_key = old; if (!aiInfo().provider) fields.provider = 'gemini'; }
  if (model && !(aiInfo().gemini || {}).model) fields.gemini_model = model;
  if (Object.keys(fields).length) { try { CFG.ai = (await api('/api/ai', fields)).ai; } catch (e) { return; } }
  try { ['geminiKey', 'geminiModel', 'askTab'].forEach(k => localStorage.removeItem('library:' + k)); } catch (e) {}
}
aiMoveBrowserKey();
