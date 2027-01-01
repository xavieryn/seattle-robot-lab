// The ground: its shape, and one material that looks up what lies where. Cracks, patches, oil, joints, fallen leaves and blades of grass are made up.
import { pools } from './weather.js';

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
  const kindsMap = soft(kinds, THREE.RGBAFormat, THREE.UnsignedByteType), leanMap = soft(lean, THREE.RGFormat, THREE.HalfFloatType);
  const paint = new Uint8Array(m * m * 4), paintMap = soft(paint, THREE.RGBAFormat, THREE.UnsignedByteType);
  const snow = new Uint8Array(m * m * 4), snowMap = soft(snow, THREE.RGBAFormat, THREE.UnsignedByteType); // depth, 255 for the deepest there can be; packed by cars; salted and wet
  // How far from the curb a spot of road is, where the curb is, and how deep water could stand; then which way the nearest curb runs
  const lay = new Uint8Array(m * m * 4), way = new Uint8Array(m * m), away = new Float32Array(m * m).fill(99), low = new Uint16Array(m * m), cs = 2 * cell;
  each((o, k) => { low[o] = H[k + n + 1]; let c = 0; for (const q of four(k)) if (S[q] === CURB) c++; if (c) { away[o] = 0; lay[o * 4 + 1] = c * 63.75; } });
  for (const [from, to, d] of [[0, m * m, 1], [m * m - 1, -1, -1]]) for (let o = from; o !== to; o += d) { const i = o / m | 0, j = o % m, near = (a, b, far) => { if (a >= 0 && a < m && b >= 0 && b < m) away[o] = Math.min(away[o], away[a * m + b] + far); }; near(i - d, j, 1); near(i, j - d, 1); near(i - d, j - d, 1.414); near(i - d, j + d, 1.414); }
  const deep = pools(low, m); for (let o = 0; o < m * m; o++) { lay[o * 4] = Math.min(255, away[o] * cs * 50); lay[o * 4 + 2] = Math.min(255, deep[o] * step * 5000); } // steps of 2 cm and 0.2 mm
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
  const uniforms = { kindsMap: { value: kindsMap }, leanMap: { value: leanMap }, paintMap: { value: paintMap }, snowMap: { value: snowMap }, layMap: { value: layMap }, wayMap: { value: wayMap }, dotMap: { value: dotMap }, looks: { value: looks }, bumps: { value: bumps }, around: { value: around.texture }, kindOf: { value: none }, snowStep: { value: 2 * meta.seasons.deepest }, painted: { value: 0 }, corner: { value: corner }, wet: { value: 0 }, pool: { value: 0 }, falling: { value: 0 }, seconds: { value: 0 }, madeUp: { value: 1 }, cold: { value: 0 }, toLamp: { value: new THREE.Vector3(0, 1, 0) } };
  const groundMaterial = new THREE.MeshStandardMaterial({ roughness: 1 });
  groundMaterial.onBeforeCompile = s => {
    Object.assign(s.uniforms, uniforms); s.defines = { ...s.defines, ...(plain() ? { PLAIN: '' } : {}) };
    s.vertexShader = s.vertexShader.replace('#include <common>', '#include <common>\nvarying vec3 vSpot;').replace('#include <begin_vertex>', '#include <begin_vertex>\nvSpot = position;');
    s.fragmentShader = s.fragmentShader.replace('#include <common>', `#include <common>
      varying vec3 vSpot; uniform float snowStep, painted, wet, pool, falling, seconds, madeUp, cold; uniform vec3 toLamp; uniform sampler2D kindsMap, leanMap, paintMap, snowMap, layMap, wayMap, dotMap, around, kindOf; uniform mediump sampler2DArray looks, bumps; uniform vec4 corner;
      // A picture as light and dark around its own mean, at two sizes and angles so that its repeat does not show
      vec2 stepX, stepY; // from one dot of the picture to the next, worked out once, so that what is not seen can be left out
      vec3 grain(float t, vec2 p, float size, vec3 mean) { const mat2 m = mat2(.8, -.6, .6, .8); float q = 1. / size, s = q / 3.7; return mix(textureGrad(looks, vec3(p * q, t), stepX * q, stepY * q).rgb, textureGrad(looks, vec3(m * p * s, t), m * stepX * s, m * stepY * s).rgb, .45) / mean; }
      vec3 bumpy(float t, vec2 p, float size) { return textureGrad(bumps, vec3(p / size, t), stepX / size, stepY / size).rgb; }
      vec4 dice(vec2 p) { return texelFetch(dotMap, ivec2(floor(p)) & 255, 0); } // four numbers for a square
      float blots(vec2 p) { return texture2D(dotMap, p / 256.).r * .6 + texture2D(dotMap, p / 97. + .3).g * .4; }
      float crack(float far, float wide, float blur) { return (1. - smoothstep(wide * .5, wide * .5 + blur, far)) * min(1., wide / blur); }`)
      .replace('#include <map_fragment>', `
      vec2 ground = vSpot.xz; stepX = dFdx(ground); stepY = dFdy(ground); vec2 spot = (ground - corner.xy) / corner.zw; vec4 w = texture2D(kindsMap, spot), lying = texture2D(snowMap, spot), lays = texture2D(layMap, spot), near = texture2D(around, spot); float blur = length(abs(stepX) + abs(stepY)) * .7 + 1e-4, far = length(cameraPosition - vSpot), old = blots(ground * 1.3), wide = blots(ground * .21 + 7.), sharp2 = max(clamp(.12 + blur * 2., .12, .5), .5 * smoothstep(0., .2, lays.g)); w.rgb = smoothstep(.5 - sharp2, .5 + sharp2, w.rgb * 1.012 + (far < 40. ? blots(ground * 9.) - .5 : 0.) * vec3(0., .16, .1) * madeUp); w.rgb /= max(1., w.r + w.g + w.b); float green = max(0., 1. - w.r - w.g - w.b);
      float seen = 1. - clamp(w.a / max(green, .01), 0., 1.), white = smoothstep(.0005, .003, lying.r * snowStep), curb = lays.g, gutter = (1. - smoothstep(.10, .42, lays.r * 5.1)) * w.r * (1. - curb);
      vec3 toEye = normalize(cameraPosition - vSpot), stone = vec3(.145, .125, .098), tar = vec3(.24, .224, .213), leafy = vec3(.319, .236, .106); 
      // Road: worn and patched asphalt, darker and dirtier along the curb
      vec3 rough2 = white > .99 && lying.g < .01 ? vec3(1.) : grain(0., ground, 4.04, tar), road = vec3(.105, .107, .11) * rough2 * mix(.86, 1.14, wide); road *= mix(vec3(1.), vec3(.66, .63, .58) * mix(.8, 1.15, old), gutter);
      // Sidewalk: the same fine stone in every slab, lighter curbs
      vec3 fine = white > .99 || w.g + w.b + green < .01 ? vec3(1.) : mix(vec3(1.), textureGrad(looks, vec3(ground / 2.38, 0.), stepX / 2.38, stepY / 2.38).rgb / tar, .5) * mix(vec3(1.), textureGrad(looks, vec3(ground / 2.5, 1.), stepX / 2.5, stepY / 2.5).rgb / stone, .3), walk = vec3(.395, .38, .35) * fine, ramp = vec3(.44, .40, .32) * fine, edge = vec3(.50, .485, .45) * fine; float cut = 0.;
      float turned = texture2D(wayMap, spot).r * 255. / 250. * 3.14159265; vec2 along = vec2(cos(turned), sin(turned)), slab = vec2(dot(ground, along), dot(ground, vec2(-along.y, along.x))) / 1.52;
      #ifndef PLAIN
      if (madeUp > 0. && white < .99 && w.r + w.g > .01) {
        vec2 off = abs(fract(slab) - .5); cut = max(crack((.5 - off.x) * 1.52, .014, blur), crack((.5 - off.y) * 1.52, .010, blur) * .7) * w.g * (1. - curb); vec4 d = dice(floor(slab));
        walk *= mix(1., mix(.90, 1.07, d.r) * (d.g > .93 ? .86 : 1.), madeUp) * (1. - .55 * cut) * mix(.93, 1.04, old); edge *= 1. - .5 * crack((.5 - abs(fract(slab.x * .5) - .5)) * 3.04, .012, blur);
        // Cracks where the road is worn, patches cut with a saw, oil where cars stand
        vec3 torn = w.r < .01 ? vec3(1.) : textureGrad(looks, vec3(ground / 3., 3.), stepX / 3., stepY / 3.).rgb / vec3(.113, .11, .099); float worn = smoothstep(.50, .62, wide) * smoothstep(.3, .9, lays.r * 5.1); road *= mix(vec3(1.), min(torn, vec3(1.15)), .75 * worn);
        vec2 q = slab * 1.52 / vec2(11., 4.7), one = fract(q); vec4 e = dice(floor(q) + 40.); vec2 lo = e.ba * .4, hi = lo + .16 + .3 * e.rb, in2 = smoothstep(lo - blur / 9., lo + blur / 9., one) * (1. - smoothstep(hi - blur / 5., hi + blur / 5., one)); float patchy = in2.x * in2.y * step(.72, e.g); vec2 rim = min(abs(one - lo), abs(one - hi)) * vec2(11., 4.7);
        road = mix(road, vec3(.062, .063, .066) * mix(vec3(1.), torn, .2) * mix(.9, 1.1, old), patchy * .8); road *= 1. - .5 * crack(min(rim.x, rim.y), .03, blur) * patchy;
        vec2 o = ground / 2.7; vec4 f = dice(floor(o) + 90.); float drop = length(fract(o) - .3 - .4 * f.rg) * 2.7 + .06 * (old - .5) * 2.; road *= 1. - .55 * step(.78, f.b) * smoothstep(.08 + .24 * f.a, .02, drop) * smoothstep(.5, .9, lays.r * 5.1) * step(lays.r * 5.1, 2.4);
        // Fallen leaves: in the gutter and under trees
        vec2 l = ground / .05 + 13.; vec4 leaf = dice(l); vec2 at = (fract(l) - .5) * mat2(cos(leaf.a * 6.3), -sin(leaf.a * 6.3), sin(leaf.a * 6.3), cos(leaf.a * 6.3)); float fallen = step(1. - (.10 * gutter + .012 * smoothstep(.1, .5, near.a) * (w.r + w.g)) * smoothstep(.35, .7, old), leaf.r) * step(length(at * vec2(1., 1.9)), .42) * (1. - smoothstep(15., 40., far)); vec3 brown = mix(vec3(.16, .10, .04), vec3(.23, .17, .06), leaf.g) * mix(.7, 1.1, leaf.b); road = mix(road, brown, fallen); walk = mix(walk, brown, fallen);
      }
      #endif
      // Green: a lawn with depth up close. Ground without laser points stays plain: no blades of grass where nothing was seen
      vec2 turf = ground;
      #ifndef PLAIN
      if (far < 30. && green > .01 && white < .99) { vec2 lean = toEye.xz / max(toEye.y, .35) * .035 * (1. - smoothstep(6., 30., far)); turf -= lean * (1. - bumpy(1., ground, 2.).b); turf -= lean * .4 * (1. - bumpy(1., turf, 2.).b); }
      #endif
      vec3 lawn = mix(vec3(.105, .135, .045), vec3(.15, .15, .06), smoothstep(.35, .75, wide) * .6) * mix(1., .8, cold), blades = lawn * (green < .01 || white > .99 ? vec3(1.) : mix(vec3(1.), grain(2., turf, 2., leafy) * vec3(.9, 1.06, .95), .85)), plot = mix(vec3(.115, .135, .055), blades, seen);
      vec4 k2 = texture2D(kindOf, spot); float drive = k2.r, hard = k2.g, bed = k2.b, wood = k2.a; // the city's own picture of what covers the yards, if there is one
      plot = mix(plot, vec3(.33, .32, .30) * fine * mix(.85, 1.1, wide), drive); plot = mix(plot, vec3(.36, .34, .31) * fine, hard); plot = mix(plot, plot * vec3(.95, .82, .8), bed); plot = mix(plot, plot * vec3(.72, .66, .6), wood); float paved = w.r + w.g + w.b + green * (drive + hard);
      vec3 base = road * w.r + mix(walk, edge, min(1., curb * 1.4)) * w.g + ramp * w.b + green * plot;
      // Water: everything turns darker, and pavement smoother
      float under = mix(1., .72, near.a), rainy = wet * under, damp = max(lying.b, rainy), stands = pool * smoothstep(.0015, .005, lays.b * .051) * paved * (1. - white), film = max(stands, rainy * gutter * .75 * smoothstep(.25, .6, old + .2 * gutter));
      base *= mix(1., mix(.74, .47, paved), damp) * (1. - .25 * stands);
      vec3 fresh = vec3(.80, .83, .87) * mix(.975, 1.02, wide), packed = vec3(.50, .51, .53) * mix(vec3(1.), rough2, .35);
      base = mix(base, mix(fresh, packed, lying.g), white);
      diffuseColor.rgb = base; vec4 over = texture2D(paintMap, spot); diffuseColor.rgb = mix(diffuseColor.rgb, over.rgb / max(over.a, .01), over.a * painted);`)
      .replace('#include <normal_fragment_begin>', `
      vec2 tilt = texture2D(leanMap, spot).rg, one2 = vec2(1. / ${m}., 0.);
      tilt += vec2(texture2D(snowMap, spot + one2.xy).r - texture2D(snowMap, spot - one2.xy).r, texture2D(snowMap, spot + one2.yx).r - texture2D(snowMap, spot - one2.yx).r) * snowStep / ${(4 * cell).toFixed(3)};
      float turfy = green * seen * (1. - drive) * (1. - hard); vec2 bump = ((turfy < .99 && white < .99 ? bumpy(0., ground, 4.04).xy - .5 : vec2(0.)) * (w.r + (1. - w.r - turfy) * .5) + (turfy > .01 && white < .99 ? bumpy(1., turf, 2.).xy - .5 : vec2(0.)) * turfy * 1.3) * 1.1 * (1. - .85 * white) * (1. - .78 * rainy * paved) * (1. - film);
      #ifndef PLAIN
      if (white > 0. && far < 60.) bump += (texture2D(dotMap, ground * 1.9).rg + texture2D(dotMap, ground * .43).ba - 1.) * .05 * white * (1. - smoothstep(10., 60., far)); // the soft grain of snow
      if (falling > 0. && far < 25.) for (int c = 0; c < 2; c++) { vec2 q = ground / .17 + float(c) * 9.4; vec4 d = dice(q); float t = fract(seconds * 1.7 + d.b), r = length(fract(q) - .5 - (d.rg - .5) * .4) * .17; bump += normalize(fract(q) - .5 - (d.rg - .5) * .4 + 1e-4) * cos((r - t * .07) * 420.) * (1. - smoothstep(.0, .02, abs(r - t * .07))) * (1. - t) * step(d.a, falling) * .22 * max(film, rainy * .25 * paved) * (1. - smoothstep(8., 25., far)); }
      #endif
      tilt *= 1. - stands; // standing water is level
      vec3 flat3 = normalize(vec3(-tilt.x + bump.x, 1., -tilt.y - bump.y)), normal = normalize((viewMatrix * vec4(flat3, 0.)).xyz), nonPerturbedNormal = normal; float faceDirection = 1.;`)
      .replace('#include <roughnessmap_fragment>', `#include <roughnessmap_fragment>
      roughnessFactor = mix(mix(.96, .82, w.r * old), .5, lying.b); roughnessFactor = mix(roughnessFactor, mix(.8, mix(.17, .34, old), paved), rainy); roughnessFactor = mix(roughnessFactor, .04 + .08 * falling, film); roughnessFactor = mix(roughnessFactor, .72, white);`)
      .replace('#include <lights_fragment_maps>', `#include <lights_fragment_maps>
      #if !defined(PLAIN) && defined(USE_ENVMAP) && defined(RE_IndirectSpecular)
      if (rainy > .02 && far < 120.) { // wet ground mirrors the sky, less where a house or a tree stands in the way
        vec3 to = reflect(-toEye, normalize(mix(vec3(0., 1., 0.), flat3, .6))); to.y = max(to.y, .02); float d = .35 + .25 * dice(gl_FragCoord.xy).r, block = 0.; for (int k = 0; k < 14; k++) { vec3 at = vSpot + to * d; vec2 uv = (at.xz - corner.xy) / corner.zw; if (uv.x < 0. || uv.y < 0. || uv.x > 1. || uv.y > 1.) break; vec4 h = texture2D(around, uv); if (at.y < h.g - .15) { block = 1.; break; } if (at.y < h.b && at.y > vSpot.y + 2.2) block = max(block, .75); d *= 1.42; }
        radiance = mix(radiance, irradiance * vec3(.14, .135, .125), block * .9);
      }
      #endif`)
      .replace('#include <aomap_fragment>', `
      float open = mix(near.r, 1., mix(.12, .5, cold)); /* snow all around throws light into the shade */ reflectedLight.indirectDiffuse *= open; reflectedLight.indirectSpecular *= mix(open, 1., rainy * .6);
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
    s.vertexShader = s.vertexShader.replace('#include <common>', `#include <common>\nattribute vec2 at; uniform sampler2D kindsMap, dotMap, tallMap, kindOf, around; uniform vec4 corner; uniform float cold; varying vec4 vBlade;`).replace('#include <begin_vertex>', `
      vec2 home = floor(cameraPosition.xz / ${gap}) + at; vec4 d = texture2D(dotMap, (home + .5) / 256.), e = texture2D(dotMap, (home.yx * .37 + .5) / 256.); vec2 foot = (home + d.rg) * ${gap}, spot = (foot - corner.xy) / corner.zw; vec4 w = texture2D(kindsMap, spot) * 1.012, kind = texture2D(kindOf, spot); vec2 h = texture2D(tallMap, spot).rg * 255.;
      float there = step(w.r + w.g + w.b + w.a + kind.r + kind.g, .02) * step(0., min(spot.x, spot.y)) * step(max(spot.x, spot.y), 1.) * step(d.b, mix(1., .35, cold)) * (1. - smoothstep(${(reach * .55).toFixed(2)}, ${reach.toFixed(2)}, distance(foot, cameraPosition.xz))), ground = floor(h.x + h.y * 256. + .5) * ${step}; there *= step(texture2D(around, spot).g, ground + .6); // none inside a house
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
    const w = world.weather ?? {}, made = state.buildings === 'illustrative' && state.detail === 'high'; uniforms.wet.value = world.wet; uniforms.pool.value = w.pool ?? 0; uniforms.falling.value = w.rain ?? 0; uniforms.seconds.value = world.clock.seconds / Math.max(1, state.clockSpeed) % 1000; uniforms.madeUp.value = made ? 1 : 0; uniforms.cold.value = snowy() ? 1 : 0; if (world.lamp) uniforms.toLamp.value.copy(world.lamp);
    const e = camera.position, over = e.y - world.over(e.x + mid[0], e.z + mid[1]); grass.visible = made && !plain() && over < 6;
    if (plain() !== rough) { rough = plain(); groundMaterial.needsUpdate = true; redraw(); }
  };
  // The city's picture of what covers each spot: 0 unknown, 1 street, 2 sidewalk, 3 driveway or parking lot, 4 other paved, 5 landscape, 6 trees or scrub, 7 building. Only colours follow it.
  function surfaces(array) {
    const wide = Math.round(Math.sqrt(array.length)), d = new Uint8Array(wide * wide * 4); for (let k = 0; k < array.length; k++) { const v = array[k]; if (v >= 3 && v <= 6) d[k * 4 + v - 3] = 255; }
    const t = new THREE.DataTexture(d, wide, wide); t.magFilter = THREE.LinearFilter; t.minFilter = THREE.LinearMipmapLinearFilter; t.generateMipmaps = true; t.anisotropy = 4; t.needsUpdate = true; if (uniforms.kindOf.value !== none) uniforms.kindOf.value.dispose(); uniforms.kindOf.value = t; redraw();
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
