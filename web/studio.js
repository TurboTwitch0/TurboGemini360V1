'use strict';

const byId = id => document.getElementById(id);
const start = byId('start-preview');
const stop = byId('stop-preview');
const previewStatus = byId('preview-status');
const video = byId('screen-video');
const emptyPreview = byId('empty-preview');
const previewMessage = byId('preview-message');
const elapsed = byId('capture-meta');
let activeStream = null;
let timer = null;
let requestId = 0;

function setPreviewStatus(label, live = false) {
  previewStatus.querySelector('span').textContent = label;
  previewStatus.classList.toggle('live', live);
}

function showPreviewMessage(message) {
  previewMessage.textContent = message;
  previewMessage.hidden = !message;
}

function stopPreview(message, restoreFocus = false) {
  requestId += 1;
  const stream = activeStream;
  activeStream = null;
  if (stream) stream.getTracks().forEach(track => track.stop());
  video.srcObject = null;
  video.hidden = true;
  stop.hidden = true;
  emptyPreview.hidden = false;
  start.disabled = false;
  clearInterval(timer);
  elapsed.textContent = '00:00';
  setPreviewStatus('Idle');
  showPreviewMessage(message);
  if (restoreFocus) start.focus();
}

if (!navigator.mediaDevices?.getDisplayMedia) {
  start.disabled = true;
  showPreviewMessage('Screen preview is unavailable in this browser. Open this page in a desktop browser with screen-sharing support.');
}

start.addEventListener('click', async () => {
  if (start.disabled) return;
  const currentRequest = ++requestId;
  start.disabled = true;
  showPreviewMessage('');
  setPreviewStatus('Choosing');
  try {
    const stream = await navigator.mediaDevices.getDisplayMedia({ video: true, audio: false });
    if (currentRequest !== requestId) {
      stream.getTracks().forEach(track => track.stop());
      return;
    }
    activeStream = stream;
    const track = stream.getVideoTracks()[0];
    if (!track || track.readyState === 'ended') throw new Error('No video track');
    track.addEventListener('ended', () => {
      if (stream === activeStream) stopPreview('Screen sharing ended.', true);
    }, { once: true });
    video.srcObject = stream;
    video.hidden = false;
    emptyPreview.hidden = true;
    stop.hidden = false;
    stop.focus();
    await video.play();
    if (currentRequest !== requestId) return;
    setPreviewStatus('Live', true);
    const since = Date.now();
    timer = setInterval(() => {
      const seconds = Math.floor((Date.now() - since) / 1000);
      elapsed.textContent = String(Math.floor(seconds / 60)).padStart(2, '0') + ':' + String(seconds % 60).padStart(2, '0');
    }, 1000);
  } catch (error) {
    if (currentRequest !== requestId) return;
    const message = error?.name === 'NotAllowedError'
      ? 'Screen selection was canceled or permission was denied. Choose Start preview to try again.'
      : 'The preview could not start. Check screen-sharing permissions and try again.';
    stopPreview(message, true);
  }
});

stop.addEventListener('click', () => stopPreview('Preview stopped.', true));
window.addEventListener('pagehide', () => {
  if (activeStream || start.disabled && navigator.mediaDevices?.getDisplayMedia) stopPreview('');
});

const brief = byId('task-brief');
const count = byId('count');
const copy = byId('copy-brief');
const copyStatus = byId('copy-status');
const handoffHint = 'Paste your brief into the local dashboard to run it.';
const dashboard = byId('local-dashboard');
const dashboardLabel = dashboard.querySelector('span');
const dashboardUrl = dashboard.href;
const examples = {
  summarize: 'Summarize the page on my screen in three bullet points. Include the main idea and the evidence supporting it.',
  review: 'Review the draft on my screen for clarity. Suggest three specific edits and explain each one.',
  compare: 'Compare the two options on my screen. List the differences and the trade-offs that matter most.'
};

function updateBrief() {
  const draft = brief.value.trim();
  count.textContent = brief.value.length.toLocaleString('en-US') + ' / 5,000';
  copy.disabled = !draft;
  dashboard.href = draft ? dashboardUrl + '#' + new URLSearchParams({ brief: draft }) : dashboardUrl;
  dashboardLabel.textContent = draft ? 'Open with task' : 'Open local dashboard';
  copyStatus.textContent = draft ? 'Choose Open with task to review your brief in the local dashboard, or copy it to paste manually.' : handoffHint;
}

brief.addEventListener('input', updateBrief);
for (const button of document.querySelectorAll('[data-example]')) {
  button.addEventListener('click', () => {
    const sample = examples[button.dataset.example];
    const text = brief.value.trimEnd();
    const expanded = text ? text + '\n\n' + sample : sample;
    if (expanded.length > brief.maxLength) {
      copyStatus.textContent = 'There is not enough space to add that prompt. Shorten your brief first.';
      return;
    }
    brief.value = expanded;
    updateBrief();
    brief.focus();
    brief.setSelectionRange(expanded.length, expanded.length);
    brief.scrollTop = brief.scrollHeight;
  });
}

copy.addEventListener('click', async () => {
  const text = brief.value.trim();
  if (!text) return;
  try {
    await navigator.clipboard.writeText(text);
    copyStatus.textContent = 'Copied. Open the local dashboard and paste your task.';
  } catch {
    brief.focus();
    brief.select();
    copyStatus.textContent = 'Your brief is selected. Use your device’s Copy command, then paste it into the local dashboard.';
  }
});
updateBrief();

const setup = byId('setup');
for (const id of ['open-setup', 'runtime-setup']) byId(id).addEventListener('click', () => setup.showModal());
byId('close-setup').addEventListener('click', () => setup.close());
setup.addEventListener('click', event => {
  if (event.target !== setup) return;
  const rect = setup.getBoundingClientRect();
  if (event.clientX < rect.left || event.clientX > rect.right || event.clientY < rect.top || event.clientY > rect.bottom) setup.close();
});
const platform = byId('platform');
const commands = byId('setup-commands');
const windowsCommands = commands.textContent;
platform.addEventListener('change', () => {
  commands.textContent = platform.value === 'windows' ? windowsCommands : [
    'python3 -m venv .venv',
    '.venv/bin/python -m pip install -r requirements.txt',
    'ollama pull qwen2.5vl:3b',
    '.venv/bin/python run.py'
  ].join('\n');
});
