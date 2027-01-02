// What a visitor may set, and how it is kept: links, undo, ready-made scenes. No page needed.
import { defaults, get } from './state.js';

const one = (...list) => v => list.includes(v), number = (low, high, whole) => v => Number.isFinite(v) && v >= low && v <= high && (!whole || Number.isInteger(v));
const spot = v => Array.isArray(v) && v.length === 2 && v.every(Number.isFinite), DAYS = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31];
export const ALLOWED = {
  season: one('summer', 'winter'), date: v => { const m = /^(\d\d)-(\d\d)$/.exec(v); return !!m && +m[2] >= 1 && +m[2] <= (DAYS[m[1] - 1] ?? 0); }, hour: v => number(0, 24)(v) && v < 24, clockSpeed: one(0, 1, 24, 72, 1440),
  weather: one('clear', 'overcast', 'rain', 'fog', 'snowfall'), changingWeather: one(true, false),
  snowDepth: number(0, .1), saltedSidewalks: number(0, 1), saltedRoads: number(0, 1), winterCase: one('low', 'normal', 'high'), seed: number(0, 99, true),
  people: one('off', 'low', 'normal', 'busy'), cars: one('off', 'normal'), 'robot.climb': one(.08, .1), 'robot.payload': number(0, 10), 'robot.crossing': one('mapped', 'any'), 'robot.wheels': one('mean', 'worst'),
  'robot.mode': one('off', 'drive', 'go', 'replay'), 'robot.run': number(0, 999, true), 'robot.driver': v => /^[\w-]{1,40}$/.test(v), 'robot.sees': one('off', 'low', 'normal', 'high'),
  camera: one('orbit', 'top', 'walk', 'robot', 'chase'), overlay: one('none', 'source', 'network', 'curbs', 'grip'), measure: one('on', 'off'),
  buildings: one('illustrative', 'measured'), detail: one('low', 'high'), quality: one('low', 'high', 'auto'),
  'placed.start': v => v === null || spot(v), 'placed.goal': v => v === null || spot(v), 'placed.obstacles': v => Array.isArray(v) && v.length <= 50 && v.every(spot),
};
export const paths = (o, before = '') => Object.entries(o).flatMap(([k, v]) => v && typeof v === 'object' && !Array.isArray(v) ? paths(v, `${before}${k}.`) : [before + k]);
const copy = v => JSON.parse(JSON.stringify(v)), same = (a, b) => JSON.stringify(a) === JSON.stringify(b);

// The link holds only what differs from the first values, in plain words
// now: what is not a setting but belongs to the scene: `time`, world seconds, and `view`, six numbers from above or four on foot
export function encode(state, now = {}) {
  const first = defaults(), said = paths(first).filter(k => !same(get(state, k), get(first, k))).map(k => { const v = get(state, k); return `${k}=${Array.isArray(v) ? (k === 'placed.obstacles' ? v : [v]).map(p => p.map(q => +q.toFixed(2)).join(',')).join(';') : typeof v === 'number' ? +v.toFixed(4) : v}`; });
  for (const k of ['time', 'view']) if (now[k] !== undefined) said.push(`${k}=${[now[k]].flat().map(v => +v.toFixed(2)).join(',')}`);
  return said.length ? ['v=1', ...said].join('&') : '';
}
export function decode(hash) {
  const changes = {}, refused = [], now = {}, first = defaults();
  for (const part of hash.replace(/^#/, '').split('&').filter(Boolean)) {
    const k = part.slice(0, part.indexOf('=')); let text; try { text = decodeURIComponent(part.slice(part.indexOf('=') + 1)); } catch { refused.push(k); continue; } if (k === 'v') { if (text !== '1') refused.push('v'); continue; }
    if (k === 'time' || k === 'view') {
      const v = text.split(',').map(q => q === '' ? NaN : +q), ok = v.every(Number.isFinite) && (k === 'time' ? v.length === 1 && v[0] >= 0 && v[0] < 1e8 : (v.length === 4 || v.length === 6) && v.every(q => Math.abs(q) < 2000));
      if (ok) now[k] = k === 'time' ? v[0] : v; else refused.push(k); continue;
    }
    if (!Object.hasOwn(ALLOWED, k)) { refused.push(k); continue; }
    const at = t => t.split(',').map(q => q === '' ? NaN : +q), was = get(first, k), v = k === 'placed.obstacles' ? text ? text.split(';').map(at) : [] : k.startsWith('placed.') ? at(text) : typeof was === 'number' ? text === '' ? NaN : +text : typeof was === 'boolean' ? { true: true, false: false }[text] : text;
    if (ALLOWED[k](v)) changes[k] = v; else refused.push(k);
  }
  return { changes, refused, now };
}

// Each entry is one gesture: the values before and after, of the settings it changed and no others
export function history() {
  const done = []; let at = 0;
  return {
    push(before, after) { if (same(before, after)) return; done.length = at; done.push(copy({ before, after })); if (done.length > 200) done.shift(); at = done.length; },
    undo: () => at ? copy(done[--at].before) : null, redo: () => at < done.length ? copy(done[at++].after) : null,
    get can() { return { undo: at > 0, redo: at < done.length }; },
  };
}

export const season = name => ({ season: name, date: name === 'winter' ? '01-15' : '06-21' });
const dry = { weather: 'clear', changingWeather: false };
export const PRESETS = {
  'Summer noon': { ...season('summer'), ...dry, hour: 13 },
  'Summer rain, evening': { ...season('summer'), weather: 'rain', changingWeather: false, hour: 20 },
  'January morning, 2 cm of snow': { ...season('winter'), ...dry, hour: 9.5, snowDepth: .02, winterCase: 'normal', saltedSidewalks: .5, saltedRoads: .5 },
  'January evening, 5 cm, still snowing': { ...season('winter'), weather: 'snowfall', changingWeather: false, hour: 17.5, snowDepth: .05, winterCase: 'normal', saltedSidewalks: .5, saltedRoads: .5 },
  'Nobody salts, low grip': { ...season('winter'), weather: 'overcast', changingWeather: false, hour: 12, snowDepth: .05, winterCase: 'low', saltedSidewalks: 0, saltedRoads: 0 },
  'Summer night': { ...season('summer'), ...dry, hour: 23.5 },
};
