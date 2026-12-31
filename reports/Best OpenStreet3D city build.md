# Beat Elm Street on Elm Street

**Rebuild the same 132 metres of Elm Street in Davis Square, Somerville, before trying anything bigger, and start with one storefront.** The existing model is accurate from a distance but breaks up close, and the public scan behind it holds panoramas with about twice the detail of its storefront textures. The best approach for one person is a mesh street built by Claude Code: LiDAR sets the dimensions, street photos set the appearance, Blender bakes the light, and three.js shows it in a browser. The main technical risk is camera position: on the Elm block, no photo with a published exact pose is itself public, so those poses must be solved first. The data and core tools are free, a Claude subscription starts at $20 a month, and an M4 Pro with 24 GB should be enough. No source supports a token, cost or hours figure for the full build, so the pilot has to measure one. Treat the $1,000 as a bonus: no written terms, deadline or judging criteria were found, and the replies on X were not read.

*How to read the claims: linked statements come from sources checked on 30 December 2026. "Inference" marks a conclusion drawn from them. "Judgment" marks a recommendation or a threshold proposed here. This research did not run the current model live, run the project's code, or test the pipeline below.*

## The $1,000 offer is a public dare without published rules

OpenStreet3D is an open project, built by Cyvl and contributors, that serves 3D street data. Its [post on X](https://x.com/daniel__pelaez/status/2137992678956785771) shows a 22-second video of a Davis Square street model and offers $1,000 to top it. **Searches of the site, documentation, repository templates and issue list found no mention of a prize**, and the obvious pages for terms return 404 ([home page](https://openstreet3d.org/), [full docs](https://docs.openstreet3d.org/llms-full.txt), [issues](https://github.com/roadgnar/openstreet3d/issues?q=)). The only formal submission route is the showcase form. It asks for a public code repository and a card picture, bars faces and licence plates, strongly prefers a live page, and says nothing about money ([showcase rules](https://docs.openstreet3d.org/share)).

"City" oversells what is there today. **Elm Street is the only full 3D model listed** ([models.json](https://openstreet3d.org/v1/models.json)). Nine ready-made blocks exist as point clouds. Davis Square is the only one scanned at street level; the other eight, in Boston, Los Angeles, Nashville, New Orleans, New York, San Diego, San Francisco and Seattle, come from aircraft ([blocks.json](https://openstreet3d.org/v1/blocks.json)). The project itself says aerial sources lack usable storefronts, signs and curbs ([full docs](https://docs.openstreet3d.org/llms-full.txt)).

That settles the location. Working on the same street gives judges a direct before-and-after, and Somerville is the only listed place where the project's own data supports eye-level work without a site visit (inference). Hanover Street in Boston is the runner-up because the city publishes openly licensed [3D buildings](https://data.boston.gov/api/3/action/package_search?q=%22Boston%203D%20Buildings%22), but it would need its own street photos.

### The current model is strong at layout and weak up close

The published model is a compact three.js scene of [11.8 MB](https://openstreet3d.org/v1/models/elm-street/model.json). Its shop order, curbs, crossings and tree positions are worth preserving. Its weaknesses, seen in the video, textures and code, are the opening:

| What a viewer notices | Evidence | Your answer |
|---|---|---|
| Smeared shop signs | Storefront atlas has 2 cm pixels and visible ghosting ([atlas](https://openstreet3d.org/v1/models/elm-street/fronts.webp), [shader](https://github.com/roadgnar/openstreet3d/blob/main/model/src/shaders.js)) | Re-project from cleaner, sharper photos |
| Flat facades and painted-on interiors | Window mullions exist in the data, but the viewer does not draw them ([viewer source](https://github.com/roadgnar/openstreet3d/blob/main/model/src/index.js)) | Real recesses, frames, awnings and room depth |
| Generic trees | Real positions, stock shapes ([model README](https://github.com/roadgnar/openstreet3d/blob/main/model/README.md)) | Species-like shapes in one consistent season |
| An empty street | The scene's car list is empty ([place.json](https://github.com/roadgnar/openstreet3d/blob/main/data/models/elm-street/place.json)) | Parked cars, bikes, poles and wires |
| One time of day | Only the golden-hour light files ship ([light.json](https://github.com/roadgnar/openstreet3d/blob/main/data/models/elm-street/light.json)) | A second mood, such as wet dusk |
| Black patches at curb ramps, pale background boxes | Seen in stills from the [video](https://x.com/daniel__pelaez/status/2137992678956785771) | Clean ground mesh and believable distant blocks |

**Compare against the video, not only the public model.** The video shows pedestrians that the public files do not contain, so it probably came from a fuller private build (inference). The project's own showcase entry also describes its film as an "earlier, more detailed build" of the block ([projects.json](https://github.com/roadgnar/openstreet3d/blob/main/showcase/projects.json)). The viewer source is published, but the code that turned scans and photos into the model is not ([repository](https://github.com/roadgnar/openstreet3d)).

## Elm's photos are sharp, but their positions must be solved

The public scan is richer than the documentation suggests. City-wide it includes [38,469 panoramas](https://dcygqrjfsypox.cloudfront.net/0e9ad4538ce0a1b7876a5bcfd6275a942b2f92472dfa4b85e93f424eb4a62eda/hackathon/parquet/layers/panoramicImagery.parquet) at 5376 x 2688, plus [311,784 posed frames](https://dcygqrjfsypox.cloudfront.net/0e9ad4538ce0a1b7876a5bcfd6275a942b2f92472dfa4b85e93f424eb4a62eda/hackathon/parquet/frames.parquet), of which only 18,276 have a public image.

The research notes seem to disagree about how many posed photos are usable. They were counting different areas:

| Area | Posed photos with a public image | What it means |
|---|---|---|
| Within 100 m of the Davis Square data origin | 56 | Good place to test a pose solver against known answers |
| Along the Elm Street model's own block | **0 of 240 posed frames** | Cannot anchor the build directly |
| Along the Elm block, other imagery | 144 panoramas and 22 front photos, without full poses | The actual texture source |

*Counts were computed from the parquet indexes linked above. The Elm figures rely on a fitted model position, in which 16 of 19 matched features fell within 1.2 m; that position is not published by the project.*

Panoramas carry position and bearing only, and the SDK states that they have [no pose](https://github.com/roadgnar/openstreet3d/blob/main/sdk/src/openstreet3d/photos/scene.py). The 240 frames still help, because their published poses trace the survey car's path. About 31% of the Elm panoramas were taken within one second of a posed frame, which gives those solves a starting point; the rest need image matching or alignment to the LiDAR (inference). **If Cyvl released the hidden Elm images, this risk would shrink sharply**, so that is the most valuable question to ask. Frames marked non-public should not be probed for.

The reward for solving poses is real. A panorama gives roughly 100 pixels per metre on a facade 8 m away, against 50 in the current atlas (inference from image size). Eight drive passes also give several chances to replace a passing car with a clean view. Expect flaws: one sampled panorama had a smeared lens on one side, and another appeared to show an unblurred pedestrian.

Three data traps would waste early sessions:

- **`davis-square.bin` does not cover the Elm model.** It has a 70 m radius, and the model's near end is about 77 m from its origin. Use the raw [Elm LiDAR tile](https://dcygqrjfsypox.cloudfront.net/0e9ad4538ce0a1b7876a5bcfd6275a942b2f92472dfa4b85e93f424eb4a62eda/ptcld_copc/global_xyz_rgb_icgu_80_10000_12000.copc.laz): 311 MB and 106.9 million points.
- **The standard `laspy` reader returns zero points from these tiles.** The repository includes a [workaround](https://github.com/roadgnar/openstreet3d/blob/main/sdk/src/openstreet3d/photos/copc_flat.py). The sampled Elm patch also had no colour, so colour must come from photos.
- **City layers are thin here.** Near the Davis Square origin they include trees, curbs, ramps and markings, but no signs, poles, streetlights or hydrants even within 300 m ([Somerville layers](https://github.com/roadgnar/openstreet3d/tree/main/data/cities/somerville)). Take those from photos and LiDAR.

### Photo rights are unconfirmed

One research note lists the street photos as CC BY 4.0; the other two found that photos are not named explicitly. The [licence page](https://docs.openstreet3d.org/license) covers "our street scans and city layers", while [LICENSE-DATA.md](https://github.com/roadgnar/openstreet3d/blob/main/LICENSE-DATA.md) names repository folders rather than the server holding the photos. The repository's [AGENTS.md](https://github.com/roadgnar/openstreet3d/blob/main/AGENTS.md) does list Somerville photos as available without an account, but access is not a licence. **Build privately now, and get written confirmation before publishing textures made from the photos.**

Google Street View and Google 3D Tiles are off limits. Google's terms bar creating content from its maps, including 3D building models ([terms](https://cloud.google.com/maps-platform/terms)), and its Street View rules prohibit tracing and extracting information ([guidelines](https://about.google/brand-resource-center/products-and-services/geo-guidelines/)). Asking Claude to describe a facade from a Street View screenshot falls inside that ban (inference).

## Build in seven stages, and stop when a check fails

A mesh street wins over the alternatives for this data (judgment). Gaussian splats, which rebuild a scene from many photos, look best only near the camera path, and views away from a driven path remain [a challenging task](https://arxiv.org/abs/2508.15529). Elm's panoramas sit about 7 m apart in the roadway, so a splat would likely smear at the sidewalk. Unreal Engine looks excellent but is hard to deliver in a browser. World models do not stay faithful to a real street.

Coding agents have a specific weakness here. The November 2026 SceneWright benchmark found their main gap is **"metric reasoning from calibrated views rather than visual plausibility"**, and that tokens spent were nearly unrelated to quality ([SceneWright](https://arxiv.org/html/2611.40692v1)). They make scenes that look right and measure wrong. Every stage therefore ends in a check that does not depend on Claude's opinion. The numeric thresholds are proposed starting points, not published standards; adjust them after the pilot.

### Stage 0. Ask Cyvl and freeze the baseline

Send the questions listed at the end. Meanwhile, run the live Elm model, save 8 to 12 fixed camera views, and pair each with a real photo. Record its load size and frame rate on your Mac.

**Check:** the same script reproduces the same views twice, and the browser reports the real GPU. On macOS, launch Playwright's Chromium with `--use-angle=metal --enable-gpu`, and stop if it names SwiftShader, which is software rendering ([guide](https://cheatsheets.davidveksler.com/photorealism-blender-threejs.txt)).

### Stage 1. Build one facade and measure its tokens

Choose one storefront that looks bad in the current model and is clean in at least two panoramas. The Burren and Buffalo Exchange both have ghosted lettering in the video, so inspect those first. Then work in this order:

1. **Prove the pose solver near the Davis Square origin.** Hide the published poses of a few public front photos, solve them, and compare the answers.
2. **Solve the Elm panoramas for the chosen facade.** Start from their position and bearing, use the posed car path where timestamps are close, then align to LiDAR edges.
3. **Build the facade.** Fit the wall to LiDAR, rectify the best views, remove cars and the watermark, and model the recesses, frames, sign and glass.
4. **Record usage.** Use a fresh session. Note `/usage` before any `/clear`, because its totals [reset on `/clear`](https://code.claude.com/docs/en/costs), and run `/Users/xavieryn/github/cyvlopencity/tools/tokens.py` before and after. That script sums local transcripts, subagents included, but only for sessions started in this project folder.

**Check:** all four must hold.

| Test | Proposed pass mark |
|---|---|
| Position | LiDAR edges land within about 10 pixels of the same edges in a panorama not used for the solve (about 10 cm at 8 m) |
| Shape | Median distance from model wall to LiDAR is 5 cm or less |
| Look | Someone who has not seen either version prefers yours in a blind side-by-side, and can read the sign |
| Cost | Tokens, active hours and number of fix rounds are written down, with setup separated from facade work |

If position fails, do not scale up. Wait for Cyvl's images, use the project's Davis Square end where posed photos exist, or arrange new photos on site.

### Stage 2. Lock the geometry of all 132 metres

Extend the ground, curbs, walls and openings along the block in plain grey. Mark every guess as `inferred`, which the project's [contributor rules](https://github.com/roadgnar/openstreet3d/blob/main/AGENTS.md) require. Use [MassGIS 2021 LiDAR](https://www.mass.gov/info-details/massgis-data-lidar-terrain-data) for roofs.

**Check:** a script reports model-to-LiDAR distance for each building and flags floating, overlapping or intersecting parts. No materials work starts while a main element is misplaced, a habit the benchmark links to its [strongest agents](https://arxiv.org/html/2611.40692v1).

### Stage 3. Set the light before adding detail

One practitioner's order is broken rendering first, then light and shadow, then large shapes, materials and small geometry, because "adding assets under bad light wastes the assets" ([guide](https://cheatsheets.davidveksler.com/photorealism-blender-threejs.txt)). Bake final light in Blender. The new three.js baker is useful for previews, but its ray-traced mode [ignores texture maps and skips instanced meshes](https://threejs.org/docs/pages/RayTracedRadiosity.html). Pin the three.js version: r188 is nine days old and removed several older rendering passes.

**Check:** the grey street already looks believable in all fixed views, with no black patches at the ramps.

### Stage 4. Finish every storefront

Repeat the pilot recipe one building at a time. Add shallow interiors behind the glass and reduce the November sunlight baked into the photos, or it will fight the new sun.

**Check:** each facade passes the pilot's position, shape and look tests, and every texture has been inspected by eye for faces, plates and the Cyvl watermark.

### Stage 5. Add trees, street life and a second mood

Trees come first because they hide box shapes, then parked cars, poles and wires. Add wet dusk with lit shops only when golden hour is finished. Moving people come last, since they are easy to get wrong (judgment).

**Check:** random camera positions look as good as the chosen ones. Keep a scored copy of every round, because late edits can hurt: in one study, [29.6% of a model's edits lowered its score](https://arxiv.org/html/2609.36380).

### Stage 6. Publish the proof with the model

Ship a live page with a slider between the real photo, the old model and yours, along with a public repository, credits and a "not affiliated" line. Aim for a first view of 10 to 15 MB (judgment).

**Check:** it loads on another computer and a phone, meets every showcase requirement, and Cyvl has confirmed photo rights in writing.

Extend toward the square and Holland Street only after this. A time-boxed splat test is optional. If someone can visit, an overcast early-morning walk with straight-on photos of each shop would improve the result more than any software change (judgment).

## Access is cheap; judgment and iteration are the real cost

| Barrier | Verdict | Evidence |
|---|---|---|
| Money | Low to start | Data, Blender and three.js are free. Claude Pro is $20 a month, Max $100, Ultra $200 ([plans](https://claude.com/pricing)) |
| Hardware | Your Mac should do | A 3D-object generator runs on an [M4 Pro with 24 GB](https://github.com/shivampkumar/trellis-mac); no Blender bake or street-size timing was found for this machine |
| Rented GPU | Optional | An RTX 4090 is listed at [$0.89 an hour](https://www.runpod.io/pricing), for films or large splats |
| Skill | Moderate | A self-described non-gamer built a [driving game of Budapest](https://dev.to/kondasviktor/im-not-a-gamer-but-i-built-a-3d-driving-game-of-my-city-by-chatting-with-claude-34f4) by chat, but says its simple blocks show up close |
| Time | Unknown | No comparable project reports hours for a survey-aligned real street |

A recognisable street is within reach of a non-expert. **Topping a survey-based one is harder**: it needs a person who can spot a wrong facade, plus basic mapping and Blender vocabulary (inference).

### Published token counts vary too widely to budget from

These figures are self-reported, and none is a reconstruction of a real street:

| Project | Tokens | Cost | Time |
|---|---|---|---|
| [One-prompt three.js scene](https://i10x.ai/news/claude-threejs-test-opus-5-5-fable-5-2-gpt-6-3-astra-cost-3d-scene) | 17,840 output | $0.36 | 150 seconds |
| [Multiplayer browser game](https://dev.to/aiskillsteam/i-built-a-multiplayer-browser-game-with-claude-code-for-31-4jb4) | About 90 million, mostly cache | $31.44 | About 1 hour of agent time |
| [Browser shooter](https://help.apiyi.com/en/ai-built-3d-game-saltline-550-dollars-8-hours-en.html) (secondary report) | 445 million in, 2.7 million out | About $550 | About 8 hours |
| [Unreal game](https://higgsfield.ai/@adilinthewildtempo/blogs/i-built-a-whole-game-with-claude-opus-5-6-every-prompt-and-the-bill) | About 10 billion | $5,112, including $3,913 for Claude | 12 hours, about 25 agents |

The costs run from cents to thousands of dollars, so quoting one as your estimate would be guesswork. What they do show is where tokens go. Long sessions repeatedly re-read their own history, and parallel agents multiply that. Anthropic says agent teams use about [seven times the tokens](https://code.claude.com/docs/en/costs) of a standard session when teammates run in plan mode.

After the pilot, multiply the facade cost by the number of facades, then add geometry, lighting and assembly as separate measured items. Three habits keep the total down: use one main session per stage, crop images to the facade being fixed, and change only one to three things per round. The last came from a builder whose image-difference score fell [from 927 to 353 in ten rounds](https://bishrulhaq.com/posts/rebuild-any-landmark-in-3d). On a subscription, the dollar figure in `/usage` is [not your bill](https://code.claude.com/docs/en/costs), and Anthropic does not publish a fixed token allowance per plan.

## Seven questions for Cyvl decide how far to go

| # | Question | Why it matters |
|---|---|---|
| 1 | Is the $1,000 offer still open, and what are the deadline, judge and criteria? | Nothing written was found |
| 2 | What counts as an entry: same street only, or any street? Are offline renders and teams allowed? | Confirms the choice of Elm Street |
| 3 | Is the thing to beat the public model or the fuller version in the video? | They appear to differ |
| 4 | Can you release the images for the 240 posed frames on the Elm block, or full poses for its 144 panoramas? | Removes the main technical risk |
| 5 | Are the server-hosted photos, panoramas and LiDAR tiles CC BY 4.0, including textures made from them? | Needed before publishing |
| 6 | May the Cyvl watermark be removed from derived textures if credit is given elsewhere? | The name and logo are [outside the licence](https://github.com/roadgnar/openstreet3d/blob/main/LICENSE-DATA.md) |
| 7 | How long will the `hackathon` data folder stay online, and who owns a winning entry? | Affects downloads and your rights |

Download the Elm tile, indexes and chosen panoramas early, since nothing says how long that folder will remain.

## Conclusion

The advantage here is not a bigger city or a larger token budget. It is a street where every claim can be checked against a laser scan and a photograph. That suits one person with an agent, because the scan supplies the measurement that agents lack, and the person supplies the eye that automated scores lack.

The decision comes after one facade. If its position can be solved, the rest is repeatable work with a measured price. If it cannot, more tokens will not rescue it, and the next step is better photos from Cyvl or from the sidewalk.
