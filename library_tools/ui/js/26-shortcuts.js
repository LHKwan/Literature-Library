// ---------- keyboard shortcuts ("?" or Settings) ----------
// Only functions here: the page is drawn before this file runs.
function openShortcuts() {
  const ctrl = IS_MAC ? '⌘' : 'Ctrl', alt = IS_MAC ? '⌥' : 'Alt';
  const table = rows => el('table', {class: 'keys'}, rows.map(([keys, what]) => el('tr', {},
    el('td', {}, keys.map((k, i) => [i ? ' or ' : null, el('kbd', {}, k)])), el('td', {}, what))));
  openModal('Keyboard shortcuts', el('div', {},
    el('div', {class: 'lbl'}, 'Library'),
    table([[['/'], 'Search'],
      [['↑ ↓', 'Enter'], 'From the search box: go through the papers, open one'],
      [[ctrl + '+click a title'], 'Open the paper in a new tab'],
      [['Shift+click a tick box'], 'Tick all papers in between'],
      [['Esc'], 'Close the dialog, or untick all papers'],
      [['?'], 'This list']]),
    el('div', {class: 'lbl'}, 'Reader'),
    table([[[ctrl + '+S'], 'Save highlights and comments into the PDF'],
      [[ctrl + '+F'], 'Find in the PDF'],
      [['Page Down', '↑ ↓'], 'Scroll the PDF'],
      [['Backspace', alt + '+←'], 'Back to where you followed a link'],
      [['Esc'], 'Close the find bar or the tool, then the reader']]),
    el('div', {class: 'lbl'}, 'Writing'),
    table([[[ctrl + '+Enter'], 'Notes and summary: save and close. Ask: send the question'],
      [['Esc'], 'Notes: save and close. Summary: close without saving (your text is kept)'],
      [['↑ ↓', 'Enter'], 'Topics and projects: pick a suggestion']])));
}
