# Techniques for a realistic, explorable 3D US street (as of 30 Dec 2026)

Evidence labels: **[measured here]** = computed by this researcher from the public files on 2026-12-30. **[vendor]** = the claim comes only from the maker of the tool. **[self-reported]** = an individual developer's own numbers. **[snippet]** = seen in a search summary, page not opened. Everything under "Inferences" is judgment, not sourced fact.

## Q0. What is the bar, and what inputs really exist? (changes the plan)

### Takeaway
The public Somerville scan includes far more than the 2M-point cloud: 420 public 360-degree panoramas lie within 100 m of the Davis Square origin, next to full LiDAR tiles. Photo-derived facades, and an experimental splat, are therefore possible from Brazil with no site visit.

### Cited Findings
**The existing Elm Street model**
- 132 m long, CC BY 4.0, 11,833,836 bytes — [model.json](https://raw.githubusercontent.com/roadgnar/openstreet3d/main/data/models/elm-street/model.json). It is the only street listed with a full 3D model — [models.json](https://openstreet3d.org/v1/models.json)
- Byte split: geometry 1.8 MB + 2.3 MB gzipped, storefront atlas `fronts.webp` 1.58 MB, wall lightmap 0.91 MB, ground lightmap 0.11 MB, material colour + relief 1.54 MB, ground colour 1.10 MB — [repo tree](https://api.github.com/repos/roadgnar/openstreet3d/git/trees/main?recursive=1) [measured here]
- `WebGLRenderer`, ACES tone mapping, PCF shadows, one sun with a 4096 shadow map (2048 on mobile) — [model/src/index.js](https://raw.githubusercontent.com/roadgnar/openstreet3d/main/model/src/index.js). A keyword search of that one file found no `EffectComposer` or post-processing pass; other source files were not searched.
- The `cars` list is empty in the scene data — [place.json](https://raw.githubusercontent.com/roadgnar/openstreet3d/main/data/models/elm-street/place.json)
- "Trees stand where the real ones do. Their shapes are stock models" (ez-tree, MIT). Brick, stone, wood and asphalt are CC0 scans — [model README](https://raw.githubusercontent.com/roadgnar/openstreet3d/main/model/README.md)
- Brightness values exist for day, gold and soft light, but only the "gold" lightmaps and sky are in the folder — [light.json](https://raw.githubusercontent.com/roadgnar/openstreet3d/main/data/models/elm-street/light.json), [repo tree](https://api.github.com/repos/roadgnar/openstreet3d/git/trees/main?recursive=1)

**Photos and LiDAR in the public scan**
- The Python SDK matches Somerville photos to LiDAR with no account. LiDAR tiles are about 300 MB each — [SDK README](https://raw.githubusercontent.com/roadgnar/openstreet3d/main/sdk/README.md)
- The 2M-point Davis Square block was captured in 2025-11; roofs and hidden ground were filled from USGS 3DEP — [blocks.json](https://openstreet3d.org/v1/blocks.json)
- Counts from the parquet files the SDK downloads ([download.py](https://raw.githubusercontent.com/roadgnar/openstreet3d/main/sdk/src/openstreet3d/photos/download.py)) [measured here], centred on lon -71.122395, lat 42.3965031:

| Asset | City-wide | Within 40 m | Within 100 m | Resolution |
|---|---|---|---|---|
| 360 panoramas | 38,469 | 132 | 420, in 14 drive passes on 20, 21 and 24 Nov 2025 | 5376 x 2688 |
| Front photos with exact pose and public image | 18,276 | 19 | 56 | 3840 x 2160 |
| `plainImagery` layer | 22,830 | 41 | 136 | 3840 x 2160 |
| All posed frames, front and rear | 311,784 | 484 | 1,521 | Most have no public image; no rear image is public |

- Median spacing is about 6.8 m along a panorama pass and 7.1 m between the public front photos [measured here]
- Panoramas have position and bearing only. The SDK says "360 panoramas and frames outside SLAM coverage have no pose" — [scene.py](https://raw.githubusercontent.com/roadgnar/openstreet3d/main/sdk/src/openstreet3d/photos/scene.py)
- One panorama inspected by eye [observed here]: sharp storefronts on one side, but a smeared, flared lens on the other, a visible stitch seam, blurred vehicles, the survey car filling the lower part, a Cyvl watermark, late-autumn trees
- Repo rules: no copying or tracing Google Maps or Street View; blur faces and plates; mark guesses `inferred` — [AGENTS.md](https://raw.githubusercontent.com/roadgnar/openstreet3d/main/AGENTS.md)
- Streets outside Somerville come from aerial flights only: "no storefronts, signs or curbs, and walls are filled in" — [llms.txt](https://openstreet3d.org/llms.txt)

### Inferences
- Somerville is the only listed place where open data supports eye-level fidelity without a visit. Elsewhere needs own photos or CC BY-SA imagery.
- A panorama gives about 15 px per degree, so roughly 140 px/m (7 mm per pixel) on a facade 6 m away. Good for storefront texture, soft for small lettering.
- Visible gaps to beat in the current model: no cars or people, stock trees, one shipped lighting state, one storefront atlas, 132 m of length.
- 1,465 posed frames within 100 m have no public image. Asking Cyvl to release them could be worth more than any software choice.

### Gaps
- Panorama coverage was measured around the Davis Square origin, not along the exact 132 m footprint.
- The licence of the CDN-hosted photos is not spelled out file by file. The README calls the project's data CC BY 4.0, but [LICENSE-DATA.md](https://raw.githubusercontent.com/roadgnar/openstreet3d/main/LICENSE-DATA.md) names repo folders. Confirm with Cyvl before publishing derived textures.
- The Elm Street model was read as code and files, not judged visually.

## Q1. How do the approaches compare?

### Takeaway
A hybrid wins: an authored mesh street, built by agents from LiDAR and real photos with baked light. Splats give the best photographic realism only where dense walking photos exist, so they are a second layer or a second project, not the base.

### Cited Findings
**Gaussian splatting**
- Street capture is a known weak case: SfM points initialise poorly in under-observed or textureless urban regions — [Street Gaussians](https://arxiv.org/pdf/2401.01339) [snippet]
- Views away from the driven path remain "a challenging task", and generative fixes often cause poor geometry and over-smoothing — [ExtraGS, Aug 2025](https://arxiv.org/abs/2508.15529)
- LiDAR helps: LR-SGS (Mar 2026) initialises Gaussians from LiDAR geometry and reflectance points and uses reflectance as a lighting-invariant channel, for self-driving scenes — [arXiv 2603.12647](https://arxiv.org/abs/2603.12647)
- Relightable: InvRGB+L (ICCV 2025) rebuilds large, relightable, dynamic scenes from one RGB+LiDAR sequence and shows night simulation and object insertion — [arXiv 2507.17613](https://arxiv.org/abs/2507.17613)
- Aerial-only input fails at ground level under standard methods; ProDiG (CVPR Findings 2026) uses diffusion to bridge the gap, so detail is synthesised — [arXiv 2604.02003](https://arxiv.org/abs/2604.02003)
- Practical relighting in three.js is a workaround: one Sept 2026 demo wrote its own relight pass because captures have baked light, and used a convex hull as shadow caster because "splats cast no shadows" — [three.js forum](https://discourse.threejs.org/t/two-gunpla-scanned-as-3d-gaussian-splats-relit-inside-a-three-js-city/94407)

**Photo-to-facade and procedural**
- SVI2LoD3 (Aug 2026) uses LLM and vision agents with zero-shot segmentation to add windows and doors to city models from volunteered street imagery; code is published — [arXiv 2608.29992](https://arxiv.org/abs/2608.29992)
- Texture2LoD3 projects panoramas onto simple building models to get rectified facade textures, then segments openings — [arXiv 2504.05249](https://arxiv.org/html/2504.05249v1) [snippet]
- Good data does not remove authoring. The open-source Manhattan game has 45,167 buildings, yet its recognisable places are 336 handmade scripts with 4.7 times the lines of the shared city code — [Veksler, Building Open Worlds, Dec 2026](https://cheatsheets.davidveksler.com/building-browser-worlds.txt)
- Same guide: "Finish one street, then extract rules", and take one street to final quality before scaling — [same](https://cheatsheets.davidveksler.com/building-browser-worlds.txt)

**Blender with agents**
- Blender 5.2 LTS shipped 14 July 2026, supported to July 2028 — [blender.org](https://www.blender.org/releases/5-2/) [snippet]. A Cycles texture cache cuts memory by up to 80% — [CG Channel](https://www.cgchannel.com/?p=177211) [snippet]
- An official Blender connector (MCP server by Blender Lab) was added to Claude in April 2026 — [claude.com](https://claude.com/connectors/blender) [snippet]; one guide says it needs Blender 5.1 or newer — [mcp.directory](https://mcp.directory/blog/claude-blender-connector-guide) [snippet]

**Unreal Engine 5**
- On Mac: software Lumen on M1+, Nanite and virtual shadow maps in beta on M2+, hardware ray tracing and MegaLights experimental on M2+. Recommended memory is 32 GB, minimum 16 GB — [Epic docs](https://dev.epicgames.com/documentation/en-us/unreal-engine/macos-development-requirements-for-unreal-engine)
- Browser delivery means Pixel Streaming, with a server GPU rendering each session. One third-party guide estimates about $0.13 per user-hour at four sessions per AWS g4dn.xlarge — [abratabia](https://www.abratabia.com/unreal-engine/pixel-streaming-hosting.php) [snippet, unverified]

**World models and image-to-3D**
- Project Genie added Street View grounding for US places in May 2026, for Google AI Ultra subscribers — [Google](https://blog.google/innovation-and-ai/models-and-research/google-deepmind/project-genie-expands/) [snippet, vendor]. The base Genie 3 model runs at 720p and 24 fps, consistent for a few minutes — [DeepMind](https://deepmind.google/blog/genie-3-a-new-frontier-for-world-models/) [snippet, vendor]
- World Labs Marble exports splats and meshes; a high-quality mesh export costs $2.80 through the API — [World Labs pricing](https://docs.worldlabs.ai/api/pricing) [snippet, vendor]. Newer World Labs items are Atlas (8 Dec 2026) and Martel (21 Dec 2026), a persistent world generator from one image — [World Labs](https://www.worldlabs.ai/blog/spark-2.0) [vendor]
- TRELLIS.2 (Mac port) turns one image into a mesh of about 400K vertices and 800K triangles with PBR textures — [trellis-mac](https://github.com/shivampkumar/trellis-mac)

**Source restrictions**
- Google's Map Tiles policy bars tracing features from imagery, building 3D or terrain models, machine interpretation and offline use — [Google policy](https://developers.google.com/maps/documentation/tile/policies)
- Mapillary images are CC BY-SA — [Mapillary help](https://help.mapillary.com/hc/en-us/articles/115001770409-CC-BY-SA-license-for-open-data) [snippet]. Whether a 3D derivative must also be share-alike was not settled.

### Inferences
Scores are 1 (poor) to 5 (best) for this builder and this street. They are judgments.

| Approach | Eye-level look | True to place | Scale | Effort | Browser | Verdict |
|---|---|---|---|---|---|---|
| **Agent-built mesh + real photo facades + baked light** | 4 | 4 | 3 | High | 5 | **Base layer** |
| Splat, dense walking capture | 5 on the path | 5 | 3 | Medium | 4 | Best hero mode if someone captures it |
| Splat from existing panoramas + LiDAR | 2 to 3 | 4 | 4 | Medium | 4 | Cheap test, time-boxed |
| Relightable splat research code | 3 to 4 | 4 | 2 | Very high | 2 | Skip |
| Photogrammetry mesh | 2 to 3 | 4 | 3 | Medium | 4 | Use for single objects; glass, thin poles and trees fail |
| LiDAR surface mesh | 2 | 4 | 4 | Low | 4 | Use as measuring reference, not as visible surface |
| Procedural only | 3 | 1 to 2 | 5 | Medium | 5 | Background blocks |
| Hand modelling in Blender | 5 | 4 | 1 | Very high | 5 | Hero props and corners only |
| Unreal Engine 5 | 5 | 4 | 4 | High | 1 | Wrong delivery model |
| World models | 3 to 4 | 1 to 2 | 2 | Low | 2 | Not a faithful street |
| Image-to-3D | 3 | 2 | n/a | Low | 4 | Props only; must be reduced heavily |

- The strongest result fuses them: LiDAR sets dimensions, photos set appearance, rules fill the unseen, handwork goes where recognition depends on it.

### Gaps
- No independent side-by-side of these methods on one street was found. The table is not a benchmark.
- No 2026 paper found combines LiDAR initialisation, city scale and relighting with a Mac or browser path.

## Q2. What runs on Apple Silicon, and what needs CUDA?

### Takeaway
The full recommended pipeline runs on the M4 Pro with 24 GB. Splat training also runs on Mac now. Rent a GPU only for large splats or research code.

### Cited Findings
| Tool | Mac status | Evidence |
|---|---|---|
| Brush v0.3.0 (14 Sep 2025, latest release) | Native Apple Silicon build | [Releases](https://github.com/ArthurBrussee/brush/releases) |
| metal-gauss 0.3.0 (Dec 2026, MIT) | Mip-NeRF 360, 7k steps, 1M splats: 26.33 dB, 9.3 min per scene on a loaded M5 [self-reported] | [Radiance Fields](https://radiancefields.com/metal-gauss-0-3-0-trains-splats-faster-on-apple-silicon) |
| msplat v1.1.4 (Aug 2026) | About 90 s for a Mip-NeRF 360 scene on M4 Max [self-reported, snippet] | [GitHub](https://github.com/rayanht/msplat) |
| Postshot 1.1.1596 (Dec 2026) | First Mac build, needs macOS 15+. Changelog does not say whether all licence features work | [Radiance Fields](https://radiancefields.com/postshot-comes-to-apple-silicon-macs) |
| COLMAP | Builds on Mac without CUDA [snippet] | [community workflow](https://gist.github.com/celestial-33/0778b1f9d9ffdd44c9223c5c3897f996) |
| TRELLIS.2 port | 5 min 13 s per object on an **M4 Pro 24 GB**, 512 setting; 24 GB+ recommended | [trellis-mac](https://github.com/shivampkumar/trellis-mac) |
| Unreal Engine 5.8 | Runs with beta or experimental features; 32 GB recommended | [Epic docs](https://dev.epicgames.com/documentation/en-us/unreal-engine/macos-development-requirements-for-unreal-engine) |
| gsplat v1.5.3 (Jul 2025) | CUDA kernels | [Releases](https://github.com/nerfstudio-project/gsplat/releases) |

- RunPod listed the RTX 4090 at $0.89/hr on 30 Dec 2026 — [RunPod](https://www.runpod.io/pricing). Other RunPod pages show $0.34 to $0.69, so check before budgeting.

### Inferences
- Research code (InvRGB+L, LR-SGS, ExtraGS, ProDiG) should be assumed CUDA-only until its repo says otherwise.
- 24 GB of shared memory is a limit on splat count and image count. Train in chunks.
- A few rented 4090 sessions should cost single-digit to low-double-digit dollars at the listed rate, so cost is not the barrier; setup time is.

### Gaps
- No independent M4 Pro 24 GB timing for a street-size splat was found, and no Blender Cycles bake time for this machine.

## Q3. What gives the most realism per hour in three.js / WebGPU?

### Takeaway
Fix light first, then real facades with depth, then ground contact and materials, then trees. Post-processing comes last. three.js added lightmap baking, probe grids and clustered lights in 2026, so some of this no longer needs Blender.

### Cited Findings
**Order of work**
- "Fix in this order: broken rendering, light and shadow, air and exposure, large shapes, materials, then small geometry. Adding assets under bad light wastes the assets" — [Veksler, Photorealism guide, Dec 2026](https://cheatsheets.davidveksler.com/photorealism-blender-threejs.txt). One developer's guide, but it separates measured, observed and rule-of-thumb claims. All bullets below without another link come from it.

**Light**
- Flat, model-like scenes usually have too much ambient light. Target there: direct light 1.4 times diffuse
- Bloom high threshold and low strength; vignette at most 8%; grain at most 1.5 of 255
- Compute exposure from scene state, not from the rendered frame

**Facades and glass**
- Street-level windows: interior mapping (a room image projected as a box behind the glass), with daylight falling off with depth
- Glass needs reflection plus slight absorption, not a milky tint. Build sill, reveal and frame first
- Distant windows: opaque reflective surface with varied room brightness

**Trees**
- Leaves need light passing through them; scale their sky reflection to about 0.35. This changed blue-gray leaves to yellow-green with no geometry change
- Match leaf coverage within 5% between detail levels, then crossfade

**Night and wet**
- Emissive lamps do not light their surroundings; bake the light pool. For far lamps use a glow map — [Building Open Worlds](https://cheatsheets.davidveksler.com/building-browser-worlds.txt)
- Never let a loaded asset add a real light: one late lamp froze a frame for 7,833 ms. Use a fixed pool

**People and traffic**
- Instanced figures with poses in a texture; advance the walk by distance covered to stop foot sliding — [Building Open Worlds](https://cheatsheets.davidveksler.com/building-browser-worlds.txt)

**What three.js offers now** ([releases](https://github.com/mrdoob/three.js/releases))

| Release | Date | Relevant additions |
|---|---|---|
| r183 | 20 Feb 2026 | `GodraysNode`, volumetric lighting with TRAA |
| r185 | 1 Jul 2026 | Clustered (Forward+) lighting, denoiser for SSR |
| r186 | 24 Sep 2026 | Native Gaussian splat renderer |
| r187 | 30 Oct 2026 | `LightMapper`, automatic lightmap UVs, faster `LightProbeGrid` bakes, VXGI entries |
| r188 | 21 Dec 2026 | Latest. Mip-splatting; `SSRPass` removed from the WebGL addons |

- `LightMapper` bakes indirect diffuse light progressively and needs `WebGPURenderer` — [docs](https://threejs.org/docs/pages/LightMapper.html). Its ray-traced source ignores texture maps, treats surfaces as opaque and skips instanced meshes — [docs](https://threejs.org/docs/pages/RayTracedRadiosity.html)
- `SSGINode` gives screen-space GI, with temporal filtering recommended — [docs](https://threejs.org/docs/pages/SSGINode.html)
- r188 also removed `GTAOPass`, `SAOPass` and `SSAOPass`; use `GTAONode` with `WebGPURenderer`, stay on r187, or bake. `LightProbe` no longer lights anything — [Photorealism guide](https://cheatsheets.davidveksler.com/photorealism-blender-threejs.txt)

### Inferences
Ranked by realism per hour for this street:

| Rank | Work | Why |
|---|---|---|
| 1 | Correct sun-to-sky ratio, real HDR sky, AgX tone mapping, baked bounce | Changes every pixel |
| 2 | Rectified photo facades on real relief: 10 to 30 cm window reveals, sills, awnings, signs | Recognition lives here; flat photo walls fail up close |
| 3 | Interior mapping and correct glass | Storefronts are mostly glass |
| 4 | Contact: curb edges, wall-foot dirt, AO, real cracks and patches | Stops things floating |
| 5 | Better trees: species, light through leaves, wind, leaf litter | Hides the box shapes of buildings; the current model uses stock trees |
| 6 | Parked cars, bikes, bins, poles, wires | The current scene data has no cars |
| 7 | A second mood: wet dusk with lit shops | Most striking change; needs a second lightmap and SSR or planar reflection |
| 8 | Walking people, slow traffic, sound | Strong in motion, easy to get wrong |
| 9 | TRAA, light bloom, slight haze | Polish |

- Use Cycles bakes for final quality, because the three.js ray-traced baker ignores textures and instanced meshes. Use `LightMapper` for quick previews.
- Delight the photo textures. The source photos carry real sun and shadow, which will fight a new sun direction.
- Pick `WebGPURenderer` and TSL for a new build, pin the version, and test the WebGL 2 fallback.

### Gaps
- No controlled study of realism gain per hour was found. The ranking is judgment informed by one practitioner's measurements on an RTX 3060, not an M4 Pro.

## Q4. How are splats and large scenes delivered on the web?

### Takeaway
Streaming with level of detail is solved well enough: plan for 1 to 3.5M splats drawn per frame whatever the total size. A mesh street stays far smaller.

### Cited Findings
- Spark 2.0 (14 Apr 2026) streams a splat tree in `.RAD` files and caps drawing at 500K to 2.5M splats by device. Most consumer devices manage only 1 to 5M splats interactively — [World Labs](https://www.worldlabs.ai/blog/spark-2.0) [vendor]
- 10M splats with full colour detail: up to 2.3 GB as PLY, 200 to 250 MB as SPZ — [World Labs](https://www.worldlabs.ai/blog/spark-2.0) [vendor]
- Spark is at v2.5.0 (25 Dec 2026), which adds SOG v3 — [releases](https://github.com/sparkjsdev/spark/releases)
- PlayCanvas Streamed SOG splits a scene into spatial chunks at several detail levels, for tens of millions of splats — [docs](https://developer.playcanvas.com/user-manual/gaussian-splatting/formats/streamed-sog/) [vendor]. The converter, `splat-transform`, is at v3.13.1 (2 Dec 2026) — [releases](https://github.com/playcanvas/splat-transform/releases)
- PlayCanvas on M4 Max, 1298 x 962: at 10M splats WebGL 2 gave 48 fps and WebGPU 124; at 35M, 13 and 76. On iPhone 13 Pro Max at 4M: 20 and 42 fps — [PlayCanvas, 3 Jun 2026](https://blog.playcanvas.com/new-in-supersplat-webgpu-and-streaming-bring-huge-performance-wins) [vendor]
- three.js's own `GaussianSplat` is described as "a minimal renderer" and works only with `WebGPURenderer` — [docs](https://threejs.org/docs/pages/GaussianSplat.html)

**Mesh scenes**
- Manhattan: 160 m tiles, 20.1 MB city plan, detail rings at about 103, 198, 325 and 475 m — [Building Open Worlds](https://cheatsheets.davidveksler.com/building-browser-worlds.txt)
- Leave distance 10 to 20% beyond enter distance; swap detail only after the new level has compiled and uploaded — [same](https://cheatsheets.davidveksler.com/building-browser-worlds.txt)
- Use meshopt geometry and KTX2 textures. A 4096 px RGBA texture takes 64 MiB of GPU memory however small the file — [Photorealism guide](https://cheatsheets.davidveksler.com/photorealism-blender-threejs.txt)

### Inferences
Suggested budgets:

| Item | Target |
|---|---|
| First view | 10 to 15 MB, interactive before the rest arrives |
| One finished 130 m block, all detail | 25 to 40 MB |
| Each extra lighting mood | 1 to 3 MB of lightmaps and sky, loaded on demand |
| Optional splat layer | 1 to 3M splats, about 20 to 75 MB as SPZ, streamed |
| Neighbourhood | 100 to 160 m tiles, 3 or 4 detail rings |

- WebP is smaller to download, KTX2 is smaller in GPU memory. For one block WebP is acceptable; for a neighbourhood use KTX2.
- Spark targets three.js and `WebGLRenderer`-style use; if the build is WebGPU, test Spark compatibility early or use the native renderer without streaming.

### Gaps
- Spark's support for `WebGPURenderer` was not confirmed.
- No independent benchmark on an M4 Pro was found.

## Q5. What are the best public examples, and why do they work?

### Takeaway
The best ones finish a small area fully, hide loading, and give the visitor something to do. No open, real, eye-level street was found that clearly beats Elm Street on both fidelity and openness.

### Cited Findings
| Example | Type | What makes it good |
|---|---|---|
| [Grace Cathedral, San Francisco](https://blog.playcanvas.com/building-the-grace-cathedral-experience) (20 Jul 2026) | Splat, real place | Full detail within 400 m plus a low-detail far set; 3.5M splats on desktop, 1.4M on mobile; coarse first, guided camera flights, layered sound, footsteps |
| [Sutro Tower](https://vincentwoo.com/3d/sutro_tower/) (2025) | Splat, real place | Over 2,800 drone photos, aligned by hand, trained on one RTX 4090 — [Radiance Fields](https://radiancefields.com/sutro-tower-3dgs-reconstruction) [snippet] |
| [Manhattan by Blendi](https://patch.gg/games/blendi/manhattan) (2026, MIT) | Mesh, survey data | 45,167 buildings, handmade landmarks, baked far shadows, bounce and street glow, taxi and delivery jobs — [analysis](https://cheatsheets.davidveksler.com/building-browser-worlds.txt) |
| [Concordia](https://concordia.davidveksler.com/explore/?viewpoint=street-first-light) (2026) | Mesh, fictional | Wet street, cherry trees, shop interiors; the source of the published realism measurements |
| [Roadarium](https://app.roadarium.com/) (Oct 2026) | Mesh, OpenStreetMap | 119 real cities with traffic, runs on phones, code written by AI agents — [forum post](https://discourse.threejs.org/t/roadarium-drive-the-real-streets-of-119-cities-in-your-browser/95169). Scale over fidelity |
| [Elm Street, OpenStreet3D](https://openstreet3d.org/) (2026) | Mesh, real place | Measurable: curbs, cracks and signs are data, not decoration |

- Manhattan and Concordia were both built largely with coding agents — [Building Open Worlds](https://cheatsheets.davidveksler.com/building-browser-worlds.txt)

### Inferences
- The open position is "one real street that looks finished, in more than one light, and still measurable".
- Give it a clear first action (walk to a shop, switch day to night, compare with the real photo). A photo-match slider would prove fidelity better than any claim.

### Gaps
- Examples were assessed from write-ups, not by running them. This is not an exhaustive list.

## Q6. Recommended pipeline

### Takeaway
Build one block as an agent-made mesh from the Somerville scan, with photo facades and Cycles-baked light, in three.js on WebGPU. Add a splat only if the panorama test or a site visit earns it.

### Cited Findings
- Agent working rules that transfer directly: freeze a baseline camera and settings, change one thing at a time, judge full-size images still and moving, refuse software rendering in screenshots — [Photorealism guide](https://cheatsheets.davidveksler.com/photorealism-blender-threejs.txt)
- On macOS launch Playwright Chromium with `--use-angle=metal --enable-gpu`, and stop if the GPU name says SwiftShader — [same](https://cheatsheets.davidveksler.com/photorealism-blender-threejs.txt)
- For a 360 walk: slow walking with the camera on a selfie stick, log colour, 30 fps or more; COLMAP can solve 360 images directly — [Qiita workflow](https://qiita.com/kotohibi/items/7f7e4cce116b42c01365) [snippet, one author]

### Inferences
**Stage A. From anywhere, including Brazil**
1. Choose the block by photo quality. Rank panoramas by sharpness and clean side, since one lens was smeared in the sampled image.
2. Pull the full LiDAR tiles, not just the 2M-point block. Fit ground, curbs and wall planes. Use the GeoJSON layers for signs, trees, markings and poles.
3. Recover panorama poses from GPS, bearing and LiDAR alignment. Start with the exactly posed front photos as anchors.
4. Rectify each storefront from the best two or three views. Remove cars, people and watermark. Reduce baked-in shadow.
5. Have agents write a facade description per building (bays, openings, depths, materials), check it against the photo, then generate geometry. Mark guesses `inferred`.
6. Install Blender 5.2 LTS. Bake two moods in Cycles: golden hour and wet dusk.
7. Assemble in three.js r188 with `WebGPURenderer`, pinned. Add interiors, trees, cars, then post-processing.
8. Run a fixed set of 8 to 12 camera poses matched to real photos after every change.

**Stage B. Time-boxed splat test**
- Convert 100 to 200 panoramas to perspective crops, mask the survey car, start from LiDAR points, train on the Mac. Stop if the view from the sidewalk smears.
- Expected result: useful for distant buildings and tree reference, weak at the sidewalk. Reasons: about 7 m spacing, all views from the road centre, three different days, one dirty lens.

**Stage C. If near Boston**
- An overcast, early-morning walk along both sidewalks and the centre line, at two heights, with overlapping photos. Add straight-on 4K photos of every storefront and close-ups of materials.
- This beats any software upgrade: it fixes texture sharpness, sidewalk viewpoints and shop interiors at once. A Boston-based helper could do it.
- Train as a hero splat mode, or use the photos only to improve the mesh facades.

**Skip:** Unreal (delivery), world models (not faithful), relightable splat research (setup cost), city-wide scale before one block is finished.

**Main risks**

| Risk | Response |
|---|---|
| Photo licence unclear | Ask Cyvl before publishing |
| Photos show November light and autumn leaves | Match that season, or delight textures and replace trees |
| r188 is nine days old and removed several WebGL passes | Pin it; fall back to r187 if something breaks |
| Agents polish one view | Test random positions, not only the chosen ones |

### Gaps
- Panorama pose recovery and the panorama splat were not tried. Their quality is a prediction.
- No reliable total-hours figure was found for a comparable solo build with agents.
