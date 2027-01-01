// The ground: its shape, and one material that looks up what lies where.
export function ground(world, groundFile) {
  const { THREE, scene, meta, redraw, snowy, snowAt, n, half, cell, step, mid, block, H, S, Q, x0, z0 } = world; const [left, back, right, front] = meta.block;
  const ROAD = 0, CURB = 1, SIDEWALK = 2, RAMP = 3;
  // Textures over the whole block, one dot for 2 x 2 cells
  const m = half, soft = (data, format, type) => { const t = new THREE.DataTexture(data, m, m, format, type); t.magFilter = THREE.LinearFilter; t.minFilter = THREE.LinearMipmapLinearFilter; t.generateMipmaps = true; t.anisotropy = 8; t.needsUpdate = true; return t; };
  const four = k => [k, k + 1, k + n, k + n + 1], each = f => { for (let i = 0; i < m; i++) for (let j = 0; j < m; j++) f(i * m + j, 2 * i * n + 2 * j, i, j); };
  const kinds = new Uint8Array(m * m * 4), lean = new Uint16Array(m * m * 2), half16 = THREE.DataUtils.toHalfFloat;
  each((o, k, i, j) => {
    for (const c of four(k)) { const s = S[c]; if (s === ROAD) kinds[o * 4] += 63; else if (s === SIDEWALK || s === CURB) kinds[o * 4 + 1] += 63; else if (s === RAMP) kinds[o * 4 + 2] += 63; else if (!Q[c]) kinds[o * 4 + 3] += 63; }
    const r = 2 * i, c = 2 * j, slope = (w, across) => { const a = Math.max(0, (across ? c : r) - w), b = Math.min(n - 1, (across ? c : r) + w); return (across ? H[r * n + b] - H[r * n + a] : H[b * n + c] - H[a * n + c]) * step / ((b - a) * cell); };
    for (const across of [1, 0]) { const wide = slope(6, across), near = slope(2, across); lean[o * 2 + (across ? 0 : 1)] = half16(Math.abs(wide - near) > .1 ? near : wide); }
  });
  const kindsMap = soft(kinds, THREE.RGBAFormat, THREE.UnsignedByteType), leanMap = soft(lean, THREE.RGFormat, THREE.HalfFloatType);
  const paint = new Uint8Array(m * m * 4), paintMap = soft(paint, THREE.RGBAFormat, THREE.UnsignedByteType);
  const snow = new Uint8Array(m * m * 4), snowMap = soft(snow, THREE.RGBAFormat, THREE.UnsignedByteType); // depth, 255 for the deepest there can be; packed by cars; salted and wet
  const loader = new THREE.TextureLoader(), picture = (f, colour) => { const t = loader.load(`assets/${f}.jpg`, () => redraw()); t.wrapS = t.wrapT = THREE.RepeatWrapping; t.anisotropy = 8; if (colour) t.colorSpace = THREE.SRGBColorSpace; return t; };

  // Ground: one material that looks up what lies where
  const uniforms = { kindsMap: { value: kindsMap }, leanMap: { value: leanMap }, paintMap: { value: paintMap }, snowMap: { value: snowMap }, snowStep: { value: 2 * meta.seasons.deepest }, painted: { value: 0 }, corner: { value: new THREE.Vector4(left - mid[0], back - mid[1], right - left, front - back) } };
  for (const f of ['asphalt', 'concrete', 'grass']) { uniforms[f] = { value: picture(f, true) }; uniforms[f + 'N'] = { value: picture(f + '_normal') }; }
  const groundMaterial = new THREE.MeshStandardMaterial({ roughness: 1 });
  groundMaterial.onBeforeCompile = s => {
    Object.assign(s.uniforms, uniforms);
    s.vertexShader = s.vertexShader.replace('#include <common>', '#include <common>\nvarying vec3 vSpot;').replace('#include <begin_vertex>', '#include <begin_vertex>\nvSpot = position;');
    s.fragmentShader = s.fragmentShader.replace('#include <common>', `#include <common>
      varying vec3 vSpot; uniform float snowStep; uniform sampler2D kindsMap, leanMap, paintMap, snowMap, asphalt, concrete, grass, asphaltN, concreteN, grassN; uniform float painted; uniform vec4 corner;
      // A picture as light and dark around its own mean, at two sizes and angles so that its repeat does not show
      vec3 grain(sampler2D t, vec2 p, float size, vec3 mean) { vec3 a = texture2D(t, p / size).rgb, b = texture2D(t, mat2(.8, -.6, .6, .8) * p / (size * 3.7)).rgb; return mix(a, b, .45) / mean; }`)
      .replace('#include <map_fragment>', `
      vec2 spot = (vSpot.xz - corner.xy) / corner.zw; vec4 w = texture2D(kindsMap, spot) * 1.012; float green = max(0., 1. - w.r - w.g - w.b);
      vec3 lawn = vec3(.115, .135, .055), base = vec3(.105, .107, .11) * grain(asphalt, vSpot.xz, 4.04, vec3(.237, .222, .21)) * w.r + vec3(.40, .385, .355) * grain(concrete, vSpot.xz, 2.5, vec3(.145, .125, .098)) * w.g + vec3(.44, .40, .32) * grain(concrete, vSpot.xz, 2.5, vec3(.145, .125, .098)) * w.b;
      // Ground without laser points stays plain: no blades of grass where nothing was seen
      base += green * lawn * mix(grain(grass, vSpot.xz, 2.51, vec3(.156, .118, .048)), vec3(1.), clamp(w.a / max(green, .01), 0., 1.));
      vec4 lying = texture2D(snowMap, spot); float white = smoothstep(.0005, .003, lying.r * snowStep);
      base *= mix(1., .58, lying.b); // wet concrete is darker
      vec3 fresh = vec3(.80, .83, .87) * mix(1., grain(concrete, vSpot.xz, 5., vec3(.145, .125, .098)).r, .06), packed = vec3(.50, .51, .53) * mix(vec3(1.), grain(asphalt, vSpot.xz, 4.04, vec3(.237, .222, .21)), .35);
      base = mix(base, mix(fresh, packed, lying.g), white);
      diffuseColor.rgb = base; vec4 over = texture2D(paintMap, spot); diffuseColor.rgb = mix(diffuseColor.rgb, over.rgb / max(over.a, .01), over.a * painted);`)
      .replace('#include <normal_fragment_begin>', `
      vec2 tilt = texture2D(leanMap, spot).rg, one = vec2(1. / ${m}., 0.);
      tilt += vec2(texture2D(snowMap, spot + one.xy).r - texture2D(snowMap, spot - one.xy).r, texture2D(snowMap, spot + one.yx).r - texture2D(snowMap, spot - one.yx).r) * snowStep / ${(4 * cell).toFixed(3)};
      vec2 bump = (texture2D(asphaltN, vSpot.xz / 4.04).xy * w.r + texture2D(concreteN, vSpot.xz / 2.5).xy * (w.g + w.b) * .6 + texture2D(grassN, vSpot.xz / 2.51).xy * max(green - w.a, 0.) - .5 * (w.r + .6 * (w.g + w.b) + max(green - w.a, 0.))) * 1.1 * (1. - .85 * white);
      vec3 normal = normalize((viewMatrix * vec4(normalize(vec3(-tilt.x + bump.x, 1., -tilt.y - bump.y)), 0.)).xyz), nonPerturbedNormal = normal; float faceDirection = 1.;`)
      .replace('#include <roughnessmap_fragment>', '#include <roughnessmap_fragment>\nroughnessFactor = mix(1., .5, lying.b);');
  };
  const { vertices, triangles } = meta.ground, spots = new Float32Array(vertices * 3), cellOf = new Uint32Array(vertices), index = new Uint32Array(triangles * 3);
  for (let k = 0, i = 0, j = 0; k < vertices; k++) {
    i = (i + groundFile[k] + 256 * groundFile[vertices + k]) & 65535; j = (j + groundFile[2 * vertices + k] + 256 * groundFile[3 * vertices + k]) & 65535;
    cellOf[k] = Math.min(i, n - 1) * n + Math.min(j, n - 1); spots[k * 3] = x0 + j * cell - mid[0]; spots[k * 3 + 1] = H[cellOf[k]] * step; spots[k * 3 + 2] = z0 + i * cell - mid[1];
  }
  for (let k = 0, fresh = 0, o = 4 * vertices, c = triangles * 3; k < c; k++) { const below = groundFile[o + k] + 256 * groundFile[o + c + k] + 65536 * groundFile[o + 2 * c + k]; index[k] = fresh - below; if (!below) fresh++; }
  const shape = new THREE.BufferGeometry(); shape.setAttribute('position', new THREE.BufferAttribute(spots, 3)); shape.setAttribute('normal', new THREE.BufferAttribute(new Int8Array(vertices * 3).map((_, k) => k % 3 === 1 ? 127 : 0), 3, true)); shape.setIndex(new THREE.BufferAttribute(index, 1));
  groundMaterial.side = THREE.DoubleSide; const groundMesh = new THREE.Mesh(shape, groundMaterial); groundMesh.receiveShadow = groundMesh.castShadow = true; scene.add(groundMesh);
  let sides, far; const rim = []; { // rim: number and cell of every upper corner of the sides
     // The cut sides of the block, and plain country beyond it where we have no data
    const p = [], side = (a, b, f) => { for (let k = 0; k < n - 8; k += 8) { const u = f(k), v = f(k + 8), y1 = H[u[0] * n + u[1]] * step, y2 = H[v[0] * n + v[1]] * step, q = ([i, j], y) => [x0 + j * cell - mid[0], y, z0 + i * cell - mid[1]], at = p.length / 3; for (const [c, [i, j]] of [[0, u], [2, v], [3, v]]) rim.push([at + c, i * n + j]); p.push(...q(u, y1), ...q(u, -3), ...q(v, y2), ...q(v, y2), ...q(u, -3), ...q(v, -3)); } };
    side(0, 0, k => [0, k]); side(0, 0, k => [n - 1, k]); side(0, 0, k => [k, 0]); side(0, 0, k => [k, n - 1]);
    const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(p, 3)); g.computeVertexNormals();
    scene.add(sides = new THREE.Mesh(g, new THREE.MeshStandardMaterial({ color: '#6b6257', roughness: 1, side: THREE.DoubleSide })));
    far = new THREE.Mesh(new THREE.CircleGeometry(5500, 48).rotateX(-Math.PI / 2).translate(0, -3, 0), new THREE.MeshStandardMaterial({ color: '#a3aa9c', roughness: 1 })); scene.add(far);
  }
  // Snow as the settings say
  function dress() {
    const y = shape.attributes.position, edge = sides.geometry.attributes.position, { open, zone, packed } = world;
    for (let k = 0; k < vertices; k++) spots[k * 3 + 1] = H[cellOf[k]] * step + snowAt(cellOf[k]); y.needsUpdate = true; for (const [c, k] of rim) edge.setY(c, H[k] * step + snowAt(k)); edge.needsUpdate = true;
    each((o, k) => { let d = 0, p = 0, w = 0; if (snowy()) for (const c of four(k)) if (open[zone[c]]) w++; else { d += snowAt(c); if (packed[zone[c]]) p++; } snow[o * 4] = Math.round(d / 4 / (2 * meta.seasons.deepest) * 255); snow[o * 4 + 1] = p * 63.75; snow[o * 4 + 2] = w * 63.75; }); snowMap.needsUpdate = true;
    far.material.color.set(snowy() ? '#dde2e6' : '#a3aa9c');
  }
  return { shape, index, material: groundMaterial, sides, far, uniforms, paint, paintMap, four, each, dress };
}
