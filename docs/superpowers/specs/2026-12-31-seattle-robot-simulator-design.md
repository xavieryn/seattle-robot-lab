# Seattle Robot Simulator: design

Status: approved by Xavier on 2026-12-31, with the answers below included. Nothing is built yet.

## Intent

A delivery-robot simulator on one real, hilly Seattle neighborhood, at real scale, in four seasons including snow. It answers one question a visitor can understand in a minute:

**How much worse does a delivery robot do on the same errand when the season changes, and does practicing in snow fix it?**

Why: it is an entry for Daniel Pelaez's OpenStreet3D challenge ($1,000 to anyone who tops the current model; no written rules found). The reference is John Pignato's [Elm Street Lab robot](https://jpig18.github.io/elm-street-lab/robot/). His README says his sidewalks are flat and his street has no snow. Hills and snow are what this adds.

## What Xavier decided

- One neighborhood only, not the whole city.
- A robot simulator, not a game, done the way Elm Street Lab does it.
- Everything at real scale, with real measurements a visitor can take.
- Different seasons, with snow modeled.
- Winter is 5 cm of snow, with some places cleared.
- 100 robots in each test: one delivery each, in every season.
- Reuse good things from the web wherever the license allows, instead of making them by hand.
- People walking and cars, as settings a visitor can change, to see how everything works together (added after approval).
- The project goes on whatever Daniel says about the challenge.
- As real as possible. When realism and looks or speed conflict, realism wins.

## Goals

1. A neighborhood in meters, built from public data, with a stated error for each kind of measurement.
2. Robots trained in a light simulator and scored in MuJoCo, on blocks they never practiced on.
3. The same deliveries run in summer, autumn, winter and spring.
4. A web page: send a robot somewhere, switch season, see the score, measure anything.
5. Reproducible from a clean checkout with documented commands, on an M4 Pro laptop with 24 GB of memory.

## Non-goals

- All of Seattle. Photo-real facades. A game with levels or points.
- Any claim about real robots or real sidewalk safety.

## Anti-goals

- Made-up detail presented as measured. The measuring tool must refuse, or label as estimated, anything not in the data (doors, windows, snow depth).
- A headline number chosen after seeing results. The comparison is fixed below.
- Snow that is only white paint. It must change the ground and the grip.

## The place

Upper and south slope of Queen Anne, about 675 x 945 m, bounding box `-122.3610,47.6240,-122.3520,47.6325`. Proposed by Claude for its hills; Xavier said yes when asked.

What the data holds in that box, checked 2026-12-31:

| Data | Records | Usable fields |
|---|---|---|
| Building outlines 2023 | 592 | Outline only. No height field |
| Sidewalks (Active) | 334 | Width 313, curb type 333, cross slope 303 |
| Curb ramps (Active) | 346 | Width 314 |
| Sidewalk observations | 1,093 | 671 with uplift height, 192 obstructions |
| Streets | 169 | Slope 163 (max 25%), width 141 |
| Marked crosswalks | 55 | Position only. Width is empty |
| Street trees | 891, 856 in service | Species 891, diameter 882. Height is empty |
| USGS LiDAR 2021 | 12 to 16 points/m², about 2.5 ground points/m² | Elevation, class |

Units in the city layers must be confirmed from metadata. Sidewalk and ramp widths look like inches.

### Curbs

Aerial LiDAR shows the curb, but only as an average. At three test spots (13 street segments), the ground profile averaged along a block showed a step of roughly 10 to 20 cm on most sides, blurred over about 1 m. By eye, about a third of the sides showed less than 10 cm. Results and script: `research_notes/Seattle robot simulator/`.

- Curb height: one measured value per block side, from the averaged step. Where the step is unclear, use the median of measured blocks and mark it estimated.
- Curb position: from the LiDAR step, checked against street width.
- This matters because the robot climbs 8 cm always, 10 cm nearly always and 18 cm never. Curb error crosses that line, so the final test is repeated with every curb 5 cm lower and 5 cm higher.
- Curb shape: a clean vertical step. The true profile is not in the data.
- Ramps: position and width from the city. Slope is computed from the curb height and an assumed length, marked estimated.

### Sidewalks

The city's sidewalk lines are schematic ("not intended to be spatially accurate"). Their widths and planting strips are used; their positions are not. Sidewalks are placed outward from the curb found in the LiDAR. Strips recorded as unimproved are not sidewalks and robots can't use them. Position is checked against an aerial photo.

### Scale

The LiDAR is served in Web Mercator (EPSG:3857), which stretches distances about 1.48 times at this latitude. City layers are in EPSG:2926, US feet. Everything is converted to one local metric frame: x east, y up, z south, origin at the center of the box, elevation in meters. A test compares at least 10 known lengths against the source data. That proves the conversion, not the real street. LiDAR sets the ground everywhere; the city's slope field is only a cross-check.

### Error (Claude's call)

Targets, to be replaced by measured values in stage 1: 0.5 m on horizontal distance, 1 point on street slope, 5 cm on averaged curb height. LiDAR and city layers are compared with each other. No field survey is planned, so the page says "agrees with city data within x", never "accurate to x". Stage 1 fails if curbs can't reach 5 cm of repeatability between the two halves of a block.

## Approaches considered

| Approach | Trade-off | |
|---|---|---|
| A. Whole city, simple | Large, weak up close; curbs can't be checked everywhere | |
| **B. One neighborhood, detailed** | Small enough to check and to train in; not all of Seattle | **Picked by Xavier** |
| C. Both | Most impressive, most work | Claude's first suggestion |

For the engine: extend Elm Street Lab's method (Python, numba, MuJoCo, three.js; MIT licensed). Unity or Unreal would look better but would discard a working robot, trainer and test. Claude's call.

## The parts

1. **`fetch`** downloads city layers and LiDAR tiles for the box once, and records URL and date.
2. **`ground`** makes terrain, streets, sidewalks, curbs and ramps. It writes 5 cm height and obstacle grids in tiles of about 100 x 100 m, and a manifest saying which values are measured and which are estimated. It also exports the area in OpenStreet3D's block format.
3. **`buildings`** gives each outline a height and simple roof shape from LiDAR. Plain materials, no invented windows.
4. **`trees`** places trunks from the city's diameter and crowns from LiDAR where visible. Genus decides evergreen or deciduous, blossom and autumn color.
5. **`seasons`** changes the ground and grip (below).
6. **`sim`** adapts Elm Street Lab's light simulator, robot and MuJoCo test to sloped ground and seasonal grip.
7. **`web`** is the page.

### Seasons

| Season | Looks | Robot feels |
|---|---|---|
| Summer | Full leaves, dry | Dry grip. The baseline |
| Autumn | Color by genus, leaves on the ground | Wet leaves under deciduous trees: patches of low grip |
| Winter | Bare deciduous trees, snow on ground and roofs | Snow fills low spots and softens curbs, less grip, drag, ice patches |
| Spring | Blossom on cherries and others, wet ground | Wet grip |

Snow depth varies with slope and tree cover, and slides off steep roofs. The robot's sensors see the snow surface, not the curb under it. Wheels sink part of the way: fresh snow compresses under the robot, packed snow does not. The body sits only 6 cm above the ground, so snow that stays deeper than that stops it.

The normal winter is 2 cm of snow (changed by Xavier on 2026-12-31 from 5 cm; depth is a setting from 0 to 10 cm). About half the building fronts and half the roads are salted, which leaves them wet, and the rest are not, so a robot meets both on one trip. Clearing goes by whole building front, since that is who shovels, with a fixed random seed. The share cleared comes from a source if one exists, otherwise it is labeled a guess and tested at a low and a high value. Ice appears only in patches.

One normal case per season is written down before any training and gives the headline. The low and high ends of each range are extra tests and never replace it. Each grip and depth value comes from a cited source and is given as a range. Results are reported across that range. If no source is found, the value is labeled a guess.

### People and cars

Settings, each changed on its own: **season**, **people** (none, few, normal, many), **cars** (none, few, normal, many), **sidewalk clearing** (low, normal, high) and **grip** (low, normal, high). The same settings and seed always give the same run.

- People walk on sidewalks and cross at legal crossings. They steer around each other and the robot, and slow down on snow and steep grades.
- Cars drive on the correct side at the posted limit, slower in snow, stop at crossings when someone is in them, and need more distance to stop on low grip. Parked cars are part of the car setting.
- "Normal" comes from Seattle's own pedestrian and traffic counts where they exist. Otherwise it is labeled a guess.
- The robot sees both only through its distance sensors. Hitting a person or a car ends a delivery and is reported separately.
- Cars need a decent open-licensed model. Hand-coded ones looked bad in the earlier experiment.

Claude's call: the main season comparison runs with people and cars off, so the season is the only thing that changes. The same 100 deliveries per season are then repeated with both at normal and reported beside it.

### How far to trust the winter result

Grip, drag and the share of cleared sidewalk are partly guesses, and on the steepest street they decide the outcome. The result is therefore shown as a table across those three, with the normal case marked, never as one number alone.

## The experiment, fixed before results

- **Robots:** same sensors and practice for all, sized like Elm Street Lab's (35 kg, climbs about 10 cm). No robot is told the season. All robots, including the flat-ground one, get two senses Elm Street's robot lacks: tilt and wheel slip. Heights ahead are measured relative to the robot's own tilt, because a 25% hill would overflow the original sensor range.
- **Three kinds:** (1) practiced on flat dry ground; (2) practiced on Queen Anne in summer; (3) practiced on Queen Anne in all four seasons. At least 3 of each, because training is partly luck.
- **Plus one planner** that does not learn, as a reference for what is possible.
- **Clutter:** random boxes are reshuffled in practice and are the same for all robot kinds. Elm Street's robots scored 46 when they practiced among fixed objects and 61 with shuffled boxes, so fixed clutter could hide the season effect.
- **Split:** practice blocks and test blocks don't overlap. The test set is chosen before training.
- **Test:** 100 robots, each with its own fixed delivery of 30 to 200 m, identical in every season. All 100 share one trained brain per run, and don't see each other, so one crash can't change another's score. The page can show all 100 at once. With 100, one robot's score can be off by about 10 points through luck, so results compare the same deliveries season by season, average at least 3 robots, and show the spread. Crossing is allowed at marked crosswalks and at corners with a mapped curb ramp, never mid-block. A delivery ends on the sidewalk in front of a building, not at a door, because doors and front steps are not in the data.
- **Outcomes:** arrived, hit, stuck, tipped, late, left the sidewalk. Sliding alone does not end a delivery, or winter would lose by definition. It is counted separately: more than 0.5 m of movement the wheels did not command.
- **Headline:** deliveries finished out of 100, summer against winter, for robots 2 and 3. Whatever comes out is what gets published, including no difference.

## The page

```
+----------------------+-------------------------------------+
| Seattle Robot Lab    |                                     |
| [ New delivery ]     |        3D street, robot,            |
| Summer Autumn        |        planned path, snow           |
| Winter  Spring       |                                     |
| Practiced: summer    |                                     |
|            all year  |                                     |
|  --%      --%        |                                     |
| summer    winter     |                                     |
| [ Measure ]          |   14.2 m  +/- x  measured           |
+----------------------+-------------------------------------+
```

- Clicking a sidewalk sends the robot there. Switching season replays the same errand.
- Measure: click two points for distance, height difference and slope, with error and "measured" or "estimated".
- Works on a phone. Target 60 fps on the M4 Pro and a first load under 20 MB.
- Says it is a simulation, credits the sources, and says it is not affiliated.

## Checks

- Scale test passes, within the stated error.
- LiDAR street slopes agree with the city's slope field, or differences are explained. In the first check they were within about 4 points.
- The robot climbs, holds and slides on test ramps as the grip physics predicts, before any training.
- The robot code reproduces Elm Street Lab's step-climbing result before hills are added.
- The page has no console errors and a season change does not move buildings or curbs.

## Order of work

1. **One block, all layers, at real scale.** Stop: Xavier looks at it, and the error targets above are met.
2. **Robot on that block** in summer and winter, untrained planner only. Stop: test ramps match the grip physics, and Xavier sees both drives. An equal score is a valid result if the ramp test passes.
3. **The whole neighborhood.**
4. **Training and the fixed test.**
5. **Page, film, OpenStreet3D export and write-up.**

Stages 1 and 2 are the cheap proof. If curbs or snow don't work there, the design changes before the expensive stages.

## Risks

- **Looks.** No facade photos, so it won't match Elm Street up close. The entry has to win on hills, snow and measurement.
- **Contest rules are unknown.** Xavier has decided the project goes on either way. To tie it to the project, the finished area is also exported in OpenStreet3D's block format.
- **License.** USGS LiDAR is public domain. The city layers are public but carry only a no-warranty statement, not a named open license. Confirm before republishing the data itself.
- **Clutter.** Trees and 192 recorded obstructions are known. Other poles and benches may be missing; random boxes fill in, marked as invented.
- **Memory.** The full area at 5 cm is about 255 million cells, so training uses tiles, not one grid.

## Left to the builder

Tile format, roof fitting method, level of detail, network size, number of training steps within a one-night budget, visual style, file layout.

## Credits required

OpenStreet3D (Cyvl and contributors, CC BY-NC 4.0: non-commercial only, checked 2026-12-31) for any part used; Elm Street Lab (John Pignato, MIT) for adapted code; City of Seattle; US Geological Survey 3DEP; MuJoCo.
