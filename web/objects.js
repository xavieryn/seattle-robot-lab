// Street objects: poles, wires, signs, steps, walls, drains. Where they stand comes from records and the laser;
// what is made up sits in meshes of its own, and goes when "Buildings" is set to "Measured only".
const WOOD = 0, CONCRETE = 1, STEEL = 2, PAINT = 3; // how a surface is grained
const GLASS = .15, BEAM = .06; // metres: how high an insulator is, and half the height of a crossarm; usual sizes
const WIRE = .006; // metres, half of a usual wire
const SHINE = '#fff0dc', BRIGHT = .72; // the light of a lamp, near white as LED lamps give, and how strong it is; made up
const LIFT = .09; // metres: our smoothed ground runs through the middle of each step, so the steps are drawn this much higher

// Every sign once on one picture. Returns the canvas and where each lies on it.
function artwork(list, density) {
  const sizes = list.map(a => a.size.map(v => Math.round(v * density))), order = list.map((_, k) => k).sort((a, b) => sizes[b][1] - sizes[a][1]), wide = 2048, spots = [];
  let x = 4, y = 4, row = 0; for (const k of order) { const [w, h] = sizes[k]; if (x + w + 4 > wide) { x = 4; y += row + 8; row = 0; } spots[k] = [x, y, w, h]; x += w + 8; row = Math.max(row, h); }
  const canvas = document.createElement('canvas'); canvas.width = wide; canvas.height = y + row + 4; const c = canvas.getContext('2d');
  const tones = { red: '#b3161f', green: '#0b6b3f', black: '#15171a', white: '#f3f3ee', yellow: '#f3c013' };
  const plate = (w, h, r) => { c.beginPath(); c.roundRect(0, 0, w, h, r); };
  // Lines of text, each as wide as it may be, in a box
  const write = (lines, x, y, w, h, ink, most = 1) => {
    if (!lines.length) return; c.fillStyle = ink; c.textAlign = 'center'; c.textBaseline = 'middle'; const face = s => `700 ${s}px "Arial Narrow", "Helvetica Neue", Arial, sans-serif`;
    c.font = face(100); const sizes = lines.map(t => Math.min(100 * w / c.measureText(t).width, h * most / 1.1)), total = sizes.reduce((a, s) => a + s * 1.1, 0), fit = Math.min(1, h / total); let at = y + (h - total * fit) / 2;
    lines.forEach((t, k) => { const s = sizes[k] * fit; c.font = face(s); c.fillText(t, x + w / 2, at + s * .58); at += s * 1.1; });
  };
  const arrow = (x, y, w, h, way) => { c.save(); c.translate(x + w / 2, y + h / 2); c.scale(way * w / 2, h / 2); c.beginPath(); for (const [a, b] of [[-1, -.32], [.25, -.32], [.25, -1], [1, 0], [.25, 1], [.25, .32], [-1, .32]]) c.lineTo(a, b); c.closePath(); c.fill(); c.restore(); };
  const noParking = (x, y, r) => { c.fillStyle = tones.black; c.textAlign = 'center'; c.textBaseline = 'middle'; c.font = `700 ${r * 1.5}px Arial, sans-serif`; c.fillText('P', x, y + r * .08); c.strokeStyle = tones.red; c.lineWidth = r * .2; c.beginPath(); c.arc(x, y, r * .9, 0, 7); c.moveTo(x - r * .62, y - r * .62); c.lineTo(x + r * .62, y + r * .62); c.stroke(); };
  list.forEach((a, k) => {
    const [x, y, w, h] = spots[k], [ink, ground] = a.colours.map(v => tones[v]), edge = Math.min(w, h) * .05, m = edge * 2.2, s = a.symbol ?? ''; c.save(); c.translate(x, y); plate(w, h, edge * 1.6); c.fillStyle = ground; c.fill(); c.clip();
    if (s !== 'do not enter') { c.save(); c.translate(edge * .7, edge * .7); plate(w - edge * 1.4, h - edge * 1.4, edge); c.strokeStyle = ink; c.lineWidth = Math.max(1.5, edge * .35); c.stroke(); c.restore(); }
    if (s === 'street name') { // the name, and the hundred block small beside it
      const [name, number] = a.words, side = number ? h * .95 : 0; write([name], m, h * .08, w - 2 * m - side, h * .84, ink); if (number) write([number], w - m - side, h * .1, side, h * .5, ink);
    } else if (s === 'do not enter') {
      c.fillStyle = tones.red; c.beginPath(); c.arc(w / 2, h / 2, w * .47, 0, 7); c.fill(); c.fillStyle = tones.white; c.fillRect(w * .14, h * .43, w * .72, h * .14); write([a.words[0]], w * .24, h * .17, w * .52, h * .22, tones.white); write([a.words[1]], w * .24, h * .61, w * .52, h * .22, tones.white);
    } else if (s.startsWith('one way')) { write(a.words, m, h * .08, w - 2 * m, h * .5, ink); c.fillStyle = ink; arrow(w * .12, h * .64, w * .76, h * .24, s.endsWith('right') ? 1 : -1);
    } else if (s === 'keep right') {
      c.strokeStyle = c.fillStyle = ink; c.lineWidth = w * .1; c.beginPath(); c.moveTo(w * .3, h * .88); c.bezierCurveTo(w * .3, h * .6, w * .7, h * .62, w * .7, h * .34); c.stroke(); c.beginPath(); c.moveTo(w * .7, h * .1); c.lineTo(w * .87, h * .36); c.lineTo(w * .53, h * .36); c.fill(); c.beginPath(); c.roundRect(w * .2, h * .14, w * .2, h * .36, w * .1); c.fill();
    } else if (s.startsWith('no parking')) {
      const way = s.endsWith('left') ? -1 : s.endsWith('right') ? 1 : 0, r = Math.min(w * .32, h * (a.words.length ? .2 : .27)); noParking(w / 2, m + r * 1.1, r); if (way) { c.fillStyle = ink; arrow(w * .18, h * .7, w * .64, h * .16, way); } write(a.words, m, m + r * 2.3, w - 2 * m, h - 2 * m - r * 2.3, ink, .3);
    } else if (s === 'parking') { // the time large, then P, then when
      write([a.words[0]], m, h * .05, w - 2 * m, h * .2, ink); const r = h * .1; c.fillStyle = ink; c.beginPath(); c.roundRect(w / 2 - r, h * .26, 2 * r, 2 * r, r * .25); c.fill(); write(['P'], w / 2 - r, h * .26, 2 * r, 2 * r, ground); write(a.words.slice(1), m, h * .49, w - 2 * m, h * .46, ink, .3);
    } else write(a.words, m, m, w - 2 * m, h - 2 * m, ink, .34);
    c.restore();
  });
  return { canvas, spots };
}

