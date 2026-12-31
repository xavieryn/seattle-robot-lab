# Prior art, per build task

Accessed 2026-12-31. Licence "opened" = licence file or API licence field read. Scout's finds (visuals_and_reuse.md) not repeated.

## Task 4: buildings and trees

| Find | Licence | What it does / fit | Verdict |
|---|---|---|---|
| McPherson Urban Tree Database, https://agdatacommons.nal.usda.gov/articles/dataset/Urban_tree_database/27006565 | CC0 (opened, API field) | Per-species equations: trunk diameter (DBH) to height and crown width, US urban trees, has a Pacific Northwest region (region list not opened; USDA archive page returned 403) | **Use it.** Fills tree height, which the city layer lacks; our DIAM is in inches, the database is metric (convert) |
| ez-tree, https://github.com/dgreenheck/ez-tree | MIT (opened) | Procedural trees in three.js | **Use it** for looks only, sized by the equations above |
| roofer (3DBAG), https://github.com/3DBAG/roofer | GPL-3.0 (opened) | LoD2.2 roofs from footprints + point cloud; C++ | **Build our own.** Expects classified building points, a heavy build, and we only need eave, ridge and flat/pitched |
| City4CFD, https://github.com/tudelft3d/City4CFD | AGPL-3.0 (API field) | LoD2 city reconstruction for wind simulation | **Skip**: same reason, stronger licence |
| 3dfier, https://github.com/tudelft3d/3dfier | GPL-3.0 (API field) | Extrudes footprints to LiDAR percentile heights (LoD1) | **Copy the idea**: height = percentile of points inside the footprint |
| City of Seattle 3D buildings | - | None found: city publishes 2D footprints; paid third-party models exist ($399+, AWS/Sanborn) | **Build our own** |

- Method for our roofs: points inside footprint (buffer in 0.5 m), drop below ground + 2 m, eave = low percentile near the outline, ridge = 95th percentile, pitched if two planes fit better than one. See sources.md E18.

## Task 5: see it and measure it

Elm Street Lab, https://github.com/jpig18/elm-street-lab , MIT (opened: "Copyright (c) 2026 John Pignato"). Keep the notice when copying.

| Part | Files | Copy as is? |
|---|---|---|
| Viewer | robot/index.html, robot/index.js, common/shell.js, common/page.css | No as is. shell.js imports `https://openstreet3d.org/lib/model.js` and loads their block. Copy the page shell, controls and playback pattern |
| Data preparation | common/street.py | No. Hard-wired to Elm Street (UTM 19N, their azimuth, their model) |
| Measuring | none found: `measure` in index.js is path length, not a user tool | Build |
| Robot, planner, drive, train | robot/src/robot.py, planner.py, drive.py, train.py, env.py, world.py | See Task 7 |

| Find | Licence | Fit | Verdict |
|---|---|---|---|
| OpenStreet3D viewer, https://github.com/roadgnar/openstreet3d | code MIT (opened); the site marks its data CC BY-NC 4.0 | `openModel` gives camera, click and labels in three.js; could show our block if exported in its format (not tried) | **Copy the idea**, or use `openModel` if export is cheap. Do not reuse their data (non-commercial) |
| three-mesh-bvh, https://github.com/gkjohnson/three-mesh-bvh | MIT (API field) | Fast click-picking on large meshes | **Use it** only if plain raycasting is slow |
| Potree, https://github.com/potree/potree | custom licence file (not read through) | Point-cloud viewer with measuring tools | **Skip**: wrong data type, large |

- `window.lab.measure(a, b)` is a few lines over the height grid. **Build our own.**

## Task 6: snow and grip

| Find | Licence | What it does / fit | Verdict |
|---|---|---|---|
| Project Chrono, https://github.com/projectchrono/chrono | BSD-3 (opened) | Has a deformable "SCM" terrain (Bekker-Wong type) with wheel sinkage (from my knowledge, not checked today). Separate C++ engine, not MuJoCo | **Skip**; possible later cross-check |
| mjlab, https://github.com/mujocolab/mjlab (docs: https://mujocolab.github.io/mjlab/source/randomization.html) | Apache-2.0 (API field) | Randomizes friction by writing model arrays at reset | **Copy the idea** |
| MuJoCo friction rule (mjlab docs, search summary) | - | A higher-priority geom's friction wins; otherwise the element-wise maximum of the two | **Important for Task 6/7**: Elm Street sets friction on wheels and ground alike, so lowering only the ground changes nothing. Set both, or give the ground higher priority, and test it |
| Snow or ice terrain example in MuJoCo | - | None found | **Build our own** (model in sources.md D14) |

