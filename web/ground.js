// The ground: its shape, and one material that looks up what lies where. Cracks, patches, oil, joints, fallen leaves and blades of grass are made up.
// Borders are smoothed, snow is thinned over joints, ramps and pads, and tyre tracks are drawn: in the look only. What lies where, and how deep, comes from the model.
import { leaves, pools } from './weather.js';

// Takes the steps out of the borders between surfaces. share: four shares for each dot of 10 cm, 0 to 252. Each dot near a border becomes the
// mean of its surroundings, but held so that the border moves by no more than `hold` dots: 20 cm inside a surface nothing changes.
export const ROUND = { ground: { wide: 2, hold: 1.2 }, cover: { wide: 3.2, hold: 1.2 } }; // in dots of 10 cm: the city's picture of the yards has coarser steps
export function smoothed(share, m, { wide, hold }) {
  const L = 4, out = share.slice(), R = Math.ceil(wide * 2), near = new Uint8Array(m * m), around = new Uint8Array(m * m), one = new Uint32Array(share.buffer, share.byteOffset, m * m), w = Array.from({ length: 2 * R + 1 }, (_, k) => Math.exp(-((k - R) ** 2) / (2 * wide * wide))), all = w.reduce((p, q) => p + q); w.forEach((v, k) => w[k] = v / all);
  const mark = (to, i, j, high) => { for (let a = Math.max(0, i - high); a <= Math.min(m - 1, i + high + 1); a++) to.fill(1, a * m + Math.max(0, j - R), a * m + Math.min(m, j + R + 2)); };
  for (let i = 0; i < m; i++) for (let j = 0, o = i * m; j < m; j++, o++) if (j + 1 < m && one[o] !== one[o + 1] || i + 1 < m && one[o] !== one[o + m]) { mark(near, i, j, R); mark(around, i, j, 2 * R); }
  const across = new Float32Array(m * m * L), ring = []; for (let a = -3; a <= 3; a++) for (let b = -3; b <= 3; b++) if (Math.hypot(a, b) < .5 + 2 * hold) ring.push([a, b, Math.min(1, Math.max(0, Math.hypot(a, b) - .5) / hold / 2)]); ring.sort((p, q) => p[2] - q[2]); // the nearest first
  for (let i = 0, o = 0; i < m; i++) for (let j = 0; j < m; j++, o++) if (around[o]) for (let b = -R; b <= R; b++) { const q = (i * m + Math.max(0, Math.min(m - 1, j + b))) * L, v = w[b + R]; for (let c = 0; c < L; c++) across[o * L + c] += v * share[q + c]; }
  for (let i = 0, o = 0; i < m; i++) for (let j = 0; j < m; j++, o++) { if (!near[o]) continue;
    for (let c = 0; c < L; c++) {
      let sum = 0; for (let a = -R; a <= R; a++) sum += w[a + R] * across[(Math.max(0, Math.min(m - 1, i + a)) * m + j) * L + c]; if (sum < .5) { out[o * L + c] = 0; continue; }
      let less = 1, more = 1, found = 0; for (const [a, b, d] of ring) { const k = i + a, l = j + b; if (k < 0 || l < 0 || k >= m || l >= m) continue; const v = share[(k * m + l) * L + c]; if (v < 252 && !(found & 1)) { less = d; found |= 1; } if (v > 0 && !(found & 2)) { more = d; found |= 2; } if (found === 3) break; } // how far to the nearest dot that is not all this surface, and to one that has some of it
      out[o * L + c] = Math.round(Math.max(less * 252, Math.min((1 - more) * 252, sum)));
    } }
  return out;
}

