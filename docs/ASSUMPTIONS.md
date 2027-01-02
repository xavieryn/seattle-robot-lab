# Assumptions

Every number we chose rather than measured on this block, with its source or the word "guess". The page reads the Winter part and shows it under "What is not real here"; `tests/test_seasons.py` checks that the values are the ones in the code.

Low has the least grip, the most drag and the fewest fronts salted. Less salt is not worse in every case: with the grip of the high case the robot climbs 40% in fresh snow, but only 20% on ice, and ice on sidewalk comes only where salt was. There more salt lowers the share of sidewalk it can climb a little, from 99.97% with none to 99.3% with all. A second agent opened the sources on 2026-12-31 (`research_notes/Seattle robot simulator/source_recheck.md`).

## Winter

### Grip is a choice, not a measurement
No source covers a small rubber wheel at walking speed near 0 C. These are our picks from car tyres, shoe rubber and lab samples, which disagree. Dry summer uses one grip everywhere, grass included; in rain, pavement has the grip of salted, wet pavement in the normal case. The result for 5 cm hangs on the grip of fresh snow, so the page also shows it with 0.05 less and more. That range is about this guess; the "9 in 10" range beside it is about luck only.

| What | Low | Normal | High | Basis |
|---|---|---|---|---|
| Grip, dry concrete | 0.8 | 0.8 | 0.8 | guess by [Elm Street Lab](https://github.com/jpig18/elm-street-lab/blob/HEAD/robot/ASSUMPTIONS.md), "tuned so that it climbs what a real one does" |
| Grip, salted, wet | 0.4 | 0.6 | 0.7 | wet concrete, car tyres 0.45 to 0.75 ([Marks](https://saferroadsconference.com/wp-content/uploads/2016/05/4-MARKS-C-Pavement-skid-resistanceFP.pdf)); the low value is our margin, a guess; slush left by salt is not modelled |
| Grip, fresh snow | 0.2 | 0.25 | 0.5 | car tyres 0.10 to 0.25 ([Cenek](https://saferroadsconference.com/wp-content/uploads/2016/05/Peter-Cenek-Frictional-Characteristics-Roadside-Grass-Types.pdf)), lab rubber at -10 C 0.55 to 0.74 ([Edinburgh thesis](https://era.ed.ac.uk/bitstreams/3c0c953e-d639-4bf8-846c-62037078792d/download)) |
| Grip, packed snow | 0.2 | 0.3 | 0.45 | car tyres 0.30 to 0.55 ([Marks](https://saferroadsconference.com/wp-content/uploads/2016/05/4-MARKS-C-Pavement-skid-resistanceFP.pdf)), a robot on a groomed skiway 0.46 ([Cool Robot](https://crobots.engineering.dartmouth.edu/papers/Crobots_ICRA_2006.pdf)) |
| Grip, ice | 0.05 | 0.1 | 0.2 | rubber on ice near 0 C ([Aalborg](https://vbn.aau.dk/ws/files/505520545/1_s2.0_S0301679X22006351_main.pdf)), boots 0.08 to 0.20 ([bench test](https://pmc.ncbi.nlm.nih.gov/articles/PMC4917907)) |

### Snow probably holds the robot back more than here
Drag is a share of the load on each wheel, on every wheel. It was measured on a robot with wheels twice as large as ours, and small wheels drag more. In fresh snow it grows in step with the depth, because wheels then sink deeper, but it is never less than on packed snow. That rule is ours, and it means that a little snow counts the same as a little more: in the normal case nothing changes from the first snow to 2.5 cm, in the high case to 5 cm, in the low case to 1.7 cm. So the result for 2 cm is as much one for 0.5 cm. The steepest slope the robot can climb is grip minus drag: by grip alone, without its motors, its balance or a run-up.

| What | Low | Normal | High | Basis |
|---|---|---|---|---|
| Drag, fresh snow of 5 cm | 0.3 | 0.2 | 0.1 | 0.21 for a whole robot on 0.51 m wheels that sank 5.6 cm ([Cool Robot](https://crobots.engineering.dartmouth.edu/papers/Crobots_ICRA_2006.pdf)); the range is a guess, and so is scaling it to other depths |
| Drag, packed snow | 0.1 | 0.1 | 0.1 | 0.09 to 0.11 on a groomed skiway ([Cool Robot](https://crobots.engineering.dartmouth.edu/papers/Crobots_ICRA_2006.pdf)) |
| Drag, salted, wet | 0 | 0 | 0 | guess: small beside the others |
| Drag, ice | 0 | 0 | 0 | guess: small beside the others |

### What is salted is a guess
We found no survey for Seattle. A front is the sidewalk nearest one building; it is salted as a whole or not at all, and chance picks which. The page shows one draw of a hundred and how much the others differ. In the normal case it is a usual one. In the low case it gets further than 91 of 100, and in the high case it has more salted than 98. A ramp is salted only if the two fronts nearest to it on its sidewalk are. Roads are salted a whole street at a time: arterials first, but the city marks none here, so 1st Ave N comes first and chance orders the others. Salted ground is wet and bare, without slush.

| What | Low | Normal | High | Basis |
|---|---|---|---|---|
| Fronts salted | 30% | 50% | 75% | guess; Regina, a city used to snow, reports 86.6% of sidewalks cleared without saying how it was counted ([Global News](https://globalnews.ca/news/9389806/regina-sidewalk-snow-removal-bylaw-enforcement-one-year)) |
| Roads salted | 50% | 50% | 50% | guess, share of road area; whole streets, so the real share is the nearest possible |

### Where ice lies is a guess
Ice lies in patches about half a metre wide, on salted sidewalk and in gutters, where water froze again. It is equally dense wherever it can lie, so less salt means less ice in all. The robot cannot see it, so the page shows it only in the "Grip" view. In gutters of unsalted roads it is under the snow and the wheel pushes that snow too.

| What | Low | Normal | High | Basis |
|---|---|---|---|---|
| Ice, where water froze again | 2% | 2% | 2% | guess, share of salted sidewalk and ramps and of gutters, not of all pavement; no source |
| Gutter width | 0.4 | 0.4 | 0.4 | guess, metres |

### Where the robot gets is worked out from grip alone
It goes in 32 directions. Its wheels need grip to push it up and to keep it from sliding sideways, both at once: the root of (rise plus drag) squared plus (lean) squared may not exceed grip. So it may cross a slope, or zigzag up one, that it cannot climb straight. Grip and drag are the mean under its six wheels, so ice counts only under the wheels that are on it, and a patch of ice hardly matters. That follows from taking the mean, which assumes that the other wheels make up for the one that slips: it is not evidence that ice is harmless. The setting "Grip of six wheels" shows the other end, where the wheel with the least grip sets it for all; the truth is in between. A place counts if the robot gets there and back. Every wheel is driven, carries the same load and uses all of its grip; motors, balance and turning are not looked at. With a run-up it also takes short steep spots on its speed.

| What | Low | Normal | High | Basis |
|---|---|---|---|---|
| Wheels from the middle | 0.25 | 0.25 | 0.25 | guess, metres ahead and beside; no real robot's were found |
| Speed of a run-up | 1.5 | 1.5 | 1.5 | guess, metres a second; [Starship](https://www.starship.xyz/faq/) gives about 1.8 at most |
| Longest spot with a run-up | 2 | 2 | 2 | guess, metres |

### Snow depth is a picked day, not a forecast
One fresh fall lies evenly on open ground. Steps are rounded off, so there is more snow in gutters and less on edges. Wheels sink most of the way in. No wind, slush, thaw or footprints. The depth is a setting, from 0 to 10 cm. The date is set to 15 January, the light follows the clock, and trees that drop their leaves are bare; the shape of their twigs is ours.

| What | Low | Normal | High | Basis |
|---|---|---|---|---|
| Snow depth | 2 cm | 2 cm | 2 cm | guess: a light fall, picked for this project; 38 of 63 winters had a day with 5 cm or more ([NOAA, Sea-Tac](https://www.ncei.noaa.gov/data/global-historical-climatology-network-daily/access/USW00024233.csv)) |
| Wheels sink | 80% | 80% | 80% | estimated, share of the depth: 60 to 80% by a formula fitted to military trucks ([CRREL](https://erdc-library.erdc.dren.mil/server/api/core/bitstreams/81b728f8-86ec-4ef8-e053-411ac80adeb3/content)) |
| Packed snow depth | 20% | 20% | 20% | guess, share of the depth: what the same formula leaves under a wheel |
| Snow under evergreens | 50% | 50% | 50% | guess, share of the snow that is missing there |
| Lane that cars pack | 2.4 | 2.4 | 2.4 | guess, metres from the curb where it begins; nearer, snow stays fresh |
| Belly above the wheels' ground | 6 cm | 6 cm | 6 cm | the model of [Elm Street Lab](https://github.com/jpig18/elm-street-lab/blob/HEAD/robot/src/robot.py), not a real robot; the belly drags once wheels sink deeper, from about 7.5 cm of snow |
| Roofs hold snow up to | 45 | 45 | 45 | guess, degrees |

## People, not in the app yet

| What | Low | Normal | High | Basis |
|---|---|---|---|---|
| People per hour | 20 | 100 | 400 | guess; no count for these streets |

## Robot

Nobody publishes the motors, the clearance or the curb a real sidewalk robot climbs. Mass, size and speed are those of Starship's robot where its maker or a third party gives them; the rest are guesses, and curb results are this model's, not a measured robot's. `tests/test_robot.py` checks the behaviour.

| What | Value | Tried | Basis |
|---|---|---|---|
| Empty weight | 38 kg | | [maker](https://www.starship.xyz/faq/); Washington allows under 54.4 kg without cargo ([RCW 46.75](https://app.leg.wa.gov/RCW/default.aspx?cite=46.75&full=true)) |
| Load | 0, 3.5 or 10 kg | | 10 kg: [third party](https://wevolver.com/specs/starship-technologies-starship-robot); 3.5 kg, a meal: guess |
| Body | 0.70 x 0.57 x 0.57 m | | third party, same page. Six wheels of 0.12 m do not fit in 0.70 m, so ours stand out 2 cm in front and behind |
| Usual speed | 1.5 m/s | 1.8 | 1.8 is the maker's top speed; the usual one is a guess; Washington allows 2.7 |
| Wheels | 6, radius 0.12 m, all driven | | number: maker; the rest is a guess |
| Torque at each wheel | 8 N m | 4, 12 | guess |
| Clearance | 6 cm | | guess |
| Springs | each wheel on its own, 3000 N/m | | Elm Street Lab; the maker says bogie |
| Centre of mass | 0.25 m up; the load 0.38 m | | guess. Stiff, it would tip at 45 degrees empty and 42 full; on its springs it tips sideways at 40 and 36. We call it tipped at 45, when it is already falling |
| Snow under the belly | 1 kPa when squeezed to half, 3 kPa against its front, grip 0.1 | up to 3 and 10 kPa | guess; no source. Starts at 7.5 cm of snow |
| Steps down and up | the map avoids curbs over 8 cm | | our choice; on dry concrete the model climbs 14 cm straight on |
| A slide | 0.5 m not asked for by the wheels, faster than 0.1 m/s; never more than the robot moved | | our definition |
| Off the path | its middle off sidewalks, ramps and crossings for 2 seconds in a row ends a delivery | | our choice |
| Reach of its laser | 6 m in clear air, 5.5 m in light rain, 5.2 m in fog and falling snow | | 6 m against a dull wall that gives back 20% of the light: our choice. Rain: Goodin et al. 2019. Fog and snow: guess |
| Time allowed | 1 minute, and twice the route at 1 m/s | | Elm Street Lab |

### The light simulator robots learn in
It moves six wheels on the real ground with the same grip, drag and slope as MuJoCo. These numbers of `seattle/env.py` were fitted to MuJoCo and have no source of their own. No result comes from it.

| What | Value | Basis |
|---|---|---|
| `TWIST`, how hard it is to turn | 0.053 m2 | fitted to MuJoCo |
| `ROCKS`, rocking while it skids round | 0.42 | fitted to MuJoCo, without a theory |
| `SLIP`, slower than this a wheel holds | 0.005 m/s | our choice |
| `STEPS`, height of step it climbs | 3 cm, plus 20 cm times the grip, at most 14 cm | measured in MuJoCo |
| `LEAN`, a step met aslant | 1.3 | measured in MuJoCo |
| `TIPS`, slope that ends a practice delivery | 30 degrees ahead, 19 sideways | our choice, on the safe side |
| `RAY_NOISE`, of the laser | 2 cm | guess by Elm Street Lab |
