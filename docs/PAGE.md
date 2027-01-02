# How the page is put together

`web/main.js` loads the export, builds the parts and handles clicks. Each part is one file. Only the owner of a file edits it.

| Part | Python, writes `web/data/<name>.gz` | Page |
|---|---|---|
| Settings, clock, file format | | `web/state.js` |
| Sun, sky, weather, light | | `web/sky.js`, `web/sun.js`, `web/weather.js` |
| Bar, map, tools, keys; links and undo | | `web/controls.js`, `web/session.js` |
| Ground and its materials | `seattle/export.py` | `web/ground.js` |
| Buildings | `seattle/looks.py` (illustrative detail) | `web/buildings.js` |
| Street objects | `seattle/objects.py`, `seattle/osm.py` | `web/objects.js` |
| Hedges, bushes, yard trees | `seattle/greenery.py` | `web/greenery.js` |
| Road paint, inferred | `seattle/markings.py` | `web/markings.js` |
| What lies around the block, coarse | `seattle/beyond.py` | `web/beyond.js` |
| Trees on the city's list | `seattle/things.py` | `web/trees.js` |
| Where the robot gets | `seattle/reach.py` | `web/reach.js` |

Shared, changed only by the integrator: `export.py`, `fetch.py`, `things.py`, `main.js`, `state.js`, `shell.js`, `tests/conftest.py`, `tests/page.mjs`, `docs/ASSUMPTIONS.md`.

## Frame

Metres, x east, z south, y up. Block: `meta.block`, x 70.3 to 230.3, z 3.4 to 163.4. In Python, y is metres above sea level. On the page, the scene is centred on the block and y starts at `meta.grid.lowest`. `world.put(x, height, z)` turns a place in the block (height above the lowest ground) into the scene.

## Settings

One object, `world.state`; all names and first values are in `web/state.js`. `lab.set('robot.climb', .1)` changes one and redraws.
`season` summer, winter. `date` MM-DD. `hour` 0 to 24, local clock time. `clockSpeed` world seconds in a real second. `weather` clear, overcast, rain, fog, snowfall. `buildings` illustrative, measured. `detail` low, high. `quality` low, high, auto.

## A part

`export function name(world, file)` builds what it draws, adds it to `world.scene` and returns an object with

- `dress()`: a setting other than the time changed. Called once when the page opens. May be slow (under 0.5 s).
- `tick()`, optional: the hour moved. Called every frame while the clock runs: under 1 ms, no new geometry, no new textures.

`world` has `THREE, scene, camera, renderer, state, meta, phone, redraw(), colour(c), random(seed), put(x, y, z), up(x, z)` (ground height), `over(x, z)` (ground or snow on it), `snowy(), snowAt(cell), at(x, z)` (cell), `H, S, Q, n, cell, step, lowest, mid, block`, and

- `world.detail(name)`: promise of `{ facts, arrays }` from `data/<name>.gz`. Ask for it after the first view and only when `detail` is high (or the setting needs it); call `redraw()` when it is in place.
- `world.sun = { direction, dark }`: written by `sky.js` only. `dark` goes from 0 by day to 1 at night: lamps and windows follow it.
- `world.wet`: 0 dry to 1 wet, written by `sky.js` only, like `world.weather` (`cloud, rain, snow, fog, wet, pool`, each 0 to 1), `world.lamp` (direction of the brightest light) and `world.plain()` (true when quality is low).
- `world.clock.seconds`: world time since the page opened. Nothing else may keep time.

A part may return `pickable`, a list of `[mesh, kind]`; clicks pass through kinds `tree` and `object`. Overlays that should not darken the ground set `userData.air = true`. Only `ground.js` may set `scene.onBeforeRender`.

The picture is drawn only when something changed: call `world.redraw()`.

## A detail file

In Python a part has `export(block)` -> `(facts, arrays)`, `limits(facts)` -> `[(id, title, text)]` and `CREDITS`. `block` has `g` (ground: `H, S, Q, M, x, z`), `buildings`, `trees`, `points` (n x 5: x, z, elevation in metres above sea level, class, return number). Facts are JSON. Arrays may be u1, u2, u4, i1, i2, i4 or f4.
`export.write_part(name, block, version)` writes one file with the stamp now in `web/data/meta.json`, so that one part can be tried without a full export. What is committed comes from `python -m seattle.export`.

## Rules

- Geometry and positions come only from measured or recorded data. What we make up is labelled illustrative, can be switched off, and is told in `limits`.
- No setting of looks, weather or time may change `H`, `S` or a measurement. Looks and time may not change the reach. Weather may, through grip and snow depth only: pavement is wet above `world.wet` 0.5, and in changing weather snow builds up to the setting.
- The same settings and seed give the same picture: use `world.random(seed)`, never `Math.random` or the real time.
- Nothing is loaded from another site while the page runs. Files from others go to `web/assets` or `web/vendor` with their licence.

