import { openModel } from 'https://openstreet3d.org/lib/model.js'

const out = document.querySelector('output'), canvas = document.querySelector('canvas')
let street
try { street = await openModel(canvas, { eye: [-70, 1.7, 1], look: [-45, 2.2, 0], progress: p => { out.textContent = `Loading Elm Street, ${Math.round(p * 100)}%` } }); out.textContent = '' }
catch (e) { out.textContent = `Elm Street did not load. ${e.message}`; throw e }
const { THREE, scene, camera, renderer } = street

// ---- Find the parts of the model by what their shaders use ----
const meshes = scene.children.filter(o => o.isMesh && o.material.isShaderMaterial), has = s => meshes.filter(o => o.material.fragmentShader.includes(s))
const [ground] = has('uGround;') .concat(has('uGround,')), [glass] = has('goods('), [sky] = has('uSky;'), walls = has('Windows on the plain')
if (!ground || !glass || !sky || !walls.length) throw Error('The OpenStreet3D model changed and this page needs an update.')
const U = ground.material.uniforms, sun = scene.children.find(o => o.isDirectionalLight), fill = scene.children.find(o => o.isHemisphereLight)

// Lamp heads measured from the model's own mesh: [x, y, z, power]. The last three are the globe lamps by the crossing.
const LAMPS = [[-74.6, 8.2, -4, 1], [-57.4, 7.65, 5.6, 1], [-34.3, 7.7, -4.3, 1], [2.5, 7.35, 4.8, 1], [20.1, 7.3, -4.6, 1], [38.7, 7.6, 5.6, 1], [-20.9, 4.4, 4.5, .3], [-12, 4.4, 4.3, .3], [-11.8, 4.4, -5.2, .3]]

// How much shop window there is along each side, so light only spills out where there is glass.
const N = 256, X0 = -90, X1 = 46, spill = new Float32Array(N * 2)
{ const p = glass.geometry.attributes.position; for (let i = 0; i < p.count; i += 4) { let a = 1e9, b = -1e9, y = 0; for (let k = 0; k < 4; k++) { a = Math.min(a, p.getX(i + k)); b = Math.max(b, p.getX(i + k)); y += p.getY(i + k) / 4 } if (y > 3.2) continue
  const row = p.getZ(i) > 0 ? N : 0; for (let k = 0; k < N; k++) { const x = X0 + (X1 - X0) * (k + .5) / N, d = Math.max(0, a - x, x - b); spill[row + k] = Math.max(spill[row + k], Math.exp(-d * d / 1.2)) } } }
const spillT = new THREE.DataTexture(spill, N, 2, THREE.RedFormat, THREE.FloatType); spillT.needsUpdate = true

const mirrorRT = new THREE.WebGLRenderTarget(1024, 576, { type: THREE.HalfFloatType, generateMipmaps: true, minFilter: THREE.LinearMipmapLinearFilter })
const E = { uDusk: { value: 0 }, uLamp: { value: LAMPS.map(l => new THREE.Vector4(...l)) }, uSpill: { value: spillT }, uWet: { value: mirrorRT.texture }, uWetM: { value: new THREE.Matrix4() } }

// ---- Evening light, added to the project's own shaders ----
const HEAD = `uniform float uDusk; uniform vec4 uLamp[${LAMPS.length}]; uniform highp sampler2D uSpill;
vec3 evening(vec3 P, vec3 n) {
  vec3 s = vec3(0.);
  for (int i = 0; i < ${LAMPS.length}; i++) { vec3 d = uLamp[i].xyz - P; float r2 = dot(d, d); d /= sqrt(r2); s += vec3(1., .62, .30) * uLamp[i].w * 26. * max(dot(n, d) * .85 + .15, 0.) * mix(1., smoothstep(-.1, .75, d.y), step(.5, uLamp[i].w)) / (r2 + 3.); }
  float u = (P.x - ${X0.toFixed(1)}) / ${(X1 - X0).toFixed(1)}, side = step(0., P.z), away = max((side > .5 ? 9.7 : 8.8) - abs(P.z), 0.);
  s += vec3(1., .72, .42) * texture(uSpill, vec2(u, .25 + .5 * side)).r * 1.15 * exp(-away * .55) * smoothstep(4.2, .3, P.y) * max(n.y, .22);
  return s;
}
`
// three.js leaves out toneMapping() when it draws to a texture, but the project's shaders always call it.
const SAFE = '#ifndef TONE_MAPPING\n#define toneMapping(c) (c)\n#endif\n'
const patch = (m, pairs) => {
  let f = m.fragmentShader
  for (const [from, to] of pairs) { if (!f.includes(from)) throw Error(`The OpenStreet3D shader changed near "${from.slice(0, 40)}".`); f = f.replace(from, to) }
  m.fragmentShader = SAFE + f; Object.assign(m.uniforms, E); m.needsUpdate = true
}
// The stored light has the sun in it, so cap it at the shade level, cool it down, then add lamps and windows.
const CALM = ['vec3 calm(vec3 l, float k) {', HEAD + 'vec3 calm(vec3 l, float k) { if (uDusk > .5) { float q = dot(l, vec3(.3, .55, .15)); return vec3(.50, .66, 1.) * min(q, uAmb * 1.1) * .30 + evening(vP, normalize(vN)); }']
for (const m of new Set(walls.map(o => o.material))) patch(m, [CALM,
  ['float fr = (.03 +', 'if (uDusk > .5 && ph > .5) c += albedo * albedo * vec3(1.5, 1.3, 1.) * smoothstep(2.7, 3.1, vP.y) * smoothstep(5., 4.4, vP.y);\n  float fr = (.03 +']])   // sign lighting above the shops