export function ground(world, groundFile) {
  const { THREE, scene, meta, redraw, renderer, state, phone, random, snowy, snowAt, n, half, cell, step, mid, block, H, S, Q, x0, z0 } = world; const [left, back, right, front] = meta.block;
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
  const rounded = smoothed(kinds, m, ROUND.ground), kindsMap = soft(rounded, THREE.RGBAFormat, THREE.UnsignedByteType), leanMap = soft(lean, THREE.RGFormat, THREE.HalfFloatType);
  const paint = new Uint8Array(m * m * 4), paintMap = soft(paint, THREE.RGBAFormat, THREE.UnsignedByteType);
  const snow = new Uint8Array(m * m * 4), snowMap = soft(snow, THREE.RGBAFormat, THREE.UnsignedByteType); // depth, 255 for the deepest there can be; packed by cars; salted and wet
  // How far from the curb a spot of road is, where the curb is, and how deep water could stand; then which way the nearest curb runs
  const lay = new Uint8Array(m * m * 4), way = new Uint8Array(m * m), away = new Float32Array(m * m).fill(99), low = new Uint16Array(m * m), cs = 2 * cell;
  each((o, k) => { low[o] = H[k + n + 1]; let c = 0; for (const q of four(k)) if (S[q] === CURB) c++; if (c) { away[o] = 0; lay[o * 4 + 1] = c * 63.75; } });
  for (const [from, to, d] of [[0, m * m, 1], [m * m - 1, -1, -1]]) for (let o = from; o !== to; o += d) { const i = o / m | 0, j = o % m, near = (a, b, far) => { if (a >= 0 && a < m && b >= 0 && b < m) away[o] = Math.min(away[o], away[a * m + b] + far); }; near(i - d, j, 1); near(i, j - d, 1); near(i - d, j - d, 1.414); near(i - d, j + d, 1.414); }
  const deep = pools(low, m); for (let o = 0; o < m * m; o++) { lay[o * 4] = Math.min(255, away[o] * cs * 25); lay[o * 4 + 2] = Math.min(255, deep[o] * step * 5000); } // steps of 4 cm and 0.2 mm; the fourth is for the yellow pads, see pads()
  const runs = meta.curbs.filter(c => c.line.length > 1).map(({ line }) => { const a = line[0], b = line.at(-1); return [a[0], a[1], b[0], b[1], Math.round((Math.atan2(b[1] - a[1], b[0] - a[0]) / Math.PI + 1) % 1 * 250)]; });
  for (let i = 0; i < m; i += 4) for (let j = 0; j < m; j += 4) { const x = x0 + j * cs, z = z0 + i * cs; let best = Infinity, to = 0; for (const [a, b, c, d, v] of runs) { const l = (c - a) ** 2 + (d - b) ** 2, t = Math.max(0, Math.min(1, ((x - a) * (c - a) + (z - b) * (d - b)) / l)), far = (a + t * (c - a) - x) ** 2 + (b + t * (d - b) - z) ** 2; if (far < best) { best = far; to = v; } } for (let a = i; a < i + 4; a++) way.fill(to, a * m + j, a * m + j + 4); }
  const layMap = soft(lay, THREE.RGBAFormat, THREE.UnsignedByteType), wayMap = new THREE.DataTexture(way, m, m, THREE.RedFormat); wayMap.needsUpdate = true;
  const tall = new Uint8Array(m * m * 2); for (let o = 0; o < m * m; o++) { tall[o * 2] = low[o] & 255; tall[o * 2 + 1] = low[o] >> 8; } const tallMap = new THREE.DataTexture(tall, m, m, THREE.RGFormat); tallMap.needsUpdate = true;
  const r = random(77), dots = Uint8Array.from({ length: 256 * 256 * 4 }, () => r() * 256), dotMap = new THREE.DataTexture(dots, 256, 256); dotMap.wrapS = dotMap.wrapT = THREE.RepeatWrapping; dotMap.magFilter = THREE.LinearFilter; dotMap.minFilter = THREE.LinearMipmapLinearFilter; dotMap.generateMipmaps = true; dotMap.needsUpdate = true;

  // Pictures in one pile each, for colour and for bumps: the graphics card takes only 16 pictures at a time
  const px = 1024, pile = (files, colour) => {
    const data = new Uint8Array(px * px * 4 * files.length).fill(128), t = new THREE.DataArrayTexture(data, px, px, files.length); t.wrapS = t.wrapT = THREE.RepeatWrapping; t.magFilter = THREE.LinearFilter; t.minFilter = THREE.LinearMipmapLinearFilter; t.generateMipmaps = true; t.anisotropy = phone ? 2 : 4; if (colour) t.colorSpace = THREE.SRGBColorSpace; t.needsUpdate = true;
    Promise.all(files.map(async (f, k) => { const i = new Image(); i.src = `assets/${f}.jpg`; await i.decode(); const c = document.createElement('canvas'); c.width = c.height = px; const d = c.getContext('2d', { willReadFrequently: true }); d.drawImage(i, 0, 0, px, px); data.set(d.getImageData(0, 0, px, px).data, k * px * px * 4); })).then(() => { t.needsUpdate = true; redraw(); }); return t;
  };
  const looks = pile(['asphalt', 'concrete', 'ground_lawn', 'road_cracks'], true), bumps = pile(['asphalt_normal', 'ground_lawn_normal']);

  // What stands around: seen once from straight above, the height of solid things, of leaves, and of the ground. From it, how much sky each spot sees, and what wet ground mirrors.
  const size = phone ? 512 : 1024, view = extra => new THREE.WebGLRenderTarget(size, size, { type: THREE.HalfFloatType, depthBuffer: false, minFilter: THREE.LinearFilter, magFilter: THREE.LinearFilter, ...extra }), heights = view(), around = view(), corner = new THREE.Vector4(left - mid[0], back - mid[1], right - left, front - back);
  const above = new THREE.OrthographicCamera(-200, 200, 200, -200, 1, 1000); above.position.y = 500; above.lookAt(0, 0, 0); above.updateMatrixWorld();
  const tallest = ground => new THREE.ShaderMaterial({ side: THREE.DoubleSide, depthTest: false, depthWrite: false, transparent: true, blending: THREE.CustomBlending, blendEquation: THREE.MaxEquation, blendSrc: THREE.OneFactor, blendDst: THREE.OneFactor, uniforms: { corner: { value: corner } }, vertexShader: `uniform vec4 corner; varying vec3 vTall; void main() { vec4 p = vec4(position, 1.);\n#ifdef USE_INSTANCING\np = instanceMatrix * p;\n#endif\np = modelMatrix * p; vTall = vec3(-50.);\n${ground ? 'vTall.rb = vec2(p.y);' : '#ifdef USE_INSTANCING\nvTall.g = p.y;\n#else\nvTall.r = p.y;\n#endif'}\ngl_Position = vec4((p.xz - corner.xy) / corner.zw * 2. - 1., 0., 1.); }`, fragmentShader: 'varying vec3 vTall; void main() { gl_FragColor = vec4(vTall, 1.); }' }), things = tallest(false), floor = tallest(true);
  const look = new THREE.Mesh(new THREE.PlaneGeometry(2, 2), new THREE.ShaderMaterial({ depthTest: false, depthWrite: false, uniforms: { heights: { value: heights.texture }, wide: { value: corner.z } }, vertexShader: 'varying vec2 vUv; void main() { vUv = uv; gl_Position = vec4(position.xy, 0., 1.); }', fragmentShader: `varying vec2 vUv; uniform sampler2D heights; uniform float wide; void main() {
    vec3 here = texture2D(heights, vUv).rgb; float shut = 0., leaves = 0.; for (int a = 0; a < 16; a++) { float t = (float(a) + .5) * .392699, d = .22, most = 0.; vec2 to = vec2(cos(t), sin(t)); for (int k = 0; k < 9; k++) { vec2 side = vec2(-to.y, to.x) * .35; vec3 h = texture2D(heights, vUv + to * d / wide).rgb; h.r = min(h.r, min(texture2D(heights, vUv + (to * d + side) / wide).r, texture2D(heights, vUv + (to * d - side) / wide).r)); /* thin things shade nothing */ most = max(most, (h.r - here.b) / d); leaves += step(here.b + 1.2, h.g) * (1. - float(k) / 9.); d *= 1.65; } shut += most * most / (1. + most * most); }
    gl_FragColor = vec4((1. - shut / 16.) * (1. - .55 * leaves / 80.), here.r, here.g, leaves / 80.); }` })); look.frustumCulled = false;

  // Ground: one material that looks up what lies where
  const none = new THREE.DataTexture(new Uint8Array(4), 1, 1); none.needsUpdate = true;
  const uniforms = { kindsMap: { value: kindsMap }, leanMap: { value: leanMap }, paintMap: { value: paintMap }, snowMap: { value: snowMap }, layMap: { value: layMap }, wayMap: { value: wayMap }, dotMap: { value: dotMap }, looks: { value: looks }, bumps: { value: bumps }, around: { value: around.texture }, kindOf: { value: none }, snowStep: { value: 2 * meta.seasons.deepest }, painted: { value: 0 }, corner: { value: corner }, wet: { value: 0 }, pool: { value: 0 }, falling: { value: 0 }, seconds: { value: 0 }, madeUp: { value: 1 }, cold: { value: 0 }, toLamp: { value: new THREE.Vector3(0, 1, 0) }, litter: { value: 0 } };
  const groundMaterial = new THREE.MeshStandardMaterial({ roughness: 1 });
  groundMaterial.onBeforeCompile = s => {
    Object.assign(s.uniforms, uniforms); s.defines = { ...s.defines, ...(plain() ? { PLAIN: '' } : {}) };
    s.vertexShader = s.vertexShader.replace('#include <common>', '#include <common>\nvarying vec3 vSpot;').replace('#include <begin_vertex>', '#include <begin_vertex>\nvSpot = position;');
    s.fragmentShader = s.fragmentShader.replace('#include <common>', `#include <common>
      varying vec3 vSpot; uniform float snowStep, painted, wet, pool, falling, seconds, madeUp, cold, litter; uniform vec3 toLamp; uniform sampler2D kindsMap, leanMap, paintMap, snowMap, layMap, wayMap, dotMap, around, kindOf; uniform mediump sampler2DArray looks, bumps; uniform vec4 corner;
      // A picture as light and dark around its own mean, at two sizes and angles so that its repeat does not show
      vec2 stepX, stepY; // from one dot of the picture to the next, worked out once, so that what is not seen can be left out
      vec3 grain(float t, vec2 p, float size, vec3 mean) { const mat2 m = mat2(.8, -.6, .6, .8); float q = 1. / size, s = q / 3.7; return mix(textureGrad(looks, vec3(p * q, t), stepX * q, stepY * q).rgb, textureGrad(looks, vec3(m * p * s, t), m * stepX * s, m * stepY * s).rgb, .45) / mean; }
      vec3 bumpy(float t, vec2 p, float size) { return textureGrad(bumps, vec3(p / size, t), stepX / size, stepY / size).rgb; }
      vec4 dice(vec2 p) { return texelFetch(dotMap, ivec2(floor(p)) & 255, 0); } // four numbers for a square
      float blots(vec2 p) { return texture2D(dotMap, p / 256.).r * .6 + texture2D(dotMap, p / 97. + .3).g * .4; }
      float crack(float far, float wide, float blur) { return (1. - smoothstep(wide * .5, wide * .5 + blur, far)) * min(1., wide / blur); }`)
      .replace('#include <map_fragment>', `
      vec3 alongX = dFdx(vSpot), alongY = dFdy(vSpot), face = cross(alongX, alongY); face *= (face.y < 0. ? -1. : 1.) / max(length(face), 1e-20); // the way this bit of ground faces
      vec2 ground = vSpot.xz, skin = ground; stepX = alongX.xz; stepY = alongY.xz; float blur = length(abs(stepX) + abs(stepY)) * .7 + 1e-4, steep = 1. - smoothstep(.55, .8, face.y);
      if (face.y < .7) { if (abs(face.x) > abs(face.z)) { skin = vSpot.zy; stepX = alongX.zy; stepY = alongY.zy; } else { skin = vSpot.xy; stepX = alongX.xy; stepY = alongY.xy; } } // pictures lie on a steep face from its side, so that they do not smear
      vec2 spot = (ground - corner.xy) / corner.zw; vec4 w = texture2D(kindsMap, spot), lying = texture2D(snowMap, spot), lays = texture2D(layMap, spot), near = texture2D(around, spot); float far = length(cameraPosition - vSpot), old = blots(ground * 1.3), wide = blots(ground * .21 + 7.), fromCurb = lays.r * 10.2;
      float soil = max(0., 1. - w.r - w.g - w.b), sharp2 = clamp(.10 + blur * 1.6, .10, .5); w.rgb = smoothstep(.5 - sharp2, .5 + sharp2, w.rgb * 1.012 + (far < 40. ? blots(ground * 9.) - .5 : 0.) * vec3(0., .16, .1) * madeUp * smoothstep(.1, .4, soil)); w.rgb /= max(1., w.r + w.g + w.b); float green = max(0., 1. - w.r - w.g - w.b);
      float seen = 1. - clamp(w.a / max(soil, .01), 0., 1.), curb = smoothstep(.15, .5, lays.g), gutter = (1. - smoothstep(.10, .42, fromCurb)) * w.r * (1. - curb);
      // Snow: as deep as the model says. It covers all but the thinnest spots and steep faces; through a few centimetres joints, ramps and pads still show (made up)
      float depth = lying.r * snowStep, lumps = blots(ground * 2.3 + 3.), cliff = steep * smoothstep(.12, .35, length(texture2D(leanMap, spot).rg)), /* steep ground, not the side of a layer of snow */ white = smoothstep(.0004, .0012, depth) * smoothstep(-.002, .007, depth * mix(1., 2.5, lying.g) + (lumps - .5) * .008) * (1. - cliff), thin = exp(-depth / .022), bare = white * (1. - thin * .9);
      vec3 toEye = normalize(cameraPosition - vSpot), stone = vec3(.145, .125, .098), tar = vec3(.24, .224, .213), leafy = vec3(.319, .236, .106); 
      // Road: worn and patched asphalt, darker and dirtier along the curb
      vec3 rough2 = bare > .95 || w.r < .01 ? vec3(1.) : grain(0., skin, 4.04, tar), road = vec3(.105, .107, .11) * rough2 * mix(.86, 1.14, wide); road *= mix(vec3(1.), vec3(.66, .63, .58) * mix(.8, 1.15, old), gutter);
      // Sidewalk: the same fine stone in every slab, lighter curbs
      vec3 fine = bare > .95 || w.g + w.b + green < .01 ? vec3(1.) : mix(vec3(1.), textureGrad(looks, vec3(skin / 2.38, 0.), stepX / 2.38, stepY / 2.38).rgb / tar, .5) * mix(vec3(1.), textureGrad(looks, vec3(skin / 2.5, 1.), stepX / 2.5, stepY / 2.5).rgb / stone, .3), walk = vec3(.395, .38, .35) * fine, ramp = vec3(.415, .388, .335) * fine, edge = vec3(.50, .485, .45) * fine; float cut = 0.;
      float turned = texture2D(wayMap, spot).r * 255. / 250. * 3.14159265; vec2 along = vec2(cos(turned), sin(turned)), slab = vec2(dot(ground, along), dot(ground, vec2(-along.y, along.x))) / 1.52;
      #ifndef PLAIN
      if (madeUp > 0. && bare < .95 && w.r + w.g > .01) {
        vec2 off = abs(fract(slab) - .5); cut = max(crack((.5 - off.x) * 1.52, .014, blur), crack((.5 - off.y) * 1.52, .010, blur) * .7) * w.g * (1. - curb); vec4 d = dice(floor(slab));
        walk *= mix(1., mix(.90, 1.07, d.r) * (d.g > .93 ? .86 : 1.), madeUp) * (1. - .55 * cut) * mix(.93, 1.04, old); edge *= 1. - .5 * crack((.5 - abs(fract(slab.x * .5) - .5)) * 3.04, .012, blur);
        // Cracks where the road is worn, patches cut with a saw, oil where cars stand
        vec3 torn = w.r < .01 ? vec3(1.) : textureGrad(looks, vec3(ground / 3., 3.), stepX / 3., stepY / 3.).rgb / vec3(.113, .11, .099); float worn = smoothstep(.50, .62, wide) * smoothstep(.3, .9, fromCurb); road *= mix(vec3(1.), min(torn, vec3(1.15)), .75 * worn);
        vec2 q = slab * 1.52 / vec2(11., 4.7), one = fract(q); vec4 e = dice(floor(q) + 40.); vec2 lo = e.ba * .4, hi = lo + vec2(.10 + .5 * e.r * e.r, .12 + .3 * e.b), rim = min(one - lo, hi - one) * vec2(11., 4.7); float inner = min(rim.x, rim.y) + (blots(ground * 3.1) - .5) * .30 + (blots(ground * 14.) - .5) * .08, feather = .03 + .14 * e.a + blur, patchy = smoothstep(-feather, feather, inner) * step(.74, e.g);
        road = mix(road, road * mix(vec3(.60, .61, .64), vec3(1.16, 1.14, 1.10), step(.72, e.a)) * mix(.88, 1.1, old), patchy * (.45 + .45 * e.b)); road *= 1. - .30 * (1. - smoothstep(0., .035 + blur, abs(inner))) * patchy * step(e.r, .6);
        vec2 o = ground / 2.7; vec4 f = dice(floor(o) + 90.); float drop = length(fract(o) - .3 - .4 * f.rg) * 2.7 + .06 * (old - .5) * 2.; road *= 1. - .55 * step(.78, f.b) * smoothstep(.08 + .24 * f.a, .02, drop) * smoothstep(.5, .9, fromCurb) * step(fromCurb, 2.4);
        // Fallen leaves: in the gutter and under trees
        if (litter > 0. && far < 40.) { vec2 l = ground / .07 + 13.; vec4 leaf = dice(l); vec2 at = (fract(l) - .5) * mat2(cos(leaf.a * 6.3), -sin(leaf.a * 6.3), sin(leaf.a * 6.3), cos(leaf.a * 6.3)); float side = abs(at.y + .05 * sin(at.x * 7.)), slim = (.10 + .09 * leaf.b) * max(0., 1. - at.x * at.x / .16) * (1. + .10 * cos(at.x * 42.)), fallen = step(1. - litter * (.16 * gutter + .05 * smoothstep(.1, .5, near.a) * (w.r + w.g)) * smoothstep(.35, .7, old), leaf.r) * step(side, slim) * (1. - smoothstep(15., 40., far)) * (1. - steep);
          vec3 brown = mix(vec3(.15, .085, .03), vec3(.26, .17, .045), leaf.g) * mix(.7, 1.1, leaf.b) * mix(.6, 1., smoothstep(.0, .012, side)); road = mix(road, brown, fallen); walk = mix(walk, brown, fallen); }
      }
      #endif
      // Green: a lawn with depth up close. Ground without laser points stays plain: no blades of grass where nothing was seen
      vec2 turf = skin;
      #ifndef PLAIN
      if (far < 30. && green > .01 && bare < .95 && steep < .5) { vec2 lean = toEye.xz / max(toEye.y, .35) * .035 * (1. - smoothstep(6., 30., far)); turf -= lean * (1. - bumpy(1., skin, 2.).b); turf -= lean * .4 * (1. - bumpy(1., turf, 2.).b); }
      #endif
      vec3 lawn = mix(vec3(.105, .135, .045), vec3(.15, .15, .06), smoothstep(.35, .75, wide) * .6) * mix(1., .8, cold), blades = lawn * (green < .01 || bare > .95 ? vec3(1.) : mix(vec3(1.), grain(2., turf, 2., leafy) * vec3(.9, 1.06, .95), .85)), plot = mix(mix(lawn * 1.02, blades, .3), blades, seen); plot = mix(plot, vec3(.125, .105, .068) * mix(.5, 1.5, blots(skin * 17.)) * mix(.7, 1.3, blots(skin * 4.)), steep * smoothstep(.30, .70, blots(skin * 2.1) + .25 * (old - .5)) * .75); /* earth shows where it is steep */
      vec4 k2 = texture2D(kindOf, spot) * 1.012; { float s = clamp(.07 + blur * .8, .07, .5); k2 = smoothstep(.5 - s, .5 + s, k2 + (far < 40. ? blots(ground * 9.) - .5 : 0.) * .12 * madeUp); } float drive = k2.r, hard = k2.g, bed = k2.b, wood = k2.a; // the city's own picture of what covers the yards, if there is one
      plot = mix(plot, vec3(.33, .32, .30) * fine * mix(.85, 1.1, wide), drive); plot = mix(plot, vec3(.36, .34, .31) * fine, hard); plot = mix(plot, plot * vec3(.95, .82, .8), bed); plot = mix(plot, plot * vec3(.72, .66, .6), wood); float paved = w.r + w.g + w.b + green * (drive + hard);
      vec3 base = mix(road * w.r + walk * w.g + ramp * w.b + green * plot, edge, max(curb * (1. - w.b), cliff * (1. - smoothstep(.12, .3, fromCurb)))); paved = mix(paved, 1., curb); base *= 1. - steep * mix(.22, .50, blots(skin * vec2(3., .6))) * paved; base *= 1. - .42 * cold * cliff; /* damp; rain marks on walls and curb faces */ base = mix(base, vec3(.43, .25, .02) * mix(.8, 1., old), lays.a * depth / (depth + .001));
      // Water: everything turns darker, and pavement smoother
      float under = mix(1., .72, near.a), rainy = wet * under, salted = lying.b * paved, damp = max(lying.b, rainy), level2 = 1. - smoothstep(.03, .09, length(texture2D(leanMap, spot).rg)), hollow = max(smoothstep(.0015, .005, lays.b * .051), level2 * smoothstep(.50, .60, blots(ground * .55 + 11.) * .7 + blots(ground * 2.1) * .2 + .12 * (1. - smoothstep(.2, 1.4, fromCurb)) * w.r)), stands = pool * hollow * paved * (1. - white) * (1. - steep), film = max(stands, max(rainy, salted * .6) * gutter * .8 * smoothstep(.25, .6, old + .2 * gutter)); // puddles: in the hollows of the model, and, made up, here and there where it is nearly level
      rainy = max(rainy, salted * (.35 + .35 * smoothstep(.3, .6, wide * .6 + old * .5)));
      base *= mix(1., mix(.74, .47, paved), damp) * (1. - .25 * stands);
      if (white > 0.) {
        vec3 fresh = vec3(.74, .77, .81) * mix(.95, 1.04, wide) * mix(.94, 1.04, lumps); fresh = mix(fresh, base * 1.15, thin * clamp(mix(.48, .30, paved) + 1.1 * (lumps - .5), .1, .8)); // the ground greys thin snow
        float brim = max(4. * w.b * (1. - w.b), 4. * green * (1. - green) * step(.02, w.g)); fresh *= 1. - min(1., thin * 1.5) * (.9 * cut + .30 * brim + .30 * curb);
        vec2 stud = fract(slab * 1.52 / .06) - .5; float pad = lays.a * min(1., exp(-depth / .03) * 1.15); fresh = mix(fresh, vec3(.52, .29, .01), min(1., pad * 1.9) * mix(.6, 1., 1. - smoothstep(.16, .30, length(stud))) * (.9 + .6 * (lumps - .5)));
        // Where cars drive: grey, pressed flat, darkest under the wheels. Tracks run along the curb; where exactly is made up
        vec2 d1 = vec2(.5 / corner.z, 0.), d2 = vec2(0., .5 / corner.w); float lane = smoothstep(.55, .9, 10.2 * length(vec2(texture2D(layMap, spot + d1).r - texture2D(layMap, spot - d1).r, texture2D(layMap, spot + d2).r - texture2D(layMap, spot - d2).r))), /* not where two curbs are as near as each other */
          drift = fromCurb + (blots(ground * .33) - .5) * .6, wheel = (1. - smoothstep(.12, .30, abs(drift - 3.2) + (blots(ground * 5.) - .5) * .16)) * lane * smoothstep(.22, .55, wide * .5 + lumps * .5), tread = far < 12. ? mix(1., .82 + .3 * step(.5, fract(slab.x * 1.52 / .045 + .8 * abs(fract(slab.y * 1.52 / .2) - .5))), 1. - smoothstep(5., 12., far)) : 1.;
        vec3 packed = mix(vec3(.50, .51, .535) * mix(.86, 1.10, lumps) * mix(.9, 1.06, wide), road * .8 + .05, min(1., thin * .35)), rut = mix(road * .6, vec3(.34, .35, .37), .30 + .45 * (1. - exp(-depth / .012))) * tread; packed = mix(packed, rut, wheel * madeUp * (.65 + .35 * old));
        base = mix(base, mix(fresh, packed, lying.g), white);
      }
      diffuseColor.rgb = base; vec4 over = texture2D(paintMap, spot); diffuseColor.rgb = mix(diffuseColor.rgb, over.rgb / max(over.a, .01), over.a * painted);`)
      .replace('#include <normal_fragment_begin>', `
      vec2 tilt = texture2D(leanMap, spot).rg, one2 = vec2(1. / ${m}., 0.);
      tilt += vec2(texture2D(snowMap, spot + one2.xy).r - texture2D(snowMap, spot - one2.xy).r, texture2D(snowMap, spot + one2.yx).r - texture2D(snowMap, spot - one2.yx).r) * snowStep / ${(4 * cell).toFixed(3)};
      float turfy = green * seen * (1. - drive) * (1. - hard); vec2 bump = ((turfy < .99 && bare < .95 ? bumpy(0., skin, 4.04).xy - .5 : vec2(0.)) * (w.r + (1. - w.r - turfy) * .5) + (turfy > .01 && bare < .95 ? bumpy(1., turf, 2.).xy - .5 : vec2(0.)) * turfy * 1.3) * 1.1 * (1. - white * (1. - .5 * thin)) * (1. - .78 * rainy * paved) * (1. - film);
      #ifndef PLAIN
      if (white > 0. && far < 60.) bump += ((texture2D(dotMap, ground * 1.9).rg - .5) * .07 * (1. - smoothstep(4., 20., far)) + (texture2D(dotMap, ground * .09).rg - .5) * .14 + (texture2D(dotMap, ground * .021).ba - .5) * .12) * white * (1. - .5 * lying.g) * (1. - smoothstep(20., 60., far)); // grain, lumps and drifts of snow
      if (falling > 0. && far < 25.) for (int c = 0; c < 2; c++) { vec2 q = ground / .17 + float(c) * 9.4; vec4 d = dice(q); float t = fract(seconds * 1.7 + d.b), r = length(fract(q) - .5 - (d.rg - .5) * .4) * .17; bump += normalize(fract(q) - .5 - (d.rg - .5) * .4 + 1e-4) * cos((r - t * .07) * 420.) * (1. - smoothstep(.0, .02, abs(r - t * .07))) * (1. - t) * step(d.a, falling) * .22 * max(film, rainy * .25 * paved) * (1. - smoothstep(8., 25., far)); }
      #endif
      tilt *= 1. - stands; bump *= 1. - .7 * steep; tilt += tilt / max(length(tilt), .05) * steep * 2.5; // standing water is level; a steep face is lit as one
      vec3 flat3 = normalize(vec3(-tilt.x + bump.x, 1., -tilt.y - bump.y)), normal = normalize((viewMatrix * vec4(flat3, 0.)).xyz), nonPerturbedNormal = normal; float faceDirection = 1.;`)
      .replace('#include <roughnessmap_fragment>', `#include <roughnessmap_fragment>
      roughnessFactor = mix(mix(.96, .82, w.r * old), .5, lying.b); roughnessFactor = mix(roughnessFactor, mix(.8, mix(.26, .46, old), paved), rainy * (1. - white)); roughnessFactor = mix(roughnessFactor, .04 + .08 * falling, film); roughnessFactor = mix(roughnessFactor, .78, white);`)
      .replace('#include <lights_fragment_maps>', `#include <lights_fragment_maps>
      #if !defined(PLAIN) && defined(USE_ENVMAP) && defined(RE_IndirectSpecular)
      if (wet * under > .02 && far < 120.) { // wet ground mirrors the sky, less where a house or a tree stands in the way
        vec3 to = reflect(-toEye, normalize(mix(vec3(0., 1., 0.), flat3, .6))); to.y = max(to.y, .02); float d = .35 + .25 * dice(gl_FragCoord.xy).r, block = 0.; for (int k = 0; k < 14; k++) { vec3 at = vSpot + to * d; vec2 uv = (at.xz - corner.xy) / corner.zw; if (uv.x < 0. || uv.y < 0. || uv.x > 1. || uv.y > 1.) break; vec4 h = texture2D(around, uv); if (at.y < h.g - .15) { block = 1.; break; } if (at.y < h.b && at.y > vSpot.y + 2.2) block = max(block, .75); d *= 1.42; }
        radiance = mix(radiance, irradiance * vec3(.14, .135, .125), block * .9);
      }
      #endif`)
      .replace('#include <aomap_fragment>', `
      float open = mix(near.r, 1., mix(.12, .84, cold)); /* snow all around throws light into the shade */ reflectedLight.indirectDiffuse *= open; reflectedLight.indirectSpecular *= mix(open, 1., rainy * .6);
      #if !defined(PLAIN) && NUM_DIR_LIGHTS > 0
      if (white > .5 && far < 14.) { vec2 g = ground / .012; vec4 d = dice(g); vec3 face = normalize(vec3(d.r - .5, .9, d.g - .5)), mid2 = normalize(toEye + toLamp); float glint = smoothstep(.9975, .9995, dot(face, mid2)) * step(.35, length(reflectedLight.directDiffuse)) * (1. - smoothstep(.2, .46, length(fract(g) - .5))); reflectedLight.directSpecular += directionalLights[0].color * glint * .35 * (1. - smoothstep(3., 14., far)) * (1. - lying.g); } // a few flakes catch the sun
      #endif`);
  };
  const plain = () => world.plain(); groundMaterial.customProgramCacheKey = () => `ground ${plain()}`;
  const { vertices, triangles } = meta.ground, spots = new Float32Array(vertices * 3), cellOf = new Uint32Array(vertices), index = new Uint32Array(triangles * 3);
  for (let k = 0, i = 0, j = 0; k < vertices; k++) {
    i = (i + groundFile[k] + 256 * groundFile[vertices + k]) & 65535; j = (j + groundFile[2 * vertices + k] + 256 * groundFile[3 * vertices + k]) & 65535;
    cellOf[k] = Math.min(i, n - 1) * n + Math.min(j, n - 1); spots[k * 3] = x0 + j * cell - mid[0]; spots[k * 3 + 1] = H[cellOf[k]] * step; spots[k * 3 + 2] = z0 + i * cell - mid[1];
  }
  for (let k = 0, fresh = 0, o = 4 * vertices, c = triangles * 3; k < c; k++) { const below = groundFile[o + k] + 256 * groundFile[o + c + k] + 65536 * groundFile[o + 2 * c + k]; index[k] = fresh - below; if (!below) fresh++; }
  const shape = new THREE.BufferGeometry(); shape.setAttribute('position', new THREE.BufferAttribute(spots, 3)); shape.setAttribute('normal', new THREE.BufferAttribute(new Int8Array(vertices * 3).map((_, k) => k % 3 === 1 ? 127 : 0), 3, true)); shape.setIndex(new THREE.BufferAttribute(index, 1));
  groundMaterial.side = THREE.DoubleSide; const groundMesh = new THREE.Mesh(shape, groundMaterial); groundMesh.receiveShadow = groundMesh.castShadow = true; groundMesh.renderOrder = 1; /* after what stands on it, which hides much of it */ scene.add(groundMesh);
  let sides, far; const rim = []; { // rim: number and cell of every upper corner of the sides
     // The cut sides of the block, and plain country beyond it where we have no data
    const p = [], side = (a, b, f) => { for (let k = 0; k < n - 8; k += 8) { const u = f(k), v = f(k + 8), y1 = H[u[0] * n + u[1]] * step, y2 = H[v[0] * n + v[1]] * step, q = ([i, j], y) => [x0 + j * cell - mid[0], y, z0 + i * cell - mid[1]], at = p.length / 3; for (const [c, [i, j]] of [[0, u], [2, v], [3, v]]) rim.push([at + c, i * n + j]); p.push(...q(u, y1), ...q(u, -3), ...q(v, y2), ...q(v, y2), ...q(u, -3), ...q(v, -3)); } };
    side(0, 0, k => [0, k]); side(0, 0, k => [n - 1, k]); side(0, 0, k => [k, 0]); side(0, 0, k => [k, n - 1]);
    const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(p, 3)); g.computeVertexNormals();
    scene.add(sides = new THREE.Mesh(g, new THREE.MeshStandardMaterial({ color: '#6b6257', roughness: 1, side: THREE.DoubleSide })));
    far = new THREE.Mesh(new THREE.CircleGeometry(5500, 48).rotateX(-Math.PI / 2).translate(0, -3, 0), new THREE.MeshStandardMaterial({ color: '#a3aa9c', roughness: 1 })); scene.add(far);
    far.material.onBeforeCompile = s => { s.fragmentShader = s.fragmentShader.replace('#include <fog_fragment>', '#ifdef USE_FOG\ngl_FragColor.rgb = mix(gl_FragColor.rgb, fogColor, smoothstep(20., 300., vFogDepth));\n#endif'); }; // it melts into the haze: nothing is known there
  }
  // Blades of grass around the camera, where the ground is green and the laser saw it. Each tuft has its own fixed place.
  const reach = 9, gap = .085, across = Math.round(2 * reach / gap), tufts = new THREE.InstancedBufferGeometry(); {
    const p = [], q = random(8); for (let b = 0; b < 5; b++) { const a = q() * 6.283, x = (q() - .5) * .07, z = (q() - .5) * .07, l = .5 + .5 * q(), c = Math.cos(a) * .0035, d = Math.sin(a) * .0035, e = (q() - .5) * .8, f = (q() - .5) * .8; p.push(x - c, 0, z - d, x + c, 0, z + d, x + e * .05, l, z + f * .05); }
    tufts.setAttribute('position', new THREE.Float32BufferAttribute(p, 3)); tufts.setAttribute('normal', new THREE.Float32BufferAttribute(p.map((_, k) => k % 3 === 1 ? 1 : 0), 3)); const at = new Float32Array(across * across * 2); for (let k = 0; k < across * across; k++) { at[k * 2] = k % across - across / 2; at[k * 2 + 1] = (k / across | 0) - across / 2; } tufts.setAttribute('at', new THREE.InstancedBufferAttribute(at, 2)); tufts.instanceCount = across * across;
  }
  const blade = new THREE.MeshStandardMaterial({ roughness: .75, side: THREE.DoubleSide }); blade.onBeforeCompile = s => {
    Object.assign(s.uniforms, uniforms, { tallMap: { value: tallMap } });
    s.vertexShader = s.vertexShader.replace('#include <common>', `#include <common>\nattribute vec2 at; uniform sampler2D kindsMap, dotMap, tallMap, kindOf, around, snowMap; uniform vec4 corner; uniform float cold; varying vec4 vBlade;`).replace('#include <begin_vertex>', `
      vec2 home = floor(cameraPosition.xz / ${gap}) + at; vec4 d = texture2D(dotMap, (home + .5) / 256.), e = texture2D(dotMap, (home.yx * .37 + .5) / 256.); vec2 foot = (home + d.rg) * ${gap}, spot = (foot - corner.xy) / corner.zw; vec4 w = texture2D(kindsMap, spot) * 1.012, kind = texture2D(kindOf, spot); vec2 h = texture2D(tallMap, spot).rg * 255.;
      float there = step(w.r + w.g + w.b, .3) * step(w.a, .3) * step(kind.r + kind.g, .3) * step(texture2D(snowMap, spot).r, .001) * step(0., min(spot.x, spot.y)) * step(max(spot.x, spot.y), 1.) * step(d.b, mix(1., .35, cold)) * (1. - smoothstep(${(reach * .55).toFixed(2)}, ${reach.toFixed(2)}, distance(foot, cameraPosition.xz))), ground = floor(h.x + h.y * 256. + .5) * ${step}; there *= step(texture2D(around, spot).g, ground + .6); // none inside a house
      float turn = d.a * 6.283; vec3 transformed = vec3(mat2(cos(turn), -sin(turn), sin(turn), cos(turn)) * position.xz, 0.).xzy; transformed *= step(.01, there); transformed.y = position.y * (.035 + .05 * e.r) * there; transformed += vec3(foot.x, ground - .004, foot.y); vBlade = vec4(position.y, d.b, e.g, texture2D(around, spot).r);`).replace('#include <defaultnormal_vertex>', 'vec3 transformedNormal = normalMatrix * vec3(0., 1., 0.);');
    s.fragmentShader = s.fragmentShader.replace('#include <common>', '#include <common>\nvarying vec4 vBlade; uniform float cold, wet;').replace('#include <map_fragment>', 'diffuseColor.rgb = mix(vec3(.075, .115, .03), vec3(.16, .20, .07), vBlade.y) * mix(.45, 1.35, vBlade.x) * mix(vec3(1.), vec3(1.25, .95, .7), step(.86, vBlade.z)) * mix(1., .8, max(cold, wet));').replace('#include <normal_fragment_begin>', 'vec3 normal = normalize(vNormal), nonPerturbedNormal = normal; float faceDirection = 1.;').replace('#include <aomap_fragment>', 'reflectedLight.indirectDiffuse *= vBlade.w;');
  };
  const grass = new THREE.Mesh(tufts, blade); grass.frustumCulled = false; grass.receiveShadow = true; grass.userData.air = true; scene.add(grass);
  // Before each picture: the weather, and who stands around if that changed
  let stood = '', rough = plain(), looking = false;
  function survey() {
    const hidden = [], was = renderer.getRenderTarget(), again = renderer.shadowMap.needsUpdate, clear = renderer.autoClear, colour = renderer.getClearColor(new THREE.Color()), alpha = renderer.getClearAlpha(), old = scene.background, own = groundMesh.material; looking = true;
    for (const c of scene.children) if (c.visible && (c.userData.air || c === groundMesh || c === far || c.isLine || c.isPoints || c.renderOrder > 0)) { hidden.push(c); c.visible = false; }
    renderer.shadowMap.needsUpdate = false; scene.background = null; renderer.setRenderTarget(heights); renderer.setClearColor(0, 0); renderer.clear(); renderer.autoClear = false; scene.overrideMaterial = things; renderer.render(scene, above); scene.overrideMaterial = null; for (const c of hidden) c.visible = true;
    groundMesh.material = floor; renderer.render(groundMesh, above); groundMesh.material = own; renderer.setRenderTarget(around); renderer.render(look, above);
    renderer.autoClear = clear; renderer.setClearColor(colour, alpha); scene.background = old; renderer.setRenderTarget(was); renderer.shadowMap.needsUpdate = again; looking = false;
  }
  scene.onBeforeRender = (_, __, camera) => {
    if (looking) return; const now = scene.children.filter(c => c.visible && !c.userData.air).map(c => `${c.id} ${c.count ?? ''} ${c.geometry?.id ?? c.children.length}`).join(); if (now !== stood) { stood = now; survey(); renderer.shadowMap.needsUpdate = true; }
    const w = world.weather ?? {}, made = state.buildings === 'illustrative' && state.detail === 'high'; uniforms.wet.value = world.wet; uniforms.pool.value = w.pool ?? 0; uniforms.falling.value = w.rain ?? 0; uniforms.seconds.value = world.clock.seconds / Math.max(1, state.clockSpeed) % 1000; uniforms.madeUp.value = made ? 1 : 0; uniforms.cold.value = snowy() ? 1 : 0; uniforms.litter.value = leaves(state.date); if (world.lamp) uniforms.toLamp.value.copy(world.lamp);
    const e = camera.position, over = e.y - world.over(e.x + mid[0], e.z + mid[1]); grass.visible = made && !plain() && over < 6;
    if (plain() !== rough) { rough = plain(); groundMaterial.needsUpdate = true; redraw(); }
  };
  // The city's picture of what covers each spot: 0 unknown, 1 street, 2 sidewalk, 3 driveway or parking lot, 4 other paved, 5 landscape, 6 trees or scrub, 7 building. Only colours follow it.
  function surfaces(array) {
    const wide = Math.round(Math.sqrt(array.length)), d = new Uint8Array(wide * wide * 4); for (let k = 0; k < array.length; k++) { const v = array[k]; if (v >= 3 && v <= 6) d[k * 4 + v - 3] = 255; }
    for (let k = 0; k < d.length; k++) if (d[k]) d[k] = 252; const t = new THREE.DataTexture(smoothed(d, wide, ROUND.cover), wide, wide); t.magFilter = THREE.LinearFilter; t.minFilter = THREE.LinearMipmapLinearFilter; t.generateMipmaps = true; t.anisotropy = 4; t.needsUpdate = true; if (uniforms.kindOf.value !== none) uniforms.kindOf.value.dispose(); uniforms.kindOf.value = t; pads(); redraw();
  }
  // The yellow pads for the blind, where the street objects put them: the ground knows them too, so that they show through thin snow
  function pads() {
    world.detail('objects').then(({ arrays: { osm_tactile: list } }) => {
      for (let o = 3; o < lay.length; o += 4) lay[o] = 0;
      for (let k = 0; k < (list?.length ?? 0); k += 5) { const [x, z, ox, oz, wide] = list.subarray(k, k + 5); for (let i = Math.floor((z - z0 - 1.5) / cs); i < (z - z0 + 1.5) / cs; i++) for (let j = Math.floor((x - x0 - 1.5) / cs); j < (x - x0 + 1.5) / cs; j++) { if (i < 0 || j < 0 || i >= m || j >= m) continue; const a = x0 + (j + .25) * cs - x, b = z0 + (i + .25) * cs - z, out = a * ox + b * oz, side = Math.abs(a * -oz + b * ox), soft2 = v => Math.max(0, Math.min(1, v / cs + .5)); lay[(i * m + j) * 4 + 3] = Math.max(lay[(i * m + j) * 4 + 3], 255 * soft2(out - .15) * soft2(.75 - out) * soft2(wide / 2 - side)); } }
      layMap.needsUpdate = true; redraw();
    }).catch(e => console.error(e));
  }
  // Snow as the settings say
  function dress() {
    const y = shape.attributes.position, edge = sides.geometry.attributes.position, { open, zone, packed } = world;
    for (let k = 0; k < vertices; k++) spots[k * 3 + 1] = H[cellOf[k]] * step + snowAt(cellOf[k]); y.needsUpdate = true; for (const [c, k] of rim) edge.setY(c, H[k] * step + snowAt(k)); edge.needsUpdate = true;
    each((o, k) => { let d = 0, p = 0, w = 0; if (snowy()) for (const c of four(k)) if (open[zone[c]] || !world.deep()) w++; else { d += snowAt(c); if (packed[zone[c]]) p++; } snow[o * 4] = Math.round(d / 4 / (2 * meta.seasons.deepest) * 255); snow[o * 4 + 1] = p * 63.75; snow[o * 4 + 2] = w * 63.75; }); snowMap.needsUpdate = true;
    far.material.color.set(snowy() ? '#c9ced3' : '#85897f');
  }
  return { shape, index, material: groundMaterial, sides, far, uniforms, paint, paintMap, four, each, dress, surfaces };
}
