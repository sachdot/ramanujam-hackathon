// Small dependency-free canvas charts for the TRAFFIQ prototype.

function setup(canvas, width, height) {
  const dpr = Math.min(window.devicePixelRatio || 1, 2);
  canvas.width = Math.round(width * dpr);
  canvas.height = Math.round(height * dpr);
  const ctx = canvas.getContext('2d');
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.clearRect(0, 0, width, height);
  ctx.textBaseline = 'middle';
  return ctx;
}

function niceMax(value) {
  if (value <= 0) return 1;
  const exponent = Math.floor(Math.log10(value));
  const fraction = value / 10 ** exponent;
  let nice;
  if (fraction <= 1) nice = 1;
  else if (fraction <= 2) nice = 2;
  else if (fraction <= 2.5) nice = 2.5;
  else if (fraction <= 5) nice = 5;
  else nice = 10;
  return nice * 10 ** exponent;
}

const AXIS = '#6f6858';
const GRID = 'rgba(23, 20, 15, 0.12)';
const INK = '#17140f';
const PAPER = '#f4eee0';
const FONT = '11px "IBM Plex Mono", ui-monospace, Menlo, Consolas, monospace';

/**
 * Line chart with optional cursor and revealed progress.
 * opts: { labels, series:[{name,color,values}], cursor (index, 0-based or null),
 *         revealCount (draw full lines faint, bold up to count), yMax, xTickEvery }
 */
