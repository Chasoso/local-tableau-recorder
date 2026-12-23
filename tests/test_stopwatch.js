const assert = require("node:assert/strict");
const {
  formatStopwatchElapsed,
  normalizeStopwatchState,
  pauseStopwatch,
  resetStopwatch,
  startStopwatch,
  stopwatchElapsedMs,
} = require("../extension/local.tableau.recorder/content/model.js");

const initial = normalizeStopwatchState(null);
assert.deepEqual(initial, { elapsedMs: 0, startedAtMs: null, visible: false });

const started = startStopwatch({ ...initial, visible: true }, 1000);
assert.equal(stopwatchElapsedMs(started, 6500), 5500);

const paused = pauseStopwatch(started, 6500);
assert.deepEqual(paused, { elapsedMs: 5500, startedAtMs: null, visible: true });
assert.equal(stopwatchElapsedMs(paused, 9000), 5500);

const resumed = startStopwatch(paused, 10000);
assert.equal(stopwatchElapsedMs(resumed, 12500), 8000);

const restored = normalizeStopwatchState(JSON.parse(JSON.stringify(resumed)));
assert.equal(stopwatchElapsedMs(restored, 13000), 8500);

const reset = resetStopwatch(resumed);
assert.deepEqual(reset, { elapsedMs: 0, startedAtMs: null, visible: true });

assert.equal(formatStopwatchElapsed(0), "00:00");
assert.equal(formatStopwatchElapsed(59999), "00:59");
assert.equal(formatStopwatchElapsed(60000), "01:00");
assert.equal(formatStopwatchElapsed(3661000), "01:01:01");
assert.equal(formatStopwatchElapsed(-1000), "00:00");

console.log("stopwatch tests passed");
