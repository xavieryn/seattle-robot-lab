// Sun, sky and haze.
import { Sky } from './vendor/three/addons/Sky.js';

export function sky(world) {
  const { THREE, scene, renderer, meta, haze, state, phone, snowy } = world;
  const toSun = new THREE.Vector3(), light = new THREE.DirectionalLight(), wide = 122, fill = new THREE.HemisphereLight();
  light.castShadow = true; light.shadow.mapSize.setScalar(phone ? 2048 : 4096);
  Object.assign(light.shadow.camera, { left: -wide, right: wide, top: wide, bottom: -wide, near: 100, far: 500 }); light.shadow.normalBias = .06; light.shadow.bias = -.0004;
  scene.add(light, light.target, fill);
  const dome = new Sky(); dome.scale.setScalar(5000); scene.add(dome);
  for (const [k, v] of Object.entries({ rayleigh: 1.1, mieCoefficient: .004, mieDirectionalG: .8, cloudCoverage: .25, cloudDensity: .3 })) if (dome.material.uniforms[k]) dome.material.uniforms[k].value = v;
  const airs = {}, prefilter = new THREE.PMREMGenerator(renderer);
  function air() { // sun and sky for the season: half past three in July, or midday in January; or clouds, with no sun and no shadows
    const cloudy = state.weather === 'overcast', name = cloudy ? 'cloud' : state.season, cold = snowy(); toSun.set(...meta.sun[state.season]);
    light.position.copy(toSun).multiplyScalar(300); light.color.set(cold ? '#ffe6c8' : '#ffedd2'); light.intensity = cloudy ? 0 : cold ? 4.6 : 5.2; light.castShadow = !cloudy; light.shadow.normalBias = cold ? .2 : .06; // a low sun needs more
    fill.color.set(cloudy ? '#e8ecef' : cold ? '#d3e0f0' : '#dfe6ea'); fill.groundColor.set(cold ? '#a9adb3' : '#7d7768'); fill.intensity = cloudy ? 2.6 : cold ? 1.25 : 1.5;
    haze.set(cloudy ? '#cfd4d8' : cold ? '#e2e7ea' : '#dbe4e6'); scene.background = haze; dome.visible = !cloudy; dome.material.uniforms.sunPosition.value.copy(toSun);
    if (!airs[name]) { // light from the sky, once for each, without the sun's disc: the lamp above is the sun
      const only = new THREE.Scene(), disc = dome.material.uniforms.showSunDisc, floor = new THREE.Mesh(new THREE.CircleGeometry(4000, 32).rotateX(-Math.PI / 2).translate(0, -40, 0), new THREE.MeshBasicMaterial({ color: '#5d6358' }));
      if (disc) disc.value = 0; only.background = new THREE.Color('#c4cace'); if (!cloudy) only.add(dome); only.add(floor); airs[name] = prefilter.fromScene(only, 0, 1, 10000).texture; scene.add(dome); if (disc) disc.value = 1;
    }
    scene.environment = airs[name]; scene.environmentIntensity = .3; renderer.shadowMap.needsUpdate = true;
  }
  return { dress: air };
}
