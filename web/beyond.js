// What lies around the block: coarse ground, one plain box for each building, round crowns where the laser saw trees (seattle/beyond.py).
// Context only. It is drawn hazier than the air, nothing in it can be clicked, and low detail leaves it out.

const NEAR = [0, 2, 5, 10, 15, 20]; // metres from the block: over these the coarse ground takes up the block's edge
const ACROSS = 4; // cells of the block between two corners along its edge
const ROAD = 0, CURB = 1, SIDEWALK = 2, RAMP = 3, BUILDING = 6, TONES = { street: [.085, .086, .090], wet: [.045, .047, .052], walk: [.30, .285, .26], lawn: [.085, .108, .035], snow: [.74, .78, .84] };
export const soften = t => { t = Math.min(1, Math.max(0, t)); return t * t * (3 - 2 * t); };

// The ground as corners and triangles, in metres of the block. edge(x, z) gives the block's own [height, colour or null] there.
export function relief({ low, step, n, outer, around }, ground, { block, lowest, edge, snow = 0 }) {
  const [left, back, right, front] = block, spots = [], tints = [], index = [], mid = [(left + right) / 2, (back + front) / 2], wide = NEAR[NEAR.length - 1], margin = wide / step;
  const coarse = (x, z) => { const u = Math.min(n - 1.001, Math.max(0, (x - low[0]) / step)), v = Math.min(n - 1.001, Math.max(0, (z - low[1]) / step)), j = u | 0, i = v | 0, a = u - j, b = v - i, k = i * n + j; return (ground[k] * (1 - a) + ground[k + 1] * a) * (1 - b) + (ground[k + n] * (1 - a) + ground[k + n + 1] * a) * b - lowest + snow; };
  const corner = (x, z) => { // what the nearest spot of the block's edge says counts less and less
    const a = Math.min(right, Math.max(left, x)), b = Math.min(front, Math.max(back, z)), far = Math.hypot(x - a, z - b), y = coarse(x, z); let own = y, tone = [0, 0, 0], part = 1 - soften(far / wide), share = 0;
    if (part > 0) { const [h, c] = edge(a, b); own = y + (h - coarse(a, b)) * part; if (c) { tone = c.map(v => v * part); share = part; } }
    spots.push(x - mid[0], own, z - mid[1]); tints.push(...tone, share); return spots.length / 3 - 1;
  };
  const sheet = (xs, zs) => { const at = zs.map(z => xs.map(x => corner(x, z))); for (let i = 0; i + 1 < zs.length; i++) for (let j = 0; j + 1 < xs.length; j++) index.push(at[i][j], at[i + 1][j], at[i][j + 1], at[i][j + 1], at[i + 1][j], at[i + 1][j + 1]); };
  const fine = (a, b, m) => Array.from({ length: m + 1 }, (_, k) => a + (b - a) * k / m), many = Math.round((right - left) / .05 / ACROSS), before = a => NEAR.map(d => a - d).reverse(), after = a => NEAR.map(d => a + d);
  sheet(fine(left, right, many), before(back)); sheet(fine(left, right, many), after(front)); sheet(before(left), fine(back, front, many)); sheet(after(right), fine(back, front, many));
  for (const xs of [before(left), after(right)]) for (const zs of [before(back), after(front)]) sheet(xs, zs);
  const seen = new Map(), last = n - 1 - around + margin, node = (i, j) => { const k = i * n + j; if (!seen.has(k)) seen.set(k, corner(low[0] + j * step, low[1] + i * step)); return seen.get(k); };
  const off = (i, j) => Math.hypot(low[0] + j * step - mid[0], low[1] + i * step - mid[1]);
  for (let i = 0; i + 1 < n; i++) for (let j = 0; j + 1 < n; j++) {
    if (i >= around - margin && i < last && j >= around - margin && j < last || Math.min(off(i, j), off(i + 1, j + 1), off(i + 1, j), off(i, j + 1)) > outer) continue;
    const a = node(i, j), b = node(i, j + 1), c = node(i + 1, j), d = node(i + 1, j + 1); index.push(a, c, b, b, c, d);
  }
  return { spots, tints, index };
}

