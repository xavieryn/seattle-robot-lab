// Where the sun and the moon are, and what their light does in the air. Pure sums, no page.
// Directions are [east, up, south], the axes of the scene. Our x axis is that of a transverse Mercator
// map drawn 150 m west of the block (seattle/frame.py): it is 0.0015 degrees off true east, so nothing is turned.
const RAD = Math.PI / 180, { sin, cos, asin, atan2, sqrt, exp, max, min, floor } = Math;
export const PLACE = { lat: 47.6275, lon: -122.3545 }, YEAR = 2026;

// Hours from UTC to the clock on the wall: summer time from the second Sunday of March to the first Sunday of November, at 2 in the morning
const sunday = (month, nth) => 1 + (7 - new Date(Date.UTC(YEAR, month - 1, 1)).getUTCDay()) % 7 + 7 * (nth - 1), FROM = 300 + sunday(3, 2), UNTIL = 1100 + sunday(11, 1);
export function zone(date, hour) { const [month, day] = date.split('-').map(Number), at = month * 100 + day + hour / 100, two = .02; return at >= FROM + two && at < UNTIL + two ? -7 : -8; }
// Days since noon UTC on 1 January 2000
export function past2000(date, hour) { const [month, day] = date.split('-').map(Number); return Date.UTC(YEAR, month - 1, day) / 864e5 - 10957.5 + (hour - zone(date, hour)) / 24; }

function seen(d, along, off, place) { // from the place among the stars to the place over Seattle
  const tilt = 23.439 * RAD, right = atan2(sin(along) * cos(tilt) - Math.tan(off) * sin(tilt), cos(along)), up = asin(sin(off) * cos(tilt) + cos(off) * sin(tilt) * sin(along));
  const turn = (280.46062 + 360.98564737 * d + place.lon) % 360 * RAD - right, lat = place.lat * RAD;
  return [-cos(up) * sin(turn), sin(lat) * sin(up) + cos(lat) * cos(up) * cos(turn), sin(lat) * cos(up) * cos(turn) - cos(lat) * sin(up)];
}
const orbit = d => { const g = (357.529 + .98560028 * d) * RAD; return (280.459 + .98564736 * d + 1.915 * sin(g) + .020 * sin(2 * g)) * RAD; };
// The formula of seattle/export.py (Astronomical Almanac, low precision): within 0.05 degree of NASA. Without refraction.
export function sun(date, hour, place = PLACE) { const d = past2000(date, hour), direction = seen(d, orbit(d), 0, place); return { direction, height: asin(direction[1]) / RAD }; }
// The moon with its seven largest swings and the shift of standing on the ground: within 1 degree of NASA at ten times of 2026
export function moon(date, hour, place = PLACE) {
  const d = past2000(date, hour), l = 218.316 + 13.176396 * d, m = (134.963 + 13.064993 * d) * RAD, f = (93.272 + 13.22935 * d) * RAD, e = (297.850 + 12.190749 * d) * RAD, g = (357.529 + .98560028 * d) * RAD;
  const along = (l + 6.289 * sin(m) + 1.274 * sin(2 * e - m) + .658 * sin(2 * e) + .214 * sin(2 * m) - .186 * sin(g) - .114 * sin(2 * f) + .059 * sin(2 * e - 2 * m) + .057 * sin(2 * e - m - g)) * RAD, off = (5.128 * sin(f) + .281 * sin(m + f) + .278 * sin(m - f) + .173 * sin(2 * e - f)) * RAD;
  const far = 60.27 - 3.28 * cos(m) - .58 * cos(2 * e - m) - .46 * cos(2 * e), v = seen(d, along, off, place); v[1] -= 1 / far; const long = Math.hypot(...v); // in radii of the Earth
  const gap = Math.acos(cos(off) * cos(along - orbit(d))), direction = v.map(c => c / long); return { direction, height: asin(direction[1]) / RAD, lit: (1 - cos(gap)) / 2 };
}
// Sunrise and sunset by the clock: the middle of the sun 0.833 degrees under the horizon, with refraction and half its width
export function daylight(date) {
  const over = h => sun(date, h).height + .833, cross = (a, b) => { for (let k = 0; k < 30; k++) { const c = (a + b) / 2; if (over(a) * over(c) <= 0) b = c; else a = c; } return (a + b) / 2; };
  return { rise: cross(1, 13), set: cross(13, 23.9) };
}

