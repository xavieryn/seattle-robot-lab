// Sun, moon, stars, clouds, haze, rain and snow in the air, and the light of all of them. The sums are in sun.js and weather.js.
// The sky is worked out from the sun's height (scattering in air, haze and ozone). It lights the scene too: no light here is painted on.
import { aims, illuminance, moon, scatter, starry, sun } from './sun.js';
import { weatherAt } from './weather.js';
import { SIGHT, sight, weatherName } from './drive.js';

const SUN = 7, BOOST = 2.5; // strength of the sun outside the air on the page's own scale; what light scattered more than once adds to the sky (a guess)
const NIGHT = [.082, .090, .108], MOON = [.34, .40, .52]; // the glow of a city sky from all sides, nearly grey and without a source one can see, and a full moon high up: brighter than true beside the day, so that the night can be read. Warm light comes from lamps and windows only
const SEES = { clear: 11000, overcast: 7000, rain: 2200, fog: 260, snowfall: 900 }; // metres one can see: guesses
const TWICE = [.72, .97, 1.35], OPEN = .86, SNOWED = .64; // how wide the eye is open: less so when snow lies everywhere, or all of it would be one flat white
const { min, max, abs, sqrt } = Math, mix = (a, b, t) => a + (b - a) * t, step = (a, b, x) => { const t = max(0, min(1, (x - a) / (b - a))); return t * t * (3 - 2 * t); }, bright = c => .2126 * c[0] + .7152 * c[1] + .0722 * c[2];

// What the robot makes out in this light and weather, by the table of seattle/sight.py: nothing before robot.gz is loaded. air: world.weather, needed when the weather changes by itself.
export const senses = (state, dark = 0, air = null, lowSun = false) => {
  const s = SIGHT.table && sight(SIGHT.table, { weather: weatherName(state, air), dark, lowSun, kind: state.robot.sees === 'off' ? 'normal' : state.robot.sees });
  return { camera: { noise: .03 + .1 * dark, gain: 1 + .8 * dark }, // share of the brightness, and how much longer it exposes at night: guesses
    modelled: !!s, note: s ? `${s.names.join(' and ')}: guesses, but for the laser in rain and the ${SIGHT.table.ceiling_m} m` : 'not loaded yet', people_m: s?.person, cars_m: s?.car, curbs_m: s?.curb, height_noise_m: s?.noise, missed: s?.missed, false_alarms: s?.falseAlarms, laser_m: s?.lidar };
};

const AIR = `
  const float GROUND = 6360., TOP = 6420.; const vec3 THIN = vec3(5.802e-3, 13.558e-3, 33.1e-3), OZONE = vec3(.65e-3, 1.881e-3, .085e-3); const float DUST = 3.0e-3;
  float leave(float r, float mu) { float b = r * mu; return -b + sqrt(max(0., b * b - r * r + TOP * TOP)); }
  vec3 lost(float high) { return THIN * exp(-high / 8.) + DUST * 1.11 * exp(-high / 1.2) + OZONE * max(0., 1. - abs(high - 25.) / 15.); }
  vec3 through(float r, float mu) { float d = leave(r, mu) / 8.; vec3 s = vec3(0.); for (int k = 0; k < 8; k++) { float t = (float(k) + .5) * d; s += lost(sqrt(r * r + t * t + 2. * r * t * mu) - GROUND); } return exp(-s * d); }
  vec3 scatter(vec3 v, vec3 s) { // the same sum as in sun.js
    float r0 = GROUND + .1, mu = max(v.y, .002), far = leave(r0, mu), c = dot(v, s), air = .0596831 * (1. + c * c), g = .78, haze = .0795775 * (1. - g * g) / pow(1. + g * g - 2. * g * c, 1.5), last = 0.; vec3 sum = vec3(0.), gone = vec3(0.);
    for (int k = 0; k < 20; k++) {
      float f = float(k + 1) / 20., end = far * f * f, t = (end + last) * .5, d = end - last; last = end; float r = sqrt(r0 * r0 + t * t + 2. * r0 * t * mu), high = r - GROUND, up = (r0 * s.y + t * c) / r;
      bool hits = up < 0. && r * r * (up * up - 1.) + GROUND * GROUND > 0.; vec3 loss = lost(high) * d; if (!hits) sum += exp(-gone - loss * .5) * through(r, up) * (THIN * exp(-high / 8.) * air + DUST * exp(-high / 1.2) * haze) * d; gone += loss;
    } return sum; }`;
