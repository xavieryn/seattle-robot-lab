// Buildings: outlines from the city, roofs from the laser.
export function buildings(world, solidFile) {
  const { THREE, scene, meta, colour, snowy, lowest, mid } = world;
  const c = meta.solid.triangles * 3, raw = new Uint16Array(solidFile.buffer, 0, c * 3), kind = solidFile.subarray(c * 6), p = new Float32Array(c * 3), [lx, ly, lz] = meta.solid.low;
  for (let k = 0; k < c; k++) { p[k * 3] = raw[k * 3] * meta.solid.size + lx - mid[0]; p[k * 3 + 1] = raw[k * 3 + 1] * meta.solid.size + ly - lowest; p[k * 3 + 2] = raw[k * 3 + 2] * meta.solid.size + lz - mid[1]; }
  const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.BufferAttribute(p, 3)); g.setAttribute('color', new THREE.BufferAttribute(new Float32Array(c * 3), 3)); g.computeVertexNormals();
  const mesh = new THREE.Mesh(g, new THREE.MeshStandardMaterial({ vertexColors: true, roughness: .92, side: THREE.DoubleSide })); mesh.castShadow = mesh.receiveShadow = true; scene.add(mesh);
  const tint = (by, white) => { const q = g.attributes.color; for (let k = 0; k < c; k++) { const v = kind[k / 3 | 0], t = white && v & 4 ? white : by[v & 3]; q.setXYZ(k, t.r, t.g, t.b); } q.needsUpdate = true; };
  const plain = [colour('#77736e'), colour('#77736e'), colour('#ddd5c8')], white = new THREE.Color(.80, .83, .87);
  const dress = () => tint(plain, snowy() ? white : null);
  tint(plain);
  return { mesh, tint, plain, dress };
}
