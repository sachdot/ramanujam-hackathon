// TRAFFIQ one-cycle model and corridor simulator (mirror of traffiq/model.py and traffiq/simulate.py).

export const CONST = {
  CAPACITY: 30,
  SLOTS: 30,
  SLOT_SECONDS: 2,
  CLEARANCE_SECONDS: 3,
  CYCLE_SECONDS: 66,
  G_MIN: 5,
  G_MAX: 25,
  B_NORMAL: 20,
  FIXED_SPLIT: 15,
  UNIT_CLEARANCE: 1.5, // clearance interval measured in 2-second slot units
  CYCLE_UNITS: 33,     // 30 green slots + 2 * 1.5 clearance units
};

export const CONTROLLER_META = {
  fixed: { key: 'fixed', label: 'Fixed 30 s / 30 s', short: 'Fixed', color: '#6f6858' },
  queue_only: { key: 'queue_only', label: 'Queue-only split', short: 'Queue-only', color: '#c8401f' },
  traffic: { key: 'traffic', label: 'TRAFFIQ', short: 'TRAFFIQ', color: '#2f6a4d' },
};

export const SCENARIOS = {
  bottleneck: {
    key: 'bottleneck',
    label: 'Bottleneck',
    meanMain: 14,
    meanSide: 12,
    cycles: 60,
    restrictedFrom: 21,
    restrictedTo: 32,
    releaseNormal: 20,
    releaseRestricted: 5,
    start: { main: 0, side: 0, link: 0 },
    note: 'Junction B releases 5 vehicles, not 20, in cycles 21–32. Mean arrivals: 14 main, 12 side.',
  },
  peak_bottleneck: {
    key: 'peak_bottleneck',
    label: 'Peak bottleneck',
    meanMain: 16,
    meanSide: 14,
    cycles: 60,
    restrictedFrom: 21,
    restrictedTo: 32,
    releaseNormal: 20,
    releaseRestricted: 5,
    start: { main: 0, side: 0, link: 0 },
    note: 'Same restriction with higher demand: 16 main and 14 side arrivals per cycle.',
  },
  open_road: {
    key: 'open_road',
    label: 'Open road',
    meanMain: 14,
    meanSide: 12,
    cycles: 60,
    restrictedFrom: 0,
    restrictedTo: -1,
    releaseNormal: 20,
    releaseRestricted: 5,
    start: { main: 0, side: 0, link: 0 },
    note: 'No bottleneck. Both adaptive rules should tie.',
  },
  worked: {
    key: 'worked',
    label: 'Worked example (1 cycle)',
    meanMain: 0,
    meanSide: 0,
    cycles: 1,
    restrictedFrom: 0,
    restrictedTo: -1,
    releaseNormal: 0,
    releaseRestricted: 0,
    start: { main: 32, side: 22, link: 23 },
    fixedError: -1,
    note: 'M = 32, S = 22, link holds 23 of 30 vehicles (7 free). No release at B. Sensor reads 6 (error −1), margin 2.',
  },
};

export function clip(value, low, high) {
  return Math.max(low, Math.min(high, value));
}

export function queueOnlySplit(mainQueue, sideQueue) {
  return clip(Math.floor((CONST.SLOTS + mainQueue - sideQueue) / 2), CONST.G_MIN, CONST.G_MAX);
}

export function queueCost(g, mainQueue, sideQueue) {
  const mainLeft = Math.max(0, mainQueue - g);
  const sideLeft = Math.max(0, sideQueue - (CONST.SLOTS - g));
  return mainLeft * mainLeft + sideLeft * sideLeft;
}

export function mainDepartures(g, mainQueue, room) {
  return Math.min(mainQueue, g, room);
}

export function sideDepartures(g, sideQueue) {
  return Math.min(sideQueue, CONST.SLOTS - g);
}

export function availableSpace(linkOccupancy, release) {
  const released = Math.min(linkOccupancy, release);
  const remaining = linkOccupancy - released;
  return { room: CONST.CAPACITY - remaining, remaining, released };
}

