// Rule lab: one-cycle calculator, queue-cost chart, guarantee checks, margin sweep.

import { checkGuarantee, cycleLaw, CONST } from './model.js';
import { costChart, groupedBars, drawLegend } from './charts.js';

const state = { M: 32, S: 22, L: 23, b: 0, error: -1, margin: 2 };
const sweepState = { sweep: null, metric: 'loss_cycles' };
let els = {};
let dataset = null;

const DEFAULTS = { ...state };
const PRESETS = {
  deck: { M: 32, S: 22, L: 23, b: 0, error: -1, margin: 2 },
  full: { M: 40, S: 18, L: 30, b: 0, error: 0, margin: 2 },
  clear: { M: 26, S: 18, L: 3, b: 12, error: 0, margin: 2 },
  heavy: { M: 48, S: 30, L: 26, b: 0, error: 1, margin: 2 },
};

const SHORT = { fixed: 'Fixed', queue_only: 'Queue-only', traffic: 'TRAFFIQ' };
const COLOR = { fixed: '#6f6858', queue_only: '#c8401f', traffic: '#2f6a4d' };

export function initLab() {
  els = {
    M: document.getElementById('lab-M'),
    S: document.getElementById('lab-S'),
    L: document.getElementById('lab-L'),
    b: document.getElementById('lab-b'),
    error: document.getElementById('lab-error'),
    margin: document.getElementById('lab-margin'),
    pipeline: document.getElementById('lab-pipeline'),
    results: document.getElementById('lab-results'),
    costChart: document.getElementById('lab-cost-chart'),
    guarantee: document.getElementById('lab-guarantee'),
    guaranteeBadge: document.getElementById('lab-guarantee-badge'),
    sweepChart: document.getElementById('lab-sweep-chart'),
    sweepLegend: document.getElementById('lab-sweep-legend'),
    sweepToggle: document.getElementById('lab-sweep-toggle'),
    presets: document.getElementById('lab-presets'),
    reset: document.getElementById('lab-reset'),
  };
  if (!els.pipeline) return;

  const keyMap = { M: 'M', S: 'S', L: 'L', b: 'b', error: 'error', margin: 'margin' };
  els.outputs = {};
  for (const key of Object.keys(keyMap)) {
    els.outputs[key] = document.getElementById(`lab-${key}-out`);
  }
  const syncInputs = () => {
    for (const key of Object.keys(keyMap)) {
      els[key].value = state[key];
      const value = state[key];
      els.outputs[key].textContent = key === 'error' && value < 0 ? `−${Math.abs(value)}` : String(value);
    }
  };
  for (const key of Object.keys(keyMap)) {
    els[key].value = state[key];
    els[key].addEventListener('input', () => {
      state[key] = Number(els[key].value);
      const value = state[key];
      els.outputs[key].textContent = key === 'error' && value < 0 ? `−${Math.abs(value)}` : String(value);
      render();
    });
  }
  syncInputs();
  els.presets.addEventListener('click', (event) => {
    const btn = event.target.closest('button[data-preset]');
    if (!btn) return;
    Object.assign(state, PRESETS[btn.dataset.preset]);
    syncInputs();
    render();
  });
  els.reset.addEventListener('click', () => {
    Object.assign(state, DEFAULTS);
    syncInputs();
    render();
  });
  if (els.sweepToggle) {
    els.sweepToggle.addEventListener('click', (event) => {
      const btn = event.target.closest('button[data-metric]');
      if (!btn) return;
      sweepState.metric = btn.dataset.metric;
      for (const b of els.sweepToggle.querySelectorAll('button')) b.classList.toggle('active', b === btn);
      drawSweep();
    });
  }
  render();
}

export function initLabSweep(data) {
  dataset = data;
  if (!data || !data.margin_sweep) return;
  sweepState.sweep = data.margin_sweep;
  drawSweep();
}

function signed(n) {
  return n < 0 ? `− ${Math.abs(n)}` : `+ ${n}`;
}

