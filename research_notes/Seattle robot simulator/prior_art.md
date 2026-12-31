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
