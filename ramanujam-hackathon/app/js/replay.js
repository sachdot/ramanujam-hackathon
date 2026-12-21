// Corridor replay: matched, animated comparison of controllers on identical arrivals.

import {
  CONST,
  CONTROLLER_META,
  SCENARIOS,
  makeInputs,
  simulate,
} from './model.js';
import { lineChart, drawLegend } from './charts.js';

const COLORS = {
  main: '#c8401f',
  side: '#c9902a',
  block: '#3b5d4b',
  traffic: '#2f6a4d',
  queue: '#c8401f',
  fixed: '#6f6858',
  bgRoad: '#e1d6bd',
  bgRoadEdge: '#b9aa8c',
  junction: '#1d1a15',
  junctionEdge: '#1d1a15',
  cell: '#e8dfca',
  cellEdge: '#c3b595',
  text: '#17140f',
  muted: '#6f6858',
  amber: '#c9902a',
  red: '#c8401f',
  green: '#2f6a4d',
};

const COMPARE_SETS = {
  qo_tf: ['queue_only', 'traffic'],
  fx_tf: ['fixed', 'traffic'],
  tf_only: ['traffic'],
  fx_qo: ['fixed', 'queue_only'],
};

const state = {
  scenarioKey: 'bottleneck',
  seed: 0,
  errorRange: 2,
  margin: 2,
  compare: 'qo_tf',
  speed: 6,
  inputs: null,
  runs: {},
  elapsedUnits: 0,
  playing: false,
  rafId: null,
  lastTs: 0,
  readoutKey: '',
};

let els = {};
let cards = [];

const clamp = (v, lo, hi) => Math.max(lo, Math.min(hi, v));

export function initReplay() {
  els = {
    scenario: document.getElementById('rp-scenario'),
    seed: document.getElementById('rp-seed'),
    dice: document.getElementById('rp-dice'),
    error: document.getElementById('rp-error'),
    errorOut: document.getElementById('rp-error-out'),
    margin: document.getElementById('rp-margin'),
    marginOut: document.getElementById('rp-margin-out'),
    compare: document.getElementById('rp-compare'),
    speed: document.getElementById('rp-speed'),
    speedOut: document.getElementById('rp-speed-out'),
    play: document.getElementById('rp-play'),
    step: document.getElementById('rp-step'),
    finish: document.getElementById('rp-finish'),
    reset: document.getElementById('rp-reset'),
    note: document.getElementById('rp-note'),
    cards: document.getElementById('rp-cards'),
    chart: document.getElementById('rp-chart'),
    legend: document.getElementById('rp-legend'),
    readout: document.getElementById('rp-readout'),
    ruleBadge: document.getElementById('rp-rule-badge'),
  };

  if (!els.cards) return;

  els.scenario.value = state.scenarioKey;
  els.seed.value = state.seed;
  els.error.value = state.errorRange;
  els.margin.value = state.margin;
  els.compare.value = state.compare;
  els.speed.value = state.speed;
  syncSliderLabels();

  els.scenario.addEventListener('change', () => {
    state.scenarioKey = els.scenario.value;
    rebuild();
  });
  els.seed.addEventListener('change', () => {
    state.seed = clamp(parseInt(els.seed.value || '0', 10) || 0, 0, 9999);
    els.seed.value = state.seed;
    rebuild();
  });
  els.dice.addEventListener('click', () => {
    state.seed = Math.floor(Math.random() * 100);
    els.seed.value = state.seed;
    rebuild();
  });
  els.error.addEventListener('input', () => {
    state.errorRange = Number(els.error.value);
    syncSliderLabels();
    rebuild();
  });
  els.margin.addEventListener('input', () => {
    state.margin = Number(els.margin.value);
    syncSliderLabels();
    rebuild();
  });
  els.compare.addEventListener('change', () => {
    state.compare = els.compare.value;
    rebuild();
  });
  els.speed.addEventListener('input', () => {
    state.speed = Number(els.speed.value);
    syncSliderLabels();
  });
  els.play.addEventListener('click', togglePlay);
  els.step.addEventListener('click', stepCycle);
  els.finish.addEventListener('click', finishRun);
  els.reset.addEventListener('click', () => {
    pause();
    state.elapsedUnits = 0;
    draw();
  });

  document.addEventListener('keydown', (event) => {
    const tab = document.getElementById('tab-replay');
    if (!tab || !tab.classList.contains('active')) return;
    if (event.target && ['INPUT', 'SELECT', 'TEXTAREA'].includes(event.target.tagName)) return;
    if (event.code === 'Space') {
      event.preventDefault();
      togglePlay();
    } else if (event.key === 'ArrowRight') {
      event.preventDefault();
      stepCycle();
    }
  });

  rebuild();
}