export function sensorReading(room, error) {
  return clip(room + error, 0, CONST.CAPACITY);
}

export function spaceBound(reading, margin) {
  return Math.min(CONST.CAPACITY, reading + margin);
}

export function safeSplit(g0, mainQueue, upperBound) {
  return Math.max(CONST.G_MIN, Math.min(g0, mainQueue, upperBound));
}

export function greenSeconds(g) {
  return { main: g * CONST.SLOT_SECONDS, side: (CONST.SLOTS - g) * CONST.SLOT_SECONDS };
}

// One-cycle rule with every intermediate term (same shape as cycle_law in Python).
export function cycleLaw(mainQueue, sideQueue, linkOccupancy, release, error = 0, margin = 2) {
  const { room, remaining, released } = availableSpace(linkOccupancy, release);
  const g0 = queueOnlySplit(mainQueue, sideQueue);
  const reading = sensorReading(room, error);
  const upperBound = spaceBound(reading, margin);
  const gStar = safeSplit(g0, mainQueue, upperBound);

  const departures = {
    fixed: { main: mainDepartures(CONST.FIXED_SPLIT, mainQueue, room), side: sideDepartures(CONST.FIXED_SPLIT, sideQueue) },
    queue_only: { main: mainDepartures(g0, mainQueue, room), side: sideDepartures(g0, sideQueue) },
    traffic: { main: mainDepartures(gStar, mainQueue, room), side: sideDepartures(gStar, sideQueue) },
  };
  const green = {
    fixed: greenSeconds(CONST.FIXED_SPLIT),
    queue_only: greenSeconds(g0),
    traffic: greenSeconds(gStar),
  };
  const costCurve = [];
  for (let g = CONST.G_MIN; g <= CONST.G_MAX; g += 1) costCurve.push({ g, cost: queueCost(g, mainQueue, sideQueue) });

  return {
    room,
    remaining,
    released,
    g0,
    reading,
    upperBound,
    gStar,
    green,
    departures,
    loss: departures.queue_only.main - departures.traffic.main,
    lossBound: Math.max(0, room - upperBound),
    costCurve,
  };
}

// Live guarantee check for one state (M, S, U) over every R from 0 to 30.
export function checkGuarantee(mainQueue, sideQueue, upperBound) {
  const g0 = queueOnlySplit(mainQueue, sideQueue);
  const gStar = safeSplit(g0, mainQueue, upperBound);
  const target = mainDepartures(g0, mainQueue, upperBound);
  const got = mainDepartures(gStar, mainQueue, upperBound);
  const holds = got === target;
  const floor = gStar === CONST.G_MIN;
  const minimal = floor || mainDepartures(gStar - 1, mainQueue, upperBound) < target;
  let worstExcess = -Infinity;
  for (let room = 0; room <= CONST.CAPACITY; room += 1) {
    const loss = mainDepartures(g0, mainQueue, room) - mainDepartures(gStar, mainQueue, room);
    worstExcess = Math.max(worstExcess, loss - Math.max(0, room - upperBound));
  }
  const costs = [];
  for (let g = CONST.G_MIN; g <= CONST.G_MAX; g += 1) costs.push(queueCost(g, mainQueue, sideQueue));
  const costOk = queueCost(g0, mainQueue, sideQueue) === Math.min(...costs);
  return {
    g0,
    gStar,
    holds,
    floor,
    minimal,
    costOk,
    lossOk: worstExcess <= 0,
    worstExcess,
    mainFlowAtU: target,
    mainFlowOneLess: floor ? null : mainDepartures(gStar - 1, mainQueue, upperBound),
    ok: holds && minimal && costOk && worstExcess <= 0,
  };
}

// ---------- Random inputs (seeded, deterministic) ----------