- Changing grip by place: per step, look up the grid under each wheel and write that wheel geom's friction; apply drag as an external force.

## Task 7: the robot, trained to drive

**Elm Street Lab** (MIT, opened; files read):
- `robot.py`: MuJoCo model, 35 kg, six 12 cm wheels, hfield ground, `step_test`, `turn_test` (TURN 1.6). **Copy**, then change grip and drag.
- `env.py`: training is its own fast numba simulator on the height grid, not MuJoCo. 92 inputs (36 rays, 45 ground samples, 11 state). **Copy and adapt**; snow grip must be added to `move`.
- `train.py`: PPO (stable-baselines3, MIT), 512 parallel streets, 8 million steps default, network saved as npz.
- `planner.py`: Dijkstra on a cost grid plus path follower. **Copy** (this is the untrained planner for stage 2).
- `drive.py`: tests the policy in MuJoCo. `index.js` runs the same 3-layer net in the browser from `robot/results/policies.bin`. **Copy**.
- Their trained policies: flat Elm Street, no snow. Same input layout would let us try one as a baseline (**try it**; not tested).

| Other | Licence | Fit | Verdict |
|---|---|---|---|
| MetaUrban, https://github.com/metadriverse/metaurban ; URBAN-SIM, https://github.com/metadriverse/urban-sim | Apache-2.0 (MetaUrban file opened; URBAN-SIM API field) | Sidewalk micromobility simulators with RL; own engines, not MuJoCo/browser; pretrained weights not checked | **Build our own**; cite as prior work (matters for the "first" claim) |
| MuJoCo Playground, https://github.com/google-deepmind/mujoco_playground | Apache-2.0 (opened) | RL tasks on MuJoCo/JAX; no sidewalk robot found | **Skip** |

## Task 8: people and cars

| Find | Licence | Fit | Verdict |
|---|---|---|---|
| SUMO, https://github.com/eclipse-sumo/sumo | EPL-2.0 (opened) | Full traffic + pedestrian simulator, can export trajectories; needs install and a network import; cannot react to our robot unless run live | **Skip** |
| PySocialForce, https://github.com/yuxiang-gao/PySocialForce | MIT (opened) | Social-force walkers in Python; last push 2022 | **Copy the idea** (the few force terms), not the package |
| RVO2, https://github.com/snape/RVO2 | Apache-2.0 (opened) | Collision avoidance, C++ | **Skip** unless walkers jam |
| JuPedSim, https://github.com/PedestrianDynamics/jupedsim | not identified by API, not read | Pedestrian dynamics | **Skip** |
| mixedTraffic, https://github.com/MTGermany/mixedTraffic | GPL-3.0 (API field) | Browser road traffic | **Skip** (GPL) |

- **Build our own**: walkers follow sidewalk centre lines with a simple push-apart term; cars follow lane lines at set speed with stop-for-obstacle. Numbers in sources.md C10-C11. No JavaScript social-force library turned up (one search).

## Tree crowns from trunk size

**Source (opened, downloaded by script, no login):** City of Portland `Park_Tree_Assessment`, 25,737 park trees with Species, DBH, TreeHeight, CrownWidthNS/EW.
https://services.arcgis.com/quVN97tn06YNGj9s/arcgis/rest/services/Park_Tree_Assessment/FeatureServer/0
- Terms (item licence field, opened): "distributed under the terms of the City of Portland Data Distribution Policy ... provided as is". **No named open licence**; the policy text was not found. City ordinance 188356 calls for open licensing (summary only). Credit "City of Portland"; ship fitted numbers, not their rows.
- Units (from the values): DBH inches, height and crown feet. The fits below output metres.
- The equations are **my own least-squares fit** (log-log) of that data, not published ones. `C` = crown width (mean of NS, EW), `H` = height.
- Ag Data Commons lists the Urban Tree Database as CC0, but its only file is a link back to the Forest Service host that refuses scripts. Not used.

