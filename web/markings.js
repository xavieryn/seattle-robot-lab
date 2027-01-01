// Paint on the road: inferred from signs and OpenStreetMap, never measured. Gone with "Measured only", and under snow.
// source(true) shows where crossings are mapped, painted or not, for the view "Measured?".
const COLOURS = ['#e6e6e0', '#e6e6e0', '#b5851f']; // stop bar, crosswalk, centre line
const HIDES = new Set([2, 3, 5]); // fresh snow, packed snow, ice under snow: what world.lies() says
export const CROSSING = '#d0459b';

export function markings(world) {
  const { THREE, scene, state, up, over, at, mid, inside } = world, group = new THREE.Group(), pickable = []; scene.add(group); group.visible = false;
  let asked = false, paint = null, mapped = [], outline = null, showing = false;
  const material = new THREE.MeshStandardMaterial({ vertexColors: true, roughness: .75 });
  material.onBeforeCompile = s => { // a little before the ground it lies on, and worn
    s.vertexShader = s.vertexShader.replace('#include <common>', '#include <common>\nattribute float bare; varying float vBare; varying vec2 vAt;').replace('#include <begin_vertex>', '#include <begin_vertex>\nvBare = bare; vAt = position.xz;')
      .replace('#include <project_vertex>', '#include <project_vertex>\nvec4 nearer = projectionMatrix * vec4(mvPosition.xyz * (1. - min(.5, .06 / length(mvPosition.xyz))), 1.); gl_Position.z = nearer.z / nearer.w * gl_Position.w;');
    s.fragmentShader = s.fragmentShader.replace('#include <common>', `#include <common>
      varying float vBare; varying vec2 vAt; float dice(vec2 p) { p = fract(p * vec2(123.34, 456.21)); p += dot(p, p + 45.32); return fract(p.x * p.y); }
      float noise(vec2 x) { vec2 i = floor(x), f = fract(x); f = f * f * (3. - 2. * f); return mix(mix(dice(i), dice(i + vec2(1, 0)), f.x), mix(dice(i + vec2(0, 1)), dice(i + vec2(1, 1)), f.x), f.y); }`)
      .replace('#include <color_fragment>', `#include <color_fragment>
      if (vBare < .5) discard; float worn = .6 * noise(vAt * 7.) + .4 * noise(vAt * 41.), near = smoothstep(.05, .01, fwidth(vAt.x) + fwidth(vAt.y));
      diffuseColor.rgb = mix(diffuseColor.rgb * (.72 + .28 * worn), vec3(.09), mix(.25, smoothstep(.55, .75, worn) * .8, near));`);
  };

  function build({ arrays: { strips, crossings } }) {
    const p = [], c = [], cells = [];
    for (let k = 0; k < strips.shape[0]; k++) {
      const [x0, z0, x1, z1, wide, kind] = strips.subarray(7 * k, 7 * k + 7), long = Math.hypot(x1 - x0, z1 - z0), [ux, uz] = [(x1 - x0) / long, (z1 - z0) / long], n = Math.ceil(long / .25), m = Math.ceil(wide / .3), tint = new THREE.Color(COLOURS[kind]);
      const q = (a, b) => { const s = a / n * long, t = (b / m - .5) * wide, x = x0 + ux * s - uz * t, z = z0 + uz * s + ux * t; p.push(x - mid[0], up(x, z) + .005, z - mid[1]); c.push(tint.r, tint.g, tint.b); cells.push(at(x, z)); };
      for (let a = 0; a < n; a++) for (let b = 0; b < m; b++) for (const [i, j] of [[0, 0], [1, 1], [1, 0], [0, 0], [0, 1], [1, 1]]) q(a + i, b + j);
    }
    const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(p, 3)); g.setAttribute('color', new THREE.Float32BufferAttribute(c, 3)); g.setAttribute('bare', new THREE.BufferAttribute(new Float32Array(cells.length), 1)); g.setAttribute('normal', new THREE.Float32BufferAttribute(p.map((_, k) => k % 3 === 1 ? 1 : 0), 3));
    paint = new THREE.Mesh(g, material); paint.receiveShadow = true; paint.userData.cells = cells; group.add(paint); pickable.push([paint, 'object']);
    mapped = Array.from({ length: crossings.shape[0] }, (_, k) => crossings.subarray(7 * k, 7 * k + 7));
    outline = new THREE.Mesh(new THREE.BufferGeometry(), new THREE.MeshBasicMaterial({ color: CROSSING, side: THREE.DoubleSide, toneMapped: false })); outline.userData.air = true; outline.frustumCulled = false; group.add(outline);
  }
  function outlines() { // two dashed lines over the street for each crossing, on the ground or the snow on it
    const p = []; for (const [x, z, sx, sz, left, right] of mapped) for (const side of [-1.5, 1.5]) for (let s = -left; s < right; s += .9) {
      const q = (a, b) => { const px = x + sx * a - sz * (side + b), pz = z + sz * a + sx * (side + b); return [px, pz]; }, e = Math.min(right, s + .55), corners = [q(s, -.08), q(e, -.08), q(e, .08), q(s, .08)]; if (!corners.every(inside)) continue;
      const high = Math.max(...corners.map(v => over(...v))) + .05; for (const k of [0, 1, 2, 0, 2, 3]) p.push(corners[k][0] - mid[0], high, corners[k][1] - mid[1]); }
    outline.geometry.dispose(); outline.geometry = new THREE.BufferGeometry(); outline.geometry.setAttribute('position', new THREE.Float32BufferAttribute(p, 3));
  }
  function dress() {
    const high = state.detail !== 'low' || showing; group.visible = high && !!paint;
    if (high && !asked) { asked = true; world.detail('markings').then(d => { build(d); dress(); world.redraw(); }).catch(e => { asked = false; console.error(e); }); }
    if (!high || !paint) return;
    paint.visible = state.buildings !== 'measured' && state.detail !== 'low'; outline.visible = showing; if (showing) outlines();
    const bare = paint.geometry.attributes.bare; paint.userData.cells.forEach((k, v) => bare.setX(v, HIDES.has(world.lies(k)) ? 0 : 1)); bare.needsUpdate = true;
  }
  return { dress, pickable, group, source(on) { if (on === showing) return; showing = on; dress(); world.redraw(); } };
}
