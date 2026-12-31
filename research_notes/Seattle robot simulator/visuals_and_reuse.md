# Visuals and reuse

Checked 2026-12-31. Spot: 47.6275, -122.3545, box 160 x 160 m. "Opened" = page or API answer read. "Summary only" = search summary, not opened. No assets downloaded.

## 1. Real imagery for this spot

| Source | Coverage here | Resolution / date | Licence | Publish derived textures? |
|---|---|---|---|---|
| **KartaView seq. 11411401** | **44 360-degree photos inside the box**, spanning E -68..+77 m, N -79..+79 m, about 16 m apart (API queried) | API fields say 2560x1440 but the `imageProcUrl` file is **13000x6500** equirectangular; KartaCam 360; shot 2023-04-26 (uploaded 2025) | CC BY-SA 4.0 (see note) | Yes, with credit; adapted textures must also be CC BY-SA 4.0 |
| **NOAA NGS 2018 Seattle ortho** | Tile 547500e5275000n exists in the file list; pixels over the block not viewed (flight lines planned for shoreline) | 0.50 m, 2018-09-02 | Access constraints "None"; US federal work | Yes (credit NOAA) |
| **USGS/USDA NAIP** | Yes (Planetary Computer STAC returns quads at this point) | 0.6 m, 2023-10-07 and 2019-10-11; 1 m 2011-2017 | Public domain (USDA) - licence page not opened | Yes |
| Panoramax | None within 500 m. Nearest 539 m; hundreds of 360s (5760x2880, 2025-26) within 900 m | - | CC BY-SA 4.0 | Yes, but not of our block |
| Wikimedia Commons | 160 m box: 1 photo (`Cherry-blossems-Queen-Anne-Seattle-WA.jpg`, 2448x3264, 2017-05-05, CC BY-SA 4.0). Also 120 Prospect St photos about 154 m N | - | per file | Yes, per file licence |
| Mapillary (via Commons uploads) | Commons holds uwrapid sequences nearest **169 m** away (2020-2021); none in the box | - | CC BY-SA 4.0 | Yes |
| Mapillary (direct) | **Not checked**: API needs an account token. Likely coverage, unverified | - | CC BY-SA 4.0 (from memory, not opened) | - |
| King County 2023 aerial (3 in) | Covers it, but **not allowed** | - | "Access to this dataset is constrained by the relevant EagleView Technologies license agreement" | **No**. The map server also rejected our request; not retried |
| King County Assessor building photos | Not checked per parcel | current eReal Property photos; historical 1937-72 record cards at Puget Sound Regional Archives (order by parcel) | No reuse licence found | **Treat as not allowed** until the county says otherwise. Use only to look at |