## The robot

| Piece | File | Job |
|---|---|---|
| Body and physics | `seattle/robot.py` | MuJoCo. Every result we report is driven here |
| Deliveries and referee | `seattle/drive.py` | routes, `run()`, how a delivery ends |
| What it sees | `seattle/sight.py`, table `seattle/sight.json` | ten conditions of weather and light; the page reads the same table |
| Light simulator and senses | `seattle/env.py` | thousands of robots at once, to learn in. Never used for a result |
| Learning | `seattle/train.py` | run by hand with `uv run --group train python -m seattle.train`; brains go to `data/brains/<practice>_<seed>.npz` |
| Tests of 100 deliveries | `seattle/trial.py` | every driver, season and case; writes `data/pinned/trials.csv`, `data/pinned/trials.json` and the replays (`data/pinned/runs.npz`) |
| Replays and brains for the page | `seattle/replay.py` | the part `robot`: `web/data/robot.gz` |
| On the page | `web/robot.js`, `web/drive.js` | the robot you see, keys and touch, replay, what it sees; `web/drive.js` holds the light simulator, with no drawing, so that Node can test it |

**Angles** go from east to south, in radians. **A driver** is called every 0.2 s with a `drive.State` and returns metres a second and radians a second.
It may use `x, z, turn, v, w, asked, rolled, pitch, roll, line, delivery.route` and what `sight` lets it see of `world`. It may not read `season`: a real robot does not know the grip.

**How a delivery ends** is in `drive.judge()`, and `env.py` and `referee()` in `web/drive.js` follow it: hit, tipped, arrived, left the path (all wheels in the road, or the middle off sidewalks, ramps and crossings for 2 seconds in a row), stuck, late. The first that is true counts.

**What the test shares with practice**: the block, but not the street. Every test delivery uses Ward Street between 1st Ave N and Warren Ave N (`drive.HELD`); no practice delivery comes onto it. Results are for the same block it practised on. Ground that no driver has seen is another area, and no driver may practise there.

**Who gets which route.** The follower and the trained drivers get the usual route, the same in every season. `season_map` is the follower on a route that goes round what is too steep for fresh snow: it reads the season, the snow's depth, the measured heights and our grip and drag for fresh snow, never what is salted, where ice is or the real grip. `told_map` is told the grip of every spot; nobody could know that. It takes the usual route where `env.possible()` allows it, else a legal one that is allowed. At 2 cm every such route was driven; at 5 cm `possible()` is too hopeful and most were not, so there it is no ceiling. All have the same time limit, from the usual route.

**The light simulator** moves one robot for 0.2 s in 4 equal parts, in Python (numba) and JavaScript alike, and a test compares the two on the same numbers:
command limited as in `drive.py` (1.5 m/s2 faster, 3 slower, 6 rad/s2 turning); each of the six wheels pushes at most its own grip times its load in all directions together, and has its own drag; the slope pulls; a step higher than it can climb stops it; what is `blocked` is a hit. In practice (`env.py`) ground that leans 30 degrees ahead or 19 sideways ends a delivery; on the page (`web/drive.js`) nothing tips over, and the page says so. It must agree with `robot.py` on: the steepest slope it climbs (`grip - drag`), how far it slides, where it stops.

**`robot.gz`**, facts: `sight` (the table), `brains` (name, practice, seed, layer sizes), `runs` (name, driver, season, case, depth, load, end, slides, seconds, start, goal, length), `trials` (rows of `data/pinned/trials.json`), `size` (numbers of `robot.py`). Arrays: `brain_<k>` f4, weights then biases, layer by layer; `path_<k>` f4 n x 7, as `Result.path`: x, z, height in metres above sea level, MuJoCo quaternion (w, x, y, z; x east, y north, z up), 5 rows a second.

**Sight.** `sight.py` gives `sight(weather, dark, low_sun, lit, case)` and, for it, metres to a person, a car and a curb, noise of the ground height, share missed, false alarms a minute, and the metres its laser reaches (6 in clear air). `sky.js` `senses(state)` gives the same from `facts.sight`. A trained driver gets the curb distance, the noise, the share missed and the laser. The distances to people and cars and the false alarms reach no driver yet. Only what rain takes from the laser and the 61 m ceiling have a source; the page must call the rest guesses.

## Links

The address holds every setting that differs from the start, and two things that are not settings: `time`, world seconds, in changing weather, and `view`, where the camera is. A link pasted into an open page is one step for undo. What cannot be used is refused and named on the card.

A setting that brings another with it (season the date, winter case the salted share) does so in `also()` in `main.js`, before the change, so that undo knows both.
