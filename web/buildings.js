// Buildings. Measured: outlines from the city, roofs from the laser, nothing else. Illustrative: the same buildings with
// straight roof edges, windows, doors and materials from seattle/looks.py. Clicks always hit the measured shape.

// Hours at which a window lights up in the evening and goes dark, and the same for the morning; hours after midnight count on from 24.
// Most are dark by one at night. r gives a number from 0 to 1 each time.
export function lamp(r) {
  const [home, on, off, late, early, up] = [r(), r(), r(), r(), r(), r()];
  return [...(home < .24 ? [99, 99] : [16.4 + 4.2 * on, late < .05 ? 31 : 21.3 + 3.7 * off]), ...(early < .28 ? [29.8 + 1.6 * up, 31.6 + up] : [99, 99])];
}
export const lit = ([on, off, rise, leave], hour) => { const h = hour < 12 ? hour + 24 : hour; return h >= on && h < off || h >= rise && h < leave; };

const DEEP = .1; // metres from the wall to the glass
const TRIM = 8, WALLS = 4, SHAKES = 1, BRICK = 2, SHINGLES = 5, MEMBRANE = 6, FIXED = { 7: '#8f8b83', 9: '#8b9092' }; // materials, as in seattle/looks.py
const DOOR = 3; // the sort of a window that is a door
const GLASS = 1, BESIDE = 2, ABOVE = 3, SILL = 4; // parts of a window
// Around an opening in a wooden wall, a brick wall, and a smooth one: width and depth of the boards beside it; how far the piece above reaches to the sides, its height and depth; the same of the sill
const SIZES = { wood: [[.085, .03], [.1, .115, .042], [.125, .05, .085]], brick: [[0, 0], [.13, .2, .018], [.07, .085, .065]], smooth: [[0, 0], [0, 0, 0], [.04, .04, .06]] }, STONE = '#b3ada0';
const kindOfWall = w => w <= SHAKES ? 0 : w === BRICK ? 1 : 2;

