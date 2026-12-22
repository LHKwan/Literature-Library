// ---------- import ----------
function openImport() {
  const ta = el('textarea', {rows: 14, placeholder: 'Paste your reading list here, for example:\n\n# Quantum jumps\nNow\n- [Paper title](https://arxiv.org/abs/2004.09812)\n- 10.1103/PhysRevB.102.014303\nSomeday\n- arXiv:cond-mat/0403310\n\n# Another topic\n- 1405.6694'});
  const go = el('button', {class: 'primary'}, 'Look up the papers');
  go.addEventListener('click', async () => {
    if (!ta.value.trim()) { ta.focus(); return; }
    const j = await act('/api/job', {type: 'import_preview', text: ta.value});
    if (!j) return;
    closeModal();
    watchJob(j.job, 'Looking up the papers', job => { if (job.state === 'done') { $('job').style.display = 'none'; showImportPreview(job.result); } });
  });
  openModal('Import a reading list', el('div', {},
    el('p', {class: 'intro', style: 'margin-bottom:10px'}, 'Paste a list of papers: links, DOIs or arXiv IDs, one or more per line. Headings become topics; a line "Now" or "Someday" sets the reading status of the papers under it, up to the next heading. You will see a preview before anything is added; no PDFs are downloaded.'),
    ta), [go], true);
  ta.focus();
}
function showImportPreview(res) {
  const map = res.headings.map(h => ({...h}));  // {name, slug, tag, kind}
  const secs = res.sections.map(s => ({...s}));
  const items = res.items.map(it => ({...it, include: true, edited: false, tags: [], projects: [], status: ''}));
  const derive = it => {
    if (it.edited) return;
    const t = [], pr = [];
    for (const h of it.headings) { const m = map.find(x => x.name === h); if (m && m.tag) (m.kind === 'project' ? pr : t).push(m.tag); }
    it.tags = [...new Set(t)]; it.projects = [...new Set(pr)];
    const s = secs.find(x => x.name === it.section); it.status = s ? s.status : '';
  };
  const body = el('div', {});
  const commit = el('button', {class: 'primary'});
  const draw = () => {
    items.forEach(derive);
    const n = items.filter(i => i.include).length;
    commit.textContent = 'Import ' + n + ' paper' + (n === 1 ? '' : 's'); commit.disabled = !n;
    const known = items.filter(i => i.existing).length;
    const parts = [el('p', {class: 'intro'}, items.length + (items.length === 1 ? ' paper found' : ' papers found') + (known ? ', ' + known + ' already in your library (they only get the tags and status)' : '') + '. ' +
      (items.length ? 'Untick anything you do not want.' : ''))];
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
          const kind = el('select', {}, el('option', {value: 'topic'}, 'Topic tag'), el('option', {value: 'project'}, 'Project tag'), el('option', {value: 'none'}, 'Nothing'));
          kind.value = h.tag ? h.kind : 'none';
          const name = el('input', {type: 'text', value: h.tag, disabled: kind.value === 'none'});
          kind.addEventListener('change', () => { if (kind.value === 'none') h.tag = ''; else {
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
            onChange: v => { it.edited = true; it.tags = v; }}).node;
          const pj = tagPicker({kind: 'project', value: it.projects, extra: importNames('project'), placeholder: 'add…',
            onChange: v => { it.edited = true; it.projects = v; }}).node;
          const st = statusSelect(it.status); st.addEventListener('change', () => { it.edited = true; it.status = st.value; });
          const who = m ? [(m.authors[0] || {}).family, m.year, m.journal_abbr || m.journal || (m.arxiv ? 'arXiv:' + m.arxiv : '')].filter(Boolean).join(' · ') : '';
          return el('tr', {class: it.include ? '' : 'excluded'}, el('td', {}, cb),
            el('td', {}, el('div', {style: 'font-weight:600'}, m ? m.title : (it.text || it.url)),
              el('div', {class: 'small muted'}, m ? who : 'Not identified: will be added from its title and link',
                it.existing ? el('span', {class: 'badge', style: 'margin-left:6px'}, 'in library: ' + it.existing.key) : null,
                it.urls.length > 1 ? el('span', {class: 'badge', style: 'margin-left:6px'}, 'listed ' + it.urls.length + '×') : null)),
            el('td', {}, tg), el('td', {}, pj), el('td', {}, st));
        }))));
    put(body, ...parts);
  };
  commit.addEventListener('click', async () => {
    const payload = items.filter(i => i.include).map(i => ({include: true, meta: i.meta, url: i.url, text: i.text,
      existing: i.existing, tags: i.tags, projects: i.projects, status: i.status}));
    closeModal(); await startJob({type: 'import_commit', items: payload}, 'Importing');
  });
  draw();
  openModal('Import preview', body, [el('button', {onclick: closeModal}, 'Cancel'), commit], true);
}

async function quit() {
  if (!(await saveAllText('Stop the app')) || !confirm('Stop the library app? (Your changes are saved.)')) return;
  try { await api('/api/quit', {}); } catch (e) {}
  document.body.append(el('div', {class: 'stopped'}, el('div', {}, 'The library app has stopped. You can close this tab.',
    el('div', {class: 'small muted', style: 'margin-top:8px'}, 'To open it again, ' + CFG.startHint + '.'))));
}