function slotMs() {
  return 120 / (0.4 + 0.6 * state.speed);
}

function syncSliderLabels() {
  els.errorOut.textContent = `±${state.errorRange} spaces`;
  els.marginOut.textContent = `${state.margin} spaces`;
  const s = slotMs();
  els.speedOut.textContent = `${(CONST.CYCLE_UNITS * s / 1000).toFixed(1)} s / cycle`;
}

function scenario() {
  return SCENARIOS[state.scenarioKey];
}

function rebuild() {
  const sc = scenario();
  state.inputs = makeInputs(sc, state.seed, state.errorRange);
  state.runs = {};
  for (const key of Object.keys(CONTROLLER_META)) {
    state.runs[key] = simulate(key, sc, state.inputs, state.margin);
  }
  state.elapsedUnits = 0;
  state.readoutKey = '';
  if (state.playing) pause();
  els.note.textContent = sc.note + (sc.fixedError !== undefined ? ' (The worked example keeps its fixed sensor reading; error and arrival controls do not change it.)' : '');
  els.ruleBadge.textContent = sc.label;
  buildCards();
  draw();
}

function visibleControllers() {
  return COMPARE_SETS[state.compare] || COMPARE_SETS.qo_tf;
}

function buildCards() {
  const sc = scenario();
  const keys = visibleControllers();
  els.cards.dataset.count = String(keys.length);
  els.cards.innerHTML = keys
    .map((key) => {
      const meta = CONTROLLER_META[key];
      return `
        <div class="panel card" data-ctrl="${key}">
          <div class="card-head">
            <div class="card-title"><span class="dot" style="background:${meta.color}"></span>${meta.label}</div>
            <div class="cycle-pill">cycle <b data-field="cycle">–</b> / ${sc.cycles}</div>
          </div>
          <canvas class="corridor-canvas" data-ctrl="${key}" width="720" height="330"></canvas>
          <div class="lane-legend">
            <span><i style="background:${COLORS.main}"></i>main road</span>
            <span><i style="background:${COLORS.side}"></i>side road</span>
            <span><i style="background:${COLORS.block}"></i>vehicles in block</span>
            <span><i class="dash"></i>protected free space (U)</span>
          </div>
          <div class="stat-row">
            <div class="stat"><span class="stat-label">Queue now</span><b class="stat-value" data-field="now">0</b></div>
            <div class="stat"><span class="stat-label">Mean queue</span><b class="stat-value" data-field="mean">–</b></div>
            <div class="stat"><span class="stat-label">Crossed</span><b class="stat-value" data-field="crossed">0</b></div>
            <div class="stat"><span class="stat-label">Main loss vs QO</span><b class="stat-value" data-field="loss">–</b></div>
          </div>
        </div>`;
    })
    .join('');
  cards = keys.map((key) => {
    const card = els.cards.querySelector(`.card[data-ctrl="${key}"]`);
    return {
      key,
      card,
      canvas: card.querySelector('canvas'),
      cycle: card.querySelector('[data-field="cycle"]'),
      now: card.querySelector('[data-field="now"]'),
      mean: card.querySelector('[data-field="mean"]'),
      crossed: card.querySelector('[data-field="crossed"]'),
      loss: card.querySelector('[data-field="loss"]'),
    };
  });
}

