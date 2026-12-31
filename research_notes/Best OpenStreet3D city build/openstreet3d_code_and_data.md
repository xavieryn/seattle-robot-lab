> **Correction, 2026-12-31:** the OpenStreet3D data licence is **CC BY-NC 4.0** (non-commercial; commercial use needs a licence from Cyvl), per https://docs.openstreet3d.org/license and LICENSE-DATA.md in the repo, both reopened today. Lines below that say CC BY 4.0 are out of date.

# OpenStreet3D: code, released model and raw data

Checked 2026-12-30 against repo commit `d68c7e2`. "Verified" = I opened the file or fetched the bytes. My own calculations and judgements are under Inferences. The repo's code was read, not run.

Link shorthand: REPO = https://github.com/roadgnar/openstreet3d/blob/main ; CDN = https://dcygqrjfsypox.cloudfront.net/0e9ad4538ce0a1b7876a5bcfd6275a942b2f92472dfa4b85e93f424eb4a62eda

## How is elm-street built, and is the pipeline published?

### Takeaway
It is a compact, hand-tuned three.js scene (about 79k drawn street triangles plus instanced trees) with photo-projected facades at 50 px/m, one baked golden-hour lighting state, and custom shaders. The viewer source and the output files are published. The code that turned scans and photos into those files is not.

### Cited Findings