for (const o of has('uSigns;')) patch(o.material, [CALM])
// Ground floor: our photo of the shop, lit from inside. Upper floors: rooms with ceiling lights, some of them on.
patch(glass.material, [CALM, ['if (uPhoto > .5) {', 'if (uDusk > .5 && vP.y < 3.6) { vec3 p = photo(vLay.y); float g = dot(p, vec3(.3, .58, .12)); seen = mix(vec3(g), p, 1.25) * vec3(1.25, 1.0, .74) * 1.5 + p * p * vec3(2.2, 1.7, 1.1) + vec3(.10, .065, .03) * smoothstep(3., .4, vP.y); }\n  else if (uPhoto > .5 && uDusk < .5) {'],
  ['vec3 wob =', 'if (uDusk > .5) { if (vP.y > 3.6) seen *= vec3(1.5, 1.25, .95) * step(.5, hash(cellId * 3.7)) + .04; }\n  vec3 wob =']])
patch(sky.material, [['uniform float uCond;', 'uniform float uCond, uDusk;'],
  ['outColor = vec4(mix(c, uFog', 'if (uDusk > .5) { float cl = dot(c, vec3(.33)), h = max(d.y, 0.); c = mix(mix(vec3(.62, .30, .17), vec3(.20, .22, .34), smoothstep(0., .22, h)), vec3(.035, .06, .15), smoothstep(.1, .75, h)) * (.75 + .3 * cl); }\n  outColor = vec4(mix(c, uFog']])
// Wet ground: darker, with a true mirror image of the street in the puddles.
patch(ground.material, [CALM, ['uniform sampler2D uGround', 'uniform sampler2D uWet; uniform mat4 uWetM;\nfloat n2(vec2 p) { vec2 i = floor(p), f = fract(p); f = f * f * (3. - 2. * f); vec4 h = fract(sin(vec4(dot(i, vec2(127.1, 311.7)), dot(i + vec2(1, 0), vec2(127.1, 311.7)), dot(i + vec2(0, 1), vec2(127.1, 311.7)), dot(i + 1., vec2(127.1, 311.7)))) * 43758.5453); return mix(mix(h.x, h.y, f.x), mix(h.z, h.w, f.x), f.y); }\nuniform sampler2D uGround'],
  ['vec3 light = lin(texture(uLm', `float pool = 0.; if (uDusk > .5) { float hollow = n2(vP.xz * .32) * .6 + n2(vP.xz * 1.1 + 7.) * .28 + (1. - grit) * .22; pool = smoothstep(.46, .60, hollow) * mix(.45, 1., road); albedo *= mix(.55, .32, pool); }
  vec3 light = lin(texture(uLm`],
  ['FINISH(c, 1.)', `if (uDusk > .5) {
    vec3 V = normalize(cameraPosition - vP); vec2 tilt = (nr.rg - .5) * mix(.075, .004, pool); vec4 q = uWetM * vec4(vP, 1.); vec2 s = q.xy / q.w + tilt; float lod = mix(4.2, .4, pool);
    vec3 r = vec3(0.); for (int i = -2; i <= 2; i++) r += textureLod(uWet, s + vec2(0., float(i) * mix(.022, .0015, pool)), lod).rgb; r *= .2;
    float F = .035 + .965 * pow(1. - max(V.y, 0.), 5.); c = mix(c, r, clamp(F * mix(.75, 1.15, pool) + .05 * pool, 0., .9)); }
  FINISH(c, 1.)`]])

