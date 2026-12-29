// ---------- import ----------
let importText = '', importTitles = [];   // the pasted list, kept until its papers are imported; its headings that are titles of papers
// title: a heading that is to be looked up as a paper
async function lookUpList(known, then, title) {
  const j = await act('/api/job', {type: 'import_preview', text: importText, titles: importTitles, ...(known ? {known} : {})});
  if (!j) return false;
  closeModal();
  watchJob(j.job, 'Looking up the papers', (job, card) => {
    if (job.state === 'done') { card.remove();
      if (title && !job.result.items.some(it => it.line === title)) {
        importTitles = importTitles.filter(t => t !== title);
        toast('No paper was found with the title \u201c' + title + '\u201d', 9000);
      }
      showImportPreview(job.result, then); }
    else if ($('modal').hidden) openImport();
  });
  return true;
}
function openImport() {
  const ta = el('textarea', {rows: 14, placeholder: 'Paste your reading list here, for example:\n\n# Quantum jumps\nNow\n- [Paper title](https://arxiv.org/abs/2004.09812)\n- 10.1103/PhysRevB.102.014303\nSomeday\n- arXiv:cond-mat/0403310\n\n# Another topic\n- 1405.6694'});
  ta.value = importText;
  ta.addEventListener('input', () => { importText = ta.value; importTitles = []; });
  const go = el('button', {class: 'primary'}, 'Look up the papers');
  go.addEventListener('click', () => {
    if (/^\s*@\s*[a-z]+\s*[{(]/im.test(ta.value)) previewBib(ta.value);   // BibTeX entries, pasted
    else if (ta.value.trim()) lookUpList(); else ta.focus();
  });
  openModal('Import a reading list', el('div', {},
    el('p', {class: 'intro', style: 'margin-bottom:10px'}, 'Paste a list of papers: links, DOIs or arXiv IDs, one or more per line. Headings become topics; a line "Now" or "Someday" sets the reading status of the papers under it, up to the next heading. You will see a preview before anything is added; no PDFs are downloaded.'),
    ta, bibChooser()), [go], true);
  ta.focus();
}
// before: the choices made in an earlier preview of the same list ("Try again" keeps them)
function showImportPreview(res, before) {
  const map = res.headings.map(h => ({...h}));  // {name, slug, tag, kind}
  const secs = res.sections.map(s => ({...s}));
  const items = res.items.map(it => ({...it, include: !it.unknown, edited: {}, tags: [], projects: [], status: ''}));
  if (before) {
    for (const [now, was, key] of [[map, before.map, 'name'], [secs, before.secs, 'name'], [items, before.items, 'url']]) {
      for (const x of now) {
        const old = was.find(y => y[key] === x[key]);
        if (!old) continue;
        if (key === 'url') { x.include = old.include; x.edited = old.edited; for (const k of Object.keys(old.edited)) x[k] = old[k]; }
        else Object.assign(x, old);
      }
    }
  }
  // several papers have this title: the one meant
  const whichOne = it => {
    const sel = el('select', {'aria-label': 'Which paper'}, it.choices.map((c, i) => el('option', {value: i}, dots((c.meta.authors[0] || {}).family, c.meta.year, c.meta.journal_abbr || c.meta.journal || (c.meta.arxiv ? 'arXiv:' + c.meta.arxiv : c.meta.doi)))));
    sel.value = Math.max(0, it.choices.findIndex(c => c.url === it.url));
    sel.addEventListener('change', () => { Object.assign(it, it.choices[sel.value]); it.urls = [it.url]; draw(); });
    return el('div', {class: 'small warn'}, 'Several papers have this title. Yours is ', sel);
  };
  const derive = it => {   // what was chosen for this paper itself stays
    const t = [], pr = [];
    for (const h of it.headings) { const m = map.find(x => x.name === h); if (m && m.tag) (m.kind === 'project' ? pr : t).push(m.tag); }
    if (!it.edited.tags) it.tags = [...new Set(t)];
    if (!it.edited.projects) it.projects = [...new Set(pr)];
    const s = secs.find(x => x.name === it.section); if (!it.edited.status) it.status = s ? s.status : '';
  };
  // what was found so far, not to be looked up again
  const knownNow = () => Object.fromEntries([...items.filter(i => i.line).map(i => ['title:' + i.line, i.choices.map(c => c.meta)]),
    ...res.unused.filter(u => u.searched).map(u => ['title:' + u.text, null]),
    ...items.filter(i => !i.line && (i.meta || i.unknown)).flatMap(i => i.urls.map(u => [u, i.meta || null]))]);
  const body = el('div', {});
  const commit = el('button', {class: 'primary'});
  const draw = () => {
    items.forEach(derive);
    const n = items.filter(i => i.include).length;
    commit.textContent = 'Import ' + plural(n, 'paper'); commit.disabled = !n;
    const known = items.filter(i => i.existing).length;
    const parts = [el('p', {class: 'intro'}, plural(items.length, 'paper') + ' found' + (known ? ', ' + known + ' already in your library (they only get the tags and status)' : '') + '. ' +
      (items.length ? 'Untick anything you do not want.' : ''))];
    const failed = [...items, ...res.unused].filter(i => i.failed), again = () => lookUpList(knownNow(), {map, secs, items});
    if (failed.length) parts.push(el('div', {class: 'jnotice', id: 'lookupfailed'},
      plural(failed.length, 'paper') + ' could not be looked up. ' + (failed[0].failed === true ? '' : failed[0].failed) + ' ',
      el('button', {onclick: again}, 'Try again')));
    if (res.unused.length) parts.push(el('div', {class: 'section-title'}, 'Lines not used'),
      el('table', {class: 'plain', id: 'unused'}, el('tbody', {}, res.unused.map(u =>
        el('tr', {}, el('td', {style: 'width:40%'}, u.text), el('td', {class: 'muted'}, u.reason))))));
    if (secs.length) parts.push(el('div', {class: 'section-title'}, 'Reading status from sections'),
      el('table', {class: 'plain'}, el('tbody', {}, secs.map(s => {
        const sel = statusSelect(s.status); sel.addEventListener('change', () => { s.status = sel.value; draw(); });
        return el('tr', {}, el('td', {style: 'width:40%'}, s.name), el('td', {}, sel));
      }))));
    if (map.length) parts.push(el('div', {class: 'section-title'}, 'Headings become tags'),
      el('table', {class: 'plain'}, el('thead', {}, el('tr', {}, el('th', {}, 'Heading in your list'), el('th', {}, 'Becomes'), el('th', {}, 'Tag name'))),
        el('tbody', {}, map.map(h => {
          const kind = el('select', {}, el('option', {value: 'topic'}, 'Topic tag'), el('option', {value: 'project'}, 'Project tag'), el('option', {value: 'none'}, 'Nothing'), el('option', {value: 'paper'}, 'It is a paper: look it up'));
          kind.value = h.tag ? h.kind : 'none';
          const name = el('input', {type: 'text', value: h.tag, disabled: kind.value === 'none'});
          kind.addEventListener('change', () => { if (kind.value === 'paper') { importTitles.push(h.name); lookUpList(knownNow(), {map, secs, items}, h.name); return; }
            if (kind.value === 'none') h.tag = ''; else {
            // a project is named like its folder ("open systems"), a topic is one word
            const before = h.tag;
            h.kind = kind.value;
            if (!before || before === h.slug || before === h.name) h.tag = h.kind === 'project' ? h.name.replace(/[\\/:*?"<>|,]+/g, ' ').trim() : h.slug;
          } draw(); });
          name.addEventListener('change', () => { h.tag = name.value.trim(); draw(); });
          return el('tr', {}, el('td', {style: 'width:40%'}, h.name), el('td', {style: 'width:150px'}, kind), el('td', {}, name));
        }))));
    parts.push(el('div', {class: 'section-title'}, 'Papers'),
      el('table', {class: 'plain'}, el('thead', {}, el('tr', {}, el('th', {}, ''), el('th', {}, 'Paper'), el('th', {style: 'width:24%'}, 'Topics'), el('th', {style: 'width:14%'}, 'Projects'), el('th', {style: 'width:110px'}, 'Status'))),
        el('tbody', {}, items.map(it => {
          const m = it.meta;
          const cb = el('input', {type: 'checkbox', checked: it.include}); cb.addEventListener('change', () => { it.include = cb.checked; draw(); });
          const importNames = kind => [...new Set(items.flatMap(i => kind === 'project' ? i.projects : i.tags))];
          const tg = tagPicker({kind: 'topic', value: it.tags, extra: importNames('topic'), placeholder: 'add…',
            onChange: v => { it.edited.tags = true; it.tags = v; }}).node;
          const pj = tagPicker({kind: 'project', value: it.projects, extra: importNames('project'), placeholder: 'add…',
            onChange: v => { it.edited.projects = true; it.projects = v; }}).node;
          const st = statusSelect(it.status); st.addEventListener('change', () => { it.edited.status = true; it.status = st.value; });
          const who = m ? dots((m.authors[0] || {}).family, m.year, m.journal_abbr || m.journal || (m.arxiv ? 'arXiv:' + m.arxiv : '')) : '';
          return el('tr', {class: it.include ? '' : 'excluded'}, el('td', {}, cb),
            el('td', {}, el('div', {style: 'font-weight:600'}, m ? m.title : (it.text || it.url)),
              el('div', {class: 'small muted'}, m ? who : it.failed ? 'Not looked up yet: if you import it now, the next rescan fills in its details'
                : it.unknown ? 'No paper has this number: check it for a typing mistake' : 'Not identified: will be added from its title and link',
                it.existing ? el('span', {class: 'badge', style: 'margin-left:6px'}, 'in library: ' + it.existing.key) : null,
                it.line ? el('span', {class: 'badge warn', style: 'margin-left:6px', title: 'Your list has no number for it: “' + it.line + '”'}, 'found by its title') : null,
                it.urls.length > 1 ? el('span', {class: 'badge', style: 'margin-left:6px'}, 'listed ' + it.urls.length + '×') : null),
              (it.choices || []).length > 1 ? whichOne(it) : null),
            el('td', {}, tg), el('td', {}, pj), el('td', {}, st));
        }))));
    put(body, ...parts);
  };
  commit.addEventListener('click', async () => {
    const payload = items.filter(i => i.include).map(i => ({include: true, meta: i.meta, url: i.url, text: i.text,
      existing: i.existing, failed: i.failed, tags: i.tags, projects: i.projects, status: i.status}));
    commit.disabled = true;
    if (await startJob({type: 'import_commit', items: payload}, 'Importing')) { importText = ''; closeModal(); }
    else commit.disabled = false;   // refused, as another task runs: the choices stay
  });
  draw();
  openModal('Import preview', body, [el('button', {onclick: openImport}, 'Back to the list'), commit], true);
}

async function quit() {
  const busy = $('job').querySelector('.jobcard:not(.done)');
  if (busy && !confirm('The app is still working (see the box at the bottom). If you stop it now, that is not finished; papers it is adding by their number are added at the next start. Stop it?')) return;
  const saved = await saveAllText('Stop the app');   // 'asked': the person has confirmed already
  if (DATA.unsaved) try { DATA.unsaved = (await api('/api/alive')).unsaved || ''; } catch (e) {}
  if (!saved || (DATA.unsaved ? !confirm('Your last changes are NOT saved, and are lost if you stop the app now. ' + DATA.unsaved + '\n\nStop it all the same?')
    : saved !== 'asked' && !busy && !confirm('Stop the library app? (Your changes are saved.)'))) return;
  try { await api('/api/quit', {}); } catch (e) {}
  document.body.append(el('div', {class: 'stopped'}, el('div', {}, 'The library app has stopped. You can close this tab.',
    el('div', {class: 'small muted', style: 'margin-top:8px'}, 'To open it again, ' + CFG.startHint + '.'))));
}