export function lineChart(canvas, opts) {
  const W = canvas.dataset.w ? Number(canvas.dataset.w) : 720;
  const H = canvas.dataset.h ? Number(canvas.dataset.h) : 270;
  const ctx = setup(canvas, W, H);
  const pad = { left: 48, right: 18, top: 16, bottom: 34 };
  const plotW = W - pad.left - pad.right;
  const plotH = H - pad.top - pad.bottom;
  const { labels, series, cursor = null, revealCount = null, xTickEvery = 10, yLabel = '' } = opts;
  const count = labels.length;
  let maxVal = 0;
  for (const s of series) for (const v of s.values) if (v > maxVal) maxVal = v;
  const yMax = opts.yMax || niceMax(maxVal * 1.08 || 1);

  const xAt = (i) => pad.left + (count <= 1 ? plotW / 2 : (i / (count - 1)) * plotW);
  const yAt = (v) => pad.top + plotH - (v / yMax) * plotH;

  // Grid + y labels
  ctx.font = FONT;
  ctx.fillStyle = AXIS;
  ctx.textAlign = 'right';
  const yTicks = 4;
  for (let t = 0; t <= yTicks; t += 1) {
    const value = (yMax / yTicks) * t;
    const y = yAt(value);
    ctx.strokeStyle = GRID;
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(pad.left, y);
    ctx.lineTo(W - pad.right, y);
    ctx.stroke();
    const label = Number.isInteger(value) ? String(value) : value.toFixed(1);
    ctx.fillText(label, pad.left - 8, y);
  }

  if (yLabel) {
    ctx.save();
    ctx.translate(13, pad.top + plotH / 2);
    ctx.rotate(-Math.PI / 2);
    ctx.textAlign = 'center';
    ctx.fillStyle = AXIS;
    ctx.fillText(yLabel, 0, 0);
    ctx.restore();
  }

  // X labels
  ctx.textAlign = 'center';
  ctx.fillStyle = AXIS;
  const step = Math.max(1, xTickEvery);
  for (let i = 0; i < count; i += 1) {
    if (i === 0 || i === count - 1 || (labels[i] % step === 0)) {
      ctx.fillText(String(labels[i]), xAt(i), H - pad.bottom + 16);
    }
  }

  // Cursor
  if (cursor !== null && cursor >= 0 && cursor < count) {
    const x = xAt(cursor);
    ctx.strokeStyle = 'rgba(23, 20, 15, 0.4)';
    ctx.setLineDash([4, 4]);
    ctx.beginPath();
    ctx.moveTo(x, pad.top);
    ctx.lineTo(x, pad.top + plotH);
    ctx.stroke();
    ctx.setLineDash([]);
  }

  const drawSeries = (s, upTo, alpha) => {
    if (!s.values.length) return;
    const limit = upTo === null ? s.values.length : Math.max(0, Math.min(s.values.length, upTo));
    if (limit < 1) return;
    ctx.globalAlpha = alpha;
    ctx.strokeStyle = s.color;
    ctx.lineWidth = 2.2;
    ctx.lineJoin = 'round';
    ctx.lineCap = 'round';
    ctx.beginPath();
    for (let i = 0; i < limit; i += 1) {
      const x = xAt(i);
      const y = yAt(s.values[i]);
      if (i === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    }
    ctx.stroke();
    if (limit === 1 || count <= 12) {
      ctx.fillStyle = s.color;
      for (let i = 0; i < limit; i += 1) {
        ctx.beginPath();
        ctx.arc(xAt(i), yAt(s.values[i]), 3, 0, Math.PI * 2);
        ctx.fill();
      }
    }
    ctx.globalAlpha = 1;
  };

  if (revealCount !== null) {
    for (const s of series) drawSeries(s, null, 0.18);
    for (const s of series) drawSeries(s, revealCount, 1);
  } else {
    for (const s of series) drawSeries(s, null, 1);
  }

  if (cursor !== null && cursor >= 0 && cursor < count) {
    for (const s of series) {
      if (cursor < s.values.length) {
        ctx.fillStyle = PAPER;
        ctx.strokeStyle = s.color;
        ctx.lineWidth = 2.4;
        ctx.beginPath();
        ctx.arc(xAt(cursor), yAt(s.values[cursor]), 4.4, 0, Math.PI * 2);
        ctx.fill();
        ctx.stroke();
      }
    }
  }
}

/** Queue-cost bars J(g) for g = 5..25 with g0 and g* highlighted. */
export function costChart(canvas, curve, g0, gStar) {
  const W = canvas.dataset.w ? Number(canvas.dataset.w) : 720;
  const H = canvas.dataset.h ? Number(canvas.dataset.h) : 250;
  const ctx = setup(canvas, W, H);
  const pad = { left: 52, right: 14, top: 20, bottom: 32 };
  const plotW = W - pad.left - pad.right;
  const plotH = H - pad.top - pad.bottom;
  const maxCost = Math.max(...curve.map((d) => d.cost), 1);
  const yMax = niceMax(maxCost * 1.08);
  const n = curve.length;
  const slot = plotW / n;
  const barW = Math.max(4, slot - 4);

  ctx.font = FONT;
  ctx.textAlign = 'right';
  ctx.fillStyle = AXIS;
  for (let t = 0; t <= 4; t += 1) {
    const value = (yMax / 4) * t;
    const y = pad.top + plotH - (value / yMax) * plotH;
    ctx.strokeStyle = GRID;
    ctx.beginPath();
    ctx.moveTo(pad.left, y);
    ctx.lineTo(W - pad.right, y);
    ctx.stroke();
    ctx.fillText(String(Math.round(value)), pad.left - 8, y);
  }

  const baseline = pad.top + plotH;
  curve.forEach((d, i) => {
    const x = pad.left + i * slot + (slot - barW) / 2;
    const h = Math.max(1, (d.cost / yMax) * plotH);
    const isG0 = d.g === g0;
    const isStar = d.g === gStar;
    ctx.fillStyle = isG0 ? '#c8401f' : '#d3c5a8';
    ctx.fillRect(x, baseline - h, barW, h);
    if (isStar) {
      ctx.strokeStyle = '#2f6a4d';
      ctx.lineWidth = 2.4;
      ctx.strokeRect(x - 1.5, baseline - h - 2.5, barW + 3, h + 4);
    }
    ctx.textAlign = 'center';
    ctx.fillStyle = AXIS;
    if (d.g % 5 === 0) ctx.fillText(String(d.g), x + barW / 2, baseline + 15);
  });

  // Value label at g0
  const i0 = curve.findIndex((d) => d.g === g0);
  if (i0 >= 0) {
    const d = curve[i0];
    const x = pad.left + i0 * slot + slot / 2;
    const y = baseline - (d.cost / yMax) * plotH;
    ctx.fillStyle = '#c8401f';
    ctx.textAlign = 'center';
    ctx.font = '600 11px "IBM Plex Mono", Menlo, monospace';
    ctx.fillText(String(d.cost), x, Math.max(10, y - 9));
  }
}

/** Grouped bars. opts: { labels, series:[{name,color,values}], yLabel, integer } */
export function groupedBars(canvas, opts) {
  const W = canvas.dataset.w ? Number(canvas.dataset.w) : 720;
  const H = canvas.dataset.h ? Number(canvas.dataset.h) : 260;
  const ctx = setup(canvas, W, H);
  const pad = { left: 50, right: 16, top: 22, bottom: 36 };
  const plotW = W - pad.left - pad.right;
  const plotH = H - pad.top - pad.bottom;
  const { labels, series, yLabel = '' } = opts;
  let maxVal = 0;
  for (const s of series) for (const v of s.values) if (v > maxVal) maxVal = v;
  const yMax = niceMax(maxVal * 1.12 || 1);
  const groups = labels.length;
  const groupW = plotW / groups;
  const inner = Math.min(groupW * 0.72, 64);
  const barW = Math.max(4, inner / series.length - 3);

  ctx.font = FONT;
  ctx.textAlign = 'right';
  ctx.fillStyle = AXIS;
  for (let t = 0; t <= 4; t += 1) {
    const value = (yMax / 4) * t;
    const y = pad.top + plotH - (value / yMax) * plotH;
    ctx.strokeStyle = GRID;
    ctx.beginPath();
    ctx.moveTo(pad.left, y);
    ctx.lineTo(W - pad.right, y);
    ctx.stroke();
    const text = Number.isInteger(value) ? String(value) : value.toFixed(1);
    ctx.fillText(text, pad.left - 8, y);
  }
  if (yLabel) {
    ctx.save();
    ctx.translate(13, pad.top + plotH / 2);
    ctx.rotate(-Math.PI / 2);
    ctx.textAlign = 'center';
    ctx.fillStyle = AXIS;
    ctx.fillText(yLabel, 0, 0);
    ctx.restore();
  }

  const baseline = pad.top + plotH;
  labels.forEach((label, gi) => {
    const cx = pad.left + gi * groupW + groupW / 2;
    const startX = cx - (series.length * (barW + 3) - 3) / 2;
    series.forEach((s, si) => {
      const v = s.values[gi];
      const x = startX + si * (barW + 3);
      const h = Math.max(v > 0 ? 1.5 : 0, (v / yMax) * plotH);
      ctx.fillStyle = s.color;
      if (h > 0) ctx.fillRect(x, baseline - h, barW, h);
      if (groups * series.length <= 20 && Number.isFinite(v)) {
        ctx.fillStyle = INK;
        ctx.textAlign = 'center';
        ctx.font = '10px "IBM Plex Mono", Menlo, monospace';
        const text = Number.isInteger(v) ? String(v) : v.toFixed(1);
        ctx.fillText(text, x + barW / 2, baseline - h - 8);
      }
    });
    ctx.fillStyle = AXIS;
    ctx.font = FONT;
    ctx.textAlign = 'center';
    ctx.fillText(String(label), cx, baseline + 16);
  });
}

export function drawLegend(container, series) {
  container.innerHTML = series
    .map(
      (s) =>
        `<span class="legend-item"><i style="background:${s.color}"></i>${s.name}</span>`,
    )
    .join('');
}