function totalUnits() {
  return scenario().cycles * CONST.CYCLE_UNITS;
}

function frameInfo() {
  const sc = scenario();
  const total = totalUnits();
  const elapsed = clamp(state.elapsedUnits, 0, total);
  const finished = elapsed >= total - 1e-9;
  let cycleIndex;
  let progress;
  if (finished) {
    cycleIndex = sc.cycles - 1;
    progress = CONST.CYCLE_UNITS;
  } else {
    cycleIndex = Math.floor(elapsed / CONST.CYCLE_UNITS);
    progress = elapsed - cycleIndex * CONST.CYCLE_UNITS;
  }
  const completedCycles = finished ? sc.cycles : cycleIndex;
  return { cycleIndex, progress, completedCycles, finished, sc };
}

function cycleTiming(row, progress, finished) {
  const g = row.g;
  const mainPhaseEnd = g;
  const clearance1End = g + CONST.UNIT_CLEARANCE;
  const sidePhaseEnd = g + CONST.UNIT_CLEARANCE + (CONST.SLOTS - g);
  const mainCross = Math.min(row.xMain, clamp(Math.floor(Math.min(progress, mainPhaseEnd) + 1e-9), 0, row.xMain));
  const sideCross = Math.min(
    row.xSide,
    clamp(Math.floor(Math.max(0, progress - clearance1End) + 1e-9), 0, row.xSide),
  );
  let mainLight;
  let sideLight;
  if (finished) {
    mainLight = 'red';
    sideLight = 'red';
  } else if (progress < mainPhaseEnd) {
    mainLight = 'green';
    sideLight = 'red';
  } else if (progress < clearance1End) {
    mainLight = 'yellow';
    sideLight = 'red';
  } else if (progress < sidePhaseEnd) {
    mainLight = 'red';
    sideLight = 'green';
  } else if (progress < CONST.CYCLE_UNITS) {
    mainLight = 'red';
    sideLight = 'yellow';
  } else {
    mainLight = 'red';
    sideLight = 'red';
  }
  return { mainCross, sideCross, mainLight, sideLight, clearance1End, sidePhaseEnd };
}

// ---------- Canvas rendering ----------

function rr(ctx, x, y, w, h) {
  ctx.beginPath();
  ctx.rect(x, y, w, h);
}

function pill(ctx, cx, cy, text, opts = {}) {
  const { bg = 'rgba(244,238,224,0.94)', fg = COLORS.text, border = 'rgba(23,20,15,0.28)', size = 12, weight = 600, align = 'center', padX = 8 } = opts;
  ctx.font = `${weight} ${size}px ui-monospace, SFMono-Regular, Menlo, Consolas, monospace`;
  const w = ctx.measureText(text).width + padX * 2;
  const h = size + 10;
  let x = cx - w / 2;
  if (align === 'left') x = cx;
  if (align === 'right') x = cx - w;
  rr(ctx, x, cy - h / 2, w, h, h / 2);
  ctx.fillStyle = bg;
  ctx.fill();
  ctx.strokeStyle = border;
  ctx.lineWidth = 1;
  ctx.stroke();
  ctx.fillStyle = fg;
  ctx.textAlign = 'center';
  ctx.textBaseline = 'middle';
  ctx.fillText(text, x + w / 2, cy + 0.5);
  return { x, w };
}

function road(ctx, x, y, w, h) {
  ctx.fillStyle = COLORS.bgRoad;
  rr(ctx, x, y, w, h, 3);
  ctx.fill();
  ctx.strokeStyle = COLORS.bgRoadEdge;
  ctx.lineWidth = 1;
  ctx.stroke();
}