export function buildings(world, solidFile) {
  const { THREE, scene, meta, colour, snowy, lowest, mid, state, renderer, redraw } = world;
  const c = meta.solid.triangles * 3, raw = new Uint16Array(solidFile.buffer, 0, c * 3), kind = solidFile.subarray(c * 6), p = new Float32Array(c * 3), [lx, ly, lz] = meta.solid.low;
  for (let k = 0; k < c; k++) { p[k * 3] = raw[k * 3] * meta.solid.size + lx - mid[0]; p[k * 3 + 1] = raw[k * 3 + 1] * meta.solid.size + ly - lowest; p[k * 3 + 2] = raw[k * 3 + 2] * meta.solid.size + lz - mid[1]; }
  const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.BufferAttribute(p, 3)); g.setAttribute('color', new THREE.BufferAttribute(new Float32Array(c * 3), 3)); g.computeVertexNormals();
  const mesh = new THREE.Mesh(g, new THREE.MeshStandardMaterial({ vertexColors: true, roughness: .92, side: THREE.DoubleSide })); mesh.castShadow = mesh.receiveShadow = true; scene.add(mesh);
  const paint = (by, white) => { const q = g.attributes.color; for (let k = 0; k < c; k++) { const v = kind[k / 3 | 0], t = white && v & 4 ? white : by[v & 3]; q.setXYZ(k, t.r, t.g, t.b); } q.needsUpdate = true; };
  const plain = [colour('#77736e'), colour('#77736e'), colour('#ddd5c8')], white = new THREE.Color(.80, .83, .87);
  const looks = new THREE.Group(); looks.visible = false; scene.add(looks);
  const uniforms = { snow: { value: 0 }, wet: { value: 0 }, dark: { value: 0 }, hour: { value: 12 }, haze: { value: world.haze ?? new THREE.Color('#dbe4e6') }, grey: { value: 0 }, toLamp: { value: new THREE.Vector3(0, 1, 0) }, floorMap: { value: null }, floorAt: { value: new THREE.Vector4(0, 0, 1, 1) } };

  // Which of the two is drawn. The measured one stays in the scene, unseen, because clicks look for it.
  let overlay = false, asked = null, ready = false;
  function choose() {
    const show = ready && !overlay && state.buildings === 'illustrative' && state.detail === 'high';
    if (looks.visible !== show) renderer.shadowMap.needsUpdate = true;
    looks.visible = show; mesh.material.visible = !show;
  }
  function tint(by, snow) { overlay = true; choose(); paint(by, snow); } // "Measured?" speaks of the measured shape, so that is what it shows
  function dress() {
    overlay = false; paint(plain, snowy() ? white : null); uniforms.snow.value = snowy() ? 1 : 0;
    if (state.buildings === 'illustrative' && state.detail === 'high') asked ??= new Promise(go => setTimeout(go)).then(() => world.detail('looks')).then(({ facts, arrays }) => { if (!arrays.corners) return; build(facts, arrays); ready = true; choose(); tick(); redraw(); });
    choose(); tick();
  }
  function tick() { uniforms.dark.value = world.sun.dark; uniforms.hour.value = state.hour < 12 ? state.hour + 24 : state.hour; uniforms.wet.value = world.wet; uniforms.grey.value = world.weather?.cloud ?? 0; if (world.lamp) uniforms.toLamp.value.copy(world.lamp); }

  // The height of the ground, one dot for 4 x 4 cells: walls are darker where they meet it
  function floor() {
    const { H, n, cell, step, x0, z0 } = world, m = H ? n >> 2 : 1, half = THREE.DataUtils.toHalfFloat, d = new Uint16Array(m * m); if (!H) d[0] = half(-1e3); else for (let i = 0; i < m; i++) for (let j = 0; j < m; j++) d[i * m + j] = half(H[(4 * i + 2) * n + 4 * j + 2] * step);
    const t = new THREE.DataTexture(d, m, m, THREE.RedFormat, THREE.HalfFloatType); t.minFilter = t.magFilter = THREE.LinearFilter; t.needsUpdate = true; uniforms.floorMap.value = t; if (H) uniforms.floorAt.value.set(x0 - cell / 2 - mid[0], z0 - cell / 2 - mid[1], n * cell, n * cell);
  }

  function build(facts, { corners, material, house, snow, windows, doors }) {
    const houses = facts.buildings, count = material.length * 3, spots = new Float32Array(count * 3), tones = new Float32Array(count * 3), sort = new Float32Array(count * 2), from = [facts.low[0] - mid[0], facts.low[1] - lowest, facts.low[2] - mid[1]];
    const palette = houses.map(h => Object.fromEntries(Object.entries(h.colours).map(([k, v]) => [k, colour(v)]))), fixed = Object.fromEntries(Object.entries(FIXED).map(([k, v]) => [k, colour(v)])), chimney = colour('#7d5346');
    for (let k = 0; k < count; k++) {
      const t = k / 3 | 0, m = material[t], own = palette[house[t]]; for (let a = 0; a < 3; a++) spots[k * 3 + a] = corners[k * 3 + a] * facts.size + from[a];
      const q = m === TRIM ? own.trim : m === SHINGLES ? own.shingles : m === MEMBRANE ? own.membrane : m <= WALLS ? m === houses[house[t]].wall ? own.wall : chimney : fixed[m]; q.toArray(tones, k * 3); sort[k * 2] = m; sort[k * 2 + 1] = snow[t];
    }
    const shape = new THREE.BufferGeometry(); shape.setAttribute('position', new THREE.BufferAttribute(spots, 3)); shape.setAttribute('color', new THREE.BufferAttribute(tones, 3)); shape.setAttribute('sort', new THREE.BufferAttribute(sort, 2)); shape.computeVertexNormals();
    floor(); const shell = new THREE.Mesh(shape, wallMaterial()); shell.castShadow = shell.receiveShadow = true; looks.add(shell);
    looks.add(openings(houses, palette, windows, doors)); const plates = numbers(houses); if (plates) looks.add(plates);
  }

  function wallMaterial() {
    const loader = new THREE.TextureLoader(), picture = (f, colours) => { const t = loader.load(`assets/${f}.jpg`, () => redraw()); t.wrapS = t.wrapT = THREE.RepeatWrapping; t.anisotropy = 8; if (colours) t.colorSpace = THREE.SRGBColorSpace; return { value: t }; };
    const pictures = { brick: picture('wall_brick', true), brickN: picture('wall_brick_normal'), shingle: picture('roof_shingles', true), shingleN: picture('roof_shingles_normal'), plaster: picture('concrete', true) };
    const m = new THREE.MeshStandardMaterial({ vertexColors: true, roughness: .9, side: THREE.DoubleSide });
    m.onBeforeCompile = s => {
      Object.assign(s.uniforms, uniforms, pictures);
      s.vertexShader = s.vertexShader.replace('#include <common>', '#include <common>\nattribute vec2 sort; varying vec2 vSort; varying vec3 vSpot, vWay;').replace('#include <begin_vertex>', '#include <begin_vertex>\nvSpot = position; vWay = normal; vSort = sort;');
      s.fragmentShader = s.fragmentShader.replace('#include <common>', `#include <common>
        varying vec2 vSort; varying vec3 vSpot, vWay; uniform float snow, wet; uniform vec4 floorAt; uniform sampler2D floorMap, brick, brickN, shingle, shingleN, plaster; vec2 dent; float dull;
        float dice(vec2 p) { p = fract(p * vec2(123.34, 456.21)); p += dot(p, p + 45.32); return fract(p.x * p.y); }
        float cloud(vec2 p) { return texture2D(plaster, p).g / .125; }
        // 1 on thin lines at whole numbers, paler when a line is thinner than a dot of the picture
        float line(float v, float width) { float d = fwidth(v), e = abs(fract(v - .5) - .5); return (1. - smoothstep(width, width + d, e)) * min(1., 2. * width / max(d, 1e-5)); }`)
        .replace('#include <color_fragment>', `
        vec3 way = normalize(vWay), side = abs(way.y) > .999 ? vec3(1., 0., 0.) : normalize(cross(vec3(0., 1., 0.), way)), rise = cross(way, side);
        vec2 at = vec2(dot(vSpot, side), dot(vSpot, rise)); int what = int(vSort.x + .5); vec3 tone = vColor.rgb; dent = vec2(0.); dull = .9;
        float old = mix(1., .5 * (cloud(at / 7.) + cloud(at.yx / 17.)), .22); // large, faint stains
        if (what == 0) { // lap siding
          float v = at.y / .145, f = fract(v), near = 1. - smoothstep(.15, .6, fwidth(v)); tone *= 1. - near * (.5 * (1. - smoothstep(.0, .09, 1. - f)) + .10 * f) + .05 * near * (dice(vec2(floor(v), floor(at.x / 3.6 + dice(vec2(floor(v), 1.)))))) - .07 * (1. - near); dent.y = -.10 * near; dull = .72;
        } else if (what == 1) { // wooden shakes
          float v = at.y / .19, r = floor(v), u = at.x / .17 + 7. * dice(vec2(r, 3.)), near = 1. - smoothstep(.15, .7, fwidth(v)); u += .25 * sin(r * 5. + floor(u) * 2.4);
          tone *= mix(.9, (.82 + .3 * dice(vec2(floor(u), r))) * (1. - .45 * line(u, .035)) * (1. - .5 * (1. - smoothstep(0., .1, 1. - fract(v)))), near); dent.y = -.10 * near;
        } else if (what == 2) { vec2 q = at / 1.4; tone *= mix(texture2D(brick, q).rgb / vec3(.277, .138, .0856), vec3(1.), .15); dent = (texture2D(brickN, q).xy - .5) * 1.3;
        } else if (what == 3) { tone *= mix(1., cloud(at / 1.3), .16); dent = vec2(cloud(at / .9 + vec2(.004, 0.)) - cloud(at / .9), cloud(at / .9 + vec2(0., .004)) - cloud(at / .9)) * .35; }
        else if (what == 4) { // panels with open joints
          float r = floor(at.y / .61); tone *= (.96 + .08 * dice(vec2(floor(at.x / 2.44 + .5 * mod(r, 2.)), r))) * (1. - .55 * max(line(at.y / .61, .009), line(at.x / 2.44 + .5 * mod(r, 2.), .0025))); dull = .6;
        } else if (what == 5) { vec2 q = at / 4.; tone *= mix(texture2D(shingle, q).rgb / vec3(.109, .106, .0973), vec3(1.), .25); dent = (texture2D(shingleN, q).xy - .5) * 1.2; dull = .95; }
        else if (what == 6) { tone *= mix(1., cloud(at / 3.3), .35) * (1. - .16 * line(at.x / 1.9, .012)); }
        else if (what == 7) { tone *= mix(1., cloud(at / 2.5), .6) ; }
        else if (what == 9) dull = .45;
        else dull = .6;
        tone *= old; float up = smoothstep(.3, .9, way.y);
        float over = vSpot.y - texture2D(floorMap, (vSpot.xz + .2 * way.xz - floorAt.xy) / floorAt.zw).r, low = (1. - up) * step(-1., over); // little light comes to where a wall meets the ground, and rain throws dirt at it
        tone *= 1. - low * (.42 * exp(-max(over, 0.) / .28) + .12 * exp(-max(over, 0.) / .9) * cloud(at / 1.7)); tone *= mix(1., .62, wet * (.35 + .65 * up)); dull = mix(dull, .35, wet * up);
        float lies = snow * vSort.y * up; tone = mix(tone, vec3(.80, .83, .87) * mix(1., cloud(at / 5.), .06), lies); dent *= 1. - .9 * lies; dull = mix(dull, .95, lies);
        diffuseColor.rgb *= tone;`)
        .replace('#include <normal_fragment_maps>', '#include <normal_fragment_maps>\nnormal = normalize(normal + (viewMatrix * vec4(side * dent.x + rise * dent.y, 0.)).xyz);')
        .replace('#include <roughnessmap_fragment>', 'float roughnessFactor = dull;');
    };
    return m;
  }

  // Windows and doors: one shape for all, drawn many times. The glass lies behind the wall, and a room behind the glass: both are a picture worked out from where you look, so the wall keeps its shape.
  function openings(houses, palette, windows, doors) {
    const spots = [], ways = [], ends = [], part = [], index = []; // ends: which share of the opening's width and height to add to a corner; part: GLASS, a board beside it, above it, or the sill. Their sizes hang on the wall, see SIZES
    const face = (points, way, what) => { const n = spots.length / 3; for (const [x, y, z, u, v] of points) { spots.push(x, y, z); ends.push(u, v); ways.push(...way); part.push(what); } index.push(n, n + 1, n + 2, n, n + 2, n + 3); };
    const block = ([x0, u0], [x1, u1], [y0, v0], [y1, v1], what) => {
      const q = (a, b, d) => [a ? x1 : x0, b ? y1 : y0, d, a ? u1 : u0, b ? v1 : v0];
      face([q(0, 0, 1), q(1, 0, 1), q(1, 1, 1), q(0, 1, 1)], [0, 0, 1], what); face([q(1, 0, 1), q(1, 0, 0), q(1, 1, 0), q(1, 1, 1)], [1, 0, 0], what); face([q(0, 0, 0), q(0, 0, 1), q(0, 1, 1), q(0, 1, 0)], [-1, 0, 0], what); face([q(0, 1, 1), q(1, 1, 1), q(1, 1, 0), q(0, 1, 0)], [0, 1, 0], what); face([q(0, 0, 0), q(1, 0, 0), q(1, 0, 1), q(0, 0, 1)], [0, -1, 0], what);
    };
    face([[0, 0, 0, -.5, 0], [0, 0, 0, .5, 0], [0, 0, 0, .5, 1], [0, 0, 0, -.5, 1]], [0, 0, 1], GLASS);
    block([-1, -.5], [0, -.5], [0, 0], [0, 1], BESIDE); block([0, .5], [1, .5], [0, 0], [0, 1], BESIDE); block([-1, -.5], [1, .5], [0, 1], [1, 1], ABOVE); block([-1, -.5], [1, .5], [-1, 0], [0, 0], SILL);
    const shape = new THREE.BufferGeometry(); shape.setAttribute('position', new THREE.Float32BufferAttribute(spots, 3)); shape.setAttribute('normal', new THREE.Float32BufferAttribute(ways, 3)); shape.setAttribute('ends', new THREE.Float32BufferAttribute(ends, 2)); shape.setAttribute('part', new THREE.Float32BufferAttribute(part, 1)); shape.setIndex(index);
    const n = windows.shape[0], all = n + doors.shape[0], size = new Float32Array(all * 4), hours = new Float32Array(all * 4), frame = new Float32Array(all * 3), leaf = new Float32Array(all * 3), reveal = new Float32Array(all * 4), stone = colour(STONE), cloth = ['#cfc8b8', '#b9b4a8', '#d8d4ca', '#a59a88', '#8d949b'].map(q => colour(q));
    const m = new THREE.InstancedMesh(shape, glassMaterial(), all), place = new THREE.Matrix4(), right = new THREE.Vector3(), up = new THREE.Vector3(0, 1, 0), out = new THREE.Vector3(), luck = houses.map(h => world.random(h.id));
    for (let k = 0; k < all; k++) {
      const door = k >= n, q = door ? doors.subarray((k - n) * 8) : windows.subarray(k * 10), [x, y, z, nx, nz, w, h] = q, own = door ? q[7] : q[8], r = luck[own];
      out.set(nx, 0, nz); right.crossVectors(up, out); place.makeBasis(right, up, out).setPosition(x - mid[0], y - lowest, z - mid[1]); m.setMatrixAt(k, place);
      size.set([w, h, door ? DOOR : q[7], r()], k * 4); hours.set(lamp(r), k * 4); palette[own].trim.toArray(frame, k * 3); (door ? palette[own].door : cloth[r() * cloth.length | 0]).toArray(leaf, k * 3);
      const sort = door ? 0 : kindOfWall(houses[own].wall); (sort ? palette[own].wall : palette[own].trim).toArray(reveal, k * 4); reveal[k * 4 + 3] = sort;
    }
    for (const [name, a, w] of [['size', size, 4], ['hours', hours, 4], ['frame', frame, 3], ['leaf', leaf, 3], ['reveal', reveal, 4]]) shape.setAttribute(name, new THREE.InstancedBufferAttribute(a, w));
    m.frustumCulled = false; m.receiveShadow = true; return m;
  }
  function glassMaterial() {
    const m = new THREE.MeshStandardMaterial({ roughness: .6 }), sizes = Object.values(SIZES), list = (k, width) => `${width < 3 ? 'vec2' : 'vec3'}[3](${sizes.map(q => `vec${width}(${q[k].map(v => v.toFixed(3)).join()})`).join()})`, stone = colour(STONE).toArray().map(v => v.toFixed(4)).join();
    m.onBeforeCompile = s => {
      Object.assign(s.uniforms, uniforms);
      s.vertexShader = s.vertexShader.replace('#include <common>', `#include <common>
        attribute vec2 ends; attribute float part; attribute vec4 size, hours; attribute vec3 frame, leaf; attribute vec4 reveal; varying vec2 vAt; varying vec3 vEye, vOut, vSide; varying float vGlass, vTop; flat varying vec4 vSize, vHours, vReveal; flat varying vec3 vFrame, vLeaf;`)
        .replace('#include <begin_vertex>', `int wall = int(reveal.w + .5); vec2 beside = ${list(0, 2)}[wall]; vec3 above = ${list(1, 3)}[wall], sill = ${list(2, 3)}[wall];
        vec3 transformed = vec3(ends * size.xy, 0.) + (part == 1. ? vec3(0., 0., .012) : part == 2. ? vec3(position.x * beside.x, 0., position.z * beside.y) : position * (part == 3. ? above : sill)); transformed.z += size.z == 3. ? .03 : 0.;
        vAt = ends * size.xy + vec2(.5 * size.x, 0.); vGlass = part == 1. ? 1. : 0.; vTop = part == 4. ? normal.y : 0.; vSize = size; vHours = hours; vFrame = part > 2.5 && wall == 1 ? vec3(${stone}) : frame; vLeaf = leaf; vReveal = reveal;
        vec3 spot = (modelMatrix * instanceMatrix * vec4(transformed, 1.)).xyz; vEye = spot - cameraPosition; vOut = instanceMatrix[2].xyz; vSide = instanceMatrix[0].xyz;`);
      s.fragmentShader = s.fragmentShader.replace('#include <common>', `#include <common>
        varying vec2 vAt; varying vec3 vEye, vOut, vSide; varying float vGlass, vTop; flat varying vec4 vSize, vHours, vReveal; flat varying vec3 vFrame, vLeaf; uniform vec3 toLamp; vec3 facing; float sunny; uniform float dark, hour, grey, snow; uniform vec3 haze; vec3 shine; float smoothness;
        float bar(float v, float at, float half_) { float d = fwidth(v); return 1. - smoothstep(half_, half_ + d, abs(v - at)); }
        float inside(vec2 p, vec2 a, vec2 b) { vec2 d = fwidth(p), q = smoothstep(a - d, a, p) * (1. - smoothstep(b, b + d, p)); return q.x * q.y; }
        float between(float h, vec2 t) { return smoothstep(t.x, t.x + .03, h) * (1. - smoothstep(t.y, t.y + .03, h)); }`)
        .replace('#include <map_fragment>', `
        shine = vec3(0.); smoothness = .6; facing = vec3(0.); sunny = 1.; diffuseColor.rgb = mix(vFrame, vec3(.80, .83, .87), snow * step(.5, vTop));
        if (vGlass > .5) {
          // The glass lies ${DEEP} m behind the wall: follow the look to there, or to the side of the opening that it meets first
          vec2 s = vSize.xy; vec3 eye = normalize(vEye), go = vec3(dot(eye, vSide), eye.y, -dot(eye, vOut)), beam = vec3(dot(toLamp, vSide), toLamp.y, dot(toLamp, vOut)); go.z = max(go.z, .02); vec2 drift = go.xy / go.z, p = vAt + drift * ${DEEP.toFixed(2)}, past = max(max(-p, p - s), 0.) / max(abs(drift), 1e-4); float deep = clamp(${DEEP.toFixed(2)} - max(past.x, past.y), 0., ${DEEP.toFixed(2)});
          bool side = max(past.x, past.y) > 0.; vec2 meets = clamp(vAt + drift * deep, vec2(0.), s), lit = meets + beam.xy / max(beam.z, .03) * deep, soft = vec2(.004 + .06 * deep); // does the sun come past the edge of the wall?
          vec2 gate = smoothstep(-soft, soft, lit) * (1. - smoothstep(s - soft, s + soft, lit)); sunny = deep < .002 ? 1. : gate.x * gate.y; facing = !side ? vOut : past.x > past.y ? vSide * (p.x < 0. ? 1. : -1.) : vec3(0., p.y < 0. ? 1. : -1., 0.); p = meets;
          float luck = vSize.w, glass = 1.; int sort = int(vSize.z + .5); vec3 solid = vFrame;
          if (sort == 0) glass = 1. - max(bar(p.y, .5 * s.y, .028), s.x > 1.25 ? bar(p.x, .5 * s.x, .045) : 0.);
          else if (sort == 1) glass = 1. - max(bar(p.y, .28 * s.y, .022), s.x > 1.1 ? bar(p.x, .5 * s.x, .022) : 0.);
          else if (sort == 2) glass = 1. - bar(p.x, .5 * s.x, .03);
          else { // a door: two panels, and three panes above
            float row = inside(p, vec2(.18, 1.42), vec2(s.x - .18, 1.88)), posts = max(bar(p.x, .5 * s.x - .11, .016), bar(p.x, .5 * s.x + .11, .016)); glass = row * (1. - posts);
            float groove = 0.; for (int k = 0; k < 2; k++) { vec2 a = vec2(.15, k == 0 ? .2 : .78), b = vec2(s.x - .15, k == 0 ? .66 : 1.3); groove += inside(p, a, b) - inside(p, a + .025, b - .025); }
            solid = vLeaf * (1. - .45 * groove); float knob = 1. - smoothstep(.028, .034, length(p - vec2(s.x - .09, 1.))); solid = mix(solid, vec3(.55, .50, .40), knob); smoothness = mix(.5, .25, knob);
          }
          if (sort != 3) glass *= inside(p, vec2(.045), s - .045); // the frame that holds the panes
          // The room behind: where a look through the pane meets its walls
          vec3 room = vec3(s.x + 1.6, 2.7, 3.6), start = vec3(p.x + .8, p.y + (sort == 3 ? 0. : .8), 0.);
          vec3 reach = (mix(vec3(0.), room, step(vec3(0.), go)) - start) / (abs(go) + 1e-4) * sign(go); float far = min(reach.x, min(reach.y, reach.z)); vec3 hit = start + go * far;
          vec3 wall = mix(vec3(.46, .42, .36), vec3(.36, .40, .42), step(.5, fract(luck * 13.7))); if (far == reach.y) wall = go.y > 0. ? vec3(.62) : vec3(.22, .15, .10); float corner = .55 + .45 * smoothstep(0., .5, min(min(hit.x, room.x - hit.x), min(hit.y, room.y - hit.y)));
          float picture = far == reach.z ? inside(hit.xy, vec2(.3 * room.x, 1.2), vec2(.3 * room.x + .7, 1.75)) + step(hit.y, .8) * step(.45 * room.x, hit.x) : 0.; wall = mix(wall, vec3(.16, .13, .11), .7 * min(picture, 1.)); wall *= corner;
          float day = .05 + .16 * exp(-.7 * hit.z), cloth = 0., way = fract(luck * 7.31), fold = .93; // curtains at the sides, a roller blind, slats, thin cloth over all, or nothing; drawn as far as the people there like
          if (sort != 3) {
            float drawn = fract(luck * 17.), edge2 = s.y * (drawn < .2 ? .06 : 1. - drawn), down = smoothstep(edge2, edge2 + .012, p.y), rail = bar(p.y, edge2 + .012, .014);
            if (way < .26) { float w = s.x * (.12 + .3 * drawn * drawn); cloth = 1. - smoothstep(w, w + .01, min(p.x, s.x - p.x)); fold = .78 + .22 * sin(p.x * 62. + 2. * sin(luck * 50.)); }
            else if (way < .50) { cloth = down; fold = .95 - .25 * rail; }
            else if (way < .74) { float v = p.y / .042, far2 = fwidth(v), tilt = .25 + .6 * fract(luck * 23.); cloth = down * mix(1. - tilt * .55 * smoothstep(.5, .6, fract(v)), 1. - tilt * .25, smoothstep(.2, .7, far2)); fold = .84 + .16 * mix(fract(v) * 2., 1., smoothstep(.2, .7, far2)) - .2 * rail; }
            else if (way < .84) { cloth = .62; fold = .95 + .05 * sin(p.x * 45. + luck * 9.); }
          }
          float lamp = max(between(hour, vHours.xy), between(hour, vHours.zw)) * smoothstep(.3, .75, dark); vec3 warm = mix(vec3(1., .66, .34), vec3(1., .84, .62), fract(luck * 5.3)) * (.75 + .6 * fract(luck * 3.1));
          vec3 behind = mix(wall * day, vLeaf * fold * (.20 + .16 * sunny * step(0., beam.z)), cloth) * (1. - dark) * mix(1., .75, grey);
          behind += lamp * warm * mix(wall * (1.5 + 1.2 * smoothstep(3.6, 0., length(hit - vec3(.5 * room.x, 2.3, 1.8)))), vLeaf * fold * .9, cloth);
          // The sky, or the ground, in the glass; old panes are not quite flat
          vec3 back = reflect(eye, normalize(vOut + .012 * vec3(sin(p.y * 5. + luck * 40.), sin(p.x * 6. + luck * 90.), cos(p.y * 4.)))); vec3 air = mix(haze, mix(vec3(.20, .38, .72), haze * .8, grey), smoothstep(0., .7, back.y)), land = vec3(.13, .14, .11);
          float mirror = .11 + .89 * pow(1. - clamp(-dot(eye, vOut), 0., 1.), 4.); vec3 seen = mix(land, air, smoothstep(-.06, .05, back.y)) * mix(1., .03, dark);
          float shade = 1. - .3 * (1. - smoothstep(0., .07, min(s.y - p.y, min(p.x, s.x - p.x)))); // the wall's shade on the pane
          shine = glass * shade * mix(behind, seen, mirror); diffuseColor.rgb = mix(solid, vec3(.01), glass) * mix(.78, 1., shade); smoothness = mix(smoothness, .06, glass);
          if (side) { shine = vec3(0.); smoothness = .9; diffuseColor.rgb = vReveal.rgb * mix(1., .62, deep / ${DEEP.toFixed(2)}); }
        }`)
        .replace('#include <roughnessmap_fragment>', 'float roughnessFactor = smoothness;')
        .replace('#include <normal_fragment_maps>', '#include <normal_fragment_maps>\nif (vGlass > .5) normal = normalize((viewMatrix * vec4(facing, 0.)).xyz);')
        .replace('#include <lights_fragment_end>', '#include <lights_fragment_end>\nreflectedLight.directDiffuse *= mix(sunny, 1., dark); reflectedLight.directSpecular *= mix(sunny, 1., dark);')
        .replace('#include <emissivemap_fragment>', 'totalEmissiveRadiance += shine;');
    };
    return m;
  }

  // Real house numbers, on small plates beside the doors
  function numbers(houses) {
    const all = houses.flatMap(h => h.numbers); if (!all.length || typeof document === 'undefined') return null;
    const rows = Math.ceil(all.length / 4), paper = document.createElement('canvas'); paper.width = 1024; paper.height = rows * 112; const pen = paper.getContext('2d'), spots = [], ways = [], at = [], index = [];
    pen.fillStyle = '#23282c'; pen.fillRect(0, 0, paper.width, paper.height); pen.fillStyle = '#e9e5da'; pen.textAlign = 'center'; pen.textBaseline = 'middle'; pen.font = '600 84px Georgia, serif';
    all.forEach(([text, x, y, z, nx, nz], k) => {
      const col = k % 4, row = k / 4 | 0, half = .17; pen.fillText(text, col * 256 + 128, row * 112 + 60, 236);
      for (const [a, b] of [[-1, 0], [1, 0], [1, 1], [-1, 1]]) { spots.push(x + nz * a * half + nx * .05 - mid[0], y + b * .15 - lowest, z - nx * a * half + nz * .05 - mid[1]); ways.push(nx, 0, nz); at.push((col + (a + 1) / 2) / 4, 1 - (row + 1 - b) / rows); } const o = k * 4; index.push(o, o + 1, o + 2, o, o + 2, o + 3);
    });
    const shape = new THREE.BufferGeometry(); shape.setAttribute('position', new THREE.Float32BufferAttribute(spots, 3)); shape.setAttribute('normal', new THREE.Float32BufferAttribute(ways, 3)); shape.setAttribute('uv', new THREE.Float32BufferAttribute(at, 2)); shape.setIndex(index);
    const picture = new THREE.CanvasTexture(paper); picture.colorSpace = THREE.SRGBColorSpace; picture.anisotropy = 8; return new THREE.Mesh(shape, new THREE.MeshStandardMaterial({ map: picture, roughness: .5 }));
  }

  paint(plain);
  return { mesh, looks, tint, plain, dress, tick, uniforms };
}
