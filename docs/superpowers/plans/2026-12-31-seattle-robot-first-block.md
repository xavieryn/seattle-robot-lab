# Seattle Robot Simulator, Plan 1: First Block Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build one hilly 160 x 160 m piece of Queen Anne at real scale, then drive an untrained robot through it in summer and in 5 cm of snow.

**Architecture:** A Python package turns city layers and USGS LiDAR into one metric height grid with a record of what is measured. Seasons modify that grid and a matching grip grid. A MuJoCo robot adapted from Elm Street Lab drives on both, and a small three.js page shows the result and measures it.

**Tech Stack:** Python 3.12 with uv; numpy, scipy, shapely, pyproj, laspy[lazrs], numba, mujoco 4.2.0, pytest; three.js, no build step.

**Spec:** `docs/superpowers/specs/2026-12-31-seattle-robot-simulator-design.md`

**Scope:** Spec stages 1 and 2 only. The full neighborhood, training, and the final page get their own plans, because both gates here can change them. OpenStreet3D export and autumn and spring are in those later plans.

## Global Constraints

- One frame everywhere: meters, x east, y up, z south. Origin latitude 47.62825, longitude -122.3565. Elevation is meters above sea level.
- Pilot block: 160 x 160 m centered on latitude 47.6275, longitude -122.3545 (Aloha St, Warren Ave N, 1st Ave N; LiDAR slopes from about 4% to 22%).
- Grid cell: 0.05 m.
- Every height or size carries `measured` or `estimated`. Never invent doors or windows.
- Error targets: 0.5 m horizontal distance, 1 percentage point street slope, 0.05 m averaged curb height.
- City sidewalk lines are drawn about 6.25 m from the street center whatever the street looks like, and the city says they are "not intended to be spatially accurate". Use their attributes, never their position.
- LiDAR sets the ground. The city slope field is only a cross-check.
- Winter normal case: 0.05 m of snow, some building fronts cleared, ice only in patches.
- This block is a practice block. It must never be used in the final test.
- Realism wins over looks or speed.
- Keep `LICENSE-elm-street-lab` (MIT, John Pignato) beside adapted code. Credit City of Seattle and USGS 3DEP on the page.
- Runs on an M4 Pro with 24 GB. Tests that need no download finish in under a minute.

## Review Focus

- A sidewalk record without a width is usually an unimproved strip (`SURFTYPE=UIMPRV`): build no sidewalk there. Only an improved sidewalk with no width gets the median, marked `estimated`. Task 3.
- The ground under a building or dense tree has no LiDAR points: fill smoothly, no holes or spikes. Task 3.
- A download stops halfway: the next run repeats it instead of reading a broken file. Task 1.
- A delivery has no legal route: it is reported as `no route`, not as a robot failure. Task 7.
- Someone measures to the sky or outside the block: the page says "no data" instead of a number. Task 5.

## Files

```
seattle/frame.py       coordinates
seattle/fetch.py       downloads and cache
seattle/curbs.py       curb position and height per block side
seattle/ground.py      height grid, surface grid, manifest
seattle/things.py      buildings and trees
seattle/seasons.py     snow, grip
seattle/robot.py       MuJoCo robot (adapted)
seattle/drive.py       routes, planner, deliveries (adapted)
seattle/export.py      files for the page
web/index.html, web/main.js
tests/                 one file per module
data/raw, build/       ignored by git
```

---

### Task 1: Frame and downloads

**Files:** Create `pyproject.toml`, `.gitignore`, `seattle/frame.py`, `seattle/fetch.py`, `tests/test_frame.py`, `tests/test_fetch.py`

**Interfaces:**
- Produces: `frame.from_lonlat(lon, lat) -> (x, z)`, `frame.from_2926(e, n) -> (x, z)`, `frame.from_3857(mx, my) -> (x, z)`, all array-friendly. `frame.BLOCK = (x0, z0, x1, z1)`.
- Produces: `fetch.layer(name) -> list[dict]` with keys `attributes` and `geometry` (shapely, local frame). Names: `sidewalks, ramps, observations, streets, crosswalks, trees, buildings`.
- Produces: `fetch.lidar() -> np.ndarray` of shape (n, 5): x, z, elevation, class, return number.

