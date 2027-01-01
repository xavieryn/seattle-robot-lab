// The weather as a function of world time and the seed, and where water stands. Pure sums, no page.
import { random } from './state.js';
const { min, max, exp } = Math, ease = t => { t = max(0, min(1, t)); return t * t * (3 - 2 * t); };
const HOUR = 3600;

// All times below are guesses, for the look only.
export const DRYING = { wet: 1.5 * HOUR, pool: 5 * HOUR }; // from the end of rain to dry pavement in the open, and to empty puddles
export const SOAKING = { wet: .15 * HOUR, pool: .8 * HOUR }; // from the first rain
export const BUILD = 3 * HOUR; // of snowfall until the snow lies as deep as the setting says
const LONG = { clear: [3, 8], clouding: [.7, 1.5], rain: [1.5, 4], clearing: [.7, 1.5] }, NAMES = Object.keys(LONG); // shortest and longest, in hours

// A weather that was chosen has lasted: pavement in the rain is wet at once. Shares from 0 to 1.
const sky = (name, more) => Object.freeze({ name, cloud: 0, rain: 0, snow: 0, fog: 0, wet: 0, pool: 0, ...more });
export const FIXED = { clear: sky('clear'), overcast: sky('overcast', { cloud: 1 }), rain: sky('rain', { cloud: 1, rain: 1, wet: 1, pool: 1 }), fog: sky('fog', { cloud: .9, fog: 1, wet: .25 }), snowfall: sky('snowfall', { cloud: 1, snow: 1 }) };

// Round k of clear, clouding, rain, clearing: where each part ends, in world seconds
const rounds = new Map();
export function course(seed, k) {
  const name = `${seed}/${k}`; if (rounds.has(name)) return rounds.get(name); if (rounds.size > 400) rounds.clear();
  let at = k ? course(seed, k - 1).end[3] : 0; const from = at, r = random(seed * 7919 + k * 104729 + 17), end = NAMES.map(n => at += (LONG[n][0] + (LONG[n][1] - LONG[n][0]) * r()) * HOUR), one = { from, end, strength: .55 + .45 * r() };
  rounds.set(name, one); return one;
}
const falls = (c, t) => ease((t - c.end[1]) / (.25 * HOUR)) * ease((c.end[2] - t) / (.25 * HOUR)); // how hard it rains or snows, 0 to 1
function round(seed, seconds) { let k = 0; while (course(seed, k).end[3] <= seconds) k++; return k; }

export function weatherAt(state, seconds) {
  if (!state.changingWeather) return FIXED[state.weather];
  const k = round(state.seed, max(0, seconds)), c = course(state.seed, k), part = c.end.findIndex(e => seconds < e), name = NAMES[part], cold = state.season === 'winter', fall = falls(c, seconds);
  const cloud = part === 0 ? 0 : part === 1 ? ease((seconds - c.end[0]) / (c.end[1] - c.end[0])) : part === 2 ? 1 : 1 - ease((seconds - c.end[2]) / (c.end[3] - c.end[2]));
  // Water: soaked while it rains, then drying; what is left of the rain before counts too
  const water = key => { const since = c.end[1], stop = c.end[2], left = k ? max(0, 1 - (seconds - course(state.seed, k - 1).end[2]) / DRYING[key]) : 0; return max(left, seconds < since ? 0 : min(1, (min(seconds, stop) - since) / SOAKING[key]) * max(0, 1 - max(0, seconds - stop) / DRYING[key])); };
  return { name, cloud, rain: cold ? 0 : fall * c.strength, snow: cold ? fall : 0, fog: 0, wet: cold ? 0 : water('wet'), pool: cold ? 0 : water('pool') };
}
// The share of the snow depth setting that has come down by then. Main may connect it to the depth; nothing here does.
export function snowfall(seconds, state) {
  if (!state.changingWeather) return 1; let sum = 0;
  for (let k = 0; sum < BUILD; k++) { const c = course(state.seed, k); if (seconds <= c.end[1]) break; const ramp = .25 * HOUR, long = c.end[2] - c.end[1], t = min(seconds, c.end[2]) - c.end[1], area = x => { x = max(0, min(1, x)); return ramp * (x ** 3 - x ** 4 / 2); }; /* the sum under ease() */ sum += t <= ramp ? area(t / ramp) : t <= long - ramp ? ramp / 2 + t - ramp : ramp / 2 + long - 2 * ramp + ramp / 2 - area((long - t) / ramp); }
  return min(1, sum / BUILD);
}

// Dead leaves on the ground, 0 to 1, by date: they come down from the end of September, most lie there in November, and by March they are gone. A guess, for the look only.
export function leaves(date) { const [month, day] = date.split('-').map(Number), at = month + (day - 1) / 31; return at >= 9.7 ? at < 11.4 ? ease((at - 9.7) / 1.5) : 1 - .5 * ease((at - 11.4) / 1.6) : .5 * ease((3.5 - at) / 2.5); }

// How deep water can stand on a square grid of whole heights before it runs over the edge of the grid (priority flood, Barnes 2014)
export function pools(heights, n) {
  const level = Int32Array.from(heights), most = level.reduce((a, b) => max(a, b), 0), first = new Int32Array(most + 1).fill(-1), next = new Int32Array(n * n).fill(-1), done = new Uint8Array(n * n);
  const add = (k, h) => { next[k] = first[h]; first[h] = k; done[k] = 1; }; for (let i = 0; i < n; i++) for (const k of [i, (n - 1) * n + i, i * n, i * n + n - 1]) if (!done[k]) add(k, level[k]);
  for (let h = 0; h <= most; h++) while (first[h] >= 0) {
    const k = first[h], i = k / n | 0, j = k % n; first[h] = next[k];
    for (const q of [i ? k - n : -1, i < n - 1 ? k + n : -1, j ? k - 1 : -1, j < n - 1 ? k + 1 : -1]) if (q >= 0 && !done[q]) { level[q] = max(level[q], h); add(q, level[q]); }
  }
  const deep = new Uint16Array(n * n); for (let k = 0; k < n * n; k++) deep[k] = level[k] - heights[k]; return deep;
}
