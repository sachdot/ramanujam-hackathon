// Entry point: load data, wire tabs, start the three panels.

import { initReplay } from './replay.js';
import { initLab, initLabSweep } from './lab.js';
import { initBench } from './bench.js';

function setupTabs() {
  const buttons = Array.from(document.querySelectorAll('.tab-btn'));
  const panels = Array.from(document.querySelectorAll('.tab'));
  const activate = (name) => {
    buttons.forEach((b) => {
      const on = b.dataset.tab === name;
      b.classList.toggle('active', on);
      b.setAttribute('aria-selected', String(on));
    });
    panels.forEach((p) => p.classList.toggle('active', p.id === `tab-${name}`));
    if (history.replaceState) history.replaceState(null, '', `#${name}`);
  };
  buttons.forEach((b) => b.addEventListener('click', () => activate(b.dataset.tab)));
  const initial = (location.hash || '').replace('#', '');
  if (['replay', 'lab', 'bench'].includes(initial)) activate(initial);
}

async function start() {
  setupTabs();
  initReplay();
  initLab();
  let data = null;
  try {
    const response = await fetch('data/results.json', { cache: 'no-store' });
    if (response.ok) data = await response.json();
  } catch (error) {
    console.warn('results.json not loaded:', error);
  }
  initBench(data);
  initLabSweep(data);
  document.body.classList.add('ready');
  window.__traffiqReady = true;
}

start();