function junction(ctx, x, y, w, h, label) {
  ctx.fillStyle = COLORS.junction;
  rr(ctx, x, y, w, h, 10);
  ctx.fill();
  ctx.strokeStyle = COLORS.junctionEdge;
  ctx.lineWidth = 1.5;
  ctx.stroke();
  ctx.fillStyle = '#f4eee0';
  ctx.font = '700 18px Fraunces, Georgia, serif';
  ctx.textAlign = 'center';
  ctx.textBaseline = 'middle';
  ctx.fillText(label, x + w / 2, y + 18);
}

function light(ctx, x, y, state, label) {
  const color = state === 'green' ? COLORS.green : state === 'yellow' ? COLORS.amber : COLORS.red;
  ctx.save();
  if (state !== 'red') {
    ctx.shadowColor = color;
    ctx.shadowBlur = 12;
  }
  ctx.fillStyle = state === 'red' ? '#b8aa8e' : color;
  ctx.beginPath();
  ctx.arc(x, y, 8, 0, Math.PI * 2);
  ctx.fill();
  ctx.restore();
  ctx.strokeStyle = 'rgba(23,20,15,0.4)';
  ctx.lineWidth = 1.5;
  ctx.beginPath();
  ctx.arc(x, y, 10, 0, Math.PI * 2);
  ctx.stroke();
  if (label) {
    ctx.fillStyle = COLORS.muted;
    ctx.font = '600 10px ui-sans-serif, system-ui, Segoe UI, sans-serif';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.fillText(label, x, y + 20);
  }
}

