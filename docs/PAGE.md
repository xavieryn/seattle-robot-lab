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

## For later: what weather and hour do to the robot

`sky.js` exports `senses(state)`: how far it sees people, cars and curbs, noise in the ground height, missed and false obstacles. Until the robot has a perception model it returns clear-day values and `modelled: false`, and the page says "not modelled yet".

## Links

The address holds every setting that differs from the start, and two things that are not settings: `time`, world seconds, in changing weather, and `view`, where the camera is. A link pasted into an open page is one step for undo. What cannot be used is refused and named on the card.

A setting that brings another with it (season the date, winter case the salted share) does so in `also()` in `main.js`, before the change, so that undo knows both.
