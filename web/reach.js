// Where a robot gets with the grip it has, there and back: the same rules as seattle/reach.py, and the page test compares the two.
const SMALL = 1e-6;

// n: cells along a side; cell: metres; edge: x and z where the grid begins; islands, slope, turn: by block of 2 x 2 cells;
// home: for each cell the way to the nearest place the robot can be; steps, wheels, crossings, total: from meta.json.
export function ways({ n, cell, edge, islands, slope, turn, home, slopeStep, reach }) {
  const half = n / 2, { steps, wheels, crossings, total } = reach, count = steps.length, cells = [], number = new Int32Array(half * half).fill(-1);
  for (let k = 0; k < islands.length; k++) if (islands[k]) { number[k] = cells.length; cells.push(k); }
  const size = cells.length, next = new Int32Array(size * count).fill(-1), east = new Float64Array(size), south = new Float64Array(size), lean = k => { const a = turn[k] * Math.PI / 128, s = slope[k] * slopeStep; return [s * Math.cos(a), s * Math.sin(a)]; };
  cells.forEach((k, c) => {
    const i = k / half | 0, j = k % half; [east[c], south[c]] = lean(k);
    steps.forEach(([a, b], h) => { const y = i + a, x = j + b; if (y >= 0 && x >= 0 && y < half && x < half && islands[y * half + x] === islands[k]) next[c * count + h] = number[y * half + x]; });
  });
  const wide = 2 * reach.home + 1, covered = []; for (let k = 0; k < home.length; k++) if (home[k]) covered.push(k);
  const walk = Uint32Array.from(covered), near = Int32Array.from(covered, k => { const v = home[k] - 1, i = (k / n | 0) + (v / wide | 0) - reach.home, j = k % n + v % wide - reach.home; return number[(i >> 1) * half + (j >> 1)]; });
  const clip = v => Math.max(0, Math.min(n - 1, v));
  const places = (way, i, j) => wheels.map(([ahead, beside]) => [Math.floor(i + (ahead * way[0] + beside * way[1]) / cell + .5), Math.floor(j + (ahead * way[1] - beside * way[0]) / cell + .5)]);
  const holds = (grip, drag, rise, side) => Math.hypot(rise + drag, side) <= grip + SMALL;

  // Whether the robot can take a crossing, both ways
  function open(c, lies, grip, drag, least) {
    for (let s = 0; s + 1 < c.path.length; s++) {
      const p = [c.path[s][1], c.path[s][0]], q = [c.path[s + 1][1], c.path[s + 1][0]], far = Math.hypot(q[0] - p[0], q[1] - p[1]); if (far < SMALL) continue;
      const way = [(q[0] - p[0]) / far, (q[1] - p[1]) / far], parts = Math.ceil(far / (2 * cell));
      for (let k = 0; k < parts; k++) {
        const t = (k + .5) / parts, i = clip(Math.floor((p[0] + t * (q[0] - p[0]) - edge[1]) / cell)), j = clip(Math.floor((p[1] + t * (q[1] - p[1]) - edge[0]) / cell));
        let g = least ? Infinity : 0, d = 0; for (const [y, x] of places(way, i, j)) { const v = lies(clip(y) * n + clip(x)); g = least ? Math.min(g, grip[v]) : g + grip[v]; d += drag[v]; } if (!least) g /= wheels.length; d /= wheels.length;
        const [e, u] = lean((i >> 1) * half + (j >> 1)), rise = u * way[0] + e * way[1], side = e * way[0] - u * way[1]; if (!holds(g, d, rise, side) || !holds(g, d, -rise, side)) return false;
      }
    }
    return true;
  }

  // lies(k): what lies on a cell, a number into grip and drag; least: the wheel with the least grip sets it for all six
  return function reached({ lies, grip, drag, climb, any, least }) {
    const ok = new Uint32Array(size), turns = count / 2;
    for (let h = 0; h < turns; h++) {
      const [a, b] = steps[h], long = Math.hypot(a, b), way = [a / long, b / long], at = places(way, 0, 0);
      for (let c = 0; c < size; c++) {
        const i = (cells[c] / half | 0) * 2, j = cells[c] % half * 2; let g = least ? Infinity : 0, d = 0; for (const [y, x] of at) { const v = lies(clip(i + y) * n + clip(j + x)); g = least ? Math.min(g, grip[v]) : g + grip[v]; d += drag[v]; } if (!least) g /= wheels.length; d /= wheels.length;
        const rise = south[c] * way[0] + east[c] * way[1], side = east[c] * way[0] - south[c] * way[1]; if (holds(g, d, rise, side)) ok[c] |= 1 << h; if (holds(g, d, -rise, side)) ok[c] |= 1 << (h + turns);
      }
    }
    const used = crossings.filter(c => c.curb <= climb && (c.mapped || any) && open(c, lies, grip, drag, least)), across = new Map();
    for (const { nodes: [a, b] } of used) { across.set(a, [...(across.get(a) ?? []), b]); across.set(b, [...(across.get(b) ?? []), a]); }
    const step = (c, h) => { if (h < count) { const m = next[c * count + h]; return m >= 0 && ok[c] >>> h & 1 && ok[m] >>> h & 1 ? m : -1; } return across.get(c)[h - count]; };
    // Places with a way there and a way back, by Tarjan's method, without recursion
    const seen = new Int32Array(size), low = new Int32Array(size), piece = new Int32Array(size).fill(-1), tried = new Uint16Array(size), path = [], stack = []; let time = 0, pieces = 0;
    for (let root = 0; root < size; root++) {
      if (seen[root]) continue; path.push(root); stack.push(root); seen[root] = low[root] = ++time;
      while (path.length) {
        const c = path[path.length - 1], all = count + (across.get(c)?.length ?? 0);
        if (tried[c] < all) { const m = step(c, tried[c]++); if (m < 0) continue; if (!seen[m]) { seen[m] = low[m] = ++time; path.push(m); stack.push(m); } else if (piece[m] < 0) low[c] = Math.min(low[c], seen[m]); }
        else { path.pop(); if (path.length) { const up = path[path.length - 1]; low[up] = Math.min(low[up], low[c]); } if (low[c] === seen[c]) { let m; do { m = stack.pop(); piece[m] = pieces; } while (m !== c); pieces++; } }
      }
    }
    const area = new Uint32Array(pieces); for (const c of near) area[piece[c]]++;
    let main = 0; for (let k = 1; k < pieces; k++) if (area[k] > area[main]) main = k;
    return { area: area[main] * cell * cell, share: area[main] * cell * cell / total, inside: k => piece[near[k]] === main, walk, crossings: used.filter(c => c.nodes.every(q => piece[q] === main)) };
  };
}
