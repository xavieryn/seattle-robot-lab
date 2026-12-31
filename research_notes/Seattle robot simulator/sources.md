# Real-world numbers: sources

Accessed 2026-12-31. "Opened" = I read the page or PDF. "Summary only" = search summary, not opened.

## A. Seattle geometry

### A1. Curb height and curb type codes
- **Standard curb height: 6 in (15.2 cm).** May be reduced (cross slope, low-impact design, emergency-access calming). Opened. Sure.
  - https://streetsillustrated.seattle.gov/design-standards/roadway-construction/curbs : "Seattle's standard curb height is 6 inches."
  - 2026 Standard Plan 410, note 1 (PDF p.201), https://www.adc.seattle.gov/documents/Departments/SPU/Construction-Resources/standards-guidelines/specifications-plans/2026-Standard-Plans.pdf : "'H' MUST BE 6\" FROM FINISHED ROADWAY GRADE UNLESS OTHERWISE SHOWN ON DRAWINGS"
  - Profile per plan 410: vertical face, top edge radius about 1/4 in to 1 in; 410B has a 1 ft 6 in curb-and-gutter section.
- **Codes** (SDOT metadata, https://www.seattle.gov/documents/departments/sdot/gis/sidewalks_od.pdf , opened, sure): 410A free standing; 410B curb and gutter; 410C doweled curb; AR armored free standing; EX extruded concrete; G granite; MONO monolithic; NONE none; OTH other; ROLLCB rolled curb; TEAC thickened edge asphalt; TEPCC thickened edge concrete; UND undetermined.
  - 2026 plan 410 draws only 410B and 410C; 410A is a legacy type.
- **Counts in our box** (live query of Sidewalks_(Active)): 410A 230, 410C 65, MONO 10, AR 10, NONE 9, OTH 5, G 2, 410B 1, ROLLCB 1, empty 1.
- **For us:** 15 cm is the design prior for a missing step. It is design height, not as-built (old 410A curbs, overlays reduce it). It sits between "climbs 10 cm nearly always" and "never at 18 cm", so ramps matter. NONE = no curb; ROLLCB and TEAC/TEPCC are not vertical steps.

### A2. Units
All opened. Sure.

| Field | Unit | Source and quote |
|---|---|---|
| SW_WIDTH | inches | sidewalks_od.pdf: "Sidewalk width from structural tab in inches" |
| RAMP_WIDTH | inches | https://www.seattle.gov/documents/departments/sdot/gis/curb_ramps_od.pdf : "Curb ramp width in inches" |
| UPLIFT_HEIGHT | inches, domain 0-20 | field alias "Uplift Height (in)", https://services.arcgis.com/ZOyb2t4B0UYuYNYH/arcgis/rest/services/Sidewalk_Observation/FeatureServer/0?f=json |
| Trees DIAM | inches, trunk at 4.5 ft | https://www.seattle.gov/documents/departments/sdot/gis/Trees_OD.pdf : "Trunk diameter in inches (at 4.5 feet from ground level)" |

- **For us:** multiply by 0.0254. Matches the "looks like inches" assumption. Sidewalk layer's own description: features "are not intended to be spatially accurate."

### A3. Curb ramp slope and length
2026 Standard Plans, plans 422a-422l (PDF pp.209-219), same URL as A1. Opened. Sure.
- Max running slope **8.3%**: "CURB RAMPS MUST HAVE A MAXIMUM RUNNING SLOPE OF 8.3% AND A MINIMUM WIDTH OF 4'-0\". THE CROSS SLOPE OF CURB RAMPS MUST BE A MAXIMUM OF 2%."
- Design target **7.5%**: "TO THE EXTENT FEASIBLE, USE 7.5% MAX FOR CURB RAMP RUNNING SLOPES IN STD PLANS 422a-422f"
- Length cap **15 ft (4.6 m)**: "CURB RAMPS ARE NOT REQUIRED TO EXCEED A LENGTH OF 15'."
- Also: wings max 10%; landings 2% max; gutter counter slope 5% max; surface level changes max 1/4 in (1/2 in bevelled). Plan 422a shows 5 ft min width in one case.
- Older ramps: city policy allows 10% for a 6 in rise where space is tight, companion ramps up to 12.5% (summary only; https://www.seattle.gov/documents/departments/sdot/services/permits/templatesandchecklists/policymemo_curbrampwings_final.pdf and related memos).
- **For us:** 15 cm rise on flat ground = 1.8 m run at 8.3%, 2.0 m at 7.5%. On a sloped street the run is longer or shorter (our geometry, not a source). Existing ramps may not meet the current plan, so "estimated" label stays. Ramp foot is essentially flush.

### A4. Licence / reuse
- **No named licence** on the GeoData items. ArcGIS item licenseInfo for Sidewalks (Active) and SDOT Trees is only a warranty disclaimer: "The City of Seattle makes no representation or warranty as to its accuracy..." (https://www.arcgis.com/sharing/rest/content/items/507f49bf3346495bba29871837e73408?f=json and .../db783659194f47ef8fbd8e010c102809?f=json). Opened. data.seattle.gov catalog shows no licence for Sidewalks (wt8y-6s4w).
- **City Open Data Policy** covers portal datasets, https://www.seattle.gov/documents/Departments/Tech/OpenData/COS_OpenDataPolicy.pdf (opened): "shall be made available without registration requirement, license requirement or restrictions on their use provided that the department may require a third party ... to explicitly identify the source and version of the public data set, and a description of any modifications". Also: "An open license on a dataset signifies there are no restrictions on copying, publishing, further distributing, modifying or using the data for a noncommercial or commercial purpose."
- **For us:** reuse and republication look allowed. Credit "City of Seattle, SDOT", give the download date, describe changes. Not sure that every GeoData layer counts as a portal dataset.

### A5. LiDAR vertical accuracy, WA_KingCounty_2021_B21
Opened. Sure.
- **Non-vegetated RMSEz: 3.4 cm** (DEM). https://www.fisheries.noaa.gov/inport/item/78465/full-list : "USGS Determined DEM Vertical Accuracy: Non-Vegetated Vertical Accuracy (NVA) = 3.4 cm RMSE"
- NVA at 95% confidence: 6.40 cm point cloud, 6.63 cm DEM (required 19.6). Vegetated 95th percentile: 22.69 / 22.98 cm. USGS project report: https://prd-tnm.s3.amazonaws.com/StagedProducts/Elevation/metadata/WA_KingCounty_2021_B21/USGS_WA_KingCounty_2021_B21_Project_Report.pdf
- Collected April-September 2021 (summary only).
- **For us:** the 5 cm curb-height target is above the 3.4 cm absolute error, and a step is a relative measurement, so plausible with averaging. The limit is point spacing and blur, not vertical noise (our judgement). Under trees error is much larger.

## B. Snow and grip

### B6. Rubber friction
No single source covers our robot (small solid rubber wheel, walking speed). Three families, which disagree:

| Surface | Shoe-sole rubber on ice, 0.3 m/s | Car tyres (accident reconstruction) | Tyre tread on lab snow, -10 C |
|---|---|---|---|
| Wet concrete | - | 0.45-0.70 sliding, 0.60-0.75 peak | - |
| Snow, loose | - | 0.10-0.25 (Baker) | about 0.4-0.8 at 0.01-1 m/s |
| Snow, packed / covered | - | 0.30 (Limpert); 0.30-0.55 (Baker) | (same study) |
| Ice, -10 C | 0.40 dynamic, 0.69 static | 0.10-0.25 (Baker, dry ice); 0.15 (Limpert) | - |
| Ice, -5 C | 0.26 dynamic, 0.52 static | - | - |
| Ice, -2 C | 0.13 dynamic, 0.48 static | - | - |
| Ice, 0 C (wet) | 0.04 dynamic, 0.16 static | 0.05-0.10 (Baker, wet ice) | - |
| Wet leaves | - | asphalt 0.60 (Limpert) | - |

- Shoe rubber on ice (opened; vulcanized rubber "RU" rows of tables 3-6): https://vbn.aau.dk/ws/files/505520545/1_s2.0_S0301679X22006351_main.pdf
- Car tyres (opened; reproduces Baker 1975 and Limpert tables): https://saferroadsconference.com/wp-content/uploads/2016/05/4-MARKS-C-Pavement-skid-resistanceFP.pdf : "Road, snow covered 0.30 0.30 / Ice 0.15 0.15". A second table (Noon 1994, opened) gives snow 0.20-0.25, ice 0.10-0.15, wet concrete 0.60: https://saferroadsconference.com/wp-content/uploads/2016/05/Peter-Cenek-Frictional-Characteristics-Roadside-Grass-Types.pdf
- Tread on snow (opened, skimmed; PhD thesis, University of Edinburgh): https://era.ed.ac.uk/bitstreams/3c0c953e-d639-4bf8-846c-62037078792d/download : "All the snow testing carried out was completed at a temperature of -10°C" and "(0.55 for blended snow at 0.01m/s) than ... (0.74 ...)". Includes ploughing by the sample. Medium-low.
- Wet leaves, **rail steel not pavement** (opened): https://eprints.whiterose.ac.uk/id/eprint/112791/1/The%20Low%20Adhesion%20Problem%20due%20to%20Leaf%20Contamination.pdf : "wet leaves in the contact area produce very low friction coefficients, below 0.1". The 0.60 car-tyre value conflicts. No measurement of rubber on wet leaves on a sidewalk found.
- **For us (our choice, not a measurement):** wet concrete 0.6 (0.45-0.75); packed snow 0.3 (0.2-0.5); fresh snow 0.25 (0.1-0.4); ice near 0 C 0.1 (0.05-0.15); wet leaves 0.4 (0.1-0.6), labelled guess. Test the ranges. Note Seattle snow is near 0 C, the slippery end.

### B7. Rolling resistance and sinkage
**Cool Robot paper checked** (opened): https://crobots.engineering.dartmouth.edu/papers/Crobots_ICRA_2006.pdf . Tyres 0.51 m dia x 0.15 m, 200 N per wheel, about 20 kPa, Antarctic snow.
- The **.15 is a Bekker prediction of compaction only, not a measurement**: "predict z0 ~ 2.0 cm and Rc/W ~ 0.15 for Antarctic snow. Adding tire-deformation resistance, R/W = 0.24 should be conservative".
- **Measured:** "on undisturbed snow averaged R/W = 0.21 ± 0.03 while sinkage averaged z = 5.6 ± 0.8 cm"; on groomed skiway "R/W ranging 0.09 – 0.11 with sinkage averaging less than 1 cm". Traction on skiway: "Tg/W = 0.46 ± 0.05 and Tn/W = 0.30 ± 0.05". Sure.

Other:
- Dartmouth FrostyBoy rigid-wheel paper (opened, one line): https://par.nsf.gov/servlets/purl/10304353 : pressure about 60 kPa "causes sinkage of about 3 to 4 cm".
- Bicycle, winter roads: Crr from about 0.01 (bare) to 0.06 (deep loose snow), Fenre and Klein-Paste 2021, https://link.springer.com/content/pdf/10.1186/s43065-021-00022-5.pdf (range: summary of the paper; large wheels, mostly maintained paths).
- CRREL shallow-snow formula (opened): https://rosap.ntl.bts.gov/view/dot/14081/dot_14081_DS1.pdf . Sinkage z = h(1 - rho0/rhof), rhof = 0.50 Mg/m3 for contact pressure up to 210 kPa; leading-wheel resistance Rs = 68.083 (rho0 a w)^0.9135 N. Fitted on vehicle tyres; **its refits differ by several times at our size, so do not use it for resistance**. The sinkage relation is usable: 5 cm snow at 100 kg/m3 gives about 4 cm. Following wheels in the same rut see far less resistance.
- **Lund tire study: could not open** (lup.lub.lu.se refused connection/timed out, 3 tries). The .40 snow / .08 ice stays "from search summary only", and a second search did not surface those figures at all. Drop it or replace with B6.
- **For us:** in 5 cm fresh snow expect sinkage up to about 4 cm (ground clearance 6 cm); front-wheel rolling resistance about 0.2 (0.1-0.3), rear wheels in ruts lower; packed snow about 0.1. These are extrapolations from a 25 cm radius wheel to a 12 cm one; smaller wheels would do worse. No measurement at 10-20 cm radius in 5 cm snow found.

### B8. How often Seattle gets 5 cm; temperature and density
Computed from NOAA GHCN-Daily, Sea-Tac station USW00024233 (downloaded and analysed): https://www.ncei.noaa.gov/data/global-historical-climatology-network-daily/access/USW00024233.csv . Sure for the data, mind the gap: **snow depth is missing for winters 1996-97 to 2007-08**.
- Winters (Nov-Mar, 140+ days of depth data) with at least one day of 5 cm or more on the ground: **38 of 63** since 1950; 10 of 17 since 2008.
- Days per winter with 5 cm or more: **3.1** since 1950, 2.1 since 2008 (average; very uneven). The current winter (Nov-Dec 2026, partial, not in the averages) already has 3 such days.
- On days with 2.5-10 cm new snow (173 days): max temp median 3.3 C (quartiles 1.7 to 5.3), min median -1.1 C (-3.3 to 0.0).
- New-snow density from water equivalent / depth: median **about 110 kg/m3** (quartiles 77-184). Rough: gauge error and rain mixed in.
- **For us:** 5 cm is a realistic, occasional winter, not "normal" every week. Say "a snow day (most winters have one)". Wet snow near 0 C, density about 100-200 kg/m3.

### B9. Share of sidewalks cleared
**No Seattle measurement found.** Other cities, both **from search summary only**:
- Minneapolis, city proactive inspections 2019-2021: about 94-95% compliance (up from 89% at first round). Their page refused my download (403). https://lims.minneapolismn.gov/Download/RCAV2/31693/Sidewalk-Snow-and-Ice-Removal-Report.pdf . Inspected days after the deadline, in a city with far more snow practice.
- Regina, surveys: 75% (2007), 72% (2010/11).
- **For us:** a guess. Test low 30% and high 75%; Seattle likely clears less than snow-belt cities (judgement, no source).

## C. People and cars

### C10. Traffic and pedestrian volumes
**Cars** (opened: live query of SDOT `2024_Arterial_Traffic_Volumes`, https://services.arcgis.com/ZOyb2t4B0UYuYNYH/arcgis/rest/services/2024_Arterial_Traffic_Volumes/FeatureServer/0 ; both directions; sure). AWDT = average weekday daily; AM/PM = peak hour.

| Segment | Lat | AWDT | AM peak /h | PM peak /h | Count date |
|---|---|---|---|---|---|
| Queen Anne Ave N, S of Highland Dr | 47.6257-47.6323 | 12,277 | 826 | 978 | 2024-04-30 |
| Queen Anne Ave N, N of Mercer St | 47.6246-47.6255 | 8,942 | 591 | 754 | 2024-02-01 |
| 1st Ave N, S of Roy St | 47.6246-47.6255 | 2,033 | 133 | 195 | 2024-02-01 |
| 1st Ave N, further south | 47.6186-47.6246 | 7,879 | - | - | 2015 study |

- Aloha St and Warren Ave N: **no count** (not arterials in the layer).
- **For us:** Queen Anne Ave N about 800-1,000 cars/h at peak; midday about 600 (guess: ~5% of AWDT per hour); side streets well under 100 (guess).

**People:** **no hourly count found** for these streets. SDOT's 2025 Traffic Report (opened, https://www.seattle.gov/documents/Departments/SDOT/About/DocumentLibrary/Reports/2025_Traffic_Report.pdf ) shows citywide quarterly pedestrian counts only as a map (p.31), no table. An older SDOT application cites about 50 crossings/h at Queen Anne Ave N and W Lee St (summary only; different location). **For us:** setting, labelled guess: low 20, medium 100, high 400 people/h per sidewalk.

### C11. Walking speed; cars on snow
- Flat: comfortable 1.39 m/s median, range 1.31-1.96, in a small test group (opened): https://pmc.ncbi.nlm.nih.gov/articles/PMC6678553/ . Toronto 1.35 ± 0.31 m/s (summary only).
- Slope, Tobler's function v = 6 exp(-3.5 |S+0.05|) km/h (formula from search summary of https://en.wikipedia.org/wiki/Tobler%27s_hiking_function ; a hiking rule, not sidewalks). Computed: flat 1.40 m/s; +10% 0.99; +20% 0.69; -10% 1.40; -20% 0.99.
- Snow: about 0.10 m/s slower than clear ground (summary only, https://www.tots.upol.cz/pdfs/tot/2021/03/07.pdf ). NTNU 2021 winter study exists but gave no numbers on the page I could read.
- Cars: FHWA says arterial speeds drop 30-40% on snowy or slushy pavement: https://ops.fhwa.dot.gov/weather/weather_events/snow_ice.htm
- Stopping: braking distance on packed snow 3-5 times dry concrete (summary only; old test, https://onlinepubs.trb.org/onlinepubs/hrbproceedings/27/27-034.pdf ). Computed v^2/(2 mu g) at 11 m/s (25 mph): 9 m at mu 0.7, 21 m at mu 0.3, plus reaction distance (~11-17 m at 1-1.5 s).
- **For us:** walkers 1.35 m/s flat, Tobler ratio on slopes, minus 0.1 m/s in snow; cars 0.65 x normal speed in snow.

### C12. Free 3D models (not downloaded)
| Asset | Licence | Formats | Link | Checked |
|---|---|---|---|---|
| Quaternius Universal Animation Library (animated mannequin) | CC0 | FBX, GLB, Blend | https://quaternius.com/packs/universalanimationlibrary.html | opened |
| Quaternius Universal Base Characters (22) | CC0 | FBX, OBJ, Blend, glTF | https://quaternius.com/packs/universalbasecharacters.html | opened |
| Quaternius Ultimate Modular Men (11, animated) | CC0 | FBX, OBJ, Blend (no glTF) | https://quaternius.com/packs/ultimatemodularcharacters.html | opened |
| Quaternius Cars Pack (8) | CC0 | FBX, OBJ, Blend (convert) | https://quaternius.com/packs/cars.html | opened |
| Kenney Car Kit | CC0 | glTF, OBJ, FBX | https://kenney.nl/assets/car-kit | summary only (site returned 403) |

- File sizes not checked. All are low-poly, stylised. CC0 needs no credit.

## D. Methods

### D13. Curb height from airborne LiDAR
- Vosselman and Liang, "Detection of curbstones in airborne laser scanning data" (ISPRS 2009, opened): https://www.isprs.org/proceedings/XXXVIII/3-W8/papers/p42.pdf . Data 20 pts/m2, FLI-MAP 400 (low-altitude helicopter).
  - "Curbstones of only 10 cm height can be clearly seen"; "Fitting a planar surface to either side of the curbstone results in an estimated height standard deviation of 1-2 cm."
  - Curb **position** RMS vs GPS: 0.18 m at 20 pts/m2, 0.25 at 10, 0.33 at 5; 0.08 m on straight sections. Completeness 0.86, 0.77, 0.58. Parked cars hide curbs (50-86% complete).
- Method: (1) take curb line from position prior (street width / city layer); (2) gather ground points in a few metres of curb on both sides; (3) fit a plane or line to road and to sidewalk separately, excluding about 0.3-0.5 m at the edge; (4) height = gap evaluated at the curb line; (5) report repeatability between block halves. Sigmoid fit to the step is an alternative (Zhou et al. 2012, not opened).
- Difference from the paper: averaging a blurred profile alone loses the step; two-sided fits do not. Steps 2-4 details are my recommendation.
- **Not found:** validated curb-height error against field survey at 2-16 pts/m2. 1-2 cm is an internal fit estimate at 20 pts/m2, so do not quote it as our accuracy.

### D14. Wheel in 5 cm snow for MuJoCo
**Recommend: MuJoCo contact friction + an applied resistance force + a lowered contact surface. Not Bekker-Wong.**
- MuJoCo has point contacts with "tangential, torsional and rolling friction" (https://mujoco.readthedocs.io/en/stable/computation/index.html , opened). No deformable snow terrain that I know of; Bekker-Wong would be custom code applying forces each step.
- Bekker-Wong is the standard theory for snow vehicles but needs snow parameters we do not have, and a Dartmouth rigid-wheel paper notes added effects (bulldozing, slip-sinkage) outside it (opened: https://par.nsf.gov/servlets/purl/10304353). Cool Robot's Bekker prediction (compaction 0.15, total 0.24) vs measured 0.21 shows the order of magnitude can be right.
- Model per wheel, fresh snow (values from B7, extrapolated):
  1. Sinkage z = h (1 - rho0/0.5), rho0 in Mg/m3 (CRREL). h 5 cm, rho0 0.1-0.2: z = 3-4 cm. Set the wheel's ground at snow surface minus z.
  2. Resistance force opposing motion = c x wheel normal load; c = 0.2 (test 0.1-0.3) for the leading wheel on each side; 0.5 c for followers in the rut (my guess).
  3. Sliding friction mu 0.25 (0.1-0.4); ice 0.1; packed snow mu 0.3, c 0.1, z = 0.
  4. Body contact with snow if z or depth exceeds 6 cm clearance.
- Apply c through an external force, not MuJoCo's rolling friction (rolling friction is a length-unit torque coefficient, only active for some contact settings; check docs).
- Real tests: Cool Robot (B7); SnoBot and SnoBot-2, Lever et al. 2009, resistance from compaction can exceed 20% of weight (summary only, https://www.sciencedirect.com/science/article/abs/pii/S0022489808000839); FrostyBoy 3-4 cm sinkage at 60 kPa.
- Not captured: slip-sinkage, digging in, snow build-up. No test found of a robot this size in 5 cm of wet snow.

### D15. Prior work, 2025-2026. Do not claim "first".
- Commercial delivery robots already run in snow and get stuck: Chicago (Serve, Coco) winter 2026, https://chicago.suntimes.com/business/2026/delivery-robots-chicago-food-coco-robotics ; Avride blog on snow handling (early 2025), https://medium.com/avride/how-avrides-four-wheeled-delivery-robots-handle-snow-5e5650ec6bf8 ; Yandex delays in Moscow. All summary only.
- Route planning for sidewalk delivery robots under uncertainty: https://arxiv.org/abs/2507.12067 (abstract list only).
- Sidewalk hazard reconstruction benchmark: https://arxiv.org/abs/2612.33755 (abstract list only).
- **Not found:** a 2025-2026 paper or open simulator combining real hilly city geometry, snow physics and a delivery robot. Search was short (a few web queries, one arXiv query), so absence is weak evidence. Safe wording: "adds hills and snow to the Elm Street approach".

## E. Step height, ground truth, roofs

### E16. Survey facts (opened) and the blurred step
Delivery 1 and 2 Technical Data Reports, https://prd-tnm.s3.amazonaws.com/StagedProducts/Elevation/metadata/WA_KingCounty_2021_B21/WA_KingCo_1_2021/reports/WA_KingCounty_2021_B21_Lidar_Delivery_1_Technical_Data_Report.pdf (same path with _2_)
- Riegl VQ-1560ii, "Survey Altitude (AGL) 2078 m", "Laser Pulse Footprint Diameter 52 cm", beam divergence 0.25 mrad, "Nominal Pulse Spacing 0.35 m", pulse length 3.0 ns, field of view 58.5 deg, side lap 55%.
- Classified ground density, project average: Delivery 1 2.61 pts/m2, Delivery 2 2.04 pts/m2. Matches our 2.3.

Edge model (my recommendation, no source validates it):
- A 52 cm footprint is a blur of sigma about 0.13 m (diameter/4 for a Gaussian beam), so about 0.5 m 10-90% width. A 1 m blur is therefore partly our processing (gridding, averaging across a curb line that is not exactly where assumed) and point spacing.
- Use raw ground points, not a grid. Fit one model per block side: z = plane along street + road cross slope x (d<0) + sidewalk cross slope x (d>0) + H x Phi((d - d0(s))/sigma), with d0 linear in distance s along the block, sigma free (bounded 0.1-0.6 m), robust loss. Or simply fit each side separately using only points 0.3-0.5 m or more from the edge and evaluate both lines at d0.
- **Test on synthetic data**: known 15.2 cm step, 52 cm footprint, 2.3 pts/m2, same crown, gutter and line error. The difference from 15.2 is the estimator's bias. This is the only way to know it.
- Likely low biases: curb position error smearing the step; one line fitted across crown or gutter; narrow window; ground filter removing edge points; parked cars removing road points near the curb.
- Symmetric footprint blur alone does not bias a two-sided fit that excludes the edge.
- **11-12 cm may also be real.** 15.2 cm is new-construction design; pavement overlays reduce the reveal (general knowledge, not checked). Do not tune the estimator until it returns 15.

### E17. Ground truth near 47.6275, -122.3545
| Source | What | Public? | Use |
|---|---|---|---|
| `Curb_Ramps_CDL` / `(Active)` (opened, 486 ramps in a slightly wider box) | width, style, install date, ADA_COMPLIANT, ASBLT drawing number (27 ramps) | yes, no login | positions; no ground truth for height |
| Same layer, ATTACHMENT fields (inspection PDFs, 464 ramps) | likely measured slopes | **no**: internal file-server paths only | needs a records request |
| Slope/length fields ("CRIA") | **not in either layer's field list**; no CRIA service found. SDOT MapServers on gisdata.seattle.gov returned "Service not started" | - | - |
| As-built drawings (numbers like 790-706, 792-345, 776-502, 794-140) | design/as-built elevations | SPU Records Vault "temporarily closed ... through Aug 1, 2027"; SeaDIR needs "a free license" application. **Stopped there.** https://www.seattle.gov/utilities/construction-resources/records-vault | request via SeaDIRSupport@seattle.gov |
| King County 2023 orthophoto | position check only, no height | imagery licensed from EagleView, use constrained by that licence (summary only); no accuracy figure found; the tile server rejected my metadata request | do not use without checking terms |

- **Result: no open curb-height ground truth found.** Cheapest real check: someone measures 10 curbs with a tape in Seattle.

### E18. Roofs vs trees with only classes 1 and 2
General practice, not checked against a source today.
1. City footprints (`Building_Outlines_2023`): class-1 points inside a footprint (buffered in 0.5 m) and above ground + 2 m are roof. Simplest. Fails: trees overhanging roofs, footprints newer or older than the 2021 flight, decks and awnings.
2. Return number (in LAS files): roofs are mostly single returns; vegetation often multiple. Fails: roof edges give two returns; dense evergreen crowns give singles.
3. Planarity: fit local planes (8-12 neighbours or RANSAC per footprint); keep residual under about 0.15 m. Fails: chimneys, roof clutter, small steep roofs with too few points, flat-topped hedges.
- Use 1, then 3 (or highest-plane) inside each footprint to drop overhang; 2 and 3 to find trees outside footprints.

## F. Weak spots

### F19. Kenney Car Kit licence: confirmed CC0 (opened)
- https://kenney-assets.itch.io/car-kit : "In OBJ, FBX, and glTF file formats ... License: CC0 1.0 Universal"
- https://opengameart.org/content/car-kit : "License(s): CC0", uploader Kenney (older upload, 2024).

### F20. Grip
| Source | Result | Versus our values |
|---|---|---|
| Winter boots, bench slip test (opened), https://pmc.ncbi.nlm.nih.gov/articles/PMC4917907 | dry ice 0.20, wet ice 0.08 (mean over footwear) | **supports** ice 0.1 (near 0 C) |
| Shoe rubber on ice 0.3 m/s (B6, opened) | 0.40 at -10 C to 0.04 at 0 C | supports 0.1 near -2 to 0 C (0.13 to 0.04); contradicts it for cold ice |
| Car tyres (B6, opened) | ice 0.10-0.25 dry, 0.05-0.10 wet; snow covered 0.30; loose 0.10-0.25; packed 0.30-0.55; wet concrete 0.45-0.75 | supports ice .1, packed .3, fresh .25 (upper end of loose), wet concrete .6 |
| Cool Robot on groomed skiway (opened) | gross traction/weight 0.46 ± 0.05, net 0.30 (200 N per wheel, cold polar snow, pneumatic tyres at zero pressure) | suggests packed .3 is **low** for cold snow |
| Edinburgh tread blocks, lab snow -10 C (opened, skimmed) | about 0.55-0.8 at 0.01 m/s, includes ploughing | **contradicts** .25/.3 as too low at -10 C |

- **Not found:** rubber on fresh or packed snow near 0 C at walking speed with 50-100 N per wheel. Keep values; run sensitivity: fresh 0.2-0.5, packed 0.2-0.45, ice 0.05-0.2.
- Wet leaves: nothing new.