export function mulberry32(seed) {
  let a = seed >>> 0;
  return function next() {
    a |= 0;
    a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

function poisson(rng, lambda) {
  if (lambda <= 0) return 0;
  const limit = Math.exp(-lambda);
  let k = 0;
  let p = 1;
  for (;;) {
    k += 1;
    p *= rng();
    if (p <= limit) return k - 1;
  }
}

export function releaseFor(scenario, cycle) {
  if (scenario.restrictedFrom && cycle >= scenario.restrictedFrom && cycle <= scenario.restrictedTo) {
    return scenario.releaseRestricted;
  }
  return scenario.releaseNormal;
}

export function makeInputs(scenario, seed, errorRange) {
  const arrivalsMain = [];
  const arrivalsSide = [];
  const errors = [];
  const rngArrivals = mulberry32((seed + 1) * 2654435761 + 17);
  const rngErrors = mulberry32((seed + 7) * 40503 + 99);
  for (let i = 0; i < scenario.cycles; i += 1) {
    arrivalsMain.push(poisson(rngArrivals, scenario.meanMain));
    arrivalsSide.push(poisson(rngArrivals, scenario.meanSide));
  }
  for (let i = 0; i < scenario.cycles; i += 1) {
    if (scenario.fixedError !== undefined) {
      errors.push(scenario.fixedError);
    } else {
      errors.push(Math.floor(rngErrors() * (2 * errorRange + 1)) - errorRange);
    }
  }
  return { arrivalsMain, arrivalsSide, errors };
}

// Simulate one controller. Trace rows hold everything the replay needs.
export function simulate(controller, scenario, inputs, margin = 2) {
  let mainQ = scenario.start.main;
  let sideQ = scenario.start.side;
  let link = scenario.start.link;
  let totalQueue = 0;
  let totalOccupancy = 0;
  let peak = 0;
  let crossedMain = 0;
  let crossedSide = 0;
  let cyclesWithLoss = 0;
  let totalLoss = 0;
  const trace = [];

  for (let index = 0; index < scenario.cycles; index += 1) {
    const cycle = index + 1;
    const mainStart = mainQ + inputs.arrivalsMain[index];
    const sideStart = sideQ + inputs.arrivalsSide[index];
    const release = releaseFor(scenario, cycle);
    const space = availableSpace(link, release);
    const g0 = queueOnlySplit(mainStart, sideStart);
    const error = inputs.errors[index];
    const reading = sensorReading(space.room, error);
    const upperBound = spaceBound(reading, margin);

    let g;
    if (controller === 'fixed') g = CONST.FIXED_SPLIT;
    else if (controller === 'queue_only') g = g0;
    else g = safeSplit(g0, mainStart, upperBound);

    const xMain = mainDepartures(g, mainStart, space.room);
    const xSide = sideDepartures(g, sideStart);
    const loss = Math.min(mainStart, g0, space.room) - Math.min(mainStart, g, space.room);

    const mainAfter = mainStart - xMain;
    const sideAfter = sideStart - xSide;
    const linkAfter = space.remaining + xMain;
    const queueAfter = mainAfter + sideAfter;

    if (loss > 0) {
      cyclesWithLoss += 1;
      totalLoss += loss;
    }
    crossedMain += xMain;
    crossedSide += xSide;
    totalQueue += queueAfter;
    totalOccupancy += queueAfter + linkAfter;
    peak = Math.max(peak, queueAfter);

    trace.push({
      cycle,
      release,
      released: space.released,
      mainStart,
      sideStart,
      linkBefore: space.remaining,
      linkOccupancyBeforeRelease: link,
      room: space.room,
      error,
      reading,
      upperBound,
      g0,
      g,
      xMain,
      xSide,
      mainAfter,
      sideAfter,
      linkAfter,
      queueAfter,
      loss,
    });
    mainQ = mainAfter;
    sideQ = sideAfter;
    link = linkAfter;
  }

  return {
    controller,
    trace,
    meanQueue: totalQueue / scenario.cycles,
    peakQueue: peak,
    meanOccupancy: totalOccupancy / scenario.cycles,
    crossedMain,
    crossedSide,
    cyclesWithLoss,
    totalLoss,
    finalMain: mainQ,
    finalSide: sideQ,
    finalLink: link,
  };
}