function render() {
  const { M, S, L, b, error, margin } = state;
  const law = cycleLaw(M, S, L, b, error, margin);
  const gi = checkGuarantee(M, S, law.upperBound);

  // Pipeline
  const steps = [
    {
      title: 'Free space after junction B',
      formula: `R = 30 − L + min(L, b) = 30 − ${L} + min(${L}, ${b}) = 30 − ${L} + ${law.released}`,
      value: law.room,
      unit: 'free spaces',
    },
    {
      title: 'Sensor reading',
      formula: `reading = clip(R + error, 0, 30) = clip(${law.room} ${signed(error)}, 0, 30)`,
      value: law.reading,
      unit: 'measured free',
    },
    {
      title: 'Safety bound',
      formula: `U = min(30, reading + margin) = min(30, ${law.reading} + ${margin})`,
      value: law.upperBound,
      unit: 'protected spaces',
    },
    {
      title: 'Queue-only split',
      formula: `g0 = clip(⌊(30 + M − S) / 2⌋, 5, 25) = clip(⌊(30 + ${M} − ${S}) / 2⌋, 5, 25)`,
      value: law.g0,
      unit: 'slots',
    },
    {
      title: 'TRAFFIQ split',
      formula: `g* = max(5, min(g0, M, U)) = max(5, min(${law.g0}, ${M}, ${law.upperBound}))`,
      value: law.gStar,
      unit: 'slots',
      accent: true,
    },
  ];
  els.pipeline.innerHTML = steps
    .map(
      (s, i) => `
      <div class="pipe-step${s.accent ? ' accent' : ''}">
        <span class="pipe-num">${i + 1}</span>
        <div class="pipe-body">
          <div class="pipe-title">${s.title}</div>
          <code class="pipe-formula">${s.formula}</code>
        </div>
        <div class="pipe-value"><b>${s.value}</b><span>${s.formula.includes('g*') || s.formula.includes('g0') ? 'slots' : s.unit}</span></div>
      </div>`,
    )
    .join('');

  // Result cards
  const qo = law.departures.queue_only;
  const tf = law.departures.traffic;
  const fx = law.departures.fixed;
  const cards = [
    {
      key: 'fixed',
      note: 'Static timer, blind to queues and free space',
      g: CONST.FIXED_SPLIT,
      d: fx,
    },
    {
      key: 'queue_only',
      note: 'Minimises squared residual queues J(g); ignores R',
      g: law.g0,
      d: qo,
    },
    {
      key: 'traffic',
      note:
        law.gStar < law.g0
          ? `Moves ${law.g0 - law.gStar} slots (${(law.g0 - law.gStar) * 2} s) to the side road; keeps every main-road departure up to U`
          : 'No green can be moved safely (U ≥ min(g0, M)); keeps the queue split',
      g: law.gStar,
      d: tf,
    },
  ];
  els.results.innerHTML = cards
    .map((c) => {
      const gs = { main: c.g * 2, side: (30 - c.g) * 2 };
      const total = c.d.main + c.d.side;
      const extra =
        c.key === 'traffic'
          ? `<div class="result-extra ${law.loss === 0 ? 'ok' : 'warn'}">Main loss vs queue-only: <b>${law.loss}</b> · bound max(0, R − U) = ${law.lossBound} · ${total >= qo.main + qo.side ? `+${total - (qo.main + qo.side)}` : total - (qo.main + qo.side)} vehicles vs queue-only</div>`
          : `<div class="result-extra">${c.key === 'queue_only' ? `Side road gets ${qo.side} vehicles; ${Math.max(0, tf.side - qo.side)} more are possible` : 'Fixed 30 s green for each road'}</div>`;
      return `
        <div class="result-card${c.key === 'traffic' ? ' accent' : ''}">
          <div class="result-head"><span class="dot" style="background:${COLOR[c.key]}"></span>${SHORT[c.key]}<span class="result-g">g = ${c.g}</span></div>
          <div class="result-green"><b>${gs.main} s</b> main <span>·</span> <b>${gs.side} s</b> side</div>
          <div class="result-flow">Main <b>${c.d.main}</b> · Side <b>${c.d.side}</b> · Total <b>${total}</b> vehicles cross A</div>
          <div class="result-note">${c.note}</div>
          ${extra}
        </div>`;
    })
    .join('');

  // Cost chart
  costChart(els.costChart, law.costCurve, law.g0, law.gStar);

  // Guarantee panel
  const rows = [];
  rows.push({
    ok: gi.holds,
    text: `F(g*, R) = F(g0, R) for every R = 0…U = ${law.upperBound}: min(M, g*, R) = min(M, g0, R) = ${gi.mainFlowAtU} at the tightest case R = U`,
  });
  if (gi.floor) {
    rows.push({ ok: true, text: `g* = 5 is the lower floor (10 s of green for each road)` });
  } else if (law.gStar === law.g0) {
    rows.push({ ok: gi.minimal, text: `No transfer is safe: g* = g0 = ${law.g0}; removing one slot at R = U would give ${gi.mainFlowOneLess} instead of ${gi.mainFlowAtU} main-road vehicles` });
  } else {
    rows.push({ ok: gi.minimal, text: `Minimal: at R = U = ${law.upperBound}, one slot less (g = ${law.gStar - 1}) gives ${gi.mainFlowOneLess} main-road vehicles instead of ${gi.mainFlowAtU}` });
  }
  rows.push({ ok: gi.costOk, text: `Queue cost: J(g0) = ${law.costCurve.find((d) => d.g === law.g0).cost} is the minimum of J(g) over g = 5…25` });
  rows.push({ ok: gi.lossOk, text: `Loss bound: for every R = 0…30, F(g0, R) − F(g*, R) ≤ max(0, R − U) with no exceptions` });
  if (dataset && dataset.verification) {
    const v = dataset.verification;
    rows.push({
      ok: v.guarantee_failures === 0 && v.minimality_failures === 0 && v.bound_violations === 0,
      text: `Exhaustive check: all ${v.triples.toLocaleString()} (M, S, U) triples with M, S = 0…60 and U = 0…30: ${v.guarantee_failures + v.minimality_failures + v.bound_violations} failures`,
    });
  }
  els.guarantee.innerHTML = rows
    .map(
      (r) =>
        `<div class="check ${r.ok ? 'ok' : 'bad'}"><span class="check-mark">${r.ok ? '✓' : '✕'}</span><span>${r.text}</span></div>`,
    )
    .join('');
  els.guaranteeBadge.textContent = gi.ok ? 'holds for this state' : 'check failed';
  els.guaranteeBadge.className = `badge ${gi.ok ? 'ok' : 'bad'}`;
}

function drawSweep() {
  if (!els.sweepChart) return;
  if (!sweepState.sweep) {
    const ctx = els.sweepChart.getContext('2d');
    els.sweepChart.width = 720;
    els.sweepChart.height = 260;
    ctx.clearRect(0, 0, 720, 260);
    ctx.fillStyle = '#6f6858';
    ctx.font = '13px "IBM Plex Mono", Menlo, monospace';
    ctx.textAlign = 'center';
    ctx.fillText('Run  python -m traffiq.experiments  and serve the app to load this chart.', 360, 130);
    return;
  }
  const sweep = sweepState.sweep;
  const metric = sweepState.metric;
  const labels = sweep.err2.map((row) => row.margin);
  const series = [
    { name: 'Sensor error ±2', color: '#c8401f', values: sweep.err2.map((r) => r[metric]) },
    { name: 'Sensor error ±5', color: '#b98218', values: sweep.err5.map((r) => r[metric]) },
  ];
  groupedBars(els.sweepChart, {
    labels,
    series,
    yLabel: metric === 'loss_cycles' ? 'cycles with loss' : 'mean queue (veh)',
  });
  drawLegend(els.sweepLegend, series);
}
