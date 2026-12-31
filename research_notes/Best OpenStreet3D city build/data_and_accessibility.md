# Extra open data for a US street model, best area, and accessibility for one person with AI agents

Research date: 2026-12-30. "Checked live" means the public API or page was queried that day. Legal points are source summaries, not legal advice.

## Data: what exists for Somerville and Massachusetts?

### Takeaway
Davis Square has the strongest free stack of the nine candidates: a November 2025 street LiDAR scan with blurred street photos, 2025 aerial imagery at 15 cm, 2021 aerial LiDAR at 8+ points/m², dense OSM shop data, and 119 openly licensed Commons photos within 300 m. The gap is straight-on, current, openly licensed facade photos.

### Cited Findings

| Source | What it gives | Resolution / count | Date | License |
|---|---|---|---|---|
| OpenStreet3D `davis-square` block | Street LiDAR and photos; roofs and hidden ground filled from USGS 3DEP | 2,000,000 points | Captured 2025-11 | CC BY 4.0 — [blocks.json](https://openstreet3d.org/v1/blocks.json) |
| OpenStreet3D city layers | 12 layers: pavement 5,080; markings 6,393; signs 3,782; trees 2,357; drains 1,222; curbs 915; sidewalks 864; streetlights 790; ramps 748; crosswalks 723; poles 652; hydrants 173 | GeoJSON | Date not seen | CC BY 4.0 — [somerville.json](https://openstreet3d.org/v1/cities/somerville.json), [license](https://docs.openstreet3d.org/license) |
| MassGIS 2025 imagery | Orthophotos, RGB + infrared | 15 cm (7.5 cm only on Cape Cod) | Spring 2025 | Public domain, credit requested — [imagery](https://www.mass.gov/info-details/massgis-data-2025-aerial-imagery), [FAQ](https://www.mass.gov/info-details/massgis-frequently-asked-questions) |
| MassGIS 2023 imagery | Same, older; useful for comparison | 15 cm | Spring 2023 | Same — [page](https://www.mass.gov/info-details/massgis-data-2023-aerial-imagery) |
| MassGIS / USGS LiDAR | Roofs, ground, tree volume | QL1, at least 8 points/m², vertical RMSE 10 cm | Spring 2021 | Same — [page](https://www.mass.gov/info-details/massgis-data-lidar-terrain-data) |
| MassGIS building structures | 2D roofprints, not 3D | Polygons | Statewide update from 2025 imagery published May 2026 | Same — [page](https://www.mass.gov/info-details/massgis-data-building-structures-2-d) |
| City of Somerville portal | Buildings, Streets, Zoning, 1 ft Contours, Open Space, Parking Meters, Trash Receptacles, Place Names | GIS files | Portal records updated 2025-02 to 2026-04 | Marked "Public Domain" — [catalog API, checked live](https://api.us.socrata.com/api/catalog/v1?domains=data.somervillema.gov&limit=300) |
| City of Somerville portal | FY2025 Tax Parcels, Impervious Surfaces | GIS files | 2025 | No license stated in the same [catalog](https://api.us.socrata.com/api/catalog/v1?domains=data.somervillema.gov&limit=300) |
| City tree inventory | All public trees, by arborists, kept up in TreeKeeper | City says it cares for more than 12,000 trees | 2017-2018, maintained since | None found — [Urban Forestry](https://www.somervillema.gov/urbanforestry) |
| OpenStreetMap | Within 200 m of Davis Square: 160 buildings (56 with height or levels), 95 named shops/amenities, 35 trees | Vector | Live 2026-12-30 | ODbL — [Overpass, checked live](https://overpass-api.de/api/interpreter), [copyright](https://www.openstreetmap.org/copyright) |
| Overture Maps | Buildings and transportation; places (shop names) | Vector | Release not checked | Buildings and transportation ODbL; places mostly CDLA Permissive 2.0, Foursquare part Apache 2.0 — [attribution](https://docs.overturemaps.org/attribution/) |
| Wikimedia Commons | Photos within 300 m of Davis Square | 119 files: 34 CC BY 4.0, 26 CC BY-SA 4.0, 13 public domain, rest older CC BY / BY-SA | 22 from 2024, 7 from 2025, 11 from 2026 | Per file — [geosearch API, checked live](https://commons.wikimedia.org/w/api.php?action=query&list=geosearch&gscoord=42.3957%7C-71.1218&gsradius=300&gsnamespace=6&gslimit=200) |
| Mapillary | Street photos | Coverage not checked | n/a | User content CC BY-SA 4.0 by default — [terms](https://www.mapillary.com/terms) |
| KartaView | Street photos | Coverage not checked | n/a | Images CC BY-SA — [OSM wiki](https://wiki.openstreetmap.org/wiki/KartaView) |

- License conflict: a data.gov copy of the Somerville Buildings layer says no license information was provided ([data.gov](https://catalog-old.data.gov/dataset/buildings), seen as a search summary only). The city's own portal says Public Domain ([catalog API](https://api.us.socrata.com/api/catalog/v1?domains=data.somervillema.gov&limit=300)).
- OpenStreet3D warns that its city layers were found by computer vision, can sit a metre or more off the scan, miss some items, and mostly cover only part of the city. — [docs](https://docs.openstreet3d.org/accuracy), [full docs](https://docs.openstreet3d.org/llms-full.txt)
- The scan and the federal survey agree to about 6 cm on road height for 80% of 54,477 points, after one 7 cm shift. It has not been checked against surveyed control points. — [accuracy](https://docs.openstreet3d.org/accuracy)
- Every item in several layers links to its source street photo, and the Python package can fetch the nearest photo and overlay LiDAR points on it. Tiles are about 300 MB each. — [full docs](https://docs.openstreet3d.org/llms-full.txt)
- The Elm Street model's first load is about 12 MB. — [model docs](https://docs.openstreet3d.org/model)

### Inferences
- Best enrichment order: Cyvl photos plus LiDAR for facades and street furniture; MassGIS 2025 for roofs and ground colour; 3DEP for roof shape; OSM/Overture for shop names; Commons for close-ups.
- The city TreeKeeper inventory should be better than the 2,357 computer-vision trees for species, but its reuse terms need a question to the city.
- CC BY-SA photos used as textures may carry share-alike to the adapted work. CC BY, public domain, or self-taken photos are simpler.
- ODbL applies to shared changed map data. Keep OSM-derived geometry in a separate file with its credit line.

### Gaps
- Mapillary needs an access token for coverage queries (not requested). The KartaView API failed with a certificate error. No coverage claim is possible for either.
- Commons photos were counted, not inspected. How many show Elm Street facades usefully is unknown.
- Coverage of the raw Cyvl photos and LiDAR beyond the published block was not measured.

## Data: what stands out in the other eight cities?

### Takeaway
Boston has the best city-made 3D buildings with a clear open license. San Francisco has the best-kept tree and footprint data. None has an OpenStreet3D street-level scan.

### Cited Findings
- OpenStreet3D's ready blocks outside Somerville are all aerial, 143,879 to 586,440 points each: Hanover Street Boston (2021), Hollywood Boulevard LA (2023), Lower Broadway Nashville (2022), Bourbon Street New Orleans (2022), 30th Avenue NYC (date unknown), Gaslamp Quarter San Diego (2014), Grant Avenue San Francisco (2023), Pike Place Seattle (2021). — [blocks.json](https://openstreet3d.org/v1/blocks.json)
- OpenStreet3D says of these sources: roofs and ground are good, but storefronts, signs and curbs need a street scan. — [full docs](https://docs.openstreet3d.org/llms-full.txt)

| City | Stands out | Date | License |
|---|---|---|---|
| Boston | "Boston 3D Buildings (Existing)": citywide scene layer, handmade and procedural models, "visualization purposes only" | Sept 2026 | PDDL — [data.boston.gov API](https://data.boston.gov/api/3/action/package_search?q=%22Boston%203D%20Buildings%22) |
| Boston | BPRD Trees (park and street) | Catalog record modified 2026-12-30 | PDDL — [API](https://data.boston.gov/api/3/action/package_search?q=BPRD%20Trees) |
| New York City | 3D model of every building present in 2014, with roof structure and more detail on some landmarks | 2014 survey | License field empty — [NYC Open Data](https://data.cityofnewyork.us/d/u5j4-zxpn) |
| New York City | LiDAR, 8+ pulses/m²; 2015 street tree census | May 2017; 2015 | License not confirmed — [LiDAR](https://catalog.data.gov/dataset/topobathymetric-lidar-data-2017), [trees](https://data.cityofnewyork.us/d/uvpi-gqnh) |
| San Francisco | Street Tree Inventory; Building Footprints with LiDAR-derived height statistics | Both updated 2026-12-29 | PDDL — [catalog API](https://data.sfgov.org/api/catalog/v1?q=building+footprints&search_context=data.sfgov.org), [footprint method](https://datasf.org/blog/new-sf-building-footprints-released-with-3d-characteristics) |
| Seattle | 2021 LiDAR averaging 28.78 first-return points/m², the densest figure found; SDOT Trees; building outlines only 2012 and 2015 found | 2021 | Trees not checked; outlines "custom" — [NV5 report](https://prd-tnm.s3.amazonaws.com/StagedProducts/Elevation/metadata/WA_KingCounty_2021_B21/WA_KingCo_2_2021/reports/WA_KingCounty_2021_B21_Lidar_Delivery_2_Technical_Data_Report.pdf), [Seattle GIS](https://data-seattlecitygis.opendata.arcgis.com/) |
| Los Angeles | 2023 countywide building outlines with heights are listed as limited to LARIAC members; the tree inventory found is from the 1990s | 2023; 1990s | Restricted; trees CC0 — [LA County](https://public.gis.lacounty.gov/arcgis/rest/services/DRP/GISNET_Public/MapServer/434/iteminfo?f=pjson), [LA trees](https://data.lacity.org/d/vt5t-mscf) |
| New Orleans | Building footprints; tree dataset | 2026-08-08; 2026-12-22 | Footprints public domain; trees unstated — [footprints](https://data.nola.gov/d/prh5-qsuf), [trees](https://data.nola.gov/d/3tyj-9x33) |
| Nashville | Building footprints, updated yearly | 2026 | Custom terms — [portal](https://data.nashville.gov/datasets/building-footprints) |
| San Diego | Building outlines from 2017 imagery; the ready LiDAR block is from 2014, the oldest dated one | 2017; 2014 | SANDAG "public domain" wording, with an EagleView/Pictometry credit — [SANDAG](https://geo.sandag.org/server/rest/services/Hosted/Building_Outlines/FeatureServer/info/iteminfo?f=pjson) |

### Inferences
- City 3D models fix massing and roofs, which matter from above. They do not fix storefronts, which matter at eye level.

### Gaps
- Boston's download page refused automated access (HTTP 403), so formats and textures were not verified beyond the API text.
- The Seattle, LA, Nashville, San Diego and NYC LiDAR rows rest partly on search summaries. Re-check before relying on them.
- Street-photo coverage was not compared across cities.

## What is not allowed?

### Takeaway
Do not use Google Street View or Google 3D Tiles as a source, a texture, a tracing guide, or input for an agent to extract facts. Real buildings can be depicted. Real shop signs are lower risk in an expressive work than as branding.

### Cited Findings
- Google Maps Platform terms, section 3.2.3: no scraping, no caching except where expressly permitted, and no creating content based on Google Maps Content. Named examples include making 3D building models from 45° imagery, indexing tree locations from Street View, and using the content "to train, test, validate or fine-tune" AI models. — [Terms](https://cloud.google.com/maps-platform/terms)
- The Map Tiles policy repeats this and lists building 3D or terrain models as a "don't". Your own 3D objects may overlay Photorealistic 3D Tiles only if they were not extracted, traced or derived from them "by hand or machine". — [Map Tiles policies](https://developers.google.com/maps/documentation/tile/policies)
- Google's Street View guidelines prohibit tracing or digitizing, using applications to analyze and extract information, offline copies, and stitching images. This applies to academic, nonprofit and commercial projects. — [Geo guidelines](https://about.google/brand-resource-center/products-and-services/geo-guidelines/)
- Copyright in a constructed building does not let its owner stop pictures or other pictorial representations of it, if it is in or visible from a public place. — [17 U.S.C. § 120](https://uscode.house.gov/us/usc/t17/s120/)
- Trademarks: Activision won summary judgment in 2020 over Humvees in Call of Duty, under the Rogers test for expressive works. — [AIPLA](https://www.aipla.org/detail/news/2020/04/08/activision-beats-humvee-trademark-claims-over-call-of-duty)
- In 2023 the Supreme Court held that Rogers does not apply when a mark is used as a source identifier for the user's own goods. — [Jack Daniel's v. VIP Products](https://www.law.cornell.edu/supct/cert/22-148)
- OpenStreet3D blurs people and vehicles by software before publishing, and says the software can miss some. — [license and privacy](https://docs.openstreet3d.org/license)

### Inferences
- Asking Claude to look at Street View screenshots and describe or rebuild a facade falls inside Google's prohibitions, even if no image is saved.
- Plain shop names in place, no logos in the project's own branding, and a "not affiliated" line keep trademark risk lower.
- Blur or replace any face or plate in your own textures, and check the output by eye.

### Gaps
- No case about real storefronts in a 3D model was verified. Murals and artwork on walls were not researched; § 120 covers buildings, so treat them separately.
- No Massachusetts-specific privacy rule was researched.

## Which area gives the best chance of a clearly better result?

### Takeaway
Build Davis Square in Somerville: redo the same 132 m of Elm Street first, then extend toward the square and Holland Street. Hanover Street in Boston is the runner-up.

### Cited Findings
- Davis Square is the only ready block of kind "street"; the other eight are "aerial". — [blocks.json](https://openstreet3d.org/v1/blocks.json)
- Aerial sources do not provide usable storefronts, signs or curbs. — [full docs](https://docs.openstreet3d.org/llms-full.txt)
- In the SceneWright benchmark, coding agents differed most in layout and geometry, and the best tier still scored only 0.44-0.54 on geometry. — [SceneWright](https://arxiv.org/html/2611.40692v1)

### Inferences
- Same street means a direct before/after comparison with the model to beat. Another city removes that comparison.
- Metric placement is the agents' weak point, and street LiDAR supplies it as measured data. In the other cities the agent would have to guess facades.
- Likely visible wins: facade depth and materials, readable signs, real tree shapes, correct roofs, lighting, and context buildings beyond the block. This was not tested against the existing model.
- Hanover Street's case: PDDL 3D buildings, PDDL trees, and the same MassGIS imagery and LiDAR. It lacks street-level capture, so it needs a photo visit.
- Pick San Francisco only if the goal changes to a larger area seen from above.

### Gaps
- No side-by-side visual review of the current Elm Street model was done here.

## Accessibility: money, tokens, skill, hardware, time

### Takeaway
Data and core tools are free, and entry cost can be one Claude subscription. Published agent-built 3D projects range from about $31 to about $5,100. No source gives a cost for a survey-aligned street like this one.

### Cited Findings

**Claude prices (official pages, fetched 2026-12-30)**

| API model | Input / MTok | Output / MTok | Cache read / MTok |
|---|---|---|---|
| Fable 5.2 | $8 | $40 | $0.20 |
| Opus 5.6 | $4 | $20 | $0.20 |
| Sonnet 5.6 | $2 | $10 | $0.10 |
| Haiku 5.5 (prompts up to 100k tokens) | $0.10 | $0.50 | $0.01 |

Source: [API pricing](https://docs.claude.com/en/docs/about-claude/pricing)

| Plan | Price | Usage |
|---|---|---|
| Pro | $20/month, or $200/year | Includes Claude Code; Fable only with paid credits |
| Max | $100/month | 5x Pro; Fable up to half the weekly limit |
| Ultra | $200/month | 10x Pro weekly; no 5-hour limit for verified accounts |

Source: [plans](https://claude.com/pricing)

- Anthropic publishes no fixed message or token count per plan. — [plans FAQ](https://claude.com/pricing)
- Enterprise Claude Code use averages about $13 per developer per active day and $150-250 per month; 90% of users stay below $30 per active day. — [Claude Code costs](https://code.claude.com/docs/en/costs)
- Agent teams use about 7x the tokens of a standard session when teammates run in plan mode. — [same](https://code.claude.com/docs/en/costs)
- `/usage` shows session tokens by model. On subscriptions its dollar figure is not the bill, and totals reset on `/clear`. — [same](https://code.claude.com/docs/en/costs)
- An image costs ⌈width/28⌉ × ⌈height/28⌉ visual tokens, up to 4,784 on Claude 4.7 and later. — [vision docs](https://platform.claude.com/docs/en/build-with-claude/vision)

**Published costs of agent-built 3D projects (self-reported, none is a real-street reconstruction)**

| Project | Tokens | Cost | Time |
|---|---|---|---|
| [One-prompt three.js scene](https://i10x.ai/news/claude-threejs-test-opus-5-5-fable-5-2-gpt-6-3-astra-cost-3d-scene), Opus 5.5 | 17,840 output | $0.36 | 150 s |
| [Multiplayer 3D browser game](https://dev.to/aiskillsteam/i-built-a-multiplayer-browser-game-with-claude-code-for-31-4jb4) | About 90 million, mostly cache | $31.44, of which $17.30 was fixes | About 1 h of agent time |
| [Godot remake with Blender](https://www.top3d.ai/learn/claude-godot-mcp-3d-game) | Not given | About $6 Claude (estimated by chatbots) + about $34 assets | About 7 h |
| [Saltline browser shooter](https://help.apiyi.com/en/ai-built-3d-game-saltline-550-dollars-8-hours-en.html) (secondary report) | 445 million in, 2.7 million out | About $550 at API prices | About 8 h |
| [Unreal game with Opus 5.6](https://higgsfield.ai/@adilinthewildtempo/blogs/i-built-a-whole-game-with-claude-opus-5-6-every-prompt-and-the-bill) | About 10 billion | $5,112: Claude $3,913, assets $762, GPUs $436 | 12 h given to the agent; about 25 agents, 69 GPU hours |

**GPU rental (on-demand pods, RunPod page dated 2026-12-15):** RTX 3090 $0.50/h, RTX 4090 $0.89/h, A100 PCIe $2.09/h, H100 PCIe $2.89/h, RTX Pro 6000 $2.69/h. — [RunPod](https://www.runpod.io/pricing)
- One builder rented an RTX 4090 at about $0.36/h; ten preview rounds plus a 4K still cost under $1, and a 30 s 1080p film cost $1.64. The builder says stills are fine on a laptop. — [Bishrul Haq, 2026-11-26](https://bishrulhaq.com/posts/rebuild-any-landmark-in-3d)

**3D tools**
- Blender is free for any purpose, and its output belongs to the user. — [Blender FAQ](https://www.blender.org/support/faq/)
- OpenStreet3D's browser library is MIT and its Python package Apache 2.0. — [GitHub](https://github.com/roadgnar/openstreet3d)
- Unreal Engine is free for a solo project at this scale. Sources disagree on the paid-seat threshold: older pages say $1 million annual revenue, and a December 2026 change log reportedly says $10 million. — [EULA](https://www.unrealengine.com/eula/unrealengine), [change log](https://www.unrealengine.com/en-US/eula-change-log/unreal)
- Meshy Pro (AI-made 3D assets) is $20/month for 1,000 credits, at 20-25 credits per generation. Free-plan output is CC BY 4.0. — [Meshy](https://docs.meshy.ai/pricing)

**Skill**
- A self-described non-gamer built a Budapest driving game in five versions by chat, with 4,000+ OSM buildings. They note that most buildings are simple blocks and that this shows when you look closely. — [DEV post](https://dev.to/kondasviktor/im-not-a-gamer-but-i-built-a-3d-driving-game-of-my-city-by-chatting-with-claude-34f4)

### Inferences
- A recognisable street is within reach of a non-expert. Beating a survey-based model needs human judgment on facades, plus some GIS and Blender vocabulary.
- An M4 Pro with 24 GB should suit three.js, Blender modelling and stills. Rent a GPU only for films or Gaussian-splat training. No benchmark on this exact machine was found.
- Cache reads dominate long runs, so long sessions and many parallel agents drive cost more than the code written.
- Record `/usage` before each `/clear` and in every session. Otherwise the project total asked for at the end cannot be rebuilt from that screen.

### Gaps
- No good evidence exists for tokens, cost or hours on a LiDAR-aligned, photo-matched street built by an agent. Do not quote a number; measure a pilot of one facade and scale from it.
- No source says how much of a weekly plan limit such a project uses.
- Tripo pricing refused access (HTTP 403).

## Where do coding agents do badly in 3D, and what helps?

### Takeaway
Agents make scenes that look plausible but are wrong in position, scale and shape. Measured checks, fixed cameras, side-by-side comparison and small fix rounds help. More tokens alone do not.

### Cited Findings
**Weak points**
- SceneWright (30 Nov 2026; 50 outdoor scenes, 22 configurations) concludes that the main gap is "metric reasoning from calibrated views rather than visual plausibility". Tokens and time per run were nearly unrelated to quality. — [SceneWright](https://arxiv.org/html/2611.40692v1)
- In its ranking, Claude Opus 5.5 was in tier 2 of 4. Opus 5.6 was not tested. — [same](https://arxiv.org/html/2611.40692v1)
- It cites earlier work in which vision-model judges picked the geometrically better of two renders at chance level. — [same](https://arxiv.org/html/2611.40692v1)
- In LEGO-Anything, 29.6% of one model's edits lowered the score, and its final scene was 3.2 points below its own best. — [LEGO-Anything](https://arxiv.org/html/2609.36380)
- Anthropic's docs say Claude's coordinate and localization outputs are approximate and should be verified. — [vision docs](https://platform.claude.com/docs/en/build-with-claude/vision)
- Typical errors seen by builders: a floating tower crown, a slab cutting through floors, tables 70 cm above their stems ([Haq](https://bishrulhaq.com/posts/rebuild-any-landmark-in-3d)), and walls you could walk through ([Higgsfield post](https://higgsfield.ai/@adilinthewildtempo/blogs/i-built-a-whole-game-with-claude-opus-5-6-every-prompt-and-the-bill)).

**What helps**
- The strongest agents inspect inputs closely, render and compare often, measure from the given cameras, and avoid editing materials while main items are misplaced. Turned into three skills, these habits raised two weaker models by 12.0% and 7.6%. — [SceneWright](https://arxiv.org/html/2611.40692v1)
- In an indoor-room study, five feedback rounds raised object recall from 33.8% to 38.4%. Ten rounds gave 39.1%, but layout and rotation scores fell. — [Code-as-Room](https://arxiv.org/html/2605.18451)
- One Claude Code builder's loop: same camera, numeric image difference plus overlay, log the worst gap, fix only one to three things per round. Order: geometry, exposure, materials, detail, props. The difference score fell from 927 to 353 in ten rounds. — [Haq](https://bishrulhaq.com/posts/rebuild-any-landmark-in-3d)
- The same builder added an automatic check for floating, intersecting and overlapping parts after finding such errors one screenshot at a time. — [same](https://bishrulhaq.com/posts/rebuild-any-landmark-in-3d)
- Model proportions from close-up photos, not the wide shot. — [same](https://bishrulhaq.com/posts/rebuild-any-landmark-in-3d)
- Another build used a separate agent that only judges and lists the ten worst problems. — [Higgsfield post](https://higgsfield.ai/@adilinthewildtempo/blogs/i-built-a-whole-game-with-claude-opus-5-6-every-prompt-and-the-bill)
- Start with a small box, one stage at a time, with one fixed camera. — [Gizmo Labs](https://gizmo-labs.com/guides/claude-code-blender-city/)

### Inferences
- For Davis Square, use distance from model surface to LiDAR points as the main score, and image comparison with the licensed street photos as the second. A screenshot loop alone can approve wrong geometry.
- Save a scored version after each round and keep the best one, because late edits can make the scene worse.

### Gaps
- The benchmarks use synthetic or simulated scenes. None tests a real US street with LiDAR given to the agent.
- Most first-hand posts are single projects without controls.