- [ ] **Step 1: Ask Xavier before creating a git repo here.** The folder is untracked inside the `~/github` repo. With a yes, run `git init` in the project. With a no, skip every commit step in this plan.
- [ ] **Step 2: Write the failing tests**

```python
def test_3857_is_not_used_as_metres():
    k = 6378137 * math.pi / 180
    my = lambda a: 6378137 * math.log(math.tan(math.pi/4 + math.radians(a)/2))
    x0, _ = frame.from_3857(-122.3545 * k, my(47.6275))
    x1, _ = frame.from_3857(-122.3545 * k + 148.4, my(47.6275))
    assert abs((x1 - x0) - 100) < 0.5

def test_directions():
    x, z = frame.from_lonlat(-122.3545, 47.6275)
    assert x > 0 and z > 0          # east and south of the origin

def test_ten_city_lengths_survive_conversion():
    # 10 longest street segments: local length against Shape__Length in US survey feet
    for local_m, feet in ten_street_lengths():
        assert abs(local_m - feet * 0.3048006096) / local_m < 0.001

def test_partial_download_is_repeated(tmp_path):
    (tmp_path / "streets.json.part").write_text('{"feat')
    assert len(fetch.layer("streets", cache=tmp_path)) == 14
```

- [ ] **Step 3: Run** `uv run pytest tests/test_frame.py tests/test_fetch.py -v`. Expected: FAIL, modules missing.
- [ ] **Step 4: Implement `frame.py`.** Transverse Mercator at the origin, scale 1, GRS80. Treat NAD83(HARN), NAD83(2011) and the LiDAR's longitude and latitude as one datum: no datum shift.
- [ ] **Step 5: Implement `fetch.py`.** Start from `research_notes/Seattle robot simulator/qa.py` and `curb.py`. Request `outSR=2926`, page by 2,000, write to `.part` then rename. Record URL, time and count in `data/raw/sources.json`. Drop LiDAR classes 7 and 18. Keep trees with status `INSVC` only.
- [ ] **Step 6: Check alignment.** Compare building outlines with LiDAR roof edges and find the x, z shift that fits best. If it exceeds 0.25 m, apply it to the LiDAR in `fetch.lidar` and record it in `sources.json`.
- [ ] **Step 7: Run the tests.** Expected: PASS. The first run downloads; later runs use the cache.
- [ ] **Step 8: Commit** `feat: local metric frame and cached Seattle data`

### Task 2: Curbs

**Files:** Create `seattle/curbs.py`, `tests/test_curbs.py`

**Interfaces:**
- Consumes: `fetch.layer("streets")`, `fetch.lidar()`
- Produces: `curbs.find(streets, points) -> list[Curb]`; `Curb(street_id: int, side: int, line: LineString, height: float, source: str, half_gap: float | None)`. `side` is -1 or 1. `half_gap` is the height difference between the two halves of the block.

- [ ] **Step 1: Write the failing tests** using made-up points: road crown, 15 cm curb, 2.5 cm noise, 2.4 points/m², and the curb blurred over 1 m as in the real data.

```python
def test_recovers_curb_on_flat():   c = one_curb(height=.15, grade=0);   assert abs(c.height - .15) < .03
def test_recovers_curb_on_hill():   c = one_curb(height=.15, grade=.22); assert abs(c.height - .15) < .03
def test_position():                c = one_curb(edge=3.8);              assert abs(offset(c) - 3.8) < .3
def test_no_step_is_estimated():    c = one_curb(height=0);              assert c.source == "estimated"
```