function drawPanel(canvas, card, frame) {
  const { cycleIndex, progress, finished } = frame;
  const run = state.runs[card.key];
  const row = run.trace[cycleIndex];
  const { mainCross, sideCross, mainLight, sideLight, sidePhaseEnd } = cycleTiming(row, progress, finished);
  const mainNow = row.mainStart - mainCross;
  const sideNow = row.sideStart - sideCross;
  const linkNow = row.linkBefore + mainCross;

  const ctx = canvas.getContext('2d');
  const dpr = Math.min(window.devicePixelRatio || 1, 2);
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.clearRect(0, 0, 720, 330);
  ctx.textBaseline = 'middle';

  // Roads
  road(ctx, 0, 152, 152, 32);      // main approach
  road(ctx, 212, 150, 346, 36);    // block
  road(ctx, 614, 152, 106, 32);    // exit past B
  road(ctx, 168, 26, 26, 88);      // side exit (top)
  road(ctx, 168, 222, 26, 106);    // side approach (bottom)

  // Lane markings
  ctx.strokeStyle = 'rgba(23,20,15,0.3)';
  ctx.lineWidth = 1.5;
  ctx.setLineDash([8, 7]);
  ctx.beginPath();
  ctx.moveTo(0, 168);
  ctx.lineTo(140, 168);
  ctx.stroke();
  ctx.beginPath();
  ctx.moveTo(181, 26);
  ctx.lineTo(181, 104);
  ctx.stroke();
  ctx.beginPath();
  ctx.moveTo(181, 236);
  ctx.lineTo(181, 326);
  ctx.stroke();
  ctx.setLineDash([]);

  // Junctions
  junction(ctx, 150, 112, 62, 112, 'A');
  junction(ctx, 556, 112, 60, 112, 'B');

  // Main queue vehicles
  const visibleMain = Math.min(mainNow, 16);
  for (let i = 0; i < visibleMain; i += 1) {
    const x = 146 - 8 - i * 8;
    ctx.fillStyle = COLORS.main;
    rr(ctx, x, 160.5, 6.2, 15, 2);
    ctx.fill();
  }
  if (mainNow > 16) {
    ctx.fillStyle = COLORS.muted;
    ctx.font = '600 10px ui-monospace, Menlo, monospace';
    ctx.textAlign = 'left';
    ctx.fillText(`+${mainNow - 16}`, 2, 147);
  }

  // Side queue vehicles
  const visibleSide = Math.min(sideNow, 12);
  for (let i = 0; i < visibleSide; i += 1) {
    const y = 228 + i * 8;
    ctx.fillStyle = COLORS.side;
    rr(ctx, 170.5, y, 21, 6.2, 2);
    ctx.fill();
  }
  if (sideNow > 12) {
    ctx.fillStyle = COLORS.muted;
    ctx.font = '600 10px ui-monospace, Menlo, monospace';
    ctx.textAlign = 'center';
    ctx.fillText(`+${sideNow - 12}`, 181, 319);
  }

  // Block cells
  const protectedCount = card.key === 'traffic' ? row.upperBound : 0;
  const flashMain = !finished && progress > 0 && mainCross > 0 && (progress - Math.floor(progress)) < 0.4;
  for (let i = 0; i < CONST.SLOTS; i += 1) {
    const x = 220 + i * 11;
    const filled = i < linkNow;
    rr(ctx, x, 155, 9, 26, 2);
    if (filled) {
      const isLast = flashMain && i === linkNow - 1;
      ctx.fillStyle = isLast ? '#e9a37c' : COLORS.block;
      ctx.fill();
      ctx.fillStyle = 'rgba(244,238,224,0.55)';
      rr(ctx, x + 2.2, 160, 4.6, 7, 1.5);
      ctx.fill();
    } else {
      ctx.fillStyle = COLORS.cell;
      ctx.fill();
      ctx.strokeStyle = COLORS.cellEdge;
      ctx.lineWidth = 1;
      ctx.stroke();
      if (i >= CONST.CAPACITY - protectedCount) {
        ctx.save();
        ctx.setLineDash([3, 3]);
        ctx.strokeStyle = COLORS.side;
        ctx.lineWidth = 1.4;
        rr(ctx, x + 0.5, 155.5, 8, 25, 2);
        ctx.stroke();
        ctx.restore();
      }
    }
  }

  // Cycle timeline strip above the block
  const stripX = 220;
  const stripY = 88;
  const stripW = 330;
  const stripH = 14;
  const unit = stripW / CONST.CYCLE_UNITS;
  const g = row.g;
  const segments = [
    { len: g, color: COLORS.main },
    { len: CONST.UNIT_CLEARANCE, color: '#9a8d73' },
    { len: CONST.SLOTS - g, color: COLORS.side },
    { len: CONST.UNIT_CLEARANCE, color: '#9a8d73' },
  ];
  let sx = stripX;
  ctx.save();
  rr(ctx, stripX, stripY, stripW, stripH, 4);
  ctx.clip();
  ctx.fillStyle = '#e8dfca';
  ctx.fillRect(stripX, stripY, stripW, stripH);
  for (const seg of segments) {
    ctx.fillStyle = seg.color;
    ctx.fillRect(sx, stripY, seg.len * unit, stripH);
    sx += seg.len * unit;
  }
  const playX = stripX + clamp(progress, 0, CONST.CYCLE_UNITS) * unit;
  ctx.fillStyle = 'rgba(23,20,15,0.92)';
  ctx.fillRect(playX - 1.2, stripY - 2, 2.4, stripH + 4);
  ctx.restore();
  ctx.strokeStyle = 'rgba(23,20,15,0.35)';
  ctx.lineWidth = 1;
  rr(ctx, stripX, stripY, stripW, stripH, 4);
  ctx.stroke();
  ctx.font = '700 11px ui-monospace, Menlo, monospace';
  ctx.textAlign = 'center';
  if (g * unit >= 44) {
    ctx.fillStyle = '#f4eee0';
    ctx.fillText(`${g * 2} s`, stripX + (g * unit) / 2, stripY + stripH / 2 + 0.5);
  }
  if ((CONST.SLOTS - g) * unit >= 44) {
    const cx = stripX + g * unit + CONST.UNIT_CLEARANCE * unit + ((CONST.SLOTS - g) * unit) / 2;
    ctx.fillStyle = '#1d1a15';
    ctx.fillText(`${(CONST.SLOTS - g) * 2} s`, cx, stripY + stripH / 2 + 0.5);
  }
  ctx.fillStyle = COLORS.muted;
  ctx.font = '600 10px ui-monospace, Menlo, monospace';
  ctx.textAlign = 'left';
  ctx.fillText('66 s cycle', stripX, stripY - 10);
  ctx.textAlign = 'right';
  ctx.fillText(`g = ${g} slots`, stripX + stripW, stripY - 10);

  // Signal lights
  light(ctx, 126, 136, mainLight, 'main');
  light(ctx, 206, 246, sideLight, 'side');

  // Labels and badges
  pill(ctx, 12, 120, `M = ${mainNow}`, { align: 'left', fg: COLORS.main, size: 13 });
  pill(ctx, 208, 300, `S = ${sideNow}`, { align: 'left', fg: COLORS.side, size: 13 });
  ctx.font = '700 11px ui-monospace, Menlo, monospace';
  ctx.fillStyle = COLORS.muted;
  ctx.textAlign = 'left';
  ctx.fillText(`BLOCK · L ${linkNow}/30 · R ${Math.max(0, 30 - linkNow)} free`, 220, 136);

  const atBottleneck = scenario().restrictedFrom && row.cycle >= scenario().restrictedFrom && row.cycle <= scenario().restrictedTo;
  if (atBottleneck) {
    pill(ctx, 586, 248, `B releases ${row.release} · restriction`, {
      bg: '#1d1a15',
      fg: '#f4eee0',
      border: '#1d1a15',
      size: 11.5,
      weight: 700,
    });
  } else {
    pill(ctx, 586, 248, `B releases ${row.release}`, {
      bg: 'rgba(244,238,224,0.94)',
      fg: '#2c261d',
      border: 'rgba(23,20,15,0.28)',
      size: 11.5,
    });
  }

  // Road names
  ctx.fillStyle = COLORS.muted;
  ctx.font = '600 10px ui-sans-serif, system-ui, Segoe UI, sans-serif';
  ctx.textAlign = 'left';
  ctx.fillText('MAIN ROAD', 10, 198);
  ctx.save();
  ctx.translate(158, 286);
  ctx.rotate(-Math.PI / 2);
  ctx.textAlign = 'center';
  ctx.fillText('SIDE ROAD', 0, 0);
  ctx.restore();

  // Footer state line
  ctx.fillStyle = COLORS.muted;
  ctx.font = '600 11px ui-monospace, Menlo, monospace';
  ctx.textAlign = 'left';
  const sensorText = card.key === 'traffic' ? `sensor ${row.reading} → U ${row.upperBound} → g* ${row.g}` : `g ${row.g}`;
  ctx.fillText(`cycle ${row.cycle}: ${sensorText}`, 12, 322);

  // Card DOM updates
  card.cycle.textContent = String(row.cycle);
  card.now.textContent = String(mainNow + sideNow);
  let completedQueue = 0;
  for (let i = 0; i < frame.completedCycles; i += 1) completedQueue += run.trace[i].queueAfter;
  card.mean.textContent = frame.completedCycles > 0 ? (completedQueue / frame.completedCycles).toFixed(1) : '–';

  let crossed = 0;
  let losses = 0;
  for (let i = 0; i < cycleIndex; i += 1) {
    crossed += run.trace[i].xMain + run.trace[i].xSide;
    losses += run.trace[i].loss;
  }
  if (finished) {
    crossed += row.xMain + row.xSide;
    losses += row.loss;
  } else {
    crossed += mainCross + sideCross;
  }
  card.crossed.textContent = String(crossed);
  if (card.key === 'queue_only') card.loss.textContent = '—';
  else card.loss.textContent = String(losses);
}

