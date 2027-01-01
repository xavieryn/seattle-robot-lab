# Seattle Robot Lab

A delivery-robot simulator on one real, hilly Seattle neighborhood, at real scale, in summer and in winter with snow (2 cm by default, adjustable).

**The question:** how much worse does a delivery robot do on the same errand when the season changes, and does practicing in snow fix it?

**Status: work in progress.** The design and plan are done. The first 160 x 160 m block of Queen Anne is being built. There are no results yet.

- [Design](docs/superpowers/specs/2026-12-31-seattle-robot-simulator-design.md)
- [Plan for the first block](docs/superpowers/plans/2026-12-31-seattle-robot-first-block.md)
- [Research notes](research_notes/)
- [`mvp/`](mvp/): an earlier experiment, a dusk version of OpenStreet3D's Elm Street

## See the block

The page in `web/` works without internet and without a build step:

```
python3 -m http.server -d web
```

Then open http://localhost:8000. Click two points to measure; "Not real here" lists what is estimated, missing or doubtful. Winter is 2 cm of snow by default (a setting from 0 to 10 cm), with about half the sidewalks and roads salted. The salted share is a guess.

To make its data again from the public sources: `uv run python -m seattle.export`. Tests: `uv run pytest` (made-up streets), `uv run pytest -m network` (the real block, slower), and `node tests/page.mjs` for the page (Node 22 and Chrome; run the export first).

Every value is marked measured or estimated. This is a simulation, not a safety claim about any real sidewalk or robot.

## Sources

- City of Seattle open data: building outlines, sidewalks, curb ramps, streets, trees. The city makes no representation or warranty as to its accuracy
- City of Seattle open data also gives poles, wires, signs, driveways, surfaces, walls, stairs and drains
- US Geological Survey 3DEP LiDAR, 2021, public domain
- [OpenStreetMap](https://www.openstreetmap.org/copyright): one hydrant, crossings and kerbs. © OpenStreetMap contributors, ODbL
- [OpenStreet3D](https://openstreet3d.org), built by Cyvl and contributors
- The page's panel, buttons, sliders and styles (`web/shell.js`, `web/page.css`) were copied and adapted from [Elm Street Lab](https://github.com/jpig18/elm-street-lab), MIT; see [NOTICE](NOTICE)
- [three.js](https://threejs.org) 0.188.0, MIT, in `web/vendor`; ground pictures from [Poly Haven](https://polyhaven.com), CC0, see [web/assets/LICENSES.md](web/assets/LICENSES.md)
- The method follows [Elm Street Lab](https://github.com/jpig18/elm-street-lab) by John Pignato, MIT

Not affiliated with any of them.