const LOOK = `
  uniform sampler2D clear, noise; uniform vec3 toSun, toMoon, sunlight, cloudy, hazy, night, moonlight, floorColour; uniform float cloud, thick, drift, disc, moonSize, stars; const float PI = 3.14159265;
  float puff(vec2 p) { return texture2D(noise, p).r * .55 + texture2D(noise, p * 2.13 + .37).g * .28 + texture2D(noise, p * 4.7 + .11).b * .17; }
  vec3 heaven(vec3 d) {
    float up = max(d.y, 0.), flat2 = max(length(d.xz) * length(toSun.xz), 1e-5), side = acos(clamp(dot(d.xz, toSun.xz) / flat2, -1., 1.)) / PI;
    vec3 c = texture2D(clear, vec2(mix(.5 / 128., 1. - .5 / 128., side), sqrt(asin(clamp(up, 0., 1.)) / (PI * .5)))).rgb + night * mix(1.6, 1., sqrt(up));
    float near = dot(d, toSun); if (disc > 0.) c += sunlight * disc * (smoothstep(.999985, .99999, near) * 60. + pow(max(near, 0.), 1800.) * .25) * step(0., d.y);
    vec3 at = cross(d, toMoon); float off = length(at) / moonSize; if (off < 1. && dot(d, toMoon) > 0.) { vec3 side2 = (d - toMoon * dot(d, toMoon)) / moonSize, face = side2 - toMoon * sqrt(1. - off * off); float lit = smoothstep(-.03, .12, dot(normalize(face), toSun)); c += moonlight * lit * (.75 + .5 * texture2D(noise, side2.xy * .06 + .3).r) * (1. - smoothstep(.93, 1., off)); }
    c += moonlight * .05 * pow(max(dot(d, toMoon), 0.), 700.);
    if (d.y > .004) { // one thin sheet of cloud, brighter towards the sun
      vec2 p = d.xz / (d.y + .12) * .055 + drift; float cover = mix(.60, .18, cloud), a = puff(p), full = smoothstep(cover, cover + .22, a) * smoothstep(.0, .16, d.y), deeper = puff(p + toSun.xz * .012);
      vec3 white = cloudy * 1.1 + sunlight * (.10 + .22 * pow(max(near, 0.), 6.)) * exp(-max(0., deeper - cover) * 5.); c = mix(c, white, full * (1. - cloud) * .9);
    }
    vec3 grey = cloudy * (1. + 2. * up) / 2.2 * (1. + .35 * (puff(d.xz / (up + .25) * .06 + drift) - .5) * smoothstep(0., .3, up)); c = mix(c, grey, cloud);
    c = mix(c, hazy, max(thick, exp(-up * 14.) * .55)); return d.y < 0. ? mix(hazy, floorColour, (1. - smoothstep(-.06, 0., d.y))) : c; }`;

// The tone curve: that of Khronos neutral (MIT, as in three.js) in the lights, but with a softer foot, which at night would swallow all there is to see
const TONE = `vec3 CustomToneMapping( vec3 color ) { color *= toneMappingExposure; float x = min(color.r, min(color.g, color.b)), low = min(.032, x * .3); color -= low; float most = max(color.r, max(color.g, color.b)); if (most < .76) return color; float peak = 1. - .0576 / (most - .52); return mix(vec3(peak), color * peak / most, 1. / (.15 * (most - peak) + 1.)); }`;

