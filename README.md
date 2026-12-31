# Seattle Robot Lab

A delivery-robot simulator on one real, hilly Seattle neighborhood, at real scale, in four seasons including 5 cm of snow.

**The question:** how much worse does a delivery robot do on the same errand when the season changes, and does practicing in snow fix it?

**Status: work in progress.** The design and plan are done. The first 160 x 160 m block of Queen Anne is being built. There are no results yet.

- [Design](docs/superpowers/specs/2026-12-31-seattle-robot-simulator-design.md)
- [Plan for the first block](docs/superpowers/plans/2026-12-31-seattle-robot-first-block.md)
- [Research notes](research_notes/)
- [`mvp/`](mvp/): an earlier experiment, a dusk version of OpenStreet3D's Elm Street

Every value is marked measured or estimated. This is a simulation, not a safety claim about any real sidewalk or robot.

## Sources

- City of Seattle open data: building outlines, sidewalks, curb ramps, streets, trees. The city makes no representation or warranty as to its accuracy
- US Geological Survey 3DEP LiDAR, 2021, public domain
- [OpenStreet3D](https://openstreet3d.org), built by Cyvl and contributors
- The method follows [Elm Street Lab](https://github.com/jpig18/elm-street-lab) by John Pignato, MIT

Not affiliated with any of them.