`C_m = a * DBH_in ** b` and `H_m = a * DBH_in ** b`. "Spread" = one standard deviation as a multiply/divide factor.

```python
# genus: (crown_a, crown_b, crown_spread, height_a, height_b, height_spread, n, dbh_lo_in, dbh_hi_in)
TREE_ALLOMETRY = {
    "Prunus":     (1.994, 0.569, 1.33, 3.657, 0.365, 1.42, 1351, 2, 32),
    "Crataegus":  (2.554, 0.483, 1.22, 3.697, 0.389, 1.25,  314, 1, 32),
    "Acer":       (1.859, 0.649, 1.27, 2.291, 0.644, 1.33, 3578, 2, 52),
    "Aesculus":   (1.295, 0.715, 1.19, 2.199, 0.648, 1.20,  115, 2, 50),
    "Salix":      (1.636, 0.622, 1.25, 3.387, 0.420, 1.27,   58, 2, 53),
    "Pinus":      (1.196, 0.696, 1.24, 1.561, 0.798, 1.37, 1003, 2, 39),
    "Malus":      (1.988, 0.599, 1.22, 2.109, 0.524, 1.29,  314, 2, 23),
    "Robinia":    (1.799, 0.621, 1.23, 5.105, 0.412, 1.36,  150, 1, 57),
    "Cornus":     (1.782, 0.648, 1.31, 2.518, 0.600, 1.31,  371, 1, 25),
    "Parrotia":   (0.886, 1.036, 1.24, 2.814, 0.522, 1.21,   30, 1, 20),
    "Fagus":      (1.022, 0.861, 1.27, 2.414, 0.702, 1.26,  255, 2, 48),
    "Quercus":    (1.294, 0.783, 1.29, 2.923, 0.626, 1.25, 2076, 1, 58),
    "Gleditsia":  (1.940, 0.685, 1.21, 2.876, 0.566, 1.26,  155, 1, 24),
    "Magnolia":   (1.530, 0.681, 1.30, 2.650, 0.522, 1.31,  278, 1, 33),
    "Thuja":      (1.683, 0.527, 1.24, 2.642, 0.621, 1.28,  946, 1, 54),
    # fallbacks
    "small_broadleaf": (1.873, 0.601, 1.31, 3.025, 0.444, 1.38,  2683, 1, 31),  # Arbutus, Ligustrum
    "large_broadleaf": (1.522, 0.713, 1.32, 2.584, 0.635, 1.33, 12062, 1, 53),  # unknown, Paulownia, others
    "conifer":         (1.410, 0.618, 1.29, 2.031, 0.798, 1.37, 10517, 2, 60),  # Juniperus, Taxus
}
```

**Coverage:** genus-specific for 107 of our 122 records; the other 15 use a fallback.

**Check against this block's LiDAR** (`web/data/meta.json`):
- 11 measured crowns (7 Prunus, 3 Malus, 1 Crataegus): predicted / measured median **1.58** (mean 8.1 m predicted vs 5.3 m measured; mean absolute error 3.3 m).
- 59 LiDAR heights: predicted / measured median 1.56.
- 17 "at least" crowns: 16 predictions are at or above the measured floor.
- Likely reasons, not proven: Seattle street trees are pruned and root-bound while these are park trees; the flight was mid-April (thin leaves); crowns that could be measured are the isolated, smaller ones.
- **Advice:** height already comes from LiDAR, so keep it. For crowns without a measurement, a height-based correction is safer than raw DBH: multiply the prediction by (LiDAR height / predicted H), limited to 0.5-1.2, then never go below the LiDAR floor. That correction is my suggestion and is untested.

## The real robot

Only Starship, Serve and the Washington rule were checked. Coco, Kiwibot, Amazon Scout, Cartken, Avride, Ottonomy: **no specs opened** (pages 403/404 or not searched).