// ---------- Draw full frame ----------

function draw() {
  const frame = frameInfo();
  for (const card of cards) drawPanel(card.canvas, card, frame);

  const keys = visibleControllers();
  const labels = frame.sc.traceLabels || Array.from({ length: frame.sc.cycles }, (_, i) => i + 1);
  const series = keys.map((key) => ({
    name: CONTROLLER_META[key].short,
    color: CONTROLLER_META[key].color,
    values: state.runs[key].trace.map((r) => r.queueAfter),
  }));
  lineChart(els.chart, {
    labels,
    series,
    cursor: frame.cycleIndex,
    revealCount: frame.completedCycles,
    xTickEvery: frame.sc.cycles > 20 ? 10 : 1,
    yLabel: 'vehicles waiting',
  });
  drawLegend(els.legend, series);

  // Readout (only rebuild when the cycle changes or the run finishes)
  const row = state.runs[keys[0]].trace[frame.cycleIndex];
  const readoutKey = `${frame.cycleIndex}|${frame.finished}|${keys.join(',')}|${state.seed}|${state.errorRange}|${state.margin}|${state.scenarioKey}`;
  if (readoutKey !== state.readoutKey) {
    state.readoutKey = readoutKey;
    els.readout.innerHTML = buildReadout(frame, keys);
  }

  els.play.textContent = state.playing ? '❚❚ Pause' : '▶ Play';
  els.play.classList.toggle('primary', !state.playing);
  els.play.setAttribute('aria-pressed', String(state.playing));
}

