// Cross-check: the browser model (app/js/model.js) must match the Python engine.
// Run: node tests/cross_check.mjs   (after python -m traffiq.experiments)
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { cycleLaw, simulate, SCENARIOS, makeInputs, checkGuarantee } from '../app/js/model.js';

const resultsPath = new URL('../app/data/results.json', import.meta.url);
const data = JSON.parse(readFileSync(resultsPath, 'utf8'));

// 1. Worked example terms match the Python engine output.
const law = cycleLaw(32, 22, 23, 0, -1, 2);
const py = data.worked_example.law;
assert.equal(law.room, py.room);
assert.equal(law.g0, py.g0);
assert.equal(law.reading, py.reading);
assert.equal(law.upperBound, py.upper_bound);
assert.equal(law.gStar, py.g_star);
assert.deepEqual(law.departures.traffic, py.departures.traffic);
assert.deepEqual(law.departures.queue_only, py.departures.queue_only);

// 2. Cost table matches.
for (const row of data.cost_table) {
  assert.equal(law.costCurve.find((d) => d.g === row.g).cost, row.cost);
}

// 3. Queue-cost minimum and guarantee hold for every triple on a coarse grid.
for (let m = 0; m <= 60; m += 5) {
  for (let s = 0; s <= 60; s += 5) {
    for (let u = 0; u <= 30; u += 3) {
      const g = checkGuarantee(m, s, u);
      assert.ok(g.ok, `guarantee failed for M=${m} S=${s} U=${u}`);
    }
  }
}

// 4. JS simulation reproduces the Python engine's worked-example trace exactly.
for (const controller of ['fixed', 'queue_only', 'traffic']) {
  const js = simulate(controller, SCENARIOS.worked, makeInputs(SCENARIOS.worked, 0, 2), 2);
  const row = js.trace[0];
  const expected = { fixed: [15, 7, 15], queue_only: [20, 7, 10], traffic: [8, 7, 22] }[controller];
  assert.deepEqual([row.g, row.xMain, row.xSide], expected);
}

console.log('cross-check passed: JS model matches the Python engine');