// Light in the air: single scattering by air, haze and ozone over a round Earth. Kilometres. Colours are red, green, blue; the sun outside the air is 1.
const GROUND = 6360, TOP = 6420, AIR = [5.802e-3, 13.558e-3, 33.1e-3], HAZE = 3.0e-3, OZONE = [.65e-3, 1.881e-3, .085e-3], AIR_HIGH = 8, HAZE_HIGH = 1.2;
const exit = (r, mu, R) => { const b = r * mu, c = b * b - r * r + R * R; return c < 0 ? -1 : -b + sqrt(c); }, hits = (r, mu) => mu < 0 && r * r * (mu * mu - 1) + GROUND * GROUND > 0;
export function through(r, mu, steps = 24) { // the share of light that comes through to height r from a direction with this sine of its height
  const long = exit(r, mu, TOP), d = long / steps; let a = 0, h = 0, o = 0; for (let k = 0; k < steps; k++) { const t = (k + .5) * d, high = sqrt(r * r + t * t + 2 * r * t * mu) - GROUND; a += exp(-high / AIR_HIGH); h += exp(-high / HAZE_HIGH); o += max(0, 1 - Math.abs(high - 25) / 15); }
  return AIR.map((v, c) => exp(-(v * a + HAZE * 1.11 * h + OZONE[c] * o) * d));
}
// Light of the sun on a surface that faces it, 1 outside the air. The disc sinks under the horizon between +0.3 and -0.9 degrees.
export function illuminance(height) { const disc = max(0, min(1, (height + .9) / 1.2)), smooth = disc * disc * (3 - 2 * disc); return smooth ? through(GROUND + .1, sin(max(height, -.2) * RAD)).map(v => v * smooth) : [0, 0, 0]; }
// Colour of the clear sky in the direction v with the sun in the direction s. sky.js has the same sum for the graphics card.
export function scatter(v, s, steps = 20) {
  const r0 = GROUND + .1, long = exit(r0, max(v[1], .002), TOP), c = v[0] * s[0] + v[1] * s[1] + v[2] * s[2], air = .0596831 * (1 + c * c), g = .78, haze = .0795775 * (1 - g * g) / (1 + g * g - 2 * g * c) ** 1.5, sum = [0, 0, 0], gone = [0, 0, 0]; let last = 0;
  for (let k = 0; k < steps; k++) {
    const end = long * ((k + 1) / steps) ** 2, t = (end + last) / 2, d = end - last; last = end; const mu = max(v[1], .002), r = sqrt(r0 * r0 + t * t + 2 * r0 * t * mu), high = r - GROUND, a = exp(-high / AIR_HIGH), h = exp(-high / HAZE_HIGH), o = max(0, 1 - Math.abs(high - 25) / 15);
    const up = (r0 * s[1] + t * c) / r, lit = hits(r, up) ? [0, 0, 0] : through(r, up, 8);
    for (let q = 0; q < 3; q++) { const loss = (AIR[q] * a + HAZE * 1.11 * h + OZONE[q] * o) * d; sum[q] += exp(-gone[q] - loss / 2) * lit[q] * (AIR[q] * a * air + HAZE * h * haze) * d; gone[q] += loss; }
  }
  return sum;
}

// The view of the lamp that throws the shadows: no larger than the block needs. half: half its width; low, high: what stands on it.
export function aims(d, half, low, high) {
  const flat = Math.hypot(d[0], d[2]) || 1, right = flat > 1e-6 && Math.abs(d[1]) < .9999 ? [d[2] / flat, 0, -d[0] / flat] : [1, 0, 0], up = [d[1] * right[2] - d[2] * right[1], d[2] * right[0] - d[0] * right[2], d[0] * right[1] - d[1] * right[0]], far = 300;
  const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2], see = p => [dot(p, right), dot(p, up), far - dot(p, d)], box = { left: 1e9, right: -1e9, bottom: 1e9, top: -1e9, near: 1e9, far: -1e9 };
  for (const x of [-half, half]) for (const z of [-half, half]) for (const y of [low, high]) { const [a, b, c] = see([x, y, z]); box.left = min(box.left, a); box.right = max(box.right, a); box.bottom = min(box.bottom, b); box.top = max(box.top, b); box.near = min(box.near, c); box.far = max(box.far, c); }
  return { ...box, see };
}
// Turns a place among the stars (x to the spring point, z to the pole) into the scene: nine numbers, row by row
export function starry(date, hour, place = PLACE) {
  const l = (280.46062 + 360.98564737 * past2000(date, hour) + place.lon) % 360 * RAD, t = place.lat * RAD, a = sin(l), b = cos(l);
  return [-a, b, 0, cos(t) * b, cos(t) * a, sin(t), sin(t) * b, sin(t) * a, -cos(t)];
}