function readoutBlock(key, row, finished) {
  const meta = CONTROLLER_META[key];
  const t = row;
  const greenText = (g) => `${g * 2} s main · ${(30 - g) * 2} s side`;
  if (key === 'traffic') {
    const steps = [
      ['B release', `d = min(L, b) = min(${t.linkOccupancyBeforeRelease}, ${t.release}) = ${t.released} → link ${t.linkBefore} → R = 30 − ${t.linkBefore} = <b>${t.room}</b>`],
      ['Sensor', `reading = clip(R + error, 0, 30) = clip(${t.room} + (${t.error >= 0 ? '+' : '−'}${Math.abs(t.error)}), 0, 30) = <b>${t.reading}</b>`],
      ['Safety bound', `U = min(30, reading + margin) = min(30, ${t.reading} + ${state.margin}) = <b>${t.upperBound}</b>`],
      ['Queue split', `g0 = clip(⌊(30 + M − S) / 2⌋, 5, 25) = clip(⌊(30 + ${t.mainStart} − ${t.sideStart}) / 2⌋, 5, 25) = <b>${t.g0}</b>`],
      ['TRAFFIQ rule', `g* = max(5, min(g0, M, U)) = max(5, min(${t.g0}, ${t.mainStart}, ${t.upperBound})) = <b>${t.gStar ?? t.g}</b>`],
    ];
    return `
      <div class="readout-block">
        <div class="readout-title"><span class="dot" style="background:${meta.color}"></span>${meta.label} <span class="muted">· cycle ${t.cycle}</span></div>
        <ol class="rule-steps">
          ${steps.map(([name, expr]) => `<li><span class="step-name">${name}</span><code>${expr}</code></li>`).join('')}
        </ol>
        <div class="readout-result">g* = <b>${t.g}</b> slots → <b>${greenText(t.g)}</b> · crosses <b>${t.xMain}</b> main + <b>${t.xSide}</b> side = <b>${t.xMain + t.xSide}</b></div>
        <div class="readout-sub">Main-road loss vs queue-only: <b>${t.loss}</b> ≤ max(0, R − U) = ${Math.max(0, t.room - t.upperBound)} · queue after cycle: ${t.queueAfter}</div>
      </div>`;
  }
  if (key === 'queue_only') {
    return `
      <div class="readout-block">
        <div class="readout-title"><span class="dot" style="background:${meta.color}"></span>${meta.label} <span class="muted">· cycle ${t.cycle}</span></div>
        <ol class="rule-steps">
          <li><span class="step-name">Queue split</span><code>g0 = clip(⌊(30 + ${t.mainStart} − ${t.sideStart}) / 2⌋, 5, 25) = <b>${t.g0}</b></code></li>
          <li><span class="step-name">Capacity ignored</span><code>R = ${t.room} free, but g = g0 regardless of room</code></li>
        </ol>
        <div class="readout-result">g = <b>${t.g}</b> slots → <b>${greenText(t.g)}</b> · crosses <b>${t.xMain}</b> main + <b>${t.xSide}</b> side = <b>${t.xMain + t.xSide}</b></div>
        <div class="readout-sub">Main flow F = min(M, g0, R) = min(${t.mainStart}, ${t.g0}, ${t.room}) = ${t.xMain} · queue after cycle: ${t.queueAfter}</div>
      </div>`;
  }
  return `
    <div class="readout-block">
      <div class="readout-title"><span class="dot" style="background:${meta.color}"></span>${meta.label} <span class="muted">· cycle ${t.cycle}</span></div>
      <ol class="rule-steps">
        <li><span class="step-name">Fixed timer</span><code>g = 15 slots (ignores queues and free space)</code></li>
      </ol>
      <div class="readout-result">g = <b>${t.g}</b> slots → <b>${greenText(t.g)}</b> · crosses <b>${t.xMain}</b> main + <b>${t.xSide}</b> side = <b>${t.xMain + t.xSide}</b></div>
      <div class="readout-sub">Queue after cycle: ${t.queueAfter} · lost main departures vs queue-only: ${t.loss}</div>
    </div>`;
}

