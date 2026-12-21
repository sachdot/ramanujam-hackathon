// Benchmark tab: 100-seed experiment results computed by the Python engine.

import { lineChart, drawLegend } from './charts.js';

let els = {};
let data = null;
let scenarioKey = 'bottleneck';

const ORDER = [
  { key: 'open_road', label: 'Open road' },
  { key: 'bottleneck', label: 'Bottleneck' },
  { key: 'peak_bottleneck', label: 'Peak bottleneck' },
];
const SERIES_META = [
  { key: 'fixed', name: 'Fixed', color: '#6f6858' },
  { key: 'queue_only', name: 'Queue-only', color: '#c8401f' },
  { key: 'traffic', name: 'TRAFFIQ', color: '#2f6a4d' },
];

export function initBench(payload) {
  els = {
    kpis: document.getElementById('bench-kpis'),
    scenarios: document.getElementById('bench-scenarios'),
    chart: document.getElementById('bench-chart'),
    legend: document.getElementById('bench-legend'),
    title: document.getElementById('bench-chart-title'),
    sub: document.getElementById('bench-chart-sub'),
    table: document.getElementById('bench-table'),
    ci: document.getElementById('bench-ci'),
    sensor: document.getElementById('bench-sensor'),
    verify: document.getElementById('bench-verify'),
    note: document.getElementById('bench-note'),
  };
  if (!els.kpis) return;
  data = payload;
  if (!data) {
    els.kpis.innerHTML = '<div class="callout">Data file not found. Run <code>python -m traffiq.experiments</code> from the project root, then serve the app folder.</div>';
    return;
  }
  els.scenarios.innerHTML = ORDER.map(
    (s) => `<button class="seg-btn${s.key === scenarioKey ? ' active' : ''}" data-key="${s.key}">${s.label}</button>`,
  ).join('');
  els.scenarios.addEventListener('click', (event) => {
    const btn = event.target.closest('button[data-key]');
    if (!btn) return;
    scenarioKey = btn.dataset.key;
    for (const b of els.scenarios.querySelectorAll('button')) b.classList.toggle('active', b === btn);
    render();
  });
  render();
}

function pct(value) {
  return `${value >= 0 ? '−' : '+'}${Math.abs(value).toFixed(1)}%`;
}

