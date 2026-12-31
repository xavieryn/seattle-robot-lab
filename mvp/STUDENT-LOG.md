# What it takes a student to build on OpenStreet3D

Built 2026-12-30 with Claude Code (Opus 5.6) on an M4 Pro MacBook. The result is `index.html`: Elm Street, with a switch between the original and a wet evening.

## Measured

| | |
|---|---|
| Time from start to finished page | about 5 minutes |
| Tokens | 24,901 output, 90,326 cache write, 1,669,581 cache read |
| Code | about 110 lines (HTML and JavaScript), no build step, no account, no key |
| Speed at 3024 x 1720 | 104 to 119 fps original, 57 to 58 fps after the rain |

**This is a best case, not a student's number.** The agent had already researched the project, and it wrote the shaders itself. A student has to know what to ask for and notice what looks wrong. Not tested: a real student, a weaker laptop, a real phone (only a phone-sized window), or other browsers.

## Where it was easy

- The docs example put the full street on screen in about 4 seconds with a few lines of code.
- `openModel()` returns the three.js `scene`, so everything can be changed.
- `curb()`, `road()`, `free()` and `wall()` answer real placement questions in metres.

## Where a student gets stuck

| Problem | What happened | What would fix it (for Cyvl) |
|---|---|---|
| Two libraries | The Quickstart opens a point cloud. The good-looking street is on another page, "3D street model" | Start the Quickstart with Elm Street |
| Changing the light is not documented | Needed the viewer's source code and edits to its shaders | A `light: 'day' / 'dusk'` option |
| Reflections break the shaders | They call `toneMapping()`, which three.js leaves out when drawing to a texture. Four compile errors | A two-line guard in the shaders |
| No list of objects | Streetlights are baked into one mesh. Found by grouping its points | Publish lamps, poles and windows as JSON |
| New objects do not sit in the scene | The ground's sunlight is baked, and moving shadows cover only a small area | Document it, with an example |
| Good objects are hard to make | Cars drawn in code looked bad after two tries, so they were removed | A small kit of licensed cars and people |
| The library address has no version | This page edits its shaders, so an update can break it. It stops with a clear message | Versioned addresses |

## Lessons for a student

1. Start from the finished model and change one big thing. Light changed the picture most.
2. Look at screenshots from fixed cameras after every change. That is how the bad cars and fake shop shelves were caught.
3. Reuse real data. Lit shop photos looked far better than invented interiors.
4. Remove what does not work.

## Next test

Give a student the docs link, one hour and no help. Record when they first see the street, when they first get stuck, and their tokens. That answers the accessibility question; this build does not.
