'use strict';

const $ = id => document.getElementById(id);
const areas = {
  'date-bounds': ['Inclusive date bounds', 'Date and time validation', '◷', '#e7f0ff', '#385bb2'],
  'choice-aliases': ['Choice aliases', 'Argument parsing', '≋', '#eeeaff', '#6142bc'],
  'empty-help-sections': ['Hide empty help sections', 'Help formatting', '≡', '#e5f6ef', '#15775c'],
  'underline-color': ['Underline color', 'Terminal styling', 'U̲', '#fff0e3', '#995024'],
  'path-suffixes': ['Filename suffix filtering', 'File path validation', '▱', '#e8f2ff', '#32608d'],
};
const fmt = new Intl.NumberFormat('en-US');
const score = value => Number(value).toFixed(1);
const dialog = $('detail');
let records = [];
let dialogRequest;
let toastTimer;

function node(tag, content, className) {
  const element = document.createElement(tag);
  if (content != null) element.textContent = content;
  if (className) element.className = className;
  return element;
}

function cell(row, element) {
  const td = node('td');
  td.append(element);
  row.append(td);
}

function renderTasks() {
  const query = $('search').value.trim().toLowerCase();
  const matches = records.filter(task => [task.title, task.surface, ...areas[task.surface].slice(0, 2)]
    .some(item => item.toLowerCase().includes(query)));
  const rows = matches.map(task => {
    const [title, description, symbol, background, foreground] = areas[task.surface];
    const row = node('tr');
    const display = node('button', null, 'task-name');
    display.type = 'button';
    const icon = node('span', symbol, 'task-icon');
    icon.setAttribute('aria-hidden', 'true');
    icon.style.setProperty('--icon-bg', background);
    icon.style.setProperty('--icon-color', foreground);
    const label = node('span');
    label.append(node('strong', title), node('small', description));
    display.append(icon, label);
    display.addEventListener('click', () => showTask(task));
    cell(row, display);
    cell(row, node('span', score(task.nop.reward), 'score'));
    cell(row, node('span', score(task.oracle.reward), 'score oracle'));
    cell(row, node('span', `${task.oracle.features.passed} passed`));
    const more = node('button', '›', 'chevron');
    more.type = 'button';
    more.setAttribute('aria-label', `Open ${title}`);
    more.addEventListener('click', () => showTask(task));
    cell(row, more);
    return row;
  });
  $('task-rows').replaceChildren(...rows);
  $('result-count').textContent = `${rows.length} of ${records.length} challenges`;
  $('no-results').hidden = Boolean(rows.length);
}

async function showTask(task) {
  if (dialogRequest) dialogRequest.abort();
  dialogRequest = new AbortController();
  const api = `/api/tasks/${encodeURIComponent(task.surface)}`;
  $('detail-area').textContent = areas[task.surface][1];
  $('detail-title').textContent = task.title;
  $('detail-download').href = `${api}/package.zip`;
  const scores = node('div', null, 'detail-scores');
  scores.append(node('span', `Baseline ${score(task.nop.reward)} · ${task.nop.features.failed} feature tests failed`),
    node('span', `Oracle ${score(task.oracle.reward)} · ${task.oracle.features.passed} feature tests passed`),
    node('span', `${fmt.format(task.oracle.regressions.passed)} regression tests passed`));
  const instruction = node('div', 'Loading instructions…', 'instruction');
  const logs = node('div', null, 'log-links');
  for (const [mode, label] of [['nop', 'Baseline'], ['oracle', 'Oracle']]) {
    for (const [kind, description] of [['features', 'feature log'], ['regressions', 'regression log']]) {
      const link = node('a', `${label} ${description}`);
      link.href = `${api}/logs/${mode}/${kind}.txt`;
      link.target = '_blank';
      link.rel = 'noopener';
      logs.append(link);
    }
  }
  $('detail-body').replaceChildren(scores, node('h3', 'Challenge instructions'), instruction, node('h3', 'Harbor evidence'), logs);
  if (!dialog.open) dialog.showModal();
  try {
    const response = await fetch(`${api}/instruction`, {signal: dialogRequest.signal});
    if (!response.ok) throw new Error('Instruction unavailable');
    const content = await response.text();
    instruction.textContent = content.replace(/^# .+\r?\n+/, '').replaceAll('\x1b', '\\x1b').trim();
  } catch (error) {
    if (error.name !== 'AbortError') instruction.textContent = 'Instructions couldn’t be loaded. The task package contains a copy.';
  }
}

function notify(message) {
  clearTimeout(toastTimer);
  $('toast').hidden = false;
  $('toast').textContent = message;
  toastTimer = setTimeout(() => { $('toast').hidden = true; }, 3000);
}

dialog.addEventListener('close', () => dialogRequest?.abort());
$('search').addEventListener('input', renderTasks);
$('copy-command').addEventListener('click', async () => {
  const commands = ['nop', 'oracle'].map(agent =>
    `~/.local/bin/harbor run -p submission/tasks/date-bounds -a ${agent} -k 1 -o pilot-output/demo-replay -y`);
  try {
    await navigator.clipboard.writeText(commands.join('\n'));
    notify('Both Harbor replay commands copied. Run them in WSL from the project folder.');
  } catch {
    notify('Clipboard unavailable. Replay commands are in the demo script.');
  }
});

function markNavigation() {
  const hash = location.hash || '#overview';
  document.querySelectorAll('.sidebar nav a').forEach(link => {
    const current = link.hash === hash;
    link.classList.toggle('current', current);
    if (current) link.setAttribute('aria-current', 'location');
    else link.removeAttribute('aria-current');
  });
}
window.addEventListener('hashchange', markNavigation);
markNavigation();

async function loadReport() {
  try {
    const response = await fetch('/api/report');
    if (!response.ok) throw new Error('Report unavailable');
    const report = await response.json();
    records = Object.keys(areas).map(key => report.tasks.find(task => task.surface === key)).filter(Boolean);
    $('task-count').textContent = fmt.format(report.validated);
    $('test-count').textContent = fmt.format(records.reduce((total, task) => total + task.oracle.features.passed, 0));
    const passing = records.map(task => task.oracle.regressions.passed);
    $('reg-count').textContent = passing.length ? fmt.format(Math.min(...passing)) : '—';
    const gates = records.reduce((total, task) => total + Number(task.nop.reward === 0 && task.nop.regressions.failed === 0)
      + Number(task.oracle.reward === 1 && task.oracle.regressions.failed === 0), 0);
    $('run-count').textContent = `${gates}/${records.length * 2}`;
    $('base-commit').textContent = report.base;
    $('search').disabled = false;
    renderTasks();
    if (report.videoAvailable) {
      $('video').src = '/demo.mp4';
      $('video').hidden = false;
      $('video-note').hidden = true;
    } else {
      $('video-note').textContent = 'Add track-1-demo.mp4 to the local pilot-output folder to play the walkthrough here.';
    }
  } catch {
    $('load-error').hidden = false;
    $('result-count').textContent = 'Report unavailable';
    $('video-note').textContent = 'Demo unavailable.';
  } finally {
    $('metrics').setAttribute('aria-busy', 'false');
  }
}
loadReport();
