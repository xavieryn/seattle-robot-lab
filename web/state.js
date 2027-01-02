// Every setting of the page, in one object. Plain data: it goes into the link, and undo copies it.
// To change one: set('snowDepth', .05), or a path such as set('robot.climb', .1). See docs/PAGE.md.
export const defaults = () => ({
  season: 'summer', date: '06-21', hour: 15.5, clockSpeed: 72, // clockSpeed: world seconds in one real second; 0 is paused, 72 a day in 20 minutes
  weather: 'clear', changingWeather: false, // clear, overcast, rain, fog, snowfall
  snowDepth: .02, saltedSidewalks: .5, saltedRoads: .5, winterCase: 'normal', seed: 83, // meta.seasons.seed, a usual draw in the normal case
  people: 'off', cars: 'off', robot: { climb: .08, payload: 0, crossing: 'mapped', wheels: 'mean', mode: 'off', run: 0, driver: 'map', sees: 'off' }, // mode: off, drive, go, replay; run: number in the list of recorded runs
  camera: 'orbit', overlay: 'none', measure: 'on',
  buildings: 'illustrative', detail: 'high', quality: 'auto',
  placed: { start: null, goal: null, obstacles: [] }, // [x, z] in the block
});
export const get = (state, path) => path.split('.').reduce((o, k) => o[k], state);
export function put(state, path, value) {
  const keys = path.split('.'), last = keys.pop(), at = keys.reduce((o, k) => o[k], state);
  if (!Object.hasOwn(at, last)) throw Error(`no setting called ${path}`);
  at[last] = value;
}
// The same numbers from the same seed, each time
export const random = seed => () => { seed = (seed + 0x6D2B79F5) | 0; let t = Math.imul(seed ^ seed >>> 15, 1 | seed); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; };

// One clock for the sky, the lights, the weather and later the robot: moves the hour, and the date at midnight.
const MONTHS = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31];
export function advance(state, seconds) {
  let hour = state.hour + seconds / 3600, [month, day] = state.date.split('-').map(Number);
  for (; hour >= 24; hour -= 24) if (++day > MONTHS[month - 1]) { day = 1; month = month % 12 + 1; }
  for (; hour < 0; hour += 24) if (--day < 1) { month = (month + 10) % 12 + 1; day = MONTHS[month - 1]; }
  state.hour = hour; state.date = `${String(month).padStart(2, '0')}-${String(day).padStart(2, '0')}`;
}

// A detail file: one line that says what is in it, then the numbers, then the stamp of the export.
export function unpack(bytes, version) {
  const said = new TextDecoder().decode(bytes.subarray(-version.length)); if (said !== version) throw Error('its files come from different exports. Reload the page without the cache');
  const end = bytes.indexOf(10), { facts, arrays } = JSON.parse(new TextDecoder().decode(bytes.subarray(0, end))), kinds = { u1: Uint8Array, u2: Uint16Array, u4: Uint32Array, i1: Int8Array, i2: Int16Array, i4: Int32Array, f4: Float32Array }, out = {};
  let from = end + 1; for (const { name, type, shape } of arrays) { const size = shape.reduce((a, b) => a * b, 1) * kinds[type].BYTES_PER_ELEMENT; out[name] = new kinds[type](bytes.slice(from, from + size).buffer); out[name].shape = shape; from += size; }
  return { facts, arrays: out };
}