- [ ] **Step 2: Run** `uv run pytest tests/test_curbs.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement `find`.** For each street segment and side:
  1. Remove the along-street slope with a cubic fit to ground points within 2.5 m of the centerline.
  2. Find the edge: the steepest rise in the median profile (0.25 m bins) within 2 m of half the street width.
  3. Fit the raw points of the whole block side at once: one slope from 0.5 to 2.5 m inside, one from 0.5 to 2 m outside, and a step at a free position. Height is the difference at the edge. Never average across the step: the laser spot is 0.52 m wide, so points near it are mixed.
  4. Run the same fit on synthetic points with a known 15.2 cm step, this survey's spacing and spot size, and report the bias. Don't tune toward 15.2: real curbs may be lower where the road was resurfaced.
  5. Mark `estimated`, and use the median of measured curbs, if there are fewer than 30 points on either side or the height is outside 0.03 to 0.30 m.
- [ ] **Step 4: Run the tests.** Expected: PASS.
- [ ] **Step 5: Run on real data** and write `build/curbs.csv`. Report the share measured and the share with `half_gap` at or below 0.05 m. Gate 1 needs at least 80% of measured curbs under that. An early trial by a reviewer reached only 29 to 57%, so expect trouble and report the true number. Also report the median height against Seattle's 6 inch (15.2 cm) standard: agreement between halves does not catch a constant error.
- [ ] **Step 6: Commit** `feat: measure curb height per block side from LiDAR`

### Task 3: Ground

**Files:** Create `seattle/ground.py`, `tests/test_ground.py`

**Interfaces:**
- Consumes: `Curb` list, city layers, LiDAR
- Produces: `ground.build() -> Ground` with `H` (float32 elevation, rows along z, columns along x), `S` (uint8 surface), `M` (bool, True where measured), `x`, `z` (cell centers). Surface codes: `ROAD=0, CURB=1, SIDEWALK=2, RAMP=3, VERGE=4, YARD=5, BUILDING=6`.
- Produces: `build/manifest.json`: for each kind of value, source, count measured, count estimated, error.

- [ ] **Step 1: Write the failing tests**

```python
def test_curb_is_a_clean_step(g):       # across a measured curb away from ramps
    assert abs(step_across(g, curb) - curb.height) < .02
def test_ramp_has_no_step(g):           assert max_rise_within(g, ramp, .10) < .03
def test_no_holes_or_spikes(g):         assert np.isfinite(g.H).all() and spikes_on_pavement(g, .30) == 0
def test_missing_width_is_estimated():  assert sidewalk(surface="PCC", width=None).source == "estimated"
def test_unimproved_is_not_a_sidewalk(): assert sidewalk(surface="UIMPRV") is None
def test_sidewalk_starts_at_the_curb():  assert abs(gap(curb_edge, sidewalk) - strip_m) < .10   # strip_m = FILLERWID * .0254
def test_slopes_match_lidar(g):         # every street segment over 30 m
    assert all(abs(a - b) < 1.0 for a, b in slopes_percent(g))
