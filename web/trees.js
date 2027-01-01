// Trees: our height, crown and trunk; the shape is made up.
export function plants(world) {
  const { THREE, scene, meta, phone, random, put, up, snowy } = world;
  const leaf = document.createElement('canvas'); leaf.width = leaf.height = 256; const d = leaf.getContext('2d'), r0 = random(7);
  for (let k = 0; k < 330; k++) { const a = r0() * 6.283, r = 116 * Math.sqrt(r0()), s = 6 + 6 * r0(), v = 175 + 80 * r0(); d.save(); d.translate(128 + r * Math.cos(a), 128 + r * Math.sin(a)); d.rotate(r0() * 6.283); d.fillStyle = `rgb(${v},${v},${v})`; d.beginPath(); d.ellipse(0, 0, s, s * .48, 0, 0, 6.283); d.fill(); d.restore(); }
  const map = new THREE.CanvasTexture(leaf); map.colorSpace = THREE.SRGBColorSpace; map.anisotropy = 4;
  const sheet = new THREE.MeshStandardMaterial({ map, alphaTest: .45, side: THREE.DoubleSide, roughness: .85 });
  // Leaves catch light as one round crown, not as flat cards
  sheet.onBeforeCompile = s => { s.vertexShader = s.vertexShader.replace('#include <common>', '#include <common>\nattribute vec3 round;').replace('#include <defaultnormal_vertex>', 'vec3 transformedNormal = normalMatrix * round;'); s.fragmentShader = s.fragmentShader.replace('#include <normal_fragment_begin>', 'vec3 normal = normalize(vNormal), nonPerturbedNormal = normal; float faceDirection = 1.;'); };
  const twig = document.createElement('canvas'); twig.width = twig.height = 256; const e = twig.getContext('2d'), r1 = random(9); e.strokeStyle = '#fff'; e.lineCap = 'round';
  const grow = (x, y, a, long, thick) => { const u = x + Math.cos(a) * long, v = y + Math.sin(a) * long; e.lineWidth = thick; e.beginPath(); e.moveTo(x, y); e.lineTo(u, v); e.stroke(); if (long > 11) for (const d of [-.42, .42]) grow(u, v, a + d + (r1() - .5) * .6, long * (.68 + .18 * r1()), Math.max(2, thick * .7)); };
  for (let k = 0; k < 3; k++) grow(128, 128, k * 2.09 + r1(), 46, 5);
  const twigMap = new THREE.CanvasTexture(twig); twigMap.anisotropy = 4; const bare = new THREE.MeshStandardMaterial({ map: twigMap, alphaTest: .3, side: THREE.DoubleSide, roughness: 1, color: '#6a5a4c' });
  const cards = [], round = [], owner = [], wood = [], o = new THREE.Object3D(), y = new THREE.Vector3(0, 1, 0);
  const limb = (a, b, r1, r2) => { const v = b.clone().sub(a), g = new THREE.CylinderGeometry(r2, r1, v.length(), 7, 1, true).translate(0, v.length() / 2, 0).applyQuaternion(new THREE.Quaternion().setFromUnitVectors(y, v.clone().normalize())).translate(a.x, a.y, a.z).toNonIndexed(); wood.push(g); };
  meta.trees.forEach((t, k) => {
    const r = random(k + 11), foot = put(t.x, up(t.x, t.z), t.z), low = t.height * (t.conifer ? .12 : .28), tall = t.height - low, wide = t.crown_m / 2, size = Math.min(.95, Math.max(.35, wide * .42)), trunk = t.trunk_m / 2;
    const top = foot.clone().add(new THREE.Vector3(0, low + tall * (t.conifer ? .95 : .55), 0)); limb(foot.clone().setY(foot.y - .2), top, trunk, trunk * .35);
    const count = Math.round(Math.min(phone ? 320 : 800, Math.max(90, 12 * (wide * wide + wide * tall) / (size * size))));
    for (let c = 0; c < count; c++) {
      const a = r() * 6.283, v = r() * 2 - 1, s = Math.cbrt(.25 + .75 * r()); let dx, dy, dz;
      if (t.conifer) { const f = 1 - Math.sqrt(r()); dy = f; const q = (1 - f) * Math.sqrt(.3 + .7 * r()); dx = q * Math.cos(a); dz = q * Math.sin(a); } else { const q = Math.sqrt(1 - v * v) * s; dx = q * Math.cos(a); dz = q * Math.sin(a); dy = (v * s + 1) / 2; }
      const reach = Math.max(wide - size * .5, .05), high = Math.max(tall - size, .1); // whole cards stay inside the recorded size
      o.position.set(foot.x + dx * reach, foot.y + low + size / 2 + dy * high, foot.z + dz * reach); o.rotation.set(r() * 6.283, r() * 6.283, r() * 6.283); o.scale.setScalar(size * (.75 + .25 * r())); o.updateMatrix();
      cards.push(o.matrix.clone()); const q = new THREE.Vector3(dx, (t.conifer ? .35 : (dy * 2 - 1)) + .25, dz).normalize(); round.push([q.x, q.y, q.z]); owner.push(k);
    }
    if (!t.conifer) for (let c = 0; c < 7; c++) { const a = c * 2.4 + r(), from = foot.clone().lerp(top, .5 + .06 * c); limb(from, new THREE.Vector3(foot.x + Math.cos(a) * wide * .62, foot.y + low + tall * (.35 + .5 * r()), foot.z + Math.sin(a) * wide * .62), trunk * .4, trunk * .1); }
  });
  const crown = (which, material, thin = 1) => { // the leaf cards of some trees as one thing to draw
    const mine = owner.map((k, i) => i).filter(i => i % thin === 0 && which(meta.trees[owner[i]])), g = new THREE.PlaneGeometry(1, 1); g.setAttribute('round', new THREE.InstancedBufferAttribute(new Float32Array(mine.flatMap(i => round[i])), 3));
    const mesh = new THREE.InstancedMesh(g, material, mine.length); mine.forEach((i, c) => mesh.setMatrixAt(c, cards[i])); mesh.castShadow = mesh.receiveShadow = true; mesh.frustumCulled = false; scene.add(mesh); return { mesh, mine };
  };
  const green = crown(t => t.evergreen, sheet), leaves = crown(t => !t.evergreen, sheet), twigs = crown(t => !t.evergreen, bare, 2); // in winter most trees are bare
  const parts = { position: [], normal: [] }; for (const w of wood) for (const k in parts) parts[k].push(w.attributes[k].array);
  const stems = new THREE.BufferGeometry(); for (const k in parts) { const all = new Float32Array(parts[k].reduce((s, a) => s + a.length, 0)); let f = 0; for (const a of parts[k]) { all.set(a, f); f += a.length; } stems.setAttribute(k, new THREE.BufferAttribute(all, 3)); }
  const trunks = new THREE.Mesh(stems, new THREE.MeshStandardMaterial({ color: '#5b4a3c', roughness: 1 })); trunks.castShadow = trunks.receiveShadow = true; scene.add(trunks);
  const paintTrees = by => { const c = new THREE.Color(); for (const { mesh, mine } of [green, leaves, twigs]) { mine.forEach((i, k) => { c.set('#ffffff'); if (mesh !== twigs.mesh || by !== natural) by(c, meta.trees[owner[i]], i); mesh.setColorAt(k, c); }); mesh.instanceColor.needsUpdate = true; } };
  const cold = new THREE.Color(.80, .83, .87), natural = (c, t, i) => { const v = (i * 7919 % 97) / 97; t.evergreen ? c.setRGB(.045 + .02 * v, .10 + .035 * v, .04) : c.setRGB(.12 + .07 * v, .22 + .07 * v, .05 + .02 * v); if (snowy() && t.evergreen) c.lerp(cold, .8 * Math.max(0, Math.min(1, (round[i][1] - (t.conifer ? .55 : .3)) * 2.2))); }; // snow on what faces up
  const dress = () => { leaves.mesh.visible = !snowy(); twigs.mesh.visible = snowy(); };
  dress(); return { crowns: [green.mesh, leaves.mesh, twigs.mesh], trunks, paint: paintTrees, natural, dress };
}