// Walls and a flat roof for each outline: corners, and the building's number and 1 for roof at each
export function blocks({ low, unit }, { corners, outlines, levels }, { mid, lowest, triangulate }) {
  const spots = [], own = [];
  for (let k = 0, from = 0; k < corners.length; from += corners[k++]) {
    const ring = Array.from({ length: corners[k] }, (_, c) => [outlines[(from + c) * 2] * unit + low[0] - mid[0], outlines[(from + c) * 2 + 1] * unit + low[1] - mid[1]]), foot = levels[k * 2] * unit - lowest - 1.5, top = levels[k * 2 + 1] * unit - lowest;
    const turned = ring.reduce((s, [x, z], c) => { const [a, b] = ring[(c + 1) % ring.length]; return s + x * b - a * z; }, 0) > 0; if (turned) ring.reverse();
    const put = (q, roof) => { for (const p of q) { spots.push(...p); own.push(k, roof); } };
    ring.forEach(([x, z], c) => { const [a, b] = ring[(c + 1) % ring.length]; put([[x, foot, z], [a, foot, b], [a, top, b], [x, foot, z], [a, top, b], [x, top, z]], 0); });
    for (const t of triangulate(ring)) { const [a, b, c] = t.map(v => ring[v]), up = (b[1] - a[1]) * (c[0] - a[0]) - (b[0] - a[0]) * (c[1] - a[1]) > 0; put((up ? [a, b, c] : [a, c, b]).map(([x, z]) => [x, top, z]), 1); }
  }
  return { spots, own };
}

