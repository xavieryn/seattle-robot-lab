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