export function sky(world) {
  const { THREE, scene, camera, renderer, haze, state, phone, redraw, random } = world, V = THREE.Vector3, flat = new THREE.OrthographicCamera(-1, 1, 1, -1, 0, 1), sheet = new THREE.PlaneGeometry(2, 2);
  THREE.ShaderChunk.tonemapping_pars_fragment = THREE.ShaderChunk.tonemapping_pars_fragment.replace(/vec3 CustomToneMapping\(.*?\}/, TONE);
  const light = new THREE.DirectionalLight(); light.castShadow = true; light.shadow.normalBias = .05; light.shadow.bias = -.0003; light.shadow.radius = 1.6; scene.add(light, light.target);
  scene.fog = new THREE.FogExp2(haze, .0002); scene.background = null; renderer.toneMapping = THREE.CustomToneMapping; renderer.toneMappingExposure = OPEN;

  // Noise for clouds: four sheets that repeat, from the seed
  const wide = 256, grain = new Uint8Array(wide * wide * 4); for (let c = 0; c < 4; c++) { const r = random(31 + c), sum = new Float32Array(wide * wide); for (const [cells, weight] of [[6, .5], [13, .27], [29, .15], [61, .08]]) { const dots = Float32Array.from({ length: cells * cells }, r); for (let i = 0; i < wide; i++) for (let j = 0; j < wide; j++) { const y = i / wide * cells, x = j / wide * cells, a = y | 0, b = x | 0, v = step(0, 1, y - a), u = step(0, 1, x - b), q = (k, l) => dots[k % cells * cells + l % cells]; sum[i * wide + j] += weight * mix(mix(q(a, b), q(a, b + 1), u), mix(q(a + 1, b), q(a + 1, b + 1), u), v); } } sum.forEach((v, k) => { grain[k * 4 + c] = max(0, min(255, (v - .5) * 420 + 128)); }); }
  const noise = new THREE.DataTexture(grain, wide, wide); noise.wrapS = noise.wrapT = THREE.RepeatWrapping; noise.minFilter = THREE.LinearMipmapLinearFilter; noise.magFilter = THREE.LinearFilter; noise.generateMipmaps = true; noise.needsUpdate = true;

  // The clear sky as a small picture: across, the turn away from the sun; up, the root of the height
  const pass = (width, height, mapping) => new THREE.WebGLRenderTarget(width, height, { type: THREE.HalfFloatType, depthBuffer: false, ...(mapping ? { mapping } : {}) }), clear = pass(128, 128), around = pass(256, 128, THREE.EquirectangularReflectionMapping); around.texture.mapping = THREE.EquirectangularReflectionMapping; around.texture.wrapS = THREE.RepeatWrapping;
  const u = { clear: { value: clear.texture }, noise: { value: noise }, toSun: { value: new V() }, toMoon: { value: new V() }, sunlight: { value: new V() }, cloudy: { value: new V() }, hazy: { value: new V() }, night: { value: new V(...NIGHT) }, moonlight: { value: new V() }, floorColour: { value: new V() }, cloud: { value: 0 }, thick: { value: 0 }, drift: { value: 0 }, disc: { value: 1 }, moonSize: { value: .0052 }, stars: { value: 0 } };
  const over = 'varying vec2 vUv; void main() { vUv = uv; gl_Position = vec4(position.xy, 0., 1.); }', made = (fragmentShader, uniforms, vertexShader = over) => new THREE.Mesh(sheet, new THREE.ShaderMaterial({ vertexShader, fragmentShader, uniforms, depthTest: false, depthWrite: false }));
  const strength = { value: SUN }, blue = { value: 0 }, clearPass = made(`varying vec2 vUv; uniform vec3 toSun; uniform float strength, blue; ${AIR} void main() { float a = vUv.x * 3.14159265, h = vUv.y * vUv.y * 1.5707963, s = length(toSun.xz); vec3 c = scatter(vec3(cos(h) * cos(a), sin(h), cos(h) * sin(a)), vec3(s, toSun.y, 0.)); gl_FragColor = vec4(mix(c, dot(c, vec3(.2126, .7152, .0722)) * vec3(${TWICE}), blue) * strength, 1.); }`, { toSun: u.toSun, strength, blue });
  const aroundPass = made(`varying vec2 vUv; ${LOOK} void main() { float a = (vUv.x - .5) * 2. * PI, h = (vUv.y - .5) * PI; gl_FragColor = vec4(heaven(vec3(cos(h) * cos(a), sin(h), cos(h) * sin(a))), 1.); }`, { ...u, disc: { value: 0 } });
  const dome = new THREE.Mesh(new THREE.BoxGeometry(2, 2, 2), new THREE.ShaderMaterial({ side: THREE.BackSide, depthWrite: false, uniforms: u, vertexShader: 'varying vec3 vTo; void main() { vTo = position; vec4 p = projectionMatrix * vec4(mat3(viewMatrix) * position * 100., 1.); gl_Position = p.xyww; }', fragmentShader: `varying vec3 vTo; ${LOOK} void main() { gl_FragColor = vec4(heaven(normalize(vTo)), 1.);\n#include <tonemapping_fragment>\n#include <colorspace_fragment>\n}` }));
  dome.frustumCulled = false; dome.renderOrder = 5; scene.add(dome);
  const few = 900, r = random(5), places = [], size = []; for (let k = 0; k < few; k++) { const z = r() * 2 - 1, a = r() * 6.283, f = sqrt(1 - z * z); places.push(f * Math.cos(a), f * Math.sin(a), z); size.push(Math.pow(r(), 7)); } // stars: the sky turns truly, their places are made up
  const turn = new THREE.Matrix3(), points = new THREE.BufferGeometry(); points.setAttribute('position', new THREE.Float32BufferAttribute(places, 3)); points.setAttribute('size', new THREE.Float32BufferAttribute(size, 1));
  const stars = new THREE.Points(points, new THREE.ShaderMaterial({ transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, uniforms: { turn: { value: turn }, stars: u.stars, dense: { value: 1 } }, vertexShader: 'attribute float size; uniform mat3 turn; uniform float stars, dense; varying float v; void main() { vec3 d = turn * position; v = stars * (.18 + size) * smoothstep(.02, .35, d.y); vec4 p = projectionMatrix * vec4(mat3(viewMatrix) * d * 100., 1.); gl_Position = p.xyww; gl_PointSize = (1.3 + 1.6 * size) * dense; }', fragmentShader: 'varying float v; void main() { float r = length(gl_PointCoord - .5) * 2.; gl_FragColor = vec4(vec3(.85, .92, 1.) * v * (1. - smoothstep(.2, 1., r)), 1.);\n#include <colorspace_fragment>\n}' }));
  stars.frustumCulled = false; stars.renderOrder = 6; scene.add(stars);

  // Rain and snow: a box of drops that stays around the camera and wraps, so nothing is moved here but a clock
  const fall = { value: 0 }, air = { value: new V() }, high = { value: 0 }; // high: the camera above the ground. From up there single drops are too fine to see, and haze does their work
  function drops(count, box, look) {
    const g = new THREE.InstancedBufferGeometry(), q = random(count + 3); g.setAttribute('position', new THREE.Float32BufferAttribute([-1, 0, 0, 1, 0, 0, 1, 1, 0, -1, 1, 0], 3)); g.setIndex([0, 1, 2, 0, 2, 3]); g.setAttribute('seed', new THREE.InstancedBufferAttribute(Float32Array.from({ length: count * 4 }, q), 4)); g.instanceCount = 0;
    const m = new THREE.Mesh(g, new THREE.ShaderMaterial({ transparent: true, depthWrite: false, side: THREE.DoubleSide, uniforms: { fall, air, high, box: { value: new V(...box) } }, vertexShader: `attribute vec4 seed; uniform vec3 box; uniform float fall, high; varying vec2 vAt; varying float vSee; void main() { ${look.move}
      vec3 home = fract(seed.xyz + go / box - cameraPosition / box) - .5, p = cameraPosition + home * box; vec3 to = p - cameraPosition; float far = length(to); vAt = vec2(position.x, position.y * 2. - 1.); vSee = (1. - smoothstep(.36, .5, max(abs(home.x), max(abs(home.y), abs(home.z))))) * smoothstep(.5, 1.6, far) * mix(1., ${look.aloft}, smoothstep(6., 45., high)); ${look.place} gl_Position = projectionMatrix * viewMatrix * vec4(p, 1.); }`,
      fragmentShader: `uniform vec3 air; varying vec2 vAt; varying float vSee; void main() { ${look.paint}\n#include <tonemapping_fragment>\n#include <colorspace_fragment>\n}` }));
    m.frustumCulled = false; m.renderOrder = 8; m.visible = false; m.onBeforeRender = (_, __, c) => { const [x, z] = [c.position.x + world.mid[0], c.position.z + world.mid[1]]; high.value = max(0, c.position.y - (world.inside([x, z]) ? world.up(x, z) : 0)); m.material.uniformsNeedUpdate = true; }; scene.add(m); return { m, count };
  }
  const streak = (width, long, strong) => ({ aloft: '.0', move: 'vec3 lean = vec3(.9, -9., .35); float pace = .85 + .3 * seed.w; vec3 go = lean * pace * fall;', place: `vec3 along = normalize(lean), side = normalize(cross(along, to)); p += side * position.x * ${width} * max(1., far * .09) - along * position.y * ${long};`, paint: `float a = (1. - vAt.x * vAt.x) * (1. - vAt.y * vAt.y) * vSee * ${strong}; gl_FragColor = vec4(air * 1.5, a);` });
  const flake = (size2, strong) => ({ aloft: '.35', move: 'vec3 go = vec3(.5, -1.1 - .5 * seed.w, .2) * fall + .25 * vec3(sin(fall * 1.3 + seed.x * 40.), 0., cos(fall * 1.1 + seed.z * 40.));', place: `vec3 side = normalize(cross(vec3(0., 1., 0.), to)), up = normalize(cross(to, side)); float s = ${size2} * (.6 + .8 * seed.y) * max(1., far * .07); p += side * position.x * s + up * vAt.y * s;`, paint: `float a = (1. - smoothstep(.25, 1., length(vAt))) * vSee * ${strong}; gl_FragColor = vec4(air * 1.9, a);` });
  const less = phone ? .4 : 1, rain = [drops(9000 * less | 0, [26, 14, 26], streak('.0032', '.42', '.34')), drops(9000 * less | 0, [170, 70, 170], streak('.006', '1.5', '.16'))], flakes = [drops(8000 * less | 0, [22, 12, 22], flake('.011', '.85')), drops(9000 * less | 0, [150, 70, 150], flake('.022', '.6'))];

  // The light of the clear sky by the height of the sun: straight up, and low down beside the sun
  const soften = (v, h) => { const k = mix(.18, .72, step(6, -4, h)), b = bright(v); return v.map((c, q) => mix(c, b * TWICE[q], k) * (1 + 2.2 * step(3, -5, h))); }; // light scattered more than once is pale and blue, and most of what is left at dusk: a guess
  const table = []; for (let h = -20; h <= 90; h++) { const s = [Math.cos(h * Math.PI / 180), Math.sin(h * Math.PI / 180), 0], times = v => soften(v, h).map(c => c * SUN * BOOST), top = times(scatter([0, 1, 0], s, 12)), low = times(scatter([0, .12, .9928], s, 12)), straight = illuminance(h).map(c => c * SUN), e = bright(straight) * (.45 + .55 * max(0, s[1])) + 3 * (bright(top) + bright(low)) / 2; table.push({ top, low, straight, e }); }
  const row = h => { const at = max(0, min(109.999, h + 20)), k = at | 0, t = at - k, [a, b] = [table[k], table[k + 1]], three = n => a[n].map((v, c) => mix(v, b[n][c], t)); return { top: three('top'), low: three('low'), straight: three('straight'), e: mix(a.e, b.e, t) }; }, noon = row(55).e;

  const prefilter = new THREE.PMREMGenerator(renderer), lit = new V(), then = { sun: new V(), cloud: -1, thick: -1, level: 0, lamp: new V() }, fog = new THREE.Color(); let target = null, before = 0, sharp = 0;
  function draw(mesh, to) { const was = renderer.getRenderTarget(), again = renderer.shadowMap.needsUpdate; renderer.shadowMap.needsUpdate = false; renderer.setRenderTarget(to); renderer.render(mesh, flat); renderer.setRenderTarget(was); renderer.shadowMap.needsUpdate = again; }

  // three.js mixes the haze in after the tone curve, so the haze goes through the same curve here
  const shown = c => { const v = c.map(q => q * renderer.toneMappingExposure), low = min(.032, min(...v) * .3), w = v.map(q => q - low), most = max(...w), peak = 1 - .0576 / (most - .52); return most < .76 ? w : w.map(q => mix(peak, q * peak / most, 1 / (.15 * (most - peak) + 1))); };

  let drawn = 0; // pictures since the light was last worked out anew
  function tick(all = false, busy = false) { // busy: the clock runs, so what is heavy may wait for the next picture
    const s = sun(state.date, state.hour), m = moon(state.date, state.hour), w = weatherAt(state, world.clock.seconds), q = row(s.height), { cloud } = w, h = s.height;
    world.weather = w; world.wet = w.wet; world.sun.direction.set(...s.direction); world.sun.dark = 1 - step(-6, 3, h - 2.5 * cloud);
    world.exposure = world.snowy() && world.deep() > 0 ? OPEN + (SNOWED - OPEN) * min(1, world.deep() / .01) * (1 - .6 * world.sun.dark) : OPEN; renderer.toneMappingExposure = world.exposure * (world.eye ?? 1);
    // The eye gets used to the dark: what is a thousand times darker looks a few times darker
    const gain = (max(q.e, noon * 6e-5) / noon) ** -.56, full = step(0, .9, cloud), night = 1 - step(-10, 1, h);
    const grey = noon * (max(q.e, noon * 1e-4) / noon) ** .46 * .23 + bright(NIGHT) * 1.3 * night, warm = step(-3, 8, h); // under clouds, about a third of the light gets through
    u.toSun.value.set(...s.direction); u.toMoon.value.set(...m.direction); const level2 = bright(q.straight), pale2 = .45 * step(2, 20, h); u.sunlight.value.set(...q.straight.map((v, c) => mix(v, level2 * [1.02, 1, .95][c], pale2))).multiplyScalar(gain ** .7); /* the eye takes part of the yellow away */ strength.value = SUN * BOOST * gain * (1 + 2.2 * step(3, -5, h)); blue.value = mix(.18, .72, step(6, -4, h)); u.cloud.value = full; u.drift.value = (state.hour + world.clock.seconds / 7200) * .05; u.stars.value = night * (1 - full) * (1 - w.fog);
    u.cloudy.value.set(...[.95, 1, 1.06].map((c, k) => mix([.72, .86, 1.15][k], c, warm) * grey)); u.night.value.set(...NIGHT).multiplyScalar(.35 + .65 * night); u.disc.value = 1 - full;
    const rise = step(-1, 12, m.height), glow = night * m.lit ** 1.5 * rise; u.moonlight.value.set(1.5, 1.45, 1.3).multiplyScalar(mix(.25, 1, night) * (1 - full) * step(-2, 3, m.height)); turn.set(...starry(state.date, state.hour)); stars.visible = u.stars.value > .01;
    // Haze takes the colour of the sky low down
    const pale = bright(q.low), tint = [.90, 1, 1.13], cool = q.low.map((v, c) => mix(mix(v, pale * tint[c], mix(.35, .8, step(0, 15, h))) * gain * 1.15 + NIGHT[c] * 1.2 * night, u.cloudy.value.getComponent(c) * .62, full)); /* the sum is too yellow: it leaves out what is scattered twice */ u.hazy.value.set(...cool); haze.setRGB(...cool, THREE.LinearSRGBColorSpace); scene.fog.color.setRGB(...shown(cool), THREE.LinearSRGBColorSpace); u.thick.value = max(w.fog * .97, .35 * w.rain * full, .6 * w.snow * full);
    const see = Math.exp(mix(mix(Math.log(SEES.clear), Math.log(SEES.overcast), cloud), 0, 0)) ** (1 - max(w.rain, w.fog, w.snow)) * SEES.rain ** w.rain * SEES.snowfall ** w.snow * SEES.fog ** w.fog; scene.fog.density = 1.73 / see; // one part in twenty gets through that far
    air.value.set(...cool); // rain and flakes are lit by the haze around them
    // One lamp: the sun, and at night the moon. Its shadows are drawn again when it has moved a quarter of a degree: at the foot of a 10 m wall they moved 4 cm
    const day = h > -2, from = day ? s.direction : m.direction, clearness = 1 - full, power = day ? u.sunlight.value : lit.set(...MOON).multiplyScalar(glow * (1 - step(-7, -3, h))), most = max(power.x, power.y, power.z) * clearness;
    light.intensity = most; if (most > 0) light.color.setRGB(power.x * clearness / most, power.y * clearness / most, power.z * clearness / most, THREE.LinearSRGBColorSpace);
    drawn++; const shade = most > .002 && (all || lit.set(...from).angleTo(then.lamp) > .0044); if (shade && !(busy && drawn < 2)) { drawn = 0;
      then.lamp.set(...from); world.lamp = then.lamp; light.position.copy(then.lamp).multiplyScalar(300); const box = aims(from, 86, -4, 62), c = light.shadow.camera; Object.assign(c, { left: box.left, right: box.right, top: box.top, bottom: box.bottom, near: max(1, box.near), far: box.far }); c.updateProjectionMatrix(); light.shadow.normalBias = mix(.17, .10, step(8, 45, h)); renderer.shadowMap.needsUpdate = true;
    }
    // Light from the whole sky
    if (all || u.toSun.value.angleTo(then.sky ?? u.toMoon.value) > .004) { draw(clearPass, clear); (then.sky ??= new V()).copy(u.toSun.value); }
    const level = bright(cool) + bright(q.top) * gain * (1 - full) + grey * full + .01, moved = u.toSun.value.angleTo(then.sun);
    if (all || !(busy && drawn < 1) && (moved > (abs(h) < 12 ? .02 : .06) && h > -16 || abs(full - then.cloud) > .04 || abs(u.thick.value - then.thick) > .05 || h < -16 && then.sun.y > -.27) || !target) { drawn = 0;
      const ground = bright(power.toArray()) * clearness * max(.03, from[1]) + 3 * level / 2; u.floorColour.value.set(.30, .28, .24).multiplyScalar(ground / 3.14 * (world.snowy() ? 2 : .75)); draw(aroundPass, around); target = prefilter.fromEquirectangular(around.texture, target); scene.environment = target.texture; then.sun.copy(u.toSun.value); then.cloud = full; then.thick = u.thick.value; then.level = level;
    }
    scene.environmentIntensity = level / then.level * mix(mix(world.snowy() ? 2.4 : 1.25, 1, full), 2.6, night); // the glow of the city at night, and what walls and snow throw back into the shade, which nothing here works out: a guess
    // In the air. It falls as fast as in life, also when the clock runs faster
    fall.value += max(0, world.clock.seconds - before) / max(1, state.clockSpeed); before = world.clock.seconds; const some = state.detail === 'high';
    for (const [list, much] of [[rain, w.rain], [flakes, w.snow]]) for (const { m, count } of list) { m.visible = some && much > .01; m.geometry.instanceCount = count * much | 0; }
  }
  // Quality: low draws fewer dots and coarser shadows. Auto is high on a laptop and low on a phone, and steps down for good once 90 pictures in a row took over 30 ms each.
  let late = 0, when = 0; world.plain = () => state.quality === 'low' || state.quality === 'auto' && (phone || late >= 90);
  function timed() { const now = performance.now(), took = now - when; when = now; if (state.quality !== 'auto' || !state.clockSpeed || late >= 90) return; late = took > 30 && took < 500 ? late + 1 : 0; if (late >= 90) dress(); }
  function dress() {
    const plain = world.plain(), size = plain ? 2048 : 4096, ratio = Math.min(devicePixelRatio, state.quality === 'low' ? 1.25 : phone ? 1.5 : 2); if (size !== sharp) { sharp = size; light.shadow.mapSize.setScalar(size); light.shadow.map?.dispose(); light.shadow.map = null; } if (renderer.getPixelRatio() !== ratio) renderer.setPixelRatio(ratio);
    stars.material.uniforms.dense.value = ratio; tick(true); renderer.shadowMap.needsUpdate = true;
  }
  for (const o of [dome, stars, ...[...rain, ...flakes].map(q => q.m)]) o.userData.air = true; // not things that stand on the ground
  // What is hidden now gets its program now, or the first night and the first rain would hold the picture up
  renderer.compile(scene, camera);
  return { dress, tick() { timed(); tick(false, state.clockSpeed > 0); } };
}