export function beyond(world, { instead = [] } = {}) {
  const { THREE, scene, state, meta, colour, random, snowy, lowest, mid, H, S, n, x0, z0, cell, step, phone, redraw } = world, group = new THREE.Group(); group.visible = false; group.userData.air = true; scene.add(group);
  const uniforms = { snow: { value: 0 }, wet: { value: 0 }, outer: { value: 580 }, cover: { value: null }, place: { value: new THREE.Vector3() } }; let asked = null, data = null, lying = '';
  const show = () => { const on = !!data && state.detail === 'high'; group.visible = on; for (const q of instead) q.visible = !on; };

  // One haze for all of it, by the distance from the block, on top of the air's own
  const material = (more, body, head = '') => {
    const m = new THREE.MeshStandardMaterial({ roughness: 1, ...more });
    m.onBeforeCompile = s => {
      Object.assign(s.uniforms, uniforms);
      s.vertexShader = s.vertexShader.replace('#include <common>', `#include <common>\nvarying vec3 vSpot, vWay; ${head} attribute vec4 own; varying vec4 vOwn;`).replace('#include <fog_vertex>', `#include <fog_vertex>
        vec4 spot4 = vec4(transformed, 1.); vec3 way3 = objectNormal;\n#ifdef USE_INSTANCING\nspot4 = instanceMatrix * spot4; way3 = mat3(instanceMatrix) * way3;\n#endif\nvSpot = spot4.xyz; vWay = way3; vOwn = own;`);
      s.fragmentShader = s.fragmentShader.replace('#include <common>', `#include <common>\nvarying vec3 vSpot, vWay; varying vec4 vOwn; uniform float snow, wet, outer; uniform vec3 place; uniform sampler2D cover;
        float dice(vec2 p) { p = fract(p * vec2(123.34, 456.21)); p += dot(p, p + 45.32); return fract(p.x * p.y); }`)
        .replace('#include <color_fragment>', `#include <color_fragment>\n${body}`)
        .replace('#include <fog_fragment>', '#include <fog_fragment>\n{ float away = length(vSpot.xz); gl_FragColor.rgb = mix(gl_FragColor.rgb, fogColor, max(.72 * (1. - exp(-max(away - 85., 0.) / 260.)), smoothstep(.55 * outer, .97 * outer, away))); }');
    }; m.customProgramCacheKey = () => 'beyond ' + body; return m;
  };
  const shape = (spots, own) => { const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(spots, 3)); g.setAttribute('own', new THREE.Float32BufferAttribute(own, 4)); return g; };
  const add = (g, m, order = 0) => { const q = new THREE.Mesh(g, m); q.raycast = () => {}; q.receiveShadow = true; q.renderOrder = order; group.add(q); return q; };
  let land = null, cut = null;
  // A building that the block's edge cuts goes on in the colours it has inside, made up there, plain when only the measured is shown
  function colours(houses) {
    const q = cut.mesh.geometry.attributes.color, palette = houses?.map(h => [colour(h.colours.wall), colour(h.colours.shingles), colour(h.colours.membrane)]);
    for (let k = 0; k < cut.house.length; k++) for (let c = 0; c < 3; c++) (palette ? palette[cut.house[k]][cut.roofs[k]] : cut.roofs[k] ? cut.roof : cut.plain).toArray(q.array, cut.from + (k * 3 + c) * 3);
    q.needsUpdate = true;
  }

  function edge(x, z) { const k = Math.min(n - 1, Math.max(0, Math.round((z - z0) / cell))) * n + Math.min(n - 1, Math.max(0, Math.round((x - x0) / cell))); const s = S[k], d = world.snowAt(k), paved = s === ROAD || s === CURB || s === SIDEWALK || s === RAMP; return [H[k] * step + d, s === BUILDING ? null : d > 0 ? TONES.snow : snowy() && s === ROAD ? TONES.wet : TONES[s === ROAD ? 'street' : paved ? 'walk' : 'lawn']]; }
  function lay() { // the ground, again when the snow on the block's edge changes
    const ends = [x0, z0, x0 + (n - 1) * cell, z0 + (n - 1) * cell], { spots, tints, index } = relief(data.facts, data.heights, { block: ends, lowest, edge, snow: snowy() ? world.deep() : 0 }), g = shape(spots, tints); g.setIndex(index); g.computeVertexNormals();
    if (land) { land.geometry.dispose(); land.geometry = g; } else land = add(g, groundMaterial(), 2);
  }
  function ball(fine) { // the lean of its skin is worked out from the dents, so that no edges show
    const g = new THREE.IcosahedronGeometry(1, fine), p = g.attributes.position, V = THREE.Vector3, v = new V(), u = new V(), w = new V(), lump = q => q.multiplyScalar(.86 + .13 * Math.sin(q.x * 4.1 + 1) * Math.sin(q.y * 4.3 + .4) + .12 * Math.sin(q.z * 4.7 + q.x * 2.));
    for (let k = 0; k < p.count; k++) {
      v.fromBufferAttribute(p, k); const at = v.clone(); u.set(Math.abs(at.x) < .7 ? 1 : 0, Math.abs(at.x) < .7 ? 0 : 1, 0).cross(at).normalize(); w.crossVectors(at, u); const a = lump(at.clone().addScaledVector(u, .05).normalize()), b = lump(at.clone().addScaledVector(w, .05).normalize());
      lump(v); p.setXYZ(k, v.x, v.y, v.z); a.sub(v).cross(b.sub(v)).normalize(); if (a.dot(v) < 0) a.negate(); g.attributes.normal.setXYZ(k, a.x, a.y, a.z);
    }
    g.setAttribute('own', new THREE.Float32BufferAttribute(new Float32Array(p.count * 4), 4)); return g;
  }
  const groundMaterial = () => material({}, `
    vec2 uv = (vSpot.xz - place.xy) / place.z; vec3 c = texture2D(cover, uv).rgb; float street = smoothstep(.35, .65, c.r);
    vec3 green = mix(vec3(.052, .072, .024), vec3(.115, .14, .05), c.g), tone = mix(mix(green, vec3(.15, .15, .125), .7 * smoothstep(.45, .1, c.g)), vec3(.085, .086, .090) * (.8 + .5 * c.g), street);
    tone = mix(tone, mix(vec3(.74, .78, .84), vec3(.42, .43, .45), street), snow); tone = mix(tone, vOwn.rgb / max(vOwn.a, 1e-4) * step(1e-4, vOwn.a), smoothstep(0., .55, vOwn.a)) * mix(1., .62, wet * (1. - snow)); diffuseColor.rgb = tone * (1. - .62 * c.b);`);

  function build({ facts, arrays: a }) {
    const heights = new Float32Array(facts.n ** 2); for (let i = 0; i < facts.n; i++) for (let j = 0, v = 0, k = i * facts.n; j < facts.n; j++, k++) heights[k] = (v += a.ground[k]) * facts.unit;
    const dots = facts.dots ** 2, rgba = new Uint8Array(dots * 4); for (let k = 0; k < dots; k++) for (let c = 0; c < 3; c++) rgba[k * 4 + c] = a.cover[c * dots + k];
    const t = new THREE.DataTexture(rgba, facts.dots, facts.dots); t.magFilter = THREE.LinearFilter; t.minFilter = THREE.LinearMipmapLinearFilter; t.generateMipmaps = true; t.anisotropy = 8; t.needsUpdate = true;
    uniforms.cover.value = t; uniforms.place.value.set(facts.low[0] - mid[0], facts.low[1] - mid[1], facts.dot * facts.dots); uniforms.outer.value = facts.outer; data = { facts, heights };
    // Buildings: one shape. Each has its own shade of the same plain colour.
    const made = blocks(facts, a, { mid, lowest, triangulate: ring => THREE.ShapeUtils.triangulateShape(ring.map(p => new THREE.Vector2(...p)), []) }), tones = [], plain = colour('#aaa397'), roof = colour('#85827d'), r = random(11), luck = Array.from(a.corners, () => .82 + .3 * r());
    for (let k = 0; k < made.own.length; k += 2) { const q = made.own[k + 1] ? roof : plain, l = luck[made.own[k]]; tones.push(q.r * l, q.g * l, q.b * l); }
    const feet = []; for (let k = 0; k < made.own.length; k += 2) feet.push(a.levels[made.own[k] * 2] * facts.unit - lowest, 0, 0, 0);
    for (let k = 0; k < a.parts.length; k++) made.spots.push(a.parts[k] * facts.unit + facts.parts_low[k % 3] - [mid[0], lowest, mid[1]][k % 3]);
    for (let k = 0; k < a.house.length; k++) for (let c = 0; c < 3; c++) { const q = a.roofs[k] ? roof : plain; tones.push(q.r, q.g, q.b); feet.push(-1e3, 0, 0, 0); }
    cut = { house: a.house, roofs: a.roofs, from: tones.length - a.house.length * 9, plain, roof }; const g = shape(made.spots, feet); g.setAttribute('color', new THREE.Float32BufferAttribute(tones, 3)); g.computeVertexNormals();
    cut.mesh = add(g, material({ vertexColors: true, side: THREE.DoubleSide }, 'float up = smoothstep(.5, .9, normalize(vWay).y); diffuseColor.rgb *= mix(mix(.62, 1., smoothstep(0., 5., vSpot.y - vOwn.x)), mix(1., .7, wet), up); diffuseColor.rgb = mix(diffuseColor.rgb, vec3(.78, .81, .86), snow * up);'));
    // Crowns: one ball with dents, turned and stretched, rounder close to the block. Their kind is not known, so in winter all lose most of their leaves.
    const count = a.trees.shape[0], q = random(12), pose = new THREE.Object3D(), tint = new THREE.Color(), bark = material({}, `float up = normalize(vWay).y; vec3 tuft = floor(vSpot * (vFogDepth < 90. ? 9.3 : 3.1)); float bit = dice(tuft.xz + tuft.y * 7.3); if (snow > .5 && bit < .55) discard; diffuseColor.rgb = mix(diffuseColor.rgb, vec3(.16, .13, .11), snow); diffuseColor.rgb *= (.62 + .38 * up) * (.78 + .44 * bit); diffuseColor.rgb = mix(diffuseColor.rgb, vec3(.7, .74, .8), snow * .3 * step(.3, up));`);
    const crowns = Array.from({ length: count }, (_, k) => { const [x, z, top, wide] = a.trees.subarray(k * 4, k * 4 + 4), X = x * facts.unit + facts.low[0], Z = z * facts.unit + facts.low[1], y = top * facts.unit - lowest, foot = heights[Math.round((Z - facts.low[1]) / facts.step) * facts.n + Math.round((X - facts.low[0]) / facts.step)] - lowest; return { x: X - mid[0], y, z: Z - mid[1], r: wide * facts.unit, tall: Math.max(1, .42 * (y - foot)), luck: [q(), q(), q(), q()] }; });
    for (const close of [true, false]) {
      const some = crowns.filter(c => Math.hypot(c.x, c.z) < 200 === close), all = new THREE.InstancedMesh(ball(close && !phone ? 2 : 1), bark, some.length); all.raycast = () => {}; all.frustumCulled = false; all.name = 'crowns';
      some.forEach((c, k) => { pose.position.set(c.x, c.y - c.tall, c.z); pose.rotation.y = c.luck[0] * 6.28; pose.scale.set(c.r, c.tall, c.r); pose.updateMatrix(); all.setMatrixAt(k, pose.matrix); all.setColorAt(k, tint.setRGB(.055 + .035 * c.luck[1], .095 + .04 * c.luck[2], .03 + .015 * c.luck[3])); }); group.add(all);
    }
    // From there to the horizon nothing is known: only haze
    const lowestThere = heights.reduce((s, h) => Math.min(s, h), 1e9) - lowest - 2, ring = new THREE.RingGeometry(facts.outer * .97, 5500, 64, 1).rotateX(-Math.PI / 2).translate(0, lowestThere, 0); ring.setAttribute('own', new THREE.Float32BufferAttribute(new Float32Array(ring.attributes.position.count * 4), 4)); add(ring, material({}, ''));
  }

  function dress() {
    uniforms.snow.value = snowy() && world.deep() > 0 ? 1 : 0;
    if (state.detail === 'high') asked ??= new Promise(go => setTimeout(go)).then(() => world.detail('beyond')).then(d => { build(d); dress(); redraw(); });
    if (data && state.detail === 'high') { const now = snowy() ? `${world.deep()} ${Array.from(world.open).join('')}` : ''; if (!land || now !== lying) { lying = now; lay(); } }
    if (cut && state.detail === 'high') { if (state.buildings !== 'illustrative') colours(); else world.detail('looks').then(d => { if (state.buildings === 'illustrative') { colours(d.facts.buildings); redraw(); } }); }
    show(); tick();
  }
  function tick() { uniforms.wet.value = world.wet; }
  return { group, dress, tick, ready: () => asked };
}