| Fact | Value | Source (kind) |
|---|---|---|
| Starship mass empty | "approx. 38kg / 83 lbs. without cargo" | https://www.starship.xyz/faq/ (maker, opened) |
| Same, other sources | 35 kg total (https://wevolver.com/specs/starship-technologies-starship-robot), 25 kg (Wikipedia), 23 kg (dimensions.com) | third party; older models likely |
| Payload, box | 10 kg; box 400 x 320 x 340 mm | Wevolver (third party) |
| Size, no flag | 697 x 569 x 571 mm | Wevolver (third party) |
| Speed | about 4 mph / 6.4 km/h (1.8 m/s) | maker FAQ |
| Wheels, curbs | 6 wheels, bogie, goes up and down curbs; **no height given** | maker FAQ |
| Snow, rain | "almost all weather conditions"; "significant snowfall" may pause service until sidewalks are swept | maker FAQ |
| Battery, sensors | 1260 Wh, over 12 h driving; ultrasonics, 12 cameras, radar | Wevolver |
| Serve Gen3 | top 11 mph (4.9 m/s), larger wheels, suspension; 14 h / 48 miles | https://newatlas.com/technology/serve-robotics-third-generation-autonomous-delivery-robot/ (press, opened); no mass found |
| Washington law | under **120 lb (54.4 kg) without cargo**, max **6 mph (2.7 m/s)** | https://app.leg.wa.gov/RCW/default.aspx?cite=46.75&full=true (regulator, opened) |
| Seattle permit for delivery robots | **none found** | one search |
| Wheel diameter, driven wheels, clearance, curb height, max slope, motor torque | **not found** for any real robot | - |

### Physics (computed; inputs marked guess are mine)
Guesses: body centre of mass 0.25 m up, payload centre 0.38 m, half track and half wheelbase 0.25 m, wheel radius 0.12 m.

| | empty 38 | meal 41.5 | full 48 kg |
|---|---|---|---|
| Centre of mass height | 0.25 m | 0.26 m | 0.28 m |
| Static tip angle (side or pitch) | 45 deg | 44 | 42 |
| Torque per wheel, 20% slope, dry (c .02) / snow (c .2), six driven | 1.6 / 2.9 Nm | 1.8 / 3.2 | 2.0 / 3.7 |
| Same, two driven | 4.8 / 8.8 Nm | 5.3 / 9.6 | 6.1 / 11.1 |
| Power at 1.5 m/s | 121 / 219 W | 132 / 240 | 152 / 277 |

- (a) Payload barely matters for static tipping on slopes we have (max 25% = 14 deg). Dynamic tipping at a curb needs the simulation.
- (b) Grip-limited grade, ignoring rolling resistance: all wheels driven about mu (.6, .3, .1); only a third of the load on driven wheels about mu/3 (20%, 10%, 3%). Subtract c in snow. Real robots' driven wheels not found; six-driven is an assumption.
- (c) Sinkage: the CRREL relation (sources.md E16/B7) does not depend on load: 2 cm snow gives about 1.2-1.6 cm, 5 cm about 3-4 cm. It was fitted to vehicles, so this is an extrapolation.
- (d) Braking distance from 1.5 / 1.8 m/s (no reaction time): mu .6: 0.19 / 0.28 m; .3: 0.38 / 0.55; .1: 1.15 / 1.65.
- (e) Elm Street's 12 Nm per wheel is 3-6 times what a 20% slope needs; realistic motor torque unknown. It is probably generous, so test 4, 8, 12 Nm.

### Recommended robot

| Parameter | Value | Range to test | Basis |
|---|---|---|---|
| Empty mass | **38 kg** | 25-45 | maker |
| Payload | empty 0, meal **3.5**, full **10 kg** | - | full: third party; meal: your 2-5 kg |
| Length x width x height | 0.70 x 0.57 x 0.57 m | - | third party |
| Speed | 1.5 m/s usual, 1.8 max | 1.0-1.8 | maker max; usual is a guess |
| Wheels | 6, radius 0.12 m, all driven | radius 0.10-0.13; 6 or 2 driven | count: maker; rest guess |
| Suspension | bogie or per-wheel travel | - | maker says bogie |
| Torque per wheel | 8 Nm | 4-12 | guess |
| Ground clearance | 6 cm | 4-10 | guess |

### Where Elm Street's robot differs
- **35 kg with no payload**: lighter than the maker's 38 kg empty, and 13 kg lighter than a full one.
- Width over wheels 0.67 m vs 0.57 m, so it is wider (more stable, fits less).
- Each wheel on its own sprung slider, not a bogie. Curb results (8 cm always, 18 cm never) are that model's behaviour, **not a measured real robot**; no real curb height was found to check them.
- Speed (1.5 m/s) and size length are close. Its torque and friction 0.8 are its own choices.

### What it sees: sensors, night and rain

**Sensors.** Starship (maker FAQ, https://www.starship.xyz/faq/ , opened): twelve cameras, radar, time-of-flight, "identifying objects up to 200 feet away" (61 m). Wevolver adds ultrasonics. Serve Gen3 has an Ouster lidar (press, newatlas). Camera placement, stereo, IMU, odometry and GPS details were **not confirmed**; other makers not checked.

**Night.** Washington law (RCW 46.75, opened): between sunset and sunrise, a light on front and rear, visible on all sides in clear weather from at least 500 feet; Starship's FAQ states the same. These lights make the robot seen; they are not stated to light its path.

**Measured evidence**
- Lidar in rain: Goodin et al. 2019 (opened), https://www.cavs.msstate.edu/publications/docs/2019/01/16156Goodin_et_al_2019_Electronics.pdf : return power ~ (rho/z^2) exp(-2 alpha z), alpha = 0.01 R^0.6 per metre, R in mm/h. Solved by me for a 20% reflective target: a lidar rated 100 m (90% target) reaches 47 / 29 / 21 / 16 m at 0 / 2.5 / 10 / 25 mm/h; rated 50 m: 24 / 17 / 14 / 11 m.
- Road tests (search summary only, https://pmc.ncbi.nlm.nih.gov/articles/PMC10422612 ): dark metal targets at 20-30 m missed in 30-40 mm/h rain or fog under 50 m; fog thicker than rain in effect.
- Stereo depth outdoors (abstract opened, https://pmc.ncbi.nlm.nih.gov/articles/PMC12736762/ ): error grows with distance and angle, "up to 3.5 m with targets at 16 m"; depends on lighting; the active projector helps little outdoors. No rain or night figures found.
- Camera at night or in rain: no detection rate usable here was opened. FHWA's night-rain headlamp study (opened) compares lamp types for human drivers, not robot cameras.

**Model to code.** Ranges in m as low / typical / high. **Only the lidar rain factor and the 61 m ceiling are sourced; every other number is my guess.**

| Condition | Person | Car | Curb or drop | Ground height noise (1 sigma, cm) | Missed per look | False per minute |
|---|---|---|---|---|---|---|
| Clear day | 15 / 25 / 40 | 25 / 40 / 60 | 3 / 5 / 8 | 0.5 / 1 / 2 | 0.01 | 0.05 |
| Overcast | 15 / 25 / 40 | 25 / 40 / 60 | 3 / 5 / 8 | 0.5 / 1 / 2 | 0.01 | 0.05 |
| Low sun into camera | 5 / 12 / 25 | 10 / 20 / 40 | 2 / 4 / 6 | 1 / 2 / 4 | 0.08 | 0.2 |
| Light rain (2.5 mm/h) | 12 / 18 / 30 | 20 / 30 / 45 | 2 / 4 / 6 | 1 / 2 / 4 (wet glare) | 0.03 | 0.2 |
| Heavy rain (10-25) | 6 / 12 / 20 | 12 / 20 / 30 | 1 / 2.5 / 4 | 2 / 4 / 8 | 0.10 | 1 |
| Fog | 6 / 12 / 25 | 10 / 20 / 35 | 1.5 / 3 / 5 | 1 / 2 / 4 | 0.08 | 0.3 |
| Dusk | 10 / 18 / 30 | 20 / 35 / 50 | 2 / 4 / 6 | 0.5 / 1.5 / 3 | 0.03 | 0.1 |
| Night, street lights | 8 / 15 / 25 | 20 / 35 / 50 | 2 / 3.5 / 5 | 1 / 2 / 3 | 0.05 | 0.15 |
| Night, dark | 3 / 8 / 15 | 15 / 30 / 45 | 1 / 2 / 4 | 1 / 2.5 / 5 | 0.15 | 0.3 |
| Falling snow | 6 / 12 / 25 | 12 / 20 / 35 | 1 / 2 / 4 | 2 / 3 / 6 | 0.10 | 1 |

- Lidar, if modelled: multiply range by the Goodin ratio, about 0.6 at 2.5 mm/h and 0.45 at 10 (rated 100 m).
- Snow on the ground hides the curb whatever the light: the sensor sees the snow surface (design already says so).
- Braking needs under 2 m at 1.5 m/s (table above), so person range rarely binds; curb range and height noise matter more.