// ---- The mirror image, drawn just before the ground ----
const eye2 = new THREE.PerspectiveCamera(), LEVEL = -.12, plane = new THREE.Plane(), clip = new THREE.Vector4(), qv = new THREE.Vector4(), target = new THREE.Vector3()
let busy = false
ground.onBeforeRender = (r, s, cam) => {
  if (busy || !E.uDusk.value || cam !== camera) return; busy = true
  camera.getWorldDirection(target).add(camera.position)
  eye2.position.set(camera.position.x, 2 * LEVEL - camera.position.y, camera.position.z); eye2.up.set(0, 1, 0); eye2.lookAt(target.x, 2 * LEVEL - target.y, target.z)
  eye2.projectionMatrix.copy(camera.projectionMatrix); eye2.updateMatrixWorld(); eye2.matrixWorldInverse.copy(eye2.matrixWorld).invert()
  E.uWetM.value.set(.5, 0, 0, .5, 0, .5, 0, .5, 0, 0, .5, .5, 0, 0, 0, 1).multiply(eye2.projectionMatrix).multiply(eye2.matrixWorldInverse)
  plane.setComponents(0, 1, 0, -LEVEL).applyMatrix4(eye2.matrixWorldInverse); clip.set(plane.normal.x, plane.normal.y, plane.normal.z, plane.constant)
  const p = eye2.projectionMatrix.elements; qv.set((Math.sign(clip.x) + p[8]) / p[0], (Math.sign(clip.y) + p[9]) / p[5], -1, (1 + p[10]) / p[14]); clip.multiplyScalar(2 / clip.dot(qv)); p[2] = clip.x; p[6] = clip.y; p[10] = clip.z + 1; p[14] = clip.w
  const back = r.getRenderTarget(), auto = r.shadowMap.autoUpdate; r.shadowMap.autoUpdate = false; ground.visible = false
  r.setRenderTarget(mirrorRT); r.clear(); r.render(s, eye2); r.setRenderTarget(back); ground.visible = true; r.shadowMap.autoUpdate = auto; busy = false
}

// ---- Lamps ----
// Real lamps for things that use standard materials, which here means the trees.
const bulbs = new THREE.Group(); for (const [x, y, z, k] of LAMPS) { const b = new THREE.PointLight(0xffb070, 60 * k, 24, 2); b.position.set(x, y - .3, z); bulbs.add(b)
  const o = new THREE.Mesh(k < 1 ? new THREE.SphereGeometry(.2, 16, 12) : new THREE.BoxGeometry(.2, .05, .42), new THREE.MeshBasicMaterial({ color: new THREE.Color(5, 3.2, 1.7) })); o.position.set(x, y + (k < 1 ? 0 : .06), z); bulbs.add(o) } scene.add(bulbs)

// ---- Switch between the two scenes ----
const day = { sunPower: U.uSunPower.value, fog: U.uFog.value.clone(), fogK: U.uFogK.value, pano: U.uPanoK.value, sun: sun.intensity, fill: fill.intensity, env: scene.environmentIntensity, fillColor: fill.color.clone(), exposure: renderer.toneMappingExposure }
function mode(name) {
  const dusk = name === 'dusk'; E.uDusk.value = +dusk; bulbs.visible = dusk
  U.uSunPower.value = dusk ? 0 : day.sunPower; U.uFog.value.copy(dusk ? new THREE.Color().setRGB(.17, .15, .20) : day.fog); U.uFogK.value = dusk ? .0055 : day.fogK; U.uPanoK.value = dusk ? day.pano * .10 : day.pano
  sun.intensity = dusk ? 0 : day.sun; fill.intensity = dusk ? day.fill * .32 : day.fill; fill.color.copy(dusk ? new THREE.Color(.5, .66, 1) : day.fillColor); scene.environmentIntensity = dusk ? .12 : day.env; renderer.toneMappingExposure = dusk ? 1.6 : day.exposure
  for (const b of document.querySelectorAll('[data-mode]')) b.setAttribute('aria-pressed', b.dataset.mode === name); sun.shadow.needsUpdate = true; street.redraw()
}
for (const b of document.querySelectorAll('[data-mode]')) b.onclick = () => { mode(b.dataset.mode); b.blur() }
mode('dusk')
Object.assign(window, { street, mode })
