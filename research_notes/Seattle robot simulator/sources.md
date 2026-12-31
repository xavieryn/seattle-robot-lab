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