export function objects(world) {
  const { THREE, scene, renderer, meta, state, phone, up, over, mid, lowest, snowy, snowAt, at, random } = world, [left, back, right, front] = meta.block, inside = (x, z) => x > left && x < right && z > back && z < front, group = new THREE.Group(), pickable = []; scene.add(group); group.visible = false;
  const V = (x, y, z) => new THREE.Vector3(x - mid[0], y, z - mid[1]), Y = new THREE.Vector3(0, 1, 0), snow = { value: 0 }, lamps = { value: 0 }, heads = { value: [] }, lit = { value: 0 }, glow = { value: new THREE.Color(SHINE) };
  let asked = false, built = null;

  // Many small shapes as one thing to draw
  function pile() {
    const parts = [];
    const add = (g, tint, grain) => { const q = g.index ? g.toNonIndexed() : g; parts.push([q.attributes.position.array, q.attributes.normal.array, new THREE.Color(tint), grain]); };
    return {
      add, empty: () => !parts.length,
      rod(a, b, r1, r2, tint, grain, sides = 8, closed = false) { const v = b.clone().sub(a), g = new THREE.CylinderGeometry(r2, r1, v.length(), sides, 1, !closed).translate(0, v.length() / 2, 0).applyQuaternion(new THREE.Quaternion().setFromUnitVectors(Y, v.normalize())).translate(a.x, a.y, a.z); add(g, tint, grain); },
      // A box around a middle: along, up, across; `ahead` is the way it runs, flat unless given a rise
      box(middle, ahead, long, high, deep, tint, grain) { const x = ahead.clone().normalize(), z = new THREE.Vector3().crossVectors(x, Y).normalize(), y = new THREE.Vector3().crossVectors(z, x); add(new THREE.BoxGeometry(long, high, deep).applyMatrix4(new THREE.Matrix4().makeBasis(x, y, z).setPosition(middle)), tint, grain); },
      quad(a, b, c, d, tint, grain) { const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute([a, b, c, a, c, d].flatMap(v => [v.x, v.y, v.z]), 3)); g.computeVertexNormals(); add(g, tint, grain); },
      mesh(material) {
        const n = parts.reduce((s, p) => s + p[0].length, 0), g = new THREE.BufferGeometry(), position = new Float32Array(n), normal = new Float32Array(n), color = new Float32Array(n), grain = new Float32Array(n / 3); let o = 0;
        for (const [p, q, c, k] of parts) { position.set(p, o); normal.set(q, o); for (let i = 0; i < p.length; i += 3) { color[o + i] = c.r; color[o + i + 1] = c.g; color[o + i + 2] = c.b; grain[(o + i) / 3] = k; } o += p.length; }
        for (const [k, v, size] of [['position', position, 3], ['normal', normal, 3], ['color', color, 3], ['grain', grain, 1]]) g.setAttribute(k, new THREE.BufferAttribute(v, size));
        const m = new THREE.Mesh(g, material); m.castShadow = m.receiveShadow = true; group.add(m); pickable.push([m, 'object']); return m;
      },
    };
  }
  // What the lamps throw on poles, signs and steps. Only these few small things pay for it.
  const lamplight = s => {
    Object.assign(s.uniforms, { lamps, heads, lit, glow });
    s.vertexShader = s.vertexShader.replace('#include <common>', '#include <common>\nvarying vec3 vLit;').replace('#include <begin_vertex>', '#include <begin_vertex>\nvLit = (modelMatrix * vec4(position, 1.)).xyz;');
    s.fragmentShader = s.fragmentShader.replace('#include <common>', `#include <common>\nvarying vec3 vLit; uniform float lamps; uniform int lit; uniform vec3 glow; uniform vec3 heads[${Math.max(1, heads.value.length)}];`)
      .replace('#include <emissivemap_fragment>', `#include <emissivemap_fragment>
      if (lamps > .01) { vec3 facing = inverseTransformDirection(normal, viewMatrix); float got = 0.; for (int k = 0; k < ${Math.max(1, heads.value.length)}; k++) { if (k >= lit) break; vec3 to = heads[k] - vLit; float far = length(to); to /= max(far, .01); got += 60. / max(far * far, 6.) * smoothstep(.0, .35, to.y) * max(dot(facing, to), 0.) * max(0., 1. - far / 16.); } totalEmissiveRadiance += diffuseColor.rgb * glow * min(got, 1.5) * lamps * .55; }`);
  };
  // Wood, concrete, steel and paint in one material: a little grain, and snow on what faces up
  const grained = before => { const stuff = new THREE.MeshStandardMaterial({ vertexColors: true, roughness: .9, side: THREE.DoubleSide });
  stuff.onBeforeCompile = s => { lamplight(s);
    s.uniforms.snowCap = snow; s.uniforms.before = { value: before };
    s.vertexShader = s.vertexShader.replace('#include <common>', '#include <common>\nattribute float grain; varying float vGrain, vUp; varying vec3 vPlace; uniform float before;').replace('#include <project_vertex>', '#include <project_vertex>\nvec4 nearer = projectionMatrix * vec4(mvPosition.xyz * (1. - min(.5, before / length(mvPosition.xyz))), 1.); gl_Position.z = nearer.z / nearer.w * gl_Position.w;').replace('#include <begin_vertex>', '#include <begin_vertex>\nvGrain = grain; vUp = normal.y; vPlace = position;');
    s.fragmentShader = s.fragmentShader.replace('#include <common>', `#include <common>
      varying float vGrain, vUp; varying vec3 vPlace; uniform float snowCap;
      float dice(vec3 p) { p = fract(p * .3183099 + .1); p *= 17.; return fract(p.x * p.y * p.z * (p.x + p.y + p.z)); }
      float noise(vec3 x) { vec3 i = floor(x), f = fract(x); f = f * f * (3. - 2. * f); return mix(mix(mix(dice(i), dice(i + vec3(1, 0, 0)), f.x), mix(dice(i + vec3(0, 1, 0)), dice(i + vec3(1, 1, 0)), f.x), f.y), mix(mix(dice(i + vec3(0, 0, 1)), dice(i + vec3(1, 0, 1)), f.x), mix(dice(i + vec3(0, 1, 1)), dice(i + vec3(1, 1, 1)), f.x), f.y), f.z); }`)
      .replace('#include <color_fragment>', `#include <color_fragment>
      bool wood = vGrain < .5, concrete = !wood && vGrain < 1.5, steel = !wood && !concrete && vGrain < 2.5;
      float worn = wood ? .62 + .5 * noise(vPlace * vec3(38., 1.3, 38.)) + .22 * noise(vPlace * vec3(9., .5, 9.)) : concrete ? .74 + .24 * noise(vPlace * 3.1) + .2 * noise(vPlace * vec3(21., 7., 21.)) : 1.;
      diffuseColor.rgb *= worn; float capped = snowCap * smoothstep(.55, .8, vUp); diffuseColor.rgb = mix(diffuseColor.rgb, vec3(.80, .83, .87), capped);`)
      .replace('#include <roughnessmap_fragment>', '#include <roughnessmap_fragment>\nif (steel) roughnessFactor = .5; else if (vGrain > 2.5) roughnessFactor = .45; roughnessFactor = mix(roughnessFactor, 1., capped);')
      .replace('#include <metalnessmap_fragment>', '#include <metalnessmap_fragment>\nif (steel) metalnessFactor = .55 * (1. - capped);');
  }; return stuff; };
  const stuff = grained(0), onGround = grained(.35); // the second hides ground up to 35 cm in front of it: ours is smooth where the steps are not
  // A wire is thinner than a dot of the screen a few metres away. There it is drawn a little over one dot wide and lets
  // light through instead, so that it grows faint with distance and neither flickers nor ends.
  const dot = { value: .001 }, wireMaterial = new THREE.MeshStandardMaterial({ color: '#17181a', roughness: .6, transparent: true, depthWrite: false });
  wireMaterial.onBeforeCompile = s => {
    s.uniforms.dot = dot;
    s.vertexShader = s.vertexShader.replace('#include <common>', '#include <common>\nuniform float dot; varying float vThin;').replace('#include <begin_vertex>', `float wide = max(${WIRE}, .8 * dot * length((modelViewMatrix * vec4(position, 1.)).xyz)); vThin = ${WIRE} / wide; vec3 transformed = position + normal * wide;`);
    s.fragmentShader = s.fragmentShader.replace('#include <common>', '#include <common>\nvarying float vThin;').replace('#include <color_fragment>', '#include <color_fragment>\ndiffuseColor.a *= max(.5, sqrt(vThin));');
  };
  const oneDot = (r, _, camera) => { dot.value = 2 / (camera.projectionMatrix.elements[5] * (r.getRenderTarget()?.height ?? r.domElement.height)); };

  // Grates lie 2 cm below the road, with a dark shaft under the bars. The depth is worked out for each dot; the ground stays whole.
  const grateMaterial = new THREE.MeshStandardMaterial({ color: '#ffffff', roughness: .7, metalness: .25 });
  grateMaterial.onBeforeCompile = s => { lamplight(s);
    s.vertexShader = s.vertexShader.replace('#include <common>', '#include <common>\nattribute vec4 spot; attribute vec2 ahead; varying vec4 vSpot; varying vec3 vSee;')
      .replace('#include <begin_vertex>', '#include <begin_vertex>\nvSpot = spot; { vec3 see = cameraPosition - position; vSee = vec3(dot(see.xz, ahead), dot(see.xz, vec2(-ahead.y, ahead.x)), see.y); }')
      .replace('#include <project_vertex>', '#include <project_vertex>\nvec4 nearer = projectionMatrix * vec4(mvPosition.xyz * (1. - min(.5, .06 / length(mvPosition.xyz))), 1.); gl_Position.z = nearer.z / nearer.w * gl_Position.w;');
    s.fragmentShader = s.fragmentShader.replace('#include <common>', `#include <common>
      varying vec4 vSpot; varying vec3 vSee;
      float within(vec2 p, vec2 size, float soft) { vec2 d = size - abs(p); return smoothstep(-soft, soft, min(d.x, d.y)); }
      float slot(vec2 p, vec2 size, float soft) { float u = abs(fract(p.x / .075 + .5) - .5) * .075, far = smoothstep(.02, .06, soft); return within(p, size - .05, soft) * mix(smoothstep(.019 + soft, .019 - soft, u), .5, far); }`)
      .replace('#include <color_fragment>', `#include <color_fragment>
      vec2 slide = -vSee.xy / max(vSee.z, .05 * length(vSee)), low = vSpot.xy + slide * .02, size = vSpot.zw; float soft = .5 * max(fwidth(vSpot.x), fwidth(vSpot.y)) + .0008;
      float inside = within(low, size, soft), open = slot(low, size, soft), through = open; for (int k = 1; k < 5; k++) through = min(through, slot(vSpot.xy + slide * (.02 + .011 * float(k)), size, soft)); // the sides of the bars
      vec3 iron = vec3(.075, .077, .08) * (.55 + .45 * smoothstep(0., .05, min(size.x - abs(low.x), size.y - abs(low.y))));
      diffuseColor.rgb = mix(vec3(.05, .05, .052), mix(iron, mix(vec3(.028), vec3(.004), through), open), inside);`);
  };

  function build({ facts, arrays }) {
    const row = (a, k) => a.subarray(k * a.shape[1], (k + 1) * a.shape[1]), rows = a => Array.from({ length: a.shape[0] }, (_, k) => row(a, k)), real = pile(), made = pile(), steps = pile(), r = random(41);
    const wires = rows(arrays.wires), poles = rows(arrays.poles);

    // Poles, their crossarms, and lamps
    const glass = new THREE.LatheGeometry([[0, 0], [.022, 0], [.024, .03], [.05, .036], [.03, .062], [.044, .07], [.028, .095], [.036, .103], [.022, .125], [.024, GLASS], [0, GLASS]].map(p => new THREE.Vector2(...p)), phone ? 7 : 10);
    const tied = new Map(); // the end of a wire: the top of its insulator, a few decimetres from where the fitted line ends
    const lenses = [], places = []; let seenLamps = 0;
    poles.forEach(([x, z, high, ax, az, low, far, lx, lz, ly, light], k) => {
      const ground = up(x, z), top = high - lowest, foot = V(x, ground - .4, z), head = V(x, top, z), tone = new THREE.Color('#85705a').offsetHSL(0, -.06 * r(), .05 * (r() - .5)), told = facts.poles[k];
      real.rod(foot, head, .165, .11, tone, WOOD, 12, true);
      const ends = wires.flatMap((w, k) => [[w[0], w[1], w[2] - lowest, 2 * k], [w[3], w[4], w[5] - lowest, 2 * k + 1]]).filter(e => Math.hypot(e[0] - x, e[1] - z) < 2.4 && Math.abs(e[2] - top) < 1.6), held = []; // the two ends of a wire that goes on share an insulator
      for (const e of ends) { const h = held.find(h => Math.hypot(h[0][0] - e[0], h[0][1] - e[1]) < .4 && Math.abs(h[0][2] - e[2]) < .35); h ? h.push(e) : held.push([e]); } for (const h of held) h.high = h.reduce((s, e) => s + e[2], 0) / h.length;
      // A crossarm a little before the pole, so low that an insulator stands between it and each wire
      const arm = (dx, dz, from, to, into, mine, most) => {
        const y = Math.min(most, ...mine.map(h => h.high - GLASS - BEAM)), off = new THREE.Vector3(-dz, 0, dx).multiplyScalar(.15), a = V(x + dx * from, y, z + dz * from), b = V(x + dx * to, y, z + dz * to), ahead = b.clone().sub(a); into.box(a.clone().lerp(b, .5).add(off), ahead, ahead.length(), 2 * BEAM, .09, '#75634f', WOOD);
        for (const t of [from * .55, to * .55]) made.rod(V(x + dx * t, y, z + dz * t).add(off), V(x, y - .55, z).add(off), .014, .014, '#8a8f94', STEEL, 5);
        for (const h of mine) { const t = (h[0][0] - x) * dx + (h[0][1] - z) * dz, p = V(x + dx * t, h.high - GLASS, z + dz * t).add(off); if (p.y > y + BEAM + .005) made.rod(p.clone().setY(y + BEAM), p, .01, .01, '#8a8f94', STEEL, 6); made.add(glass.clone().translate(p.x, p.y, p.z), '#6f5f52', PAINT); for (const e of h) tied.set(e[3], p.clone().setY(h.high)); }
        return y; };
      // One arm for each way the wires leave; the first as wide as the laser saw it
      if (ax || az) {
        const along = h => (h[0][0] - x) * ax + (h[0][1] - z) * az, across = h => -(h[0][0] - x) * az + (h[0][1] - z) * ax, mine = held.filter(h => Math.abs(across(h)) < .6 || Math.abs(along(h)) > Math.abs(across(h))), others = held.filter(h => !mine.includes(h));
        const first = arm(ax, az, Math.min(low, ...mine.map(along)) - .08, Math.max(far, ...mine.map(along)) + .08, told.arm_seen ? real : made, mine, top - .08);
        if (others.length) arm(-az, ax, Math.min(-.3, ...others.map(across)) - .08, Math.max(.3, ...others.map(across)) + .08, made, others, first - 2 * BEAM - .01);
      }
      if (light) {
        const into = told.lamp_seen ? real : made, y = ly - lowest, out = new THREE.Vector3(lx - x, 0, lz - z), reach = out.length(); out.normalize(); const from = V(x, y - .55, z).addScaledVector(out, .1), to = V(lx, y + .02, lz).addScaledVector(out, -.3), bend = from.clone().lerp(to, .45).setY(y + .12);
        const curve = new THREE.QuadraticBezierCurve3(from, bend, to); into.add(new THREE.TubeGeometry(curve, 10, .032, 7), '#9aa0a5', STEEL);
        into.box(V(lx, y, lz).addScaledVector(out, .02), out, .66, .1, .27, '#8f959a', STEEL); const lens = new THREE.BoxGeometry(.42, .03, .2).applyMatrix4(new THREE.Matrix4().makeBasis(out, Y, new THREE.Vector3().crossVectors(out, Y)).setPosition(V(lx, y - .062, lz).addScaledVector(out, .06))); const k = told.lamp_seen ? seenLamps++ : places.length; lenses.splice(k, 0, lens); places.splice(k, 0, [lx, lz, y, reach]); // those the laser saw come first
      }
    });

    // Wires: cut at the edge of the block
    const strand = seen => {
      const p = [], q = [], sides = 4; for (const [which, [x0, z0, y0, x1, z1, y1, sag, measured]] of wires.entries()) { if (!!measured !== seen) continue;
        const n = Math.max(12, Math.ceil(Math.hypot(x1 - x0, z1 - z0) / 1.5)), a = new THREE.Vector3(x1 - x0, 0, z1 - z0).normalize(), side = new THREE.Vector3(-a.z, 0, a.x), spot = t => [x0 + (x1 - x0) * t, y0 + (y1 - y0) * t - 4 * sag * t * (1 - t) - lowest, z0 + (z1 - z0) * t], ring = Array.from({ length: sides + 1 }, (_, k) => side.clone().multiplyScalar(Math.cos(k / sides * 6.2832)).addScaledVector(Y, Math.sin(k / sides * 6.2832)));
        for (let k = 0; k < n; k++) { const u = spot(k / n), v = spot((k + 1) / n); if (!inside(u[0], u[2]) || !inside(v[0], v[2])) continue; const c = !k && tied.get(2 * which) || V(...u), d = k === n - 1 && tied.get(2 * which + 1) || V(...v); for (let j = 0; j < sides; j++) for (const [e, f] of [[c, ring[j]], [d, ring[j]], [d, ring[j + 1]], [c, ring[j]], [d, ring[j + 1]], [c, ring[j + 1]]]) { p.push(e.x, e.y, e.z); q.push(f.x, f.y, f.z); } } }
      const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(p, 3)); g.setAttribute('normal', new THREE.Float32BufferAttribute(q, 3)); const m = new THREE.Mesh(g, wireMaterial); m.frustumCulled = false; m.onBeforeRender = oneDot; group.add(m); return m; };
    strand(true); const guessed = strand(false);

    // Signs on their posts
    const posts = rows(arrays.posts), signs = rows(arrays.signs); posts.forEach(([x, z, kind, high]) => { const y = up(x, z), a = V(x, y - .2, z), b = V(x, y + high, z); if (kind === 0) real.box(a.clone().lerp(b, .5), new THREE.Vector3(0, 1, 1e-4), high + .2, .05, .05, '#a3a8ab', STEEL); else if (kind === 1) real.rod(a, b, .038, .038, '#a3a8ab', STEEL, 10, true); else if (kind === 2) real.box(a.clone().lerp(b, .5), new THREE.Vector3(0, 1, 1e-4), high + .2, .1, .1, '#8a7357', WOOD); });
    { const { canvas, spots } = artwork(facts.art, phone ? 480 : 800), p = [], n = [], t = []; signs.forEach(([post, art, turn, w, h, y, out]) => {
        const [x, z, kind] = posts[post], face = new THREE.Vector3(Math.sin(turn), 0, Math.cos(turn)), right = new THREE.Vector3(face.z, 0, -face.x), c = V(x, up(x, z) + y, z).addScaledVector(face, (out || .035 + (kind === 2 ? .025 : 0)) + .004), [u, v, s, q] = spots[art], corner = (a, b) => c.clone().addScaledVector(right, a * w / 2).addScaledVector(Y, b * h / 2);
        for (const [a, b] of [[-1, -1], [1, -1], [1, 1], [-1, -1], [1, 1], [-1, 1]]) { const e = corner(a, b); p.push(e.x, e.y, e.z); n.push(face.x, 0, face.z); t.push((u + s * (a + 1) / 2) / canvas.width, 1 - (v + q * (1 - b) / 2) / canvas.height); } });
      const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(p, 3)); g.setAttribute('normal', new THREE.Float32BufferAttribute(n, 3)); g.setAttribute('uv', new THREE.Float32BufferAttribute(t, 2));
      const map = new THREE.CanvasTexture(canvas); map.colorSpace = THREE.SRGBColorSpace; map.anisotropy = 8; const material = new THREE.MeshStandardMaterial({ map, alphaTest: .5, side: THREE.DoubleSide, roughness: .55 });
      material.onBeforeCompile = s => { lamplight(s); s.fragmentShader = s.fragmentShader.replace('#include <map_fragment>', '#include <map_fragment>\nif (!gl_FrontFacing) diffuseColor.rgb = vec3(.36, .37, .38);'); }; // bare metal behind
      const m = new THREE.Mesh(g, material); m.castShadow = m.receiveShadow = true; group.add(m); pickable.push([m, 'object']); }

    // The stairway, and its handrail on the side the map gives
    { const list = rows(arrays.steps), half = facts.steps.width / 2, rail = []; for (const [k, [x, z, high, dx, dz, deep]] of list.entries()) { const y = high - lowest + LIFT, ahead = new THREE.Vector3(dx, 0, dz), tall = facts.steps.riser + .45; steps.box(V(x + dx * (deep / 2 + .01), y - tall / 2, z + dz * (deep / 2 + .01)), ahead, deep + .03, tall, 2 * half, k % 2 ? '#aaa69d' : '#a5a198', CONCRETE); const way = facts.osm.handrail === 'left' ? -1 : 1; if (k % 5 === 0 || k === list.length - 1) rail.push(V(x - dz * way * (half - .08) + dx * .12, y, z + dx * way * (half - .08) + dz * .12)); }
      if (facts.osm.handrail) for (const [k, p] of rail.entries()) { const q = p.clone().setY(p.y + .92); made.rod(p.clone().setY(p.y - .1), q, .021, .021, '#54595d', STEEL, 7); if (k) made.rod(rail[k - 1].clone().setY(rail[k - 1].y + .92), q, .024, .024, '#54595d', STEEL, 7, true); } }

    // Retaining walls: a face where our ground rises, a coping, and earth back to the ground
    { const list = rows(arrays.walls); let run = []; const close = () => { if (run.length > 1) for (const [k, s] of [[0, run[0]], [1, run.at(-1)]]) real.quad(s.foot, s.edge, s.back, s.back.clone().setY(s.foot.y), '#a29e95', CONCRETE); run = []; };
      for (const [id, x, z, base, ux, uz, high, deep] of list) { const thick = Math.min(.25, deep), s = { id, foot: V(x, base - lowest - .3, z), edge: V(x, high - lowest + .06, z), back: V(x + ux * thick, high - lowest + .06, z + uz * thick), rear: V(x + ux * deep, high - lowest - .02, z + uz * deep) }, p = run.at(-1);
        if (p && (p.id !== id || p.edge.distanceTo(s.edge) > 1.4)) close(); const q = run.at(-1); if (q) { real.quad(q.foot, s.foot, s.edge, q.edge, '#a29e95', CONCRETE); real.quad(q.edge, s.edge, s.back, q.back, '#b3afa6', CONCRETE); real.quad(q.back, s.back, s.rear, q.rear, '#6a6a48', CONCRETE); } run.push(s); } close(); }

    // Drains, in the road
    const grates = []; { const p = [], n = [], spots = [], way = []; for (const [, , turn, , x, z, w, d] of rows(arrays.drains)) {
        const ahead = [Math.cos(turn), -Math.sin(turn)], first = p.length / 3, corner = (a, b) => { const u = (a / 6 - .5) * (w + .01), v = (b / 6 - .5) * (d + .01), px = x + ahead[0] * u - ahead[1] * v, pz = z + ahead[1] * u + ahead[0] * v; p.push(px - mid[0], up(px, pz) + .004, pz - mid[1]); n.push(0, 1, 0); spots.push(u, v, w / 2, d / 2); way.push(...ahead); };
        for (let a = 0; a < 6; a++) for (let b = 0; b < 6; b++) for (const [i, j] of [[0, 0], [1, 1], [1, 0], [0, 0], [0, 1], [1, 1]]) corner(a + i, b + j); grates.push({ cell: at(x, z), from: first, to: p.length / 3 }); }
      const g = new THREE.BufferGeometry(); for (const [k, v, size] of [['position', p, 3], ['normal', n, 3], ['spot', spots, 4], ['ahead', way, 2]]) g.setAttribute(k, new THREE.Float32BufferAttribute(v, size));
      const m = grates.mesh = new THREE.Mesh(g, grateMaterial); m.receiveShadow = true; group.add(m); pickable.push([m, 'object']); grates.high = Float32Array.from(p.filter((_, k) => k % 3 === 1)); }

    // From OpenStreetMap: a hydrant facing the road, and bumps for the blind at the foot of ramps
    for (const [x, z, dx, dz] of rows(arrays.osm_hydrants)) { const y = up(x, z), red = '#b9a321', p = h => V(x, y + h, z), out = new THREE.Vector3(dx, 0, dz), side = new THREE.Vector3(-dz, 0, dx); real.rod(p(-.05), p(.05), .17, .17, red, PAINT, 16, true); real.rod(p(.05), p(.6), .115, .11, red, PAINT, 16, true); real.rod(p(.58), p(.63), .15, .15, red, PAINT, 16, true); real.add(new THREE.SphereGeometry(.125, 16, 8, 0, 6.2832, 0, 1.5708).translate(...p(.62).toArray()), red, PAINT); real.rod(p(.72), p(.8), .035, .03, red, PAINT, 5, true); real.rod(p(.43), p(.43).addScaledVector(out, .2), .085, .085, red, PAINT, 12, true); for (const s of [-1, 1]) real.rod(p(.45), p(.45).addScaledVector(side, .18 * s), .055, .055, red, PAINT, 12, true); }
    for (const [x, z, ox, oz, wide] of rows(arrays.osm_tactile)) { const spot = (a, b) => { const px = x + ox * a - oz * b, pz = z + oz * a + ox * b; return V(px, up(px, pz) + .012, pz); }; for (let a = 0; a < 3; a++) for (let b = 0; b < 4; b++) { const w = wide / 4; real.quad(spot(.15 + a * .2, -wide / 2 + b * w), spot(.15 + a * .2, -wide / 2 + (b + 1) * w), spot(.35 + a * .2, -wide / 2 + (b + 1) * w), spot(.35 + a * .2, -wide / 2 + b * w), '#b08a22', CONCRETE); } }

    real.mesh(stuff); const extra = made.mesh(stuff), flight = steps.mesh(onGround);

    // Lamps: a lens that glows, a soft star around it, and light lying on the ground
    const lens = new THREE.MeshBasicMaterial({ color: '#8d8f8c' }), lensMeshes = [lenses.slice(0, seenLamps), lenses.slice(seenLamps)].map(some => { const q = pile(); for (const g of some) q.add(g, '#ffffff', PAINT); const m = q.mesh(lens); if (m) m.castShadow = false; return m; });
    const star = document.createElement('canvas'); star.width = star.height = 64; { const c = star.getContext('2d'), f = c.createRadialGradient(32, 32, 0, 32, 32, 32); f.addColorStop(0, 'rgba(255,255,255,1)'); f.addColorStop(.12, 'rgba(255,255,255,.55)'); f.addColorStop(.4, 'rgba(255,255,255,.1)'); f.addColorStop(1, 'rgba(255,255,255,0)'); c.fillStyle = f; c.fillRect(0, 0, 64, 64); }
    const halo = new THREE.Points(new THREE.BufferGeometry().setFromPoints(places.map(([x, z, y]) => V(x, y - .1, z))), new THREE.PointsMaterial({ map: new THREE.CanvasTexture(star), color: SHINE, size: 2.2, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending })); group.add(halo);
    const wide = 13, cut = phone ? 1 : .5, p = [], strength = [], index = []; let sure = 0; for (const [which, [lx, lz, y]] of places.entries()) { if (which === seenLamps) sure = index.length; const n = Math.round(2 * wide / cut), first = p.length / 3, ok = []; for (let i = 0; i <= n; i++) for (let j = 0; j <= n; j++) { const x = lx - wide + j * cut, z = lz - wide + i * cut, d = Math.hypot(x - lx, z - lz), there = inside(x, z); ok.push(there && d < wide); const h = there ? y - up(x, z) : 8, c = h / Math.hypot(h, d); p.push(x - mid[0], 0, z - mid[1]); strength.push(d < wide ? c ** 4 * Math.min(1, (wide - d) / 5) : 0); } for (let i = 0; i < n; i++) for (let j = 0; j < n; j++) { const a = i * (n + 1) + j; if (ok[a] && ok[a + 1] && ok[a + n + 1] && ok[a + n + 2]) index.push(...[a, a + n + 1, a + 1, a + 1, a + n + 1, a + n + 2].map(v => v + first)); } }
    if (seenLamps === places.length) sure = index.length; const shine = new THREE.BufferGeometry(); shine.setAttribute('position', new THREE.Float32BufferAttribute(p, 3)); shine.setAttribute('strength', new THREE.Float32BufferAttribute(strength, 1)); shine.setIndex(index);
    // How much of the light each ground gives back: asphalt little, concrete much, a building nothing
    const size = world.half, tones = new Uint8Array(size * size * 4), kinds = arrays.surface_kind, back = [[92, 93, 97], [178, 175, 168], [178, 175, 168], [178, 175, 168], [84, 102, 52], [84, 102, 52], [0, 0, 0]];
    for (let i = 0, k = 0; i < size; i++) for (let j = 0; j < size; j++, k++) { const s = world.S[(2 * i * world.n) + 2 * j], t = back[(s === 4 || s === 5) && kinds[k] > 1 && kinds[k] < 5 ? 2 : s]; tones[4 * k] = t[0]; tones[4 * k + 1] = t[1]; tones[4 * k + 2] = t[2]; tones[4 * k + 3] = 255; }
    const tone = new THREE.DataTexture(tones, size, size); tone.magFilter = THREE.LinearFilter; tone.minFilter = THREE.LinearMipmapLinearFilter; tone.generateMipmaps = true; tone.needsUpdate = true;
    shine.setAttribute('white', new THREE.BufferAttribute(new Float32Array(strength.length), 1));
    const pool = new THREE.Mesh(shine, new THREE.ShaderMaterial({ uniforms: { lamps, glow, tone: { value: tone }, wide: { value: world.half * 2 * world.cell } }, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, polygonOffset: true, polygonOffsetFactor: -6, polygonOffsetUnits: -60, vertexShader: 'attribute float strength, white; uniform float wide; varying float s, w; varying vec2 at; void main() { s = strength; w = white; at = position.xz / wide + .5; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.); }', fragmentShader: `uniform sampler2D tone; uniform vec3 glow; uniform float lamps; varying float s, w; varying vec2 at; void main() { gl_FragColor = vec4(mix(texture2D(tone, at).rgb, vec3(.8, .83, .88), w) * sqrt(glow) * s * lamps * ${BRIGHT}, 1.); }` })); pool.renderOrder = 2; pool.frustumCulled = false; group.add(pool);
    heads.value = places.map(([x, z, y]) => V(x, y, z));
    const lay = () => { const q = shine.attributes.position, w = shine.attributes.white; for (let k = 0; k < q.count; k++) { const x = q.getX(k) + mid[0], z = q.getZ(k) + mid[1]; const there = inside(x, z); q.setY(k, there ? over(x, z) + .03 : 0); w.setX(k, there && snowAt(at(x, z)) > .004 ? 1 : 0); } q.needsUpdate = w.needsUpdate = true;
      const y = grates.mesh.geometry.attributes.position; for (const { cell, from, to } of grates) for (let k = from; k < to; k++) y.setY(k, snowAt(cell) > .004 ? -50 : grates.high[k]); y.needsUpdate = true; }; // on the ground, or the snow on it
    const middle = row(arrays.steps, 20); const onlySeen = on => { lit.value = on ? seenLamps : places.length; halo.geometry.setDrawRange(0, on ? seenLamps : Infinity); shine.setDrawRange(0, on ? sure : Infinity); if (lensMeshes[1]) lensMeshes[1].visible = !on; };
    return { guessed, extra, onlySeen, flight, lens, grates, halo, pool, lay, middle, off: new THREE.Color('#8d8f8c'), on: new THREE.Color('#fff6ea') };
  }

  function tick() {
    const dark = world.sun.dark; lamps.value = dark; if (!built) return;
    built.lens.color.lerpColors(built.off, built.on, dark); built.halo.visible = built.pool.visible = dark > .01; built.halo.material.opacity = dark;
  }
  function dress() {
    const high = state.detail !== 'low'; group.visible = high && !!built;
    if (high && !asked) { asked = true; setTimeout(async () => { try { built = build(await world.detail('objects')); } catch (e) { asked = false; console.error(e); return; } dress(); renderer.shadowMap.needsUpdate = true; world.redraw(); }); }
    if (!high || !built) return;
    const bare = state.buildings === 'measured'; built.guessed.visible = built.extra.visible = !bare; built.onlySeen(bare);
    snow.value = snowy() ? 1 : 0; built.flight.position.y = snowy() ? snowAt(at(built.middle[0], built.middle[1])) : 0; built.lay(); tick(); renderer.shadowMap.needsUpdate = true;
  }
  return { dress, tick, pickable, group };
}