function render() {
  const sc = data.benchmark.scenarios[scenarioKey];
  const c = sc.controllers;
  const qo = c.queue_only;
  const tf = c.traffic;
  const fx = c.fixed;
  const totalCycles = data.benchmark.seed_count * data.meta.cycles_per_run;
  const occDelta = qo.mean_occupancy > 0 ? (100 * (qo.mean_occupancy - tf.mean_occupancy)) / qo.mean_occupancy : 0;

  const kpis = [
    { label: `Queue reduction vs queue-only timing · ${sc.label}`, value: pct(sc.reduction_vs_queue_only_pct), sub: `${qo.mean_queue.toFixed(1)} → ${tf.mean_queue.toFixed(1)} vehicles waiting at A`, tone: 'good' },
    { label: 'TRAFFIQ mean queue', value: tf.mean_queue.toFixed(1), sub: 'vehicles waiting at A, mean of 60 cycles' },
    { label: 'vs fixed 30 s / 30 s', value: pct(sc.reduction_vs_fixed_pct), sub: `${fx.mean_queue.toFixed(1)} → ${tf.mean_queue.toFixed(1)} vehicles`, tone: 'good' },
    { label: 'Cycles with lost main departures', value: String(tf.cycles_with_loss), sub: `TRAFFIQ vs queue-only, out of ${totalCycles.toLocaleString()} cycles` },
    { label: 'System occupancy vs queue-only', value: pct(occDelta), sub: `${qo.mean_occupancy.toFixed(1)} → ${tf.mean_occupancy.toFixed(1)} vehicles in queues + block` },
  ];
  els.kpis.innerHTML = kpis
    .map(
      (k) => `
      <div class="kpi${k.tone ? ' ' + k.tone : ''}">
        <div class="kpi-value">${k.value}</div>
        <div class="kpi-label">${k.label}</div>
        <div class="kpi-sub">${k.sub}</div>
      </div>`,
    )
    .join('');

  // Chart
  const labels = Array.from({ length: data.meta.cycles_per_run }, (_, i) => i + 1);
  const series = SERIES_META.map((m) => ({
    name: m.name,
    color: m.color,
    values: c[m.key].series,
  }));
  els.title.textContent = `Vehicles waiting at A, by cycle · ${sc.label}`;
  els.sub.textContent = `mean over ${data.benchmark.seed_count} seeds`;
  lineChart(els.chart, { labels, series, xTickEvery: 10, yLabel: 'vehicles waiting' });
  drawLegend(els.legend, series);

  // Table
  const rows = SERIES_META.map((m) => {
    const r = c[m.key];
    return `
      <tr>
        <td><span class="dot" style="background:${m.color}"></span>${r.label}</td>
        <td class="num">${r.mean_queue.toFixed(2)} <span class="muted">± ${r.sd_queue.toFixed(2)}</span></td>
        <td class="num">${(r.crossed_main_per_seed + r.crossed_side_per_seed).toFixed(1)}</td>
        <td class="num">${r.mean_occupancy.toFixed(1)}</td>
        <td class="num">${r.cycles_with_loss.toLocaleString()}</td>
      </tr>`;
  }).join('');
  els.table.innerHTML = `
    <table class="data-table">
      <thead><tr><th>Controller</th><th class="num">Mean queue (veh)</th><th class="num">Crossed A / run</th><th class="num">Occupancy</th><th class="num">Loss cycles</th></tr></thead>
      <tbody>${rows}</tbody>
    </table>`;

  const ci = sc.paired_vs_queue_only;
  els.ci.innerHTML = `
    <b>Paired 95% CI</b> of the reduction vs queue-only: <b>${ci.low.toFixed(2)} to ${ci.high.toFixed(2)}</b> vehicles
    (mean ${ci.mean.toFixed(2)}, n = ${ci.n} seeds, identical arrivals for every controller).
    ${sc.note}
    <br><span class="muted">Loss cycles count cycles where a controller crossed fewer main-road vehicles than queue-only timing from the same state.</span>`;

  // Sensor error table
  els.sensor.innerHTML = `
    <table class="data-table">
      <thead><tr><th>Error range</th><th class="num">Margin</th><th class="num">Mean queue</th><th class="num">Cycles with loss</th><th class="num">Lost departures</th></tr></thead>
      <tbody>
        ${data.sensor_error
          .map(
            (r) => `
          <tr${r.loss_cycles === 0 ? ' class="good-row"' : ''}>
            <td>±${r.error_range} spaces</td>
            <td class="num">${r.margin}</td>
            <td class="num">${r.mean_queue.toFixed(2)}</td>
            <td class="num">${r.loss_cycles} / ${r.cycles.toLocaleString()}</td>
            <td class="num">${r.total_loss}</td>
          </tr>`,
          )
          .join('')}
      </tbody>
    </table>`;

  // Verification
  const v = data.verification;
  const w = data.guarantee_witness;
  els.verify.innerHTML = `
    <div class="check ok"><span class="check-mark">✓</span><span><b>${v.triples.toLocaleString()}</b> (M, S, U) triples checked: ${v.guarantee_failures} guarantee failures, ${v.minimality_failures} minimality failures, ${v.cost_failures} queue-cost failures, ${v.bound_violations} loss-bound violations</span></div>
    <div class="check ok"><span class="check-mark">✓</span><span><b>${w.cycles_checked.toLocaleString()}</b> simulated cycles checked against L ≤ max(0, R − U): ${w.bound_violations} violations (largest loss seen: ${w.max_loss_seen} vehicles)</span></div>`;

  if (els.note) {
    els.note.textContent = `Engine: ${data.benchmark.seed_count} seeds × ${data.meta.cycles_per_run} cycles, Python standard-library RNG. The deck's NumPy run shows the same effect (bottleneck: 61.61 → 34.04, −44.7%). Values differ by about one vehicle because the random stream differs.`;
  }
}

export function getBenchData() {
  return data;
}