**Package**
- 132 m block, 11,833,836 bytes, CC BY 4.0, axes x along / y up / z across, metres — [model.json](https://openstreet3d.org/v1/models/elm-street/model.json). It is the only entry in [models.json](https://openstreet3d.org/v1/models.json).
- No glTF, OBJ or USD is shipped. Geometry is raw typed arrays in `street.bin.gz` and `models.bin.gz`, indexed by `street.json` and `models.json` — [elm-street folder](https://github.com/roadgnar/openstreet3d/tree/main/data/models/elm-street), [loader `pack()`](https://github.com/roadgnar/openstreet3d/blob/main/model/src/index.js)

**Geometry (triangles, counted from the index files)** — [street.json](https://github.com/roadgnar/openstreet3d/blob/main/data/models/elm-street/street.json), [models.json](https://github.com/roadgnar/openstreet3d/blob/main/data/models/elm-street/models.json)

| Part | Triangles | Drawn by public model.js? |
|---|---|---|
| wall | 21,938 | yes |
| far (surroundings and more) | 50,173 | yes |
| glass | 272 | yes |
| sign | 1,426 | yes |
| ground | 4,982 | yes |
| mull (window mullions) | 7,410 | **no** |
| text (shop lettering) | 44 | **no** |
| cond (condition overlay) | 27,946 | **no** |
| each of 4 tree models | about 7,418 wood + 27,648 to 29,184 leaf | yes, instanced |

- The mesh loop names only wall, far, glass, sign and ground — [index.js](https://github.com/roadgnar/openstreet3d/blob/main/model/src/index.js)
- `place.json` has 21 trees, 121 bushes, 2 flower groups and an empty `cars` list. The public code has no people — [place.json](https://github.com/roadgnar/openstreet3d/blob/main/data/models/elm-street/place.json)

**Textures (sizes read from the files)** — [elm-street folder](https://github.com/roadgnar/openstreet3d/tree/main/data/models/elm-street); world extents from [shaders.js](https://github.com/roadgnar/openstreet3d/blob/main/model/src/shaders.js)

| File | Pixels | Covers | Density |
|---|---|---|---|
| fronts.webp (storefront atlas) | 3300 x 3000 | 4 strips, each 66 m x 15 m | 50 px/m (2 cm) |
| ground_c.webp (ground color) | 2400 x 3400 | 2 halves, each 24 m x 68 m | 50 px/m |
| paint.png (paint as distance field), ground_map.png | 1200 x 1700 | same | 25 px/m |
| lm_ground_gold.webp | 4096 x 724 | 136 m x 24 m | about 30 px/m |
| lm_walls_gold.webp | 4096 x 2560 | all walls | varies |
| mat_color / mat_relief.webp | 512 x 6144 | 12 tiling materials at 512 px | tiled |
| leaf_*.webp | 768 x 768 | 3 leaf cards | |
| pano_gold.jpg | 1024 x 1536 | 3 reflection panoramas, 1024 x 512 each | |
| sky_gold.jpg | 4096 x 1048 | sky | |
| walk.png | 2680 x 320 | height and obstacle map | 10 cm cells |

**Lighting and shading** — [index.js](https://github.com/roadgnar/openstreet3d/blob/main/model/src/index.js), [shaders.js](https://github.com/roadgnar/openstreet3d/blob/main/model/src/shaders.js)
- Light on walls and ground is precomputed and looked up. Real-time shadows (4096 map; 2048 on phones) are used for trees and added objects.
- Sun direction, color, exposure and fog are constants (sun elevation 27 degrees, "late afternoon"). ACES tone mapping. No post-processing: no ambient occlusion pass, bloom, depth of field or temporal anti-aliasing.
- `light.json` holds values for `day`, `gold` and `soft`, but only the `gold` lightmaps, panorama and sky are shipped — [light.json](https://github.com/roadgnar/openstreet3d/blob/main/data/models/elm-street/light.json)
- Facade photos are used as base color. Below about 1 m the shader mirrors the strip above and blends to a plain material, because, per the code comment, the lowest metre "is full of passing cars".
- Reflections blend 3 low-resolution panoramas. There is no screen-space or planar reflection.
- `openModel` has no option for time of day, season or weather. The camera target is clamped to x -82..38, z -7..7.

**Trees and materials**
- Tree shapes, leaves and bark are stock [ez-tree](https://github.com/dgreenheck/ez-tree) models (MIT); surfaces are CC0 scans. "Trees stand where the real ones do. Their shapes are stock models." — [model/README.md](https://github.com/roadgnar/openstreet3d/blob/main/model/README.md)

**What is published**
- `npm run build` only bundles the viewer with esbuild; dependency is three 0.188.0 — [model/package.json](https://github.com/roadgnar/openstreet3d/blob/main/model/package.json)
- `kit/` builds block.json files, indexes and docs tables. Nothing in the repo projects photos to facades, bakes light or meshes a scan — [repo tree](https://github.com/roadgnar/openstreet3d)
- "The website itself is kept in a separate repo" — [AGENTS.md](https://github.com/roadgnar/openstreet3d/blob/main/AGENTS.md)
- The only showcase entry captions its film as showing "an earlier, more detailed build of the same block" — [projects.json](https://github.com/roadgnar/openstreet3d/blob/main/showcase/projects.json). A commit is titled "Make the Elm Street model a fifth lighter and cache it longer" — [commits](https://github.com/roadgnar/openstreet3d/commits/main)

### Inferences
- The video's "After" shows pedestrians, which the public files and model.js do not contain. The video probably comes from a fuller private build. Compare your result with the video, not only with the public model.
- `day` and `soft` lightmaps, mullions and shop lettering appear to have been produced and then dropped from the public viewer.

### Gaps
- Tools used for baking, facade projection and meshing are not stated anywhere I looked.

## Does the public data include street photos, and are camera poses available?

### Takeaway
Yes, and far more than the docs suggest: 3840 x 2160 photos, 5376 x 2688 360-degree panoramas, calibrated intrinsics, camera poses and raw LiDAR, all reachable without login. The catch is that on the Elm Street block, no photo with a published pose is itself public. The best imagery there is 144 panoramas with position and bearing only.

### Cited Findings

**Where it is**
- The SDK's photo module names a public CDN scene with parquet indexes: frames, cameras, tiles and 10 layers — [download.py](https://github.com/roadgnar/openstreet3d/blob/main/sdk/src/openstreet3d/photos/download.py). The docs describe it as `os3d.scan("somerville")` — [Python docs](https://docs.openstreet3d.org/python)

| Index (all fetched OK) | Size | Rows |
|---|---|---|
| [frames.parquet](https://dcygqrjfsypox.cloudfront.net/0e9ad4538ce0a1b7876a5bcfd6275a942b2f92472dfa4b85e93f424eb4a62eda/hackathon/parquet/frames.parquet) | 47.7 MB | 311,784 posed frames, half front, half rear |
| [cameras.parquet](https://dcygqrjfsypox.cloudfront.net/0e9ad4538ce0a1b7876a5bcfd6275a942b2f92472dfa4b85e93f424eb4a62eda/hackathon/parquet/cameras.parquet) | 9 KB | 16 camera entries |
| [tiles.parquet](https://dcygqrjfsypox.cloudfront.net/0e9ad4538ce0a1b7876a5bcfd6275a942b2f92472dfa4b85e93f424eb4a62eda/hackathon/parquet/tiles.parquet) | 23.7 MB | 514 LiDAR tiles |
| [panoramicImagery.parquet](https://dcygqrjfsypox.cloudfront.net/0e9ad4538ce0a1b7876a5bcfd6275a942b2f92472dfa4b85e93f424eb4a62eda/hackathon/parquet/layers/panoramicImagery.parquet) | 2.9 MB | 38,469 panoramas |
| [plainImagery.parquet](https://dcygqrjfsypox.cloudfront.net/0e9ad4538ce0a1b7876a5bcfd6275a942b2f92472dfa4b85e93f424eb4a62eda/hackathon/parquet/layers/plainImagery.parquet) | 1.8 MB | 22,830 front photos |
| [distresses.parquet](https://dcygqrjfsypox.cloudfront.net/0e9ad4538ce0a1b7876a5bcfd6275a942b2f92472dfa4b85e93f424eb4a62eda/hackathon/parquet/layers/distresses.parquet) | 11.4 MB | 84,612 road defects |

**Photos**
- Front photos are 3840 x 2160 JPEG, about 1.6 to 2.4 MB; three opened — [sample](https://dcygqrjfsypox.cloudfront.net/0e9ad4538ce0a1b7876a5bcfd6275a942b2f92472dfa4b85e93f424eb4a62eda/images/GX030783_MP4_1763756044527387_front_3000.jpg)
- Panoramas are 5376 x 2688 JPEG, about 2 to 2.8 MB; four opened — [sample](https://dcygqrjfsypox.cloudfront.net/0e9ad4538ce0a1b7876a5bcfd6275a942b2f92472dfa4b85e93f424eb4a62eda/images360/GS010083_360_1764001463576003_360_3000.jpg). The index stores a viewer link; the image address is its `image_url` parameter.
- `photo` links in the Somerville layers point to the same CDN. The tree photo I opened is a full 3840 x 2160 frame with a red dot on the item, not a crop — [sample](https://dcygqrjfsypox.cloudfront.net/0e9ad4538ce0a1b7876a5bcfd6275a942b2f92472dfa4b85e93f424eb4a62eda/Tree/GX020776_MP4_1763653861449188_front_3000__Tree_8014.jpg)
- Photos carry a Cyvl watermark, and the survey car fills the bottom of the frame. Vehicles and people are blurred (same samples).

**Poses**
- Every row in `frames` has UTM camera position (EPSG:32619), a 3x4 camera-to-UTM pose, timestamp and intrinsics id. Cameras are given with fx, fy, cx, cy and distortion, e.g. front fx = 1840.95 at 3840 x 2160 — frames and cameras parquet above
- Only 18,276 of the 311,784 posed frames are flagged `has_public_image`; the rest have no image link — frames.parquet above
- "360 panoramas and frames outside SLAM coverage have no pose" — [scene.py](https://github.com/roadgnar/openstreet3d/blob/main/sdk/src/openstreet3d/photos/scene.py). Panoramas do have lat, lon, bearing and timestamp.

**LiDAR**
- The [tile covering Elm Street](https://dcygqrjfsypox.cloudfront.net/0e9ad4538ce0a1b7876a5bcfd6275a942b2f92472dfa4b85e93f424eb4a62eda/ptcld_copc/global_xyz_rgb_icgu_80_10000_12000.copc.laz) has 106,907,924 points in 311 MB, about 580 m x 770 m.
- These COPC files have a flat hierarchy, so stock `laspy` returns zero points. I hit this. The repo has a workaround — [copc_flat.py](https://github.com/roadgnar/openstreet3d/blob/main/sdk/src/openstreet3d/photos/copc_flat.py)

**License**
- "Our street scans and city layers" are CC BY 4.0 — [license page](https://docs.openstreet3d.org/license). AGENTS.md lists Somerville "Photos, LiDAR, signs, markings and pavement, with no account needed" — [AGENTS.md](https://github.com/roadgnar/openstreet3d/blob/main/AGENTS.md)
- The Cyvl name and logo are not covered — [LICENSE-DATA.md](https://github.com/roadgnar/openstreet3d/blob/main/LICENSE-DATA.md)
- Blurring is by software that "can miss one" — [license page](https://docs.openstreet3d.org/license)

### Inferences

**Georeference for the model (my fit, not published).** Matching the model's trees and ramps to the public layers gave 16 of 19 matches within 1.2 m. Model origin is about 42.395459, -71.121943. Model +x points about 116 degrees counter-clockwise from east (roughly north-northwest).

**Coverage on the block (x -90..46, within 9 m of the centre line), using that fit**

| Source | Count | Use |
|---|---|---|
| Panoramas | 144, in 8 drive passes on 20, 21 and 24 Nov 2025 (plus 3 strays), about 7 m apart | Best facade source. Poses must be solved |
| Front photos (plainImagery) | 22 | High detail, but no pose for these |
| Posed frames | 240 (120 front, 120 rear) | Poses only. **None has a public image** |
| Near the davis-square origin instead | 36 posed public photos within 70 m, 56 within 100 m | Photos and poses both available |

- 31% of the Elm panoramas were taken within 1 s of a posed frame, so the vehicle path can start those solves. The rest need structure-from-motion or image-to-LiDAR alignment.
- LiDAR on a 12 m x 12 m patch of the block: 486,216 points in one pass, over 2,000 points per square metre near road level. RGB was zero for all of them, so color must come from photos. Four tiles overlap the davis-square origin, so other passes may exist on Elm.
- **`davis-square.bin` does not cover the Elm model.** It has a 70 m radius, and the model's near end is about 77 m from its origin. Use the raw COPC tile.
- Panoramas give about 100 px/m on a facade 8 m away, twice the current atlas.
- Several passes at different positions make it possible to remove cars and blur by taking a clean view from another pass.
- One panorama I opened appears to show a pedestrian who was not blurred. Check every source image before publishing renders or textures.

### Gaps
- LICENSE-DATA.md names repo folders, not the CDN photos and tiles. The docs' wording covers "street scans", but photos are not listed by name. Worth confirming before publishing derived textures.
- The CDN folder is called `hackathon`; nothing says how long it will stay up.
- I did not test whether frames flagged non-public can be reached, because they are marked as not public.

## What are the visible weaknesses of the current model?

### Takeaway
The street reads as real from a distance, but it breaks up close: smeared storefronts, flat window glass, black patches at curb ramps, stock trees in the wrong season, a pale empty background, and one fixed time of day.

### Cited Findings
Data and code facts:
- Facade atlas holds 2 cm pixels — [fronts.webp](https://openstreet3d.org/v1/models/elm-street/fronts.webp), [shaders.js](https://github.com/roadgnar/openstreet3d/blob/main/model/src/shaders.js)
- The atlas has visible ghosting: warped sign lettering, a tree trunk baked onto a shopfront, blurred lower metre — [fronts.webp](https://openstreet3d.org/v1/models/elm-street/fronts.webp)
- The sidewalk color map is a uniform tile pattern, while the road has photo-like cracks and patches — [ground_c.webp](https://openstreet3d.org/v1/models/elm-street/ground_c.webp)
- `conditions.json` holds 490 cracks and 137 damage areas, dated December 2026 — [conditions.json](https://github.com/roadgnar/openstreet3d/blob/main/data/models/elm-street/conditions.json)
- Source photos show bare or orange November trees, parked cars, overhead wires, banners and bright signs — [sample](https://dcygqrjfsypox.cloudfront.net/0e9ad4538ce0a1b7876a5bcfd6275a942b2f92472dfa4b85e93f424eb4a62eda/images/GX010786_MP4_1763999792056494_front_3000.jpg)

### Inferences
From the video (1080 x 1224, 22 s; stills viewed at 3.5, 9.5 and 15 s — [post](https://x.com/daniel__pelaez/status/2137992678956785771)), most visible first:
1. **Storefront smear.** "Buffalo Exchange" and "The Burren" lettering is ghosted. Interiors are painted on glass, with no depth.
2. **Black squares at the curb ramps** by the raised crosswalk. They look like a rendering fault, in the middle of the frame.
3. **Trees.** Only 4 shapes, clumpy foliage, yellow and green side by side. They do not match the November photos.
4. **Background.** The street ends in pale haze and plain pink or beige boxes with simple windows.
5. **Flat facades.** Little depth in cornices, awnings, frames and door recesses. Mullions exist in the data but are not drawn.
6. **Life.** Few people, simply modelled, and no parked cars, though the real block is full of them.
7. **Lighting.** One sun angle, some areas washed out, weak contact shadows, plain gradient sky.
8. **Road.** Better than "Before", but some cracks look like dark stains.
9. **Reach.** 132 m only, with a clamped camera.

Strengths to keep: correct shop order, real curb lines, crossings and tree positions, consistent warm light, a 12 MB browser load.

### Gaps
- I judged from the video, textures and code. I did not run the live viewer, so its frame rate and any faults absent from the video are unchecked.

## What do the SDK, MCP server, CLI and model.js offer, and what are their limits?

### Takeaway
They are good for finding, measuring and drawing on data. None of them creates a photoreal model.

### Cited Findings

| Tool | Offers | Limits |
|---|---|---|
| Python SDK ([docs](https://docs.openstreet3d.org/python)) | Open a street as arrays; save .ply .laz .las .npz; ground .obj; sections; layers | Only the ground is meshed. Address streets are aerial: "Storefronts, signs and curbs need a street scan" |
| SDK photos ([source](https://github.com/roadgnar/openstreet3d/tree/main/sdk/src/openstreet3d/photos)) | Photo to LiDAR projection, pixel measuring, camera model, viewer | Somerville only; no panorama poses; LiDAR tiles about 300 MB each |
| SDK segmentation ([segment.py](https://github.com/roadgnar/openstreet3d/blob/main/sdk/src/openstreet3d/photos/segment.py)) | Text prompt to masks, lifted to 3D | Hosted SAM3 on fal.ai; needs your own key |
| CLI ([docs](https://docs.openstreet3d.org/cli)) | start, get, find, blocks, layers | Default radius 80 m |
| MCP ([docs](https://docs.openstreet3d.org/mcp-server)) | find_address, list_cities, list_streets, list_layers, get_layer, get_example | Read-only; 200 items per call; 20 requests and 5 tool calls per batch; no photo, pose or model tool |
| model.js ([docs](https://docs.openstreet3d.org/model)) | openModel, height/free/road/curb/wall queries, drawing, findPath; exposes `scene` and `THREE` | Loads its own format from its own site path; one model; fixed light |
| openstreet3d.js ([docs](https://docs.openstreet3d.org/browser)) | Point cloud viewer for any US street | 1.5M points, 600k on phones |

**Layers near Davis Square** (my count from [data/cities/somerville](https://github.com/roadgnar/openstreet3d/tree/main/data/cities/somerville); items within 150 m of the block's published origin)

| Has items | Count | Has none, even within 300 m |
|---|---|---|
| markings | 269 | pavement |
| trees | 55 | signs |
| curbs | 48 | poles |
| ramps | 42 | streetlights |
| sidewalks | 37 | hydrants |
| crosswalks | 22 | drains |

- Layer positions "can be a metre or more from the scan, and some items are missed" — [accuracy](https://docs.openstreet3d.org/accuracy)
- The scan and the federal survey agree on road height within about 6 cm for 80% of 54,477 points — [accuracy](https://docs.openstreet3d.org/accuracy)
- Only 27% of davis-square points take color from a photo — [davis-square.json](https://github.com/roadgnar/openstreet3d/blob/main/data/blocks/davis-square.json)

### Inferences
- Signs, lamps, hydrants, manholes and road defects on Elm must come from `conditions.json`, `place.json`, the panoramas or the LiDAR, not from the city layers.
- `openModel` resolves files relative to its own address, so a new model needs a self-hosted copy of model.js or a separate renderer. Unreal, Blender or a splat viewer are all open choices.

### Gaps
- I read the MCP and SDK docs and source but did not call or run them.

## What are the contribution, showcase and license rules, and are there terms for the $1,000 offer?

### Takeaway
**I found no written terms, deadline, judging criteria or entry process for the $1,000 offer.** The showcase form is the only formal submission route, and it says nothing about a prize.

### Cited Findings

**The $1,000 offer**
- I searched for "$1,000", prize, bounty, contest, challenge, reward and judging. No hit in the repo's docs and templates, the [home page](https://openstreet3d.org/), [showcase](https://openstreet3d.org/showcase/), [examples](https://openstreet3d.org/examples/), [llms.txt](https://openstreet3d.org/llms.txt), [full docs text](https://docs.openstreet3d.org/llms-full.txt) or the [issue list](https://github.com/roadgnar/openstreet3d/issues?q=). `/terms/` and `/challenge/` return 404.

**Showcase** — [Share your project](https://docs.openstreet3d.org/share)
- Submit through a GitHub issue form. Required: name, maker, one line (160 characters), hook (240), background, what you built, how it uses OpenStreet3D, what you found, **public code repo**, streets used, a card picture (8:5, at least 960 x 600), and permission to show it.
- A live page is "strongly preferred". Up to 12 pictures or videos. No faces or licence plates.
- They "put the good ones on the showcase". One project is listed today — [projects.json](https://github.com/roadgnar/openstreet3d/blob/main/showcase/projects.json)

**Contributing to the repo** — [CONTRIBUTING.md](https://github.com/roadgnar/openstreet3d/blob/main/CONTRIBUTING.md), [AGENTS.md](https://github.com/roadgnar/openstreet3d/blob/main/AGENTS.md)
- Every element needs a source that allows reuse; guesses are marked `inferred`.
- No copying or tracing Google Maps, Street View, Apple Maps or other closed maps.
- Files over 5 MB are linked, not committed. Contributed code becomes MIT and block data CC BY 4.0.
- Finished scenes should be glTF or 3D Tiles, hosted elsewhere and linked — [block spec](https://github.com/roadgnar/openstreet3d/blob/main/spec/README.md)

**Licenses** — [license page](https://docs.openstreet3d.org/license), [LICENSE-DATA.md](https://github.com/roadgnar/openstreet3d/blob/main/LICENSE-DATA.md)

| Item | License | What you must do |
|---|---|---|
| Scans, layers, Elm model | CC BY 4.0 | Credit "OpenStreet3D, built by Cyvl and contributors", with a link |
| Browser library, examples | MIT | Keep the notice |
| Python package | Apache 2.0 | Keep LICENSE and NOTICE |
| OpenStreetMap / Overture outlines | ODbL for most layers | Credit; share changed outline data under ODbL |
| USGS, USDA, Census | Public domain | None |

### Inferences
- A safe entry meets the showcase rules: public repo, live page, clean credits, no Street View, no faces or plates.
- "Top my model" is subjective. A side-by-side on the same block with matching camera paths is the easiest to judge.

### Gaps
- Not known: who judges, the deadline, whether other streets, offline renders or team entries count, and who owns the entry. Only the post's author can answer. I did not contact anyone or re-read replies on X.
