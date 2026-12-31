# Assumptions

Every number we chose rather than measured on this block, with its source or the word "guess". The page reads the Winter part and shows it under "What is not real here"; `tests/test_seasons.py` checks that the values are the ones in the code.

Low is the worst case for the robot: least grip, most drag, fewest fronts cleared. A second agent opened the sources on 2026-12-31 (`research_notes/Seattle robot simulator/source_recheck.md`).

## Winter

### Grip is a choice, not a measurement
No source covers a small rubber wheel at walking speed near 0 C. These are our picks from car tyres, shoe rubber and lab samples, which disagree. Summer uses one grip everywhere, grass included.

| What | Low | Normal | High | Basis |
|---|---|---|---|---|
| Grip, dry concrete | 0.8 | 0.8 | 0.8 | guess by [Elm Street Lab](https://github.com/jpig18/elm-street-lab/blob/HEAD/robot/ASSUMPTIONS.md), "tuned so that it climbs what a real one does" |
| Grip, cleared, wet | 0.4 | 0.6 | 0.7 | wet concrete, car tyres 0.45 to 0.75 ([Marks](https://saferroadsconference.com/wp-content/uploads/2016/05/4-MARKS-C-Pavement-skid-resistanceFP.pdf)); the low value is our margin, a guess |
| Grip, fresh snow | 0.2 | 0.25 | 0.5 | car tyres 0.10 to 0.25 ([Cenek](https://saferroadsconference.com/wp-content/uploads/2016/05/Peter-Cenek-Frictional-Characteristics-Roadside-Grass-Types.pdf)), lab rubber at -10 C 0.55 to 0.74 ([Edinburgh thesis](https://era.ed.ac.uk/bitstreams/3c0c953e-d639-4bf8-846c-62037078792d/download)) |
| Grip, packed snow | 0.2 | 0.3 | 0.45 | car tyres 0.30 to 0.55 ([Marks](https://saferroadsconference.com/wp-content/uploads/2016/05/4-MARKS-C-Pavement-skid-resistanceFP.pdf)), a robot on a groomed skiway 0.46 ([Cool Robot](https://crobots.engineering.dartmouth.edu/papers/Crobots_ICRA_2006.pdf)) |
| Grip, ice | 0.05 | 0.1 | 0.2 | rubber on ice near 0 C ([Aalborg](https://vbn.aau.dk/ws/files/505520545/1_s2.0_S0301679X22006351_main.pdf)), boots 0.08 to 0.20 ([bench test](https://pmc.ncbi.nlm.nih.gov/articles/PMC4917907)) |

### Snow probably holds the robot back more than here
Drag is a share of the load on each wheel, on every wheel. It was measured on a robot with wheels twice as large as ours, and small wheels drag more. The steepest slope the robot can climb is grip minus drag: by grip alone, without its motors, its balance or a run-up.

| What | Low | Normal | High | Basis |
|---|---|---|---|---|
| Drag, fresh snow | 0.3 | 0.2 | 0.1 | 0.21 for a whole robot on 0.51 m wheels ([Cool Robot](https://crobots.engineering.dartmouth.edu/papers/Crobots_ICRA_2006.pdf)); the range is a guess |
| Drag, packed snow | 0.1 | 0.1 | 0.1 | 0.09 to 0.11 on a groomed skiway ([Cool Robot](https://crobots.engineering.dartmouth.edu/papers/Crobots_ICRA_2006.pdf)) |
| Drag, cleared, wet | 0 | 0 | 0 | guess: small beside the others |
| Drag, ice | 0 | 0 | 0 | guess: small beside the others |

### Which fronts are cleared is a guess
We found no survey for Seattle. A front is the sidewalk nearest one building; it is cleared as a whole or not at all, to bare wet concrete, and chance picks which. A ramp is cleared only if the two fronts nearest to it on its sidewalk are. The snow that is shovelled away is not drawn as a bank.

| What | Low | Normal | High | Basis |
|---|---|---|---|---|
| Fronts cleared | 30% | 50% | 75% | guess; Regina, a city used to snow, reports 86.6% without saying how it was counted ([Global News](https://globalnews.ca/news/9389806/regina-sidewalk-snow-removal-bylaw-enforcement-one-year)) |

### Where ice lies is a guess
Ice lies in patches about half a metre wide, on cleared pavement and in gutters. The robot cannot see it, so the page shows it only in the "Grip" view. In gutters it is under the snow and the wheel pushes that snow too.

| What | Low | Normal | High | Basis |
|---|---|---|---|---|
| Ice on pavement | 2% | 2% | 2% | guess, share of sidewalk, ramps and gutters; no source |
| Gutter width | 0.4 | 0.4 | 0.4 | guess, metres |

### Snow depth is a picked day, not a forecast
One fresh fall lies evenly on open ground. Steps are rounded off, so there is more snow in gutters and less on edges. Wheels sink most of the way in. No wind, slush, thaw or footprints. The light is that of 15 January at midday, and trees that drop their leaves are bare; the shape of their twigs is ours.

| What | Low | Normal | High | Basis |
|---|---|---|---|---|
| Snow depth | 5 cm | 5 cm | 5 cm | 38 of 63 Seattle winters had such a day ([NOAA, Sea-Tac](https://www.ncei.noaa.gov/data/global-historical-climatology-network-daily/access/USW00024233.csv)) |
| Wheels sink | 4 cm | 4 cm | 4 cm | estimated: 3 to 4 cm by a formula fitted to military trucks ([CRREL](https://erdc-library.erdc.dren.mil/server/api/core/bitstreams/81b728f8-86ec-4ef8-e053-411ac80adeb3/content)) |
| Packed snow depth | 1 cm | 1 cm | 1 cm | guess: what the same formula leaves under a wheel |
| Snow under evergreens | 50% | 50% | 50% | guess, share of the snow that is missing there |
| Lane that cars pack | 2.4 | 2.4 | 2.4 | guess, metres from the curb where it begins; nearer, snow stays fresh |
| Roofs hold snow up to | 45 | 45 | 45 | guess, degrees |

## People, not in the app yet

| What | Low | Normal | High | Basis |
|---|---|---|---|---|
| People per hour | 20 | 100 | 400 | guess; no count for these streets |
