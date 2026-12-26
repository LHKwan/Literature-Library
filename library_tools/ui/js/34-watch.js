// ---------- the arXiv watch: new papers for your keywords and authors ----------
// Off until it is set up in Settings. The app asks arXiv once a day (litlib/library/watching.py);
// what it finds waits in a tab of its own until it is added or dismissed.
const watchLine = w => [plural(w.words.length, 'keyword'), plural(w.authors.length, 'author'), w.categories.length ? 'in ' + w.categories.join(', ') : 'in all of arXiv'].join(', ');
function watchSettings() {
  const w = DATA.watch;
  return el('div', {class: 'setting'}, el('div', {}, 'arXiv watch'),
    el('div', {class: 'row'}, el('span', {}, w.on ? 'On: ' + watchLine(w) : 'Off'), el('button', {onclick: openWatch}, w.on ? 'Change…' : 'Set up…')),
    el('div', {class: 'small muted'}, 'Looks once a day for new papers with your keywords or authors.'));
}
function openWatch() {
  const w = DATA.watch, area = (list, rows, tip) => { const t = el('textarea', {rows, spellcheck: false, placeholder: tip}); t.value = list.join('\n'); return t; };
  const words = area(w.words, 4, 'one per line, e.g.\nspin liquid\ntensor network'), authors = area(w.authors, 3, 'one per line, e.g.\nAlexei Kitaev');
  const cats = el('input', {type: 'text', spellcheck: false, placeholder: 'e.g. quant-ph, cond-mat.str-el (empty: all of arXiv)'});
  cats.value = (w.categories.length || w.on ? w.categories : w.suggested || []).join(', ');
  const wrong = el('div', {class: 'small macrobad', role: 'alert'});
  const save = async on => {
    let j;
    try { j = await api('/api/set_watch', {on, words: words.value, authors: authors.value, categories: cats.value}); } catch (e) { wrong.textContent = e.message; return; }
    DATA.watch = j.watch; closeModal();
    if (!on && S.tab === 'arxiv') S.tab = 'library';
    if (on) S.tab = 'arxiv'; else toast('The arXiv watch is off');
    renderAll();
    if (on && j.watch.due) lookAtArxiv();
  };
  openModal('arXiv watch', el('div', {}, el('p', {class: 'intro'}, 'Once a day, when the app is open, it asks arXiv for new papers that have one of the keywords in the title or abstract, or one of the authors. You then add or dismiss them; nothing is added by itself.'),
    el('div', {class: 'form-grid'}, el('label', {}, 'Keywords'), words, el('label', {}, 'Authors'), authors, el('label', {}, 'Only in'), cats), wrong),
  [w.on ? el('button', {onclick: () => save(false)}, 'Turn off') : el('button', {onclick: closeModal}, 'Cancel'),
    el('button', {class: 'primary', onclick: () => save(true)}, w.on ? 'Save' : 'Turn on')]);
  words.focus();
}
const isoToday = () => new Date().toLocaleDateString('sv');   // 2026-12-24, as the app writes it
const lookAtArxiv = quiet => startJob({type: 'arxiv_watch'}, 'Looking for new papers on arXiv', async (job, card) => {
  await reload();
  if (job.state === 'done') card.querySelector('.jhead span').textContent = '✓ ' + (job.result ? plural(job.result, 'new paper') + ' on arXiv' : 'Nothing new on arXiv');
}, quiet === true);
// Once a day: when the page opens, and in a page left open within an hour after midnight.
function watchDaily() {
  let tried = '';
  const look = () => {
    const w = DATA.watch;
    if (!w.on || w.offline || tried === isoToday() || !(w.due || w.asked !== isoToday())) return;
    tried = isoToday(); lookAtArxiv(true);
  };
  look(); setInterval(look, 3600e3);
}
async function dismissPapers(numbers, back) {
  const j = await act('/api/dismiss', {papers: numbers, back});
  if (j) { DATA.watch = j.watch; renderAll(); }
}
function renderWatch() {
  const w = DATA.watch, day = s => new Date(s + 'T12:00').toLocaleDateString(undefined, {day: 'numeric', month: 'short', year: 'numeric'});
  const card = e => {
    const text = el('p', {class: 'summary clamp', title: 'Click to read all of it', onclick: () => text.classList.toggle('clamp')}, e.abstract);
    return el('div', {class: 'card'}, el('h3', {}, el('a', {href: 'https://arxiv.org/abs/' + e.arxiv, target: '_blank', rel: 'noopener'}, e.title)),
      el('div', {class: 'small muted'}, el('span', {title: e.authors_full}, e.authors), ' · ' + dots(day(e.submitted), e.category, e.why.length ? 'found by: ' + e.why.join(', ') : '')), text,
      el('div', {class: 'row', style: 'margin-top:9px'}, el('button', {class: 'primary', onclick: () => openAdd({text: e.arxiv})}, 'Add…'),
        el('button', {onclick: () => dismissPapers([e.arxiv]), title: 'Take it off this list'}, 'Dismiss')));
  };
  const shown = w.new.slice(0, S.limit);
  put($('main'), el('div', {class: 'row intro', style: 'max-width:none'},
    el('span', {}, (w.asked && !w.due ? 'Last looked ' + (w.asked === isoToday() ? 'today' : 'on ' + day(w.asked)) : 'Not looked yet today') + ' for ' + watchLine(w) + '.'),
    el('button', {class: 'link', onclick: openWatch}, 'Change…'), el('button', {class: 'link', onclick: lookAtArxiv}, 'Look now'), el('span', {class: 'spacer'}),
    w.new.length > 1 ? el('button', {onclick: () => dismissPapers(w.new.map(e => e.arxiv))}, 'Dismiss all ' + w.new.length) : null),
  w.more ? el('p', {class: 'small muted'}, 'There were too many papers to list them all. Fewer or more exact keywords, or categories, give a better list.') : null,
  shown.map(card), w.new.length ? null : el('div', {class: 'empty'}, w.due ? 'New papers appear here.' : 'No new papers for now.'),
  w.new.length > shown.length ? el('button', {onclick: () => { S.limit += PAGE; renderAll(); }}, 'Show more') : null,
  w.dismissed.length ? el('details', {class: 'small muted', style: 'margin-top:14px'}, el('summary', {style: 'cursor:pointer'}, 'Dismissed (' + w.dismissed.length + ')'),
    w.dismissed.map(e => el('div', {class: 'row', style: 'margin:4px 0'}, el('span', {}, e.title + ' (' + e.authors + ')'), el('button', {class: 'link small', onclick: () => dismissPapers([e.arxiv], true)}, 'Put back')))) : null);
  typeset($('main'));
}