Links
- KartaView API: https://api.kartaview.org/2.0/photo/?sequenceId=11411401&itemsPerPage=150&page=1 (opened). `itemsPerPage` max 150. Radius search returns only one hit per area, so page the sequence. Full-size field: `fileurlProc` (equirectangular "wrapped_proc"). Faces and plates marked auto-blurred.
- KartaView licence: see note under this list.
- NOAA: https://www.fisheries.noaa.gov/inport/item/54994 (opened) ; files https://coastalimagery.blob.core.windows.net/digitalcoast/SeattleWA_RGB_2018_8647/index.html (opened; whole set 2.4 GB, only one tile needed)
- NAIP: https://planetarycomputer.microsoft.com/api/stac/v1/search?collections=naip&bbox=-122.3546,47.6274,-122.3544,47.6276 (opened); service https://imagery.nationalmap.gov/arcgis/rest/services/USGSNAIPImagery/ImageServer (opened)
- Panoramax: https://api.panoramax.xyz/api/search (opened)
- King County EagleView constraint: ArcGIS Online item "King County Aerial 2023" (opened via https://www.arcgis.com/sharing/rest/search)

**Checked by the orchestrator, 2026-12-31 (replaces the notes below on licence and resolution).** KartaView's own terms, read in a browser: images are CC BY-SA 4.0, "free to copy, distribute, transmit and adapt", with the credit "© Grab and KartaView Contributors" (https://kartaview.org/terms, section 4). The full image is 13000 x 6500, not 2560 x 1440: use the `imageProcUrl` field, since `storage13` addresses time out. That is about 36 px per degree, or 5 mm per pixel at 10 m. The picture covers a band of about 85 degrees up and down; sky above and road below are black, and the car's roof is visible. Stored `gpsAccuracy` is 0 and headings look rounded, so poses must be solved. One photo was viewed.

KartaView licence, earlier note: **secondary source only.** The OpenStreetMap wiki (opened) says images are CC BY-SA 4.0: https://wiki.openstreetmap.org/wiki/KartaView . KartaView's own https://kartaview.org/terms loads empty without a browser, so its clauses are unread. ShareAlike means textures made from these photos must be published under the same licence; where quality is equal, prefer a source without that condition (NOAA, NAIP, CC0 materials).

Recommendation: use the 44 KartaView panoramas as facade, pavement and street-furniture reference and as projection textures; keep every derived texture in its own folder under CC BY-SA 4.0 with credit, so ShareAlike does not spread to code. Late April gives blossom and young leaves, no snow. Camera is at road level, so upper floors are seen at an angle. The 13000 px version is about 36 px per degree (about 5 mm per pixel at 10 m, before blur and compression); use it. Content covers only about +42 to -40 degrees of latitude (black above and below), so tall walls close to the road are cut off.

## 2. Ready assets

Sizes: Poly Haven = 1k glTF with textures (API). Sketchfab = glb/gltf archive size and licence as returned by its public search API (model page not opened; download needs a Sketchfab account). Car models may carry real brand trademarks; prefer generic ones.

### Materials (all CC0, opened licence pages)
- Poly Haven https://polyhaven.com/license : `asphalt_01..07`, `clean_asphalt`, `worn_asphalt`, `asphalt_snow`, `snow_01..05`, `snow_floor`, `concrete_pavement(_02,_03)`, `concrete_pavers(_02,_03)`, `leafy_grass`, `grass_ground`, `sparse_grass`, `withered_grass`. Link pattern https://polyhaven.com/a/<name>
- ambientCG https://docs.ambientcg.com/license/ : `Snow004..015`, `Asphalt025C/031/033`, `Road007..015` (with markings), `Concrete031..049`, `Grass001..008`. Link pattern https://ambientcg.com/view?id=<name>

### Trees
| Item | Licence | Size | Link | Note |
|---|---|---|---|---|
| **EZ-Tree** generator | MIT (repo page opened) | code; leaf PNGs in repo | https://github.com/dgreenheck/ez-tree | Presets only ash, aspen, oak, pine, bush, trellis. Cherry, maple, dogwood, hawthorn, magnolia need our own parameters and leaf cards. Bare = leaf count 0. Has LOD generation (summary only) |
| three.js `TreeGenerator` addon | MIT (three.js) | code | https://threejs.org/docs/pages/TreeGenerator.html | Branches only, seeded, made for instancing. Good bare tree |
| Japanese Maple | CC BY | 16 MB, 40k tris | https://sketchfab.com/3d-models/none-b6eb627413ed40fdb8b0a1e1c9038fa9 | |
| Japanese Maple | CC BY | 9.5 MB, 54k | https://sketchfab.com/3d-models/none-003c6ab20e644655ba36fe54cb04765b | |
| Cherry Blossom (Sakura) Realistic | CC BY | 27.5 MB, 284k | https://sketchfab.com/3d-models/none-6c70f11081e4438b878f4c007a48ab65 | Too heavy without LOD |
| Poly Haven `tree_small_02` | CC0 | **101 MB** | https://polyhaven.com/a/tree_small_02 | Photoreal, only as source for baked impostors |
| Vinish.Dev animated trees (cherry, oak, red maple) | CC BY 4.0 | not checked | https://vinish.dev/free-3d-models/premium-living-trees | Summary only |

No usable CC0/CC BY dogwood, hawthorn or magnolia found. Generate them.

### Cars
| Item | Licence | Size | Link |
|---|---|---|---|
| **Generic passenger car pack** (first choice: unbranded, 2442 likes) | CC BY | 27 MB, 69k tris for the pack | https://sketchfab.com/3d-models/none-20f9af9b8a404d5cb022ac6fe87f21f5 |
| Generic Cars Kit | CC BY | 5.8 MB, 94k | https://sketchfab.com/3d-models/none-e7bd96dc1db64649bc4a9965a9215c00 |
| Generic Sedan Car | CC BY | 45 MB, 113k | https://sketchfab.com/3d-models/none-58c33766470d46e7b2aed542650494e5 |
| Lowpoly Generic SUV | CC BY | 17 MB, 8k | https://sketchfab.com/3d-models/none-edc994ad28ed438cb365c0e0389ac177 |
| Toyota Prius 2020 (branded) | CC BY | 18 MB, 180k | https://sketchfab.com/3d-models/none-ad0d925cb51040798d96f166db8c7f80 |
| 2022 Subaru Outback (branded) | CC BY | 52 MB, 484k | https://sketchfab.com/3d-models/none-a44abee6689e429881209fc6299f505c |
| Kenney Car Kit, 45 models | CC0 (opened) | small, stylised: not realistic | https://kenney.nl/assets/car-kit |
| Small price car | CC BY | 23 MB, 42k tris | https://sketchfab.com/3d-models/none-67c84e4d30ae42fda22c0a0c7526df26 |
| Ford Focus Sedan | CC BY | 35 MB, 805k (decimate) | https://sketchfab.com/3d-models/none-9bc5e9e5edd5487f97d8501a22c3c8b5 |
| Dodge Ram 2500 | CC BY | 31 MB, 146k | https://sketchfab.com/3d-models/none-b4259af6d85d472b8fde9517bcd38154 |
| Realistic Pickup Lowpoly | CC BY | 16 MB, 26k | https://sketchfab.com/3d-models/none-ae1b1715dcd940de8064af5159fe1266 |
| Poly Haven `covered_car` (parked, under a tarp) | CC0 | 2.3 MB | https://polyhaven.com/a/covered_car |

Visual quality of the generic packs is not verified (previews not viewed): check them before adopting. Branded models may be extracted from games, so a CC label on them is not reliable; use generic ones. No CC0 realistic modern car set found.

### People
| Item | Licence | Note | Link |
|---|---|---|---|
| **Microsoft Rocketbox**, 115 rigged realistic adults and children, with animations | MIT (GitHub API: spdx MIT; page opened) | FBX, needs conversion to glb and texture downsizing; repo about 4 GB, take 8-12 avatars; repo archived | https://github.com/microsoft/Microsoft-Rocketbox |
| Quaternius Universal Animation Library, 120+ clips | CC0 (licence not shown in text we read; summary/memory, confirm) | retargetable humanoid | https://quaternius.com/packs/universalanimationlibrary.html |

Rocketbox avatars have no winter coats as a set; recolour or choose long-sleeve ones for snow. Mixamo is not CC0/CC BY (Adobe terms restrict sharing raw files), so avoid committing it to a public repo (from memory, not opened).

### Delivery robot
No CC0 or CC BY sidewalk delivery robot found (web search and Sketchfab licence-filtered search both empty; hits were paid/royalty-free). **Model our own** from boxes and wheels; do not copy Starship's design or logo.

### Street furniture
| Item | Licence | Size |
|---|---|---|
| Poly Haven `fire_hydrant` | CC0 | 5.5 MB |
| Poly Haven `painted_wooden_bench` | CC0 | 2.0 MB |
| Poly Haven `street_lamp_01`, `_02` | CC0 | 2.2 MB |
| Poly Haven `modular_electricity_poles` (Queen Anne has overhead wires) | CC0 | 12.4 MB |
| Poly Haven `metal_trash_can`, `water_manhole_cover`, `modular_street_seating` | CC0 | not measured |
| Sketchfab "Street decor pack" | CC BY | 7.7 MB, 12k tris, https://sketchfab.com/3d-models/none-a31c171ad9d847dc94b6efb5d5d7b169 |

Poly Haven links: https://polyhaven.com/a/<name>. US-style signs and hydrants may need repainting to Seattle colours.

## 3. three.js techniques and open code

Licences from the GitHub API (checked). Demo pages marked 200 = URL responds; behaviour not tested.

| Need | What to use | Licence | Demo / link |
|---|---|---|---|
| Snow that keeps tracks | **GroundsJS**: snow/mud/sand surfaces that take footprints and wheel sweeps (description; summary only for wheels) | Apache-2.0 | https://github.com/maxliebscher/groundsjs (new, 107 stars) |
| Snow track technique | Stamp a capsule per wheel into a render target (R depth, G berm, B packed, MAX blend); displace ground vertices by it | Skigame and snow-patrol repos have **no licence**: idea only, copy no code | https://github.com/adamknowsball/Skigame (summary only) |
| Snow on roofs, cars, branches | Our own: in the material, mix in snow by `smoothstep` of world normal y, offset vertices along y by 5 cm on up faces, mask under canopy with a top-down depth render | own code | technique from memory |
| Falling snow | three.js `webgpu_compute_particles_snow` | MIT | https://threejs.org/examples/webgpu_compute_particles_snow.html |
| Wet ground | Wetness mask: darken albedo, drop roughness, flat normal in puddles; add reflection only in puddles (`webgpu_reflection_roughness`) | MIT | https://threejs.org/examples/webgpu_reflection_roughness.html ; method write-up https://seblagarde.wordpress.com/2012/12/10/observe-rainy-world/ (summary only) |
| Sun position by date and latitude | **SunCalc** | BSD-2-Clause | https://github.com/mourner/suncalc |
| Physical sky, aerial haze | **@takram/three-atmosphere** (date + ECEF position to sun and sky); simpler: `webgl_shaders_sky` | MIT | https://github.com/takram-design-engineering/three-geospatial ; https://threejs.org/examples/webgl_shaders_sky.html |
| Sharp shadows over 160 m | `webgl_shadowmap_csm` (built-in CSM addon) | MIT | https://threejs.org/examples/webgl_shadowmap_csm.html |
| Ambient occlusion, live | **N8AO**; or three's GTAO (`webgpu_postprocessing_ao`) | CC0 / MIT | https://github.com/N8python/n8ao |
| Baked light | **three-gpu-pathtracer** to bake, or bake in Blender into a second UV set | MIT | https://github.com/gkjohnson/three-gpu-pathtracer |
| Instanced trees with culling and LOD | **@three.ez/instanced-mesh** (per-instance frustum culling, BVH, LOD); built-in `BatchedMesh` | MIT | https://github.com/agargaro/instanced-mesh ; https://threejs.org/examples/webgl_batch_lod_bvh.html |
| Walking crowd | `webgpu_skinning_instancing`; for WebGL, vertex animation textures | MIT | https://threejs.org/examples/webgpu_skinning_instancing.html |
| Traffic | InstancedMesh along centreline splines, simple car-following; no library needed | own | - |
| Far trees | Octahedral impostors baked from the near model | own / from memory | - |

Choose WebGL or WebGPU renderer first: the `webgpu_*` examples and TSL materials do not drop into `WebGLRenderer`; N8AO and `webgl_*` examples are WebGL.

## 4. Best-looking city scenes in a browser, and why

| Scene | What makes it look real | Reuse |
|---|---|---|
| **Streets GL** https://streets.gl (repo page opened) | Atmosphere with aerial perspective, deferred PBR, TAA, SSAO, screen-space reflections, bloom, time of day, OSM buildings and roads | MIT code: https://github.com/StrandedKitty/streets-gl . Closest match to our problem; read its atmosphere and post chain. Facades are generic, so not photoreal up close |
| **Belle Oaks** (opened) https://discourse.threejs.org/t/belle-oaks-an-8-gb-district-rebuilt-as-a-13-mb-3d-map-with-baked-light/97586 | All light baked in Blender Cycles into textures; simple boxes with protruding balconies; 13 MB, about 51k triangles, 13 meshes; 4096 px bakes for facades and ground. Lesson: they dropped decimation and remodelled simply | Method only |
| Zippy Town (summary only) https://discourse.threejs.org/t/title-zippy-town-a-toy-city-with-live-traffic-day-night-lighting-and-a-scroll-driven-camera/94955 | Day and night Cycles lightmaps blended in a shader; cars take brightness from baked road samples | Method only |

Takeaways: (1) bake sun, sky and AO for static geometry, one bake per season; (2) contact shadows/AO under cars, people, curbs, trees; (3) haze with distance; (4) filmic tone mapping and temporal anti-aliasing; (5) roughness variation and decals (cracks, patches, lane paint, leaves) so no surface is uniform; (6) small clutter: wires, poles, bins, hydrants, signs. (4)-(6) are general practice, not from a source.

## 5. Data-driven facades with what we have

| Method | Inputs | Licence / tool | Label |
|---|---|---|---|
| **A. Projective texturing from KartaView 360s**: pose each panorama (GPS + heading, then refine by hand against building corners), cast each wall quad into it, bake to a texture atlas; mask cars and trees | our LiDAR walls + 44 photos | own code; textures CC BY-SA 4.0 | **real** where seen |
| **B. Window/door detection on those rectified wall textures**, then place real 3D windows with recess and glass | A | https://github.com/jfemiani/facade-segmentation (MIT, 61 stars, old; model weights and training data licence not checked); or mark by hand (44 photos, few buildings: hand marking is likely faster) | real positions |
| C. Parametric fill: floor lines and window grid from wall width, LiDAR height and a style per building | footprints + heights | own | **invented** - label it |
| D. Attributes to pick style: year built, storeys, use from King County Assessor extracts and Seattle permit data (https://data.seattle.gov , "Issued Construction Permits", API answered) | parcel id | open-data terms not checked; assessor download terms not readable | real attribute, invented look |

CMP Facade Database (training data): CC BY-SA per its page https://cmp.felk.cvut.cz/~tylecr1/facade/ (summary only).

Do A, then hand-mark windows; C only for walls no photo sees (backs, courtyards). Keep a per-wall `source: photo | invented` field.

## Use these ten things

| # | What | Why | Licence | Effort | Replaces |
|---|---|---|---|---|---|
| 1 | KartaView sequence 11411401 (44 360s in the box) | only real street-level imagery on our block found | CC BY-SA 4.0 | 2-4 days (pose + project) | blank facades |
| 2 | Poly Haven + ambientCG materials | ready PBR asphalt, pavement, grass, 5+ snow sets | CC0 | 0.5-1 day | flat colours |
| 3 | SunCalc + takram three-atmosphere (or `Sky`) + CSM | correct Seattle sun for date, haze, shadows | BSD-2 / MIT | 1 day | generic light |
| 4 | Baked light and AO (Blender or three-gpu-pathtracer) | biggest realism jump in the best demo | MIT | 2-3 days | flat shading |
| 5 | EZ-Tree + our species parameters and leaf cards, with `instanced-mesh` LODs | 856 trees by species, leafy and bare | MIT | 2-3 days | placeholder trees |
| 6 | Microsoft Rocketbox avatars | only realistic free animated people found | MIT | 1-2 days (FBX to glb) | no people |
| 7 | NOAA 2018 0.5 m ortho, NAIP 2023 0.6 m | ground colour, paint and roof reference | public / US federal | 0.5 day | untextured ground, roofs |
| 8 | Snow: own normal-based cover + wheel stamp map (GroundsJS as reference) | 5 cm snow that keeps tracks | Apache-2.0 | 2-3 days | none |
| 9 | N8AO | cheap contact shadows on moving things | CC0 | 0.5 day | floating objects |
| 10 | CC BY "Generic passenger car pack" + Poly Haven street furniture | unbranded realistic cars; no CC0 realistic set found | CC BY / CC0 | 1-2 days | no cars, empty sidewalk |

Delivery robot: model it ourselves. Effort figures are rough estimates.

## Not allowed or not usable

- Google Street View and Google 3D Tiles (project rule).
- King County 2023 aerial imagery: EagleView licence; server rejected the request.
- King County Assessor building photos: no reuse licence found; do not publish.
- Skigame and snow-patrol code: no licence.
- Paid / royalty-free marketplace delivery robots: not CC.
- Not checked: Mapillary direct coverage (needs account).

## 6. Posing the 44 panoramas

### What the data is (in.json and one full image, both read)
- Three separate drive pieces, not one straight drive: sequence index 174-186 (13 photos, has a turn), 537-546 (10), 1119-1139 (21). Median gap 5.5-7.3 m, max 11 m. Times about 19:00, 19:14, 19:31. Expect three separate models.
- Fields: `lat/lng`, `matchLat/matchLng`, `heading`; `gpsAccuracy` 0.0000 and `cameraParameters` empty, so no accuracy or calibration. `heading` follows the drive direction closely (268 westbound, 90 eastbound, 0 northbound), so treat it as GPS course, not a compass.
- Image: multi-lens stitched 360 on a car roof; car body fills part of the lower band (mask it); heavy vegetation hides many walls.

### Tools
| Tool | Spherical support | Size / run | Licence | Verdict |
|---|---|---|---|---|
| **COLMAP / pycolmap 4.1+** | Native equirectangular model since 4.1.0; release note says native is faster but **less accurate** than rendering perspective views with `panorama_sfm.py` (release page opened). Script has `--use_cpu` | macOS arm64 wheel 21 MB (PyPI, 4.2.1); CPU time on a laptop not stated. My guess: tens of minutes to a few hours for 44 panos split into views | BSD-3 (PyPI) | **First choice** |
| OpenSfM | Spherical cameras and GPS priors (from memory and a paper summary) | builds from source or Docker; size not stated | BSD-2; `mapillary/OpenSfM` is **archived**; `OpenDroneMap/OpenSfM` fork is active | Second choice |
| Meshroom | Equirectangular model since 2025.1 (third-party listing only) | large app; dense steps need an NVIDIA GPU (memory) | MPL-2.0 (summary only) | Skip |

No source states that any of these works on a 44-photo drive; unproven until tried. Risks: 5-11 m gaps with foliage, stitch seams (no single optical centre), forward motion.
Links: https://github.com/colmap/colmap/releases/tag/4.1.0 ; https://github.com/colmap/colmap/blob/main/python/examples/panorama_sfm.py ; https://pypi.org/project/pycolmap/ ; https://github.com/OpenDroneMap/OpenSfM

### Tying to the map
- GPS only: similarity fit to camera positions. On a straight piece this cannot fix roll about the drive line, and the GPS error carries straight into the textures. Not enough.
- LiDAR ground: fit reconstructed road points to it for tilt, height and scale (scale also from camera height). Our judgement.
- Footprints: project SfM points to plan view, pick 3 or more building corners, Procrustes fit (https://arxiv.org/pdf/1507.03698); footprint constraints inside bundle adjustment reduce drift (https://www.graphics.rwth-aachen.de/media/papers/ICCV13_city_reconstructions_APa8RY0.pdf). Both summary only.
- Accuracy: street-view alignment errors about 3 m are reported as typical for GPS-tagged panoramas, and 1.27 m for a cross-view method (summary only, neither is our setup). We have no measured number; hold out 2-3 corners and report the reprojection error.
- OrienterNet (single image to OSM map): code and weights CC-BY-NC (README checked). Do not use.

### Fallback (probably the fastest route; our own design, untested)
Per photo there are x, y, yaw, plus small pitch and roll.
1. Start at GPS `matchLat/matchLng` or `lat/lng`, yaw = drive direction plus one fixed camera offset (find which image column is forward).
2. Camera height = one constant above the LiDAR road for all 44.
3. Pitch/roll from the horizon or vertical lines (poles, wall corners).
4. Reproject the road part of the panorama to a top view on the LiDAR surface and slide/rotate until curbs match our curb lines. This fixes cross-street position and yaw; curbs are visible where walls are hidden.
5. Fix along-street position with building corners, poles, street corners.
6. Refine by least squares on clicked correspondences (8-10 per photo where possible, `scipy.optimize`). 44 photos is small enough to click by hand.
Use SfM, if it succeeds, only to link neighbouring photos so fewer need clicks.

### Masking people, cars, plates
| Tool | Masks | Licence |
|---|---|---|
| Mask R-CNN / DeepLabV3 in torchvision | people, cars (pretrained; runs on CPU) | BSD-3 code (weight terms follow training data, not checked) |
| Mask2Former / detectron2 | better segmentation, includes vegetation and sky classes | MIT / Apache-2.0 (Mask2Former repo archived) |
| SAM 2 | click-to-mask by hand | Apache-2.0 |
| EgoBlur | faces and number plates only; models downloaded separately | Apache-2.0 (repo) https://github.com/facebookresearch/EgoBlur |
| Ultralytics YOLO | - | AGPL-3.0: avoid |
Run on perspective crops, not on the equirectangular image. KartaView already marks these photos `BLURRED`; still check before publishing. Hedges and trees need masking too.

### Other photos of this block
- KartaView: only one other sequence within about 250 m (2019, flat 1920x1080, none in our box).
- Mapillary: content from users is CC BY-SA (https://www.mapillary.com/terms , opened). Coverage inside the box **not checked** (needs an account token). The Commons copies nearest us are 169 m away. Worth one manual look on mapillary.com by the user.
- Panoramax: nothing within 500 m. Commons: one cherry-blossom photo in the box.