function buildReadout(frame, keys) {
  const parts = keys.map((key) => readoutBlock(key, state.runs[key].trace[frame.cycleIndex], frame.finished));
  if (frame.finished) {
    const sc = scenario();
    const lines = keys
      .map((key) => {
        const r = state.runs[key];
        return `<span><span class="dot" style="background:${CONTROLLER_META[key].color}"></span>${CONTROLLER_META[key].short}: <b>${r.meanQueue.toFixed(1)}</b> mean queue</span>`;
      })
      .join('');
    let extra = '';
    if (keys.includes('queue_only') && keys.includes('traffic')) {
      const q = state.runs.queue_only.meanQueue;
      const t = state.runs.traffic.meanQueue;
      const pct = q > 0 ? (100 * (q - t)) / q : 0;
      extra = `<span class="summary-accent">${pct >= 0 ? '−' : '+'}${Math.abs(pct).toFixed(1)}% vs queue-only</span>`;
    }
    parts.push(`
      <div class="run-summary">
        <div class="summary-title">Run complete · ${sc.cycles} ${sc.cycles === 1 ? 'cycle' : 'cycles'} · seed ${state.seed}${sc.fixedError === undefined ? ` · error ±${state.errorRange} · margin ${state.margin}` : ''}</div>
        <div class="summary-line">${lines}${extra}</div>
      </div>`);
  }
  return parts.join('');
}

// ---------- Transport ----------

function pause() {
  state.playing = false;
  if (state.rafId) cancelAnimationFrame(state.rafId);
  state.rafId = null;
}

function togglePlay() {
  if (state.playing) {
    pause();
    draw();
    return;
  }
  if (state.elapsedUnits >= totalUnits() - 1e-9) state.elapsedUnits = 0;
  state.playing = true;
  state.lastTs = 0;
  state.rafId = requestAnimationFrame(tick);
  draw();
}

function tick(ts) {
  if (!state.playing) return;
  if (!state.lastTs) state.lastTs = ts;
  const dt = Math.min(100, ts - state.lastTs);
  state.lastTs = ts;
  state.elapsedUnits += dt / slotMs();
  const total = totalUnits();
  if (state.elapsedUnits >= total) {
    state.elapsedUnits = total;
    state.playing = false;
    state.rafId = null;
    draw();
    return;
  }
  draw();
  state.rafId = requestAnimationFrame(tick);
}

function stepCycle() {
  pause();
  const total = totalUnits();
  const next = (Math.floor(state.elapsedUnits / CONST.CYCLE_UNITS + 1e-9) + 1) * CONST.CYCLE_UNITS;
  state.elapsedUnits = Math.min(total, next);
  draw();
}

function finishRun() {
  pause();
  state.elapsedUnits = totalUnits();
  draw();
}