```

- [ ] **Step 2: Run** `uv run pytest tests/test_ground.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement `build`.** Smooth LiDAR ground surface first, filling gaps from neighbors; then stamp road, curb, sidewalk and ramp shapes on it. Place each sidewalk outward from the LiDAR curb: planting strip (`FILLERWID`), then `SW_WIDTH`, both inches. Ramp run is curb height / 0.083 (the city's maximum slope), at most 4.6 m, marked `estimated`. Use the city curb type only as a label.
- [ ] **Step 4: Run the tests.** Expected: PASS.
- [ ] **Step 5: Compare with the city slope field** and add the differences to the manifest. A gap over 4 points needs a written explanation.
- [ ] **Step 6: Commit** `feat: metric ground with curbs, ramps and a record of what is measured`

### Task 4: Buildings and trees

**Files:** Create `seattle/things.py`, `tests/test_things.py`

**Interfaces:**
- Produces: `things.buildings(layer, points, g) -> list[Building]` with `outline, base, eave, ridge, roof` (`"flat"` or `"pitched"`), `source`.
- Produces: `things.trees(layer, points, g) -> list[Tree]` with `x, z, trunk_m, height, crown_m, genus, evergreen, source`.
- Produces: `things.blocked(g, buildings, trees) -> np.ndarray` (bool, same shape as `g.H`).

- [ ] **Step 1: Write the failing tests**

```python
def test_flat_roof_height():        assert abs(box_building(height=9).eave - 9) < .3
def test_pitched_roof():            b = gable(eave=6, ridge=9); assert b.roof == "pitched" and abs(b.ridge - 9) < .5
def test_overhanging_tree_ignored():assert abs(box_building(height=6, tree_over=15).ridge - 6) < .5
def test_trunk_units():             assert abs(tree(DIAM=10).trunk_m - .254) < .001
def test_leaf_habit():              assert not tree(genus="Prunus", species="serrulata").evergreen
def test_evergreen_cherry():        assert tree(genus="Prunus", species="laurocerasus").evergreen
```

- [ ] **Step 2: Run** `uv run pytest tests/test_things.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement.** Heights are above `base`, the lowest ground touching the outline. Confirm `DIAM` is inches from metadata. Leaf habit is by species where a genus is mixed (*Prunus laurocerasus* and *Magnolia grandiflora* are evergreen). Tree height comes from LiDAR within the crown; without points, estimate from trunk size and mark it.
- [ ] **Step 4: Run the tests.** Expected: PASS.
- [ ] **Step 5: Commit** `feat: buildings and street trees from public data`

### Task 4b: Real photos on the buildings

Added after the scout found 44 street-level 360 photos inside the block (KartaView sequence 11411401, 2023-04-26, CC BY-SA 4.0, 13000 x 6500).

**Files:** Create `seattle/photos.py`, `tests/test_photos.py`, `web/data/photos/LICENSE.md`

**Interfaces:**
- Produces: `photos.fetch() -> list[Photo]` (cached in `data/raw/photos`), `photos.solve(photo, g, buildings, points) -> Pose(x, y, z, yaw, pitch, roll, error_px, source)`, `photos.facade(building, side, poses) -> image | None`.

- [ ] **Step 1: Write the failing tests:** a made-up scene with a known pose is recovered within 0.10 m and 0.2 degrees; a photo that can't be solved gives no texture instead of a wrong one; every texture file has a credit line.
- [ ] **Step 2: Solve poses** by matching photos to each other and to LiDAR and building edges. Report the error for all 44; use only those under 10 px at full size.
- [ ] **Step 3: Pilot on ONE building.** Stop and show the orchestrator before doing the rest.
- [ ] **Step 4: Texture the sides a photo really sees.** The rest stays plain, never filled with invented windows. Leave out people, cars and readable plates.
- [ ] **Step 5: Compare curbs:** where a photo shows a curb clearly, estimate its height from the solved pose, as a second opinion on Task 2.
- [ ] **Step 6: Keep textures in `web/data/photos/` under CC BY-SA 4.0**, credited "© Grab and KartaView Contributors", apart from the code.
- [ ] **Step 7: Commit** `feat: real facades from open street photos`

### Task 5: See it and measure it

**Files:** Create `seattle/export.py`, `web/index.html`, `web/main.js`, `tests/test_export.py`, `tests/page.mjs`

**Interfaces:**
- Produces: `export.write(g, buildings, trees, out="web/data")`. Page exposes `window.lab.measure(a, b) -> {distance, rise, slope, source, error} | null`, with points as `[x, z]`.

- [ ] **Step 1: Write the failing tests**

```python
def test_page_heights_match_grid(): assert max_abs_diff(exported_mesh, g) < .02
def test_download_size():           assert total_bytes("web/data") < 20_000_000
```

`tests/page.mjs` opens the page in muted, headless Chrome and checks: no console errors; `measure` agrees with Python within 0.02 m on 10 fixed pairs; a pair outside the block gives `null` and the text "no data"; a 390 px wide view does not scroll sideways.

- [ ] **Step 2: Run** `uv run pytest tests/test_export.py -v && node tests/page.mjs`. Expected: FAIL.
- [ ] **Step 3: Implement.** Plain materials, no invented windows. Fine mesh on pavement, coarse elsewhere. Orbit and walking views at 1.6 m. Measuring shows distance, rise, slope, error, and "measured" or "estimated"; either end estimated makes the result estimated. Distance error text: "agrees with city data within x".
- [ ] **Step 4: Run the tests.** Expected: PASS.
- [ ] **Step 5: Commit** `feat: page to view and measure the block`

**GATE 1. Stop.** Show Xavier the page plus: share of curbs measured, curb repeatability, slope differences, frame rate. If curbs miss the 0.05 m target, go back to the spec before Task 6.

### Task 6: Snow and grip

**Files:** Create `seattle/seasons.py`, `docs/ASSUMPTIONS.md`, `tests/test_seasons.py`

**Interfaces:**
- Consumes: `Ground`, `Building` list, `Tree` list
- Produces: `seasons.make(g, buildings, trees, name, case="normal", seed=0) -> Season` with `top` (surface the sensors see), `ride` (surface wheels rest on), `grip`, `drag` (all float32 grids), `cleared` (bool). `name` is `"summer"` or `"winter"`; `case` is `"low"`, `"normal"` or `"high"`.

Starting values, from `research_notes/Seattle robot simulator/sources.md`. **A second agent must open every source and confirm it before this task starts.** The grip values are the researcher's choice from mixed sources, not one measurement.

| Surface | Grip low / normal / high | Drag low / normal / high | Basis |
|---|---|---|---|
| Dry concrete | .8 | 0 | Elm Street Lab |
| Cleared, wet | .4 / .6 / .7 | 0 | Mixed sources |
| Fresh snow, 5 cm | .2 / .25 / .5 | .1 / .2 / .3 | Drag: Cool Robot measured .21 in soft snow with 25 cm radius wheels; nothing found for 12 cm wheels |
| Packed snow | .2 / .3 / .45 | .1 | Mixed sources; .09 to .11 measured on groomed snow |
| Ice patch | .05 / .1 / .2 | 0 | Mixed sources |

With the normal fresh-snow values a robot climbs only about 5% (grip minus drag). Most streets here are steeper, so cleared sidewalk will decide most winter deliveries. Show this to Xavier; don't tune it away.

The robot's worst case pairs lowest grip with highest drag. Share of fronts cleared: .3 / .5 / .75, a guess: no Seattle survey was found, and other cities report more (search summaries only). Ice: 2% of pavement, a guess, only on cleared pavement and gutters.

- [ ] **Step 1: Write the failing tests**

```python
def test_summer_changes_nothing():   s = make("summer"); assert (s.top == g.H).all() and (s.grip == .8).all()
def test_snow_is_5cm_on_open_flat(): assert abs(np.median(depth(open_flat)) - .05) < .005
def test_snow_hides_curbs():         assert step_across(s.top, curb) < step_across(g.H, curb)
def test_cleared_by_whole_front():   assert every_front_is_all_or_nothing(s.cleared)
def test_share_cleared():            assert abs(share_of_fronts(s) - .5) < .1
def test_wheels_sink():              assert (s.ride <= s.top).all() and (s.ride >= g.H).all()
def test_same_seed_same_snow():      assert same(make("winter", seed=3), make("winter", seed=3))
```

- [ ] **Step 2: Run** `uv run pytest tests/test_seasons.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement `make`.** Snow settles deeper in gutters and thinner under evergreens, keeping the open-ground median. Wheels sink about 4 of the 5 cm in fresh snow (CRREL relation, see sources). A front is the sidewalk nearest one building. Curb ramps at corners stay uncleared unless both neighboring fronts are cleared. Roofs steeper than 45 degrees hold no snow.
- [ ] **Step 4: Run the tests.** Expected: PASS.
- [ ] **Step 5: Write `docs/ASSUMPTIONS.md`** listing every value above with source or the word "guess", and add a Summer/Winter switch to the page. Extend `tests/page.mjs`: switching season must not move buildings or change a curb measurement.
- [ ] **Step 6: Commit** `feat: summer and 5 cm winter with patchy clearing`

### Task 7: The robot in both seasons

**Files:** Create `seattle/robot.py`, `seattle/drive.py`, `LICENSE-elm-street-lab`, `tests/test_robot.py`, `tests/test_drive.py`. Adapt from github.com/jpig18/elm-street-lab `robot/src/robot.py`, `planner.py`, `drive.py`.

**Interfaces:**
- Produces: `robot.build(season, blocked) -> mujoco.MjModel`; `robot.step(m, d, season)`.
- Produces: `drive.deliveries(g, blocked, n, seed) -> list[Delivery]`; `drive.run(delivery, season_name, case) -> Result(end, path, slides)`. `end` is one of `arrived, hit, stuck, tipped, late, left_sidewalk, no_route`.

- [ ] **Step 1: Write the failing physics tests**

```python
def test_elm_street_steps():   # their result: 8 cm always, 18 cm never
    assert climbs(.08) and not climbs(.18)
def test_holds_when_grip_beats_grade():   assert moved_when_parked(grade=.22, grip=.30) < .05
def test_slides_when_grade_beats_grip():  assert moved_when_parked(grade=.22, grip=.15) > .5
def test_drag_adds_to_the_hill():         assert climbs_hill(.10, grip=.3, drag=.05) and not climbs_hill(.22, grip=.3, drag=.15)
def test_grip_changes_under_each_wheel(): assert yaw_drift(left_grip=.8, right_grip=.08) > yaw_drift(.8, .8)
```

- [ ] **Step 2: Run** `uv run pytest tests/test_robot.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement `robot.py`.** MuJoCo uses the larger friction of two touching shapes, so set the ground's to 0 and set each wheel's every physics step from `season.grip` under it. Apply drag as a force against each wheel's motion: `drag` x the load on that wheel for the leading wheels, half of that for wheels rolling in their track. Physics ground is `season.ride`. Hold the wheels with a brake when the command is zero: the original motors creep downhill even with good grip. Model the 6 cm belly against `season.top`: snow above it adds drag and can stop the robot. Keep the original size, 35 kg weight and motors.
- [ ] **Step 4: Run the physics tests.** Expected: PASS. Do not tune grip values to make them pass.
- [ ] **Step 5: Write the failing delivery tests**

```python
def test_lengths():               assert all(30 <= d.length <= 200 for d in ds)
def test_crosses_only_at_ramps(): assert no_mid_block_crossing(ds)
def test_same_every_season():     assert deliveries(seed=1) == deliveries(seed=1)
def test_no_route_is_not_failure(): assert run(walled_in, "summer").end == "no_route"
def test_slide_alone_continues(): r = run(slides_then_recovers, "winter"); assert r.slides >= 1 and r.end == "arrived"
```

- [ ] **Step 6: Implement `drive.py`.** The planner uses the full map and avoids steps above 8 cm. A delivery ends on the sidewalk in front of a building, within 0.5 m. A slide is more than 0.5 m of motion the wheels did not command. `left_sidewalk` means all wheels in the road away from a legal crossing.
- [ ] **Step 7: Run all tests.** Expected: PASS.
- [ ] **Step 8: Run the pilot:** 20 deliveries in summer and the same 20 in winter for each of low, normal and high. 80 runs, spread over 8 processes. Write `build/pilot.csv` and add playback of any run to the page.
- [ ] **Step 9: Commit** `feat: robot drives the block in summer and snow`

### Task 8: People and cars

**Files:** Create `seattle/traffic.py`, `seattle/settings.py`, `tests/test_traffic.py`; modify `seattle/drive.py`, `seattle/seasons.py`, `web/main.js`

**Interfaces:**
- Produces: `settings.Settings(season="summer", people="none", cars="none", clearing="normal", grip="normal", seed=0)`. People and cars take `none, few, normal, many`; clearing and grip take `low, normal, high`. It replaces the `season_name, case` arguments of `drive.run`.
- Produces: `traffic.Traffic(g, season, settings)` with `step(dt, robot_xz)`, `people` and `cars` (arrays of x, z, heading, speed).
- `Result.end` gains `hit_person` and `hit_car`.

- [ ] **Step 1: Write the failing tests**

```python
def test_none_means_none():          t = traffic(people="none", cars="none"); assert len(t.people) == len(t.cars) == 0
def test_none_changes_no_result():   assert run(d, Settings()) == result_before_traffic_existed(d)
def test_people_stay_legal():        assert no_one_in_road_away_from_crossings(run_minutes(2, people="many"))
def test_people_avoid_a_parked_robot(): assert contacts_with_parked_robot(people="many") == 0
def test_car_stops_for_person():     assert min_gap(car, person_in_crossing) > 1.0
def test_car_needs_more_room_on_snow(): assert stopping_distance(grip=.3) > 2 * stopping_distance(grip=.8)
def test_robot_senses_both():        assert laser_sees(person) and laser_sees(car)
def test_same_seed_same_traffic():   assert same(traffic(seed=4), traffic(seed=4))
```

- [ ] **Step 2: Run** `uv run pytest tests/test_traffic.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement.** Social-force steering for people; lane following with a safe gap for cars. Counts and speeds come from `research_notes/Seattle robot simulator/sources.md`, copied to `docs/ASSUMPTIONS.md` with source or the word "guess".
  Starting values: people 20 / 100 / 400 per hour (a guess, no count found); cars 195 per hour on 1st Ave N (city count, 2024, PM peak, taken south of Roy St, about 250 m south of the block, so a guess here), no count for Aloha or Warren, also guesses. Walking 1.35 m/s on the flat, 0.99 at +10%, 0.69 at +20%, 0.1 m/s slower on snow. Cars 30 to 40% slower in snow.
- [ ] **Step 4: Add the settings panel** to the page, one control per setting, with a summary line of what is on.
- [ ] **Step 5: Run all tests.** Expected: PASS.
- [ ] **Step 6: Repeat the 20 pilot deliveries** in summer and winter with people and cars at normal; add them to `build/pilot.csv`.
- [ ] **Step 7: Commit** `feat: people and cars as settings`

**GATE 2. Stop.** Show Xavier the same delivery in both seasons and the pilot table, with and without people and cars. Equal scores are a valid result if the physics tests pass. Then write Plan 2: the whole neighborhood, autumn and spring, training, and 100 fixed deliveries per season on blocks never used for practice.

## Notes for Plan 2

- Elm Street's trainer stores height as 16-bit millimeters, which overflows above 32.7 m. This neighborhood needs floats or a base height per tile.
- Repeat the final test with every curb 5 cm lower and higher.

---

## Amendments after the source re-check (apply to Tasks 6, 7 and 8; they win over the task text)

A second agent reopened every source (`research_notes/Seattle robot simulator/source_recheck.md`). Changes:

1. **Snow drag.** The 0.21 from Cool Robot is a whole-vehicle average on 0.51 m wheels. Use 0.2 on every wheel in fresh snow (range 0.1 to 0.3), with no half-drag for following wheels. Our wheels are smaller, so the truth is probably higher: show results across the range.
2. **Climbing in snow.** Do not state "about 5%". Compute the slope the robot can climb from the grip and drag values in use, and report that.
3. **Walking speed on slopes.** With 1.35 m/s on the flat: 0.95 m/s at +10% and 0.67 m/s at +20%.
4. **Cars.** The 195 per hour on 1st Ave N is one direction, counted south of the block: a guess here. Dry speed 20 mph (8.9 m/s) on these residential streets, then the snow factor.
5. **Wheel.** Radius 0.12 m (diameter 0.24 m).
6. **Belly in snow.** The Elm Street robot's skirt never touches the ground, so the belly dragging in snow is new code with its own test.
7. **MuJoCo friction.** A contact uses the higher-priority geom's friction, otherwise the larger of the two. Setting only the ground does nothing if the wheel has more. Set both or set priority, and test that the grip in use is the one asked for.
8. **Not found in any source, so marked as guesses in the app:** the share of sidewalk cleared, the 2% ice share, people per hour.
9. **Sinking 4 cm in 5 cm of snow:** supported by one report fitted on military trucks (3 to 4 cm). Loosely applies; keep, marked estimated.
