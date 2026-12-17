# Appearance (colour / grey / IR) for Scantastic: made-up-data results

*Scantastic add-on research. Copyright Matthew Armstrong. Text CC BY-SA 4.0; code PolyForm Noncommercial 1.0.0.*

**EVERY NUMBER IN THIS FILE COMES FROM MADE-UP DATA.** A ray-cast simulator (`tools/kinect_scene_sim.py` room and primitives, re-rendered by `tools/appearance_lib.py` so that
every hit also carries a surface id, a position and a texture) draws a room, a table and an object. Colours, textures, inks, lights, shadows, exposure, IR reflectance and projector
dots are all **invented by me** (`tools/appearance_params.py`, one PARAMS dict, value + range). **No camera, no real ink, no real room, no real auto-exposure was used.**
Geometry and depth noise are the Kinect v2 model of yesterday (512x424, 24-frame hand-held orbit, same seeds as `tools/pipeline_lib.py` for the piles).
All registrations are Open3D with the same chain, loop-closure, pose-graph and polish code as yesterday (`pipeline_lib.register`, unchanged); only the ICP step and the point clouds
are swapped for coloured ones (`appearance_lib.ColourICP`). Yesterday's depth-only registration is input (a).

## 0. Short answer

1. **Appearance did NOT reliably improve registration in this simulator.** Best median pose errors stayed with depth only or with depth plus a *non-varying* picture:
   room in, piles: depth 0.044 deg, grey 0.052 deg, RGB 0.092 deg (all within noise of each other, but the colour runs took 3.5x longer: 19 s against 5.5 s for 24 frames on this machine, single thread).
   Object-only piles: depth 0.152 deg against RGB/grey 0.46 deg.
   Colour helped in one place only: room in at the bad tracker (0.8 deg + 8 mm per frame): RGB 0.051 deg, leak 0.13, completeness 0.85 against depth 0.086 deg, leak 0.44, completeness 0.78 (n = 3).
2. **Grey is as good as RGB** wherever registration was stable (object-only piles 0.463 vs 0.467 deg; plain-albedo piles 0.356 vs 0.354; busy room 0.043 vs 0.044). Where it was chaotic (symmetric objects, worst frames 10-35 deg) RGB and grey differ by more than the noise in either direction; no ordering can be claimed. Confirmed.
3. **IR amplitude >= grey on Kinect v2: refuted for the piles, true-but-hollow for symmetric objects.** Room in IR raw was 0.094 deg against grey 0.052 (but best completeness, 0.967); object-only piles 1.54 deg against 0.47. On the symmetric objects IR beat grey and RGB in most draws (cylinder 1.25 vs 3.22/6.73 deg) but equalled depth only (1.17) - it won because grey/RGB suffer the exposure drift, not because IR carried information.
   My "range-corrected" IR (albedo x cos, no 1/z^2) was *worse* than raw IR room-in (0.363 deg, leak 0.19): I do not know why; the raw 1/z^2 image may simply act as a depth-like cue. Treat both IR variants as unresolved.
4. **Projector-pattern IR hurts unless emitter-off pictures are used: partly confirmed.** Piles: emitter-on 0.120 deg room in (depth 0.044) and 0.647 object-only with a worst frame of 19 deg (depth 0.152, worst 0.58); emitter-off 0.045 room in, 0.304 object-only. On symmetric objects the dots did not hurt (1.08 vs 1.17 deg on the cylinder) and emitter-off pictures were worse (3.1-3.5 deg): the dim, noisy ambient-IR picture carries little.
5. **"Appearance only helps on plain geometry with patterned albedo": not confirmed.** Patterned vs plain albedo changed little and not consistently (RGB: cylinder 6.7 vs 5.2 deg, sphere 3.0 vs 5.2, slab 0.58 vs 0.92). The only hint is the flat slab: RGB/grey 0.58/0.63 deg against depth 0.84 (better in 1-2 of 3 draws - within noise).
6. **Plain-albedo symmetric objects: nothing helps; state the failure.** Cylinder and sphere with plain colour: depth 1.17 / 4.12 deg (median of 3 draws, worst frames 14 deg), leak 0.27-0.34 and completeness 0.53-0.71 after the final cut; no input fixed it, and RGB/grey were worse (5-9 deg).
7. **Outlines (picture cube).** Depth steps alone give the cleanest hull for ordinary objects (leak 0.044, completeness 0.992) but see only 71% of the outline (the base is missing) and **find nothing at all for a 3-4 mm coin or card** (designation needs 15 mm). Grey and colour edges find the object (recall about 1.0) but include the cast shadow (precision 0.62-0.64, hull leak 0.32-0.34). **The chroma shadow test works** (precision 0.84, hull leak 0.21) **except when the object is a darker version of the table's own hue: then it declares the object a shadow (recall 0.01, completeness 0.28)**. Hue-only difference: grey edges miss it (recall 0.65), colour edges do not. A strong, long shadow breaks grey and colour edges (recall 0.2) and not the chroma test.
8. **Exposure drift roughly doubles the object-only pose error (0.165 -> 0.319 deg RGB) and a per-pair gain match removes most of the worst-frame damage (4.5 -> 1.1 deg worst, grey 0.281 -> 0.204)**; room in the effect is small (0.034 -> 0.025). IR needs no match (its rows differ only by noise draws - which also shows the noise floor of these tables is about x2 at n = 3).
9. **Where colour goes: P_grey (grey for registration and outlines, RGB only for texture at the end) is the sensible pipeline here.** Poses 0.052 deg (P_depth 0.044, P_rgb 0.092), completeness 0.957; texture error is the same for all of them (0.054-0.056; the shading, exposure and noise dominate, not the poses). A colour pose-refinement step did not improve texture error (0.0544 -> 0.0545) and made poses worse (0.05 -> 0.35 deg). Outlines cost 20-115 ms; registration is where the time goes (5.5 s depth, 18.5 s with colour).
10. **Label map (Q6):** costs 25-38 ms per 512x424 frame here (OpenCV + NumPy), is 5 kB as PNG (depth PNG 127 kB, grey PNG 102 kB, colour JPEG q90 28 kB at depth resolution), but this simple labeller is poor: S recall 0.77-0.98, **precision only 0.13-0.31**, H recall <= 0.10, O trivially perfect (truth defined by the same rule). Excluding S/H/O pixels did **not** help registration (better in 1 of 5), **destroyed** the outline step when done by relabelling pixels (recall 0.2), and helped texture slightly (4 of 5, mean error -4%). JPEG q90 4:2:0 lowers S recall by 5-13 points and O recall by 5-22 points: labelling before compression is better, but the gap is moderate.
11. **Verdict per sensor:** see section 8.

Doubtful in the existing material: see section 9 (one is important: the app's `_colored_icp` has no robust kernel and in my test that alone cost a factor 6-8 in pose error).

## 1. What was run

| item | value |
|---|---|
| scene geometry | Kinect v2 profile (512x424, 70x60 deg), hand-held 24-frame orbit (360 deg), 5 cube views, 6 hold frames; piles = yesterday's seeds 1000-1003; new objects: cylinder (mug/can R 4 cm, h 11 cm), sphere (R 7 cm), flat slab (20 x 14 x 2.4 cm standing), card (9 x 6 x 0.3 cm), coin (R 2 cm, 4 mm) |
| tracker | truth x accumulating drift 0.3 deg + 3 mm (default, "d03") and 0.8 deg + 8 mm ("d08") per frame; cube pose error 0.5 deg + 5 mm |
| registration inputs | (a) depth only, point-to-plane, Tukey 6 mm (yesterday's); (b) coloured ICP RGB; (c) grey = luma copied to 3 channels; (d) IR amplitude raw (albedo x cos / z^2, sqrt-compressed); (d2) IR range-corrected (albedo x cos); (e) projector IR, emitter on; (f) projector IR using only emitter-off pictures. Colour ICP = Open3D `registration_colored_icp`, lambda 0.968, **plus the same Tukey kernel as (a)** (see section 9), 30 mm then 12 mm correspondence distance, same gates and loop closures |
| frame sets | "room in" = everything within 1.5 m; "object-only" = scaffold-hull cut (fat6 outlines from the truth mask, 6 px too fat + wobble, yesterday's registration cut) |
| final cut for m2/m3 | hull AND cylinder with the registered poses (yesterday's best) |
| metrics | m1 pose error vs truth (deg and camera-centre mm, frame 0 anchored), m2 leak share (merged 3 mm points > 1 cm from the GT surface), m3 completeness (GT points with a merged point within 5 mm), time |
| objects per cell | piles: 4 (room in / object-only, default drift), 3 (busy room, bad drift), 2 (plain albedo); symmetric objects: 3 draws each (different drift draw + texture seed) for object-only default drift, 1 draw for room in and bad drift |
| compute | final runs 44 min wall on 2 workers (Q1 16 + Q1b 5 + Q1r 2, Q3 9, Q2/Q4/Q6 about 3, Q5 + repeats 11), plus about 15 min of tests, one aborted chain and the re-runs after the two bug fixes in section 9; about 60 min in all. Times in tables are single-thread on this container, **not measured on a 7th-gen i3** (expect 2-3x slower) |
| ICP point cap | 10,000 points per frame (yesterday 20,000) to fit the budget; depth-only (a) uses the same cap here, so its room-in numbers differ slightly from yesterday's |

Medians over objects, worst in brackets (max for errors; min for completeness). "worst frame of worst object" is the largest single-frame error of any object in the cell.

![example frames](fig1_example_frames.png)
`results/fig1_example_frames.png`: top two rows plain / busy room, frame 0 (RGB, grey, Kinect-v2-style IR amplitude, projector IR with dots, emitter-off IR x3 gain); bottom row frame 8 of the busy room. The texture stays on the object, the dots move with the camera, the IR has no cast shadow (the shadow is visible in the RGB, grey and emitter-off pictures).

## 2. Question 1: does appearance help alignment, and is grey enough?

### Piles (patterned objects), plain room, default drift

**Room in (n = 4)**

| registration input | n | m1 deg median (worst frame of worst object) | m1 mm median (worst) | m2 leak median (worst) | m3 completeness median (worst) | reg time s | ICP errors |
|---|---|---|---|---|---|---|---|
| (a) depth only | 4 | 0.044 (1.21) | 3.7 (14) | 0.000 (0.002) | 0.909 (0.779) | 5.5 | 0 |
| (b) RGB | 4 | 0.092 (0.65) | 4.2 (24) | 0.000 (0.300) | 0.948 (0.660) | 19.1 | 0 |
| (c) grey | 4 | 0.052 (0.47) | 3.5 (17) | 0.000 (0.205) | 0.957 (0.778) | 18.5 | 0 |
| (d) IR amp raw | 4 | 0.094 (1.28) | 1.8 (16) | 0.000 (0.000) | 0.967 (0.955) | 19.7 | 0 |
| (d2) IR amp range-corrected | 4 | 0.363 (2.17) | 13.7 (47) | 0.192 (0.501) | 0.794 (0.586) | 20.1 | 0 |
| (e) proj. IR on | 4 | 0.120 (1.19) | 1.9 (32) | 0.000 (0.297) | 0.968 (0.722) | 17.2 | 0 |
| (f) proj. IR emitter-off | 4 | 0.045 (3.97) | 4.0 (49) | 0.000 (0.018) | 0.915 (0.770) | 18.0 | 0 |

**Object-only, hull cut (n = 4)**

| registration input | n | m1 deg median (worst frame of worst object) | m1 mm median (worst) | m2 leak median (worst) | m3 completeness median (worst) | reg time s | ICP errors |
|---|---|---|---|---|---|---|---|
| (a) depth only | 4 | 0.152 (0.58) | 2.3 (9) | 0.000 (0.000) | 0.967 (0.957) | 0.8 | 0 |
| (b) RGB | 4 | 0.463 (2.34) | 8.0 (26) | 0.000 (0.152) | 0.967 (0.641) | 2.0 | 0 |
| (c) grey | 4 | 0.467 (2.19) | 7.6 (25) | 0.000 (0.209) | 0.967 (0.640) | 1.8 | 0 |
| (d) IR amp raw | 4 | 1.544 (17.48) | 19.9 (219) | 0.000 (0.160) | 0.924 (0.748) | 1.7 | 0 |
| (d2) IR amp range-corrected | 4 | 1.112 (10.83) | 14.7 (138) | 0.000 (0.000) | 0.968 (0.956) | 1.7 | 0 |
| (e) proj. IR on | 4 | 0.647 (19.00) | 11.8 (234) | 0.010 (0.121) | 0.857 (0.734) | 1.7 | 0 |
| (f) proj. IR emitter-off | 4 | 0.304 (0.76) | 3.7 (14) | 0.000 (0.000) | 0.968 (0.956) | 1.8 | 0 |

**Busy room (posters, wood-grain table), room in (n = 3; row (a) is the same three objects with the plain room, depth does not depend on appearance)**

| registration input | n | m1 deg median (worst frame of worst object) | m1 mm median (worst) | m2 leak median (worst) | m3 completeness median (worst) | reg time s | ICP errors |
|---|---|---|---|---|---|---|---|
| (a) depth only | 3 | 0.024 (0.09) | 3.1 (9) | 0.000 (0.002) | 0.853 (0.779) | 5.4 | 0 |
| (b) RGB | 3 | 0.043 (0.13) | 5.2 (13) | 0.007 (0.164) | 0.776 (0.776) | 19.4 | 0 |
| (c) grey | 3 | 0.044 (0.12) | 3.6 (13) | 0.000 (0.188) | 0.868 (0.777) | 19.5 | 0 |
| (d) IR amp raw | 3 | 0.065 (0.86) | 2.2 (25) | 0.000 (0.212) | 0.966 (0.736) | 18.8 | 0 |
| (d2) IR amp range-corrected | 3 | 0.042 (0.69) | 2.3 (23) | 0.000 (0.105) | 0.967 (0.622) | 18.6 | 0 |
| (e) proj. IR on | 3 | 0.062 (0.88) | 2.0 (25) | 0.000 (0.120) | 0.966 (0.724) | 18.6 | 0 |
| (f) proj. IR emitter-off | 3 | 0.024 (0.06) | 3.1 (7) | 0.000 (0.001) | 0.931 (0.791) | 18.2 | 0 |

**Bad tracker, 0.8 deg + 8 mm per frame, room in (n = 3) and object-only (n = 3)**

| registration input | n | m1 deg median (worst frame of worst object) | m1 mm median (worst) | m2 leak median (worst) | m3 completeness median (worst) | reg time s | ICP errors |
|---|---|---|---|---|---|---|---|
| (a) depth only | 3 | 0.086 (2.70) | 14.5 (35) | 0.440 (0.448) | 0.781 (0.656) | 7.0 | 0 |
| (b) RGB | 3 | 0.051 (1.43) | 9.0 (48) | 0.132 (0.446) | 0.854 (0.767) | 21.9 | 0 |
| (c) grey | 3 | 0.092 (1.48) | 10.5 (57) | 0.324 (0.353) | 0.765 (0.744) | 22.5 | 0 |
| (d2) IR amp range-corrected | 3 | 0.648 (4.09) | 30.1 (66) | 0.481 (0.504) | 0.731 (0.579) | 28.5 | 0 |

| registration input | n | m1 deg median (worst frame of worst object) | m1 mm median (worst) | m2 leak median (worst) | m3 completeness median (worst) | reg time s | ICP errors |
|---|---|---|---|---|---|---|---|
| (a) depth only | 3 | 0.141 (0.94) | 1.6 (22) | 0.000 (0.109) | 0.967 (0.720) | 0.9 | 0 |
| (b) RGB | 3 | 0.562 (2.01) | 8.5 (49) | 0.000 (0.351) | 0.967 (0.627) | 2.8 | 0 |
| (c) grey | 3 | 0.437 (5.03) | 5.1 (92) | 0.000 (0.389) | 0.968 (0.591) | 2.5 | 0 |
| (d2) IR amp range-corrected | 3 | 0.643 (3.86) | 13.4 (44) | 0.000 (0.104) | 0.965 (0.791) | 2.2 | 0 |

**Plain-albedo piles (n = 2), default drift: room in and object-only**

| registration input | n | m1 deg median (worst frame of worst object) | m1 mm median (worst) | m2 leak median (worst) | m3 completeness median (worst) | reg time s | ICP errors |
|---|---|---|---|---|---|---|---|
| (a) depth only | 2 | 0.023 (0.09) | 1.9 (9) | 0.001 (0.002) | 0.884 (0.779) | 5.9 | 0 |
| (b) RGB | 2 | 0.043 (0.10) | 3.8 (14) | 0.100 (0.201) | 0.881 (0.772) | 20.9 | 0 |
| (c) grey | 2 | 0.037 (0.07) | 3.4 (15) | 0.099 (0.198) | 0.882 (0.774) | 21.4 | 0 |
| (d2) IR amp range-corrected | 2 | 0.197 (0.56) | 17.8 (46) | 0.209 (0.418) | 0.788 (0.588) | 23.0 | 0 |

| registration input | n | m1 deg median (worst frame of worst object) | m1 mm median (worst) | m2 leak median (worst) | m3 completeness median (worst) | reg time s | ICP errors |
|---|---|---|---|---|---|---|---|
| (a) depth only | 2 | 0.114 (0.39) | 2.0 (9) | 0.000 (0.000) | 0.974 (0.957) | 0.8 | 0 |
| (b) RGB | 2 | 0.356 (1.29) | 5.8 (21) | 0.026 (0.053) | 0.913 (0.837) | 2.3 | 0 |
| (c) grey | 2 | 0.354 (1.09) | 5.3 (18) | 0.001 (0.001) | 0.927 (0.865) | 2.4 | 0 |
| (d2) IR amp range-corrected | 2 | 0.486 (1.77) | 7.5 (23) | 0.000 (0.000) | 0.962 (0.933) | 2.0 | 0 |

### Geometry-poor objects, object-only (hull cut), default drift, 3 draws each: median deg (worst frame in any draw)

| object | albedo | draws | (a) depth only | (b) RGB | (c) grey | (d) IR amp raw | (d2) IR amp range-corrected | (e) proj. IR on | (f) proj. IR emitter-off |
|---|---|---|---|---|---|---|---|---|---|
| cylinder | patterned | 3 | 1.17 (14.24) | 6.73 (17.54) | 3.22 (12.37) | 1.25 (10.22) | 1.10 (16.83) | 1.08 (16.96) | 3.45 (9.74) |
| cylinder | plain | 3 | 1.17 (14.24) | 5.18 (25.53) | 9.28 (34.84) | 1.30 (10.23) | 1.01 (15.16) | 1.09 (16.35) | 3.11 (12.78) |
| sphere | patterned | 3 | 4.12 (14.47) | 2.98 (9.16) | 9.05 (22.27) | 1.39 (4.69) | 1.26 (10.88) | 1.54 (10.44) | 2.95 (8.52) |
| sphere | plain | 3 | 4.12 (14.47) | 5.22 (31.74) | 5.47 (31.87) | 1.55 (9.65) | 1.85 (10.09) | 1.62 (10.44) | 3.32 (8.80) |
| slab | patterned | 3 | 0.84 (3.70) | 0.58 (2.52) | 0.63 (2.42) | 0.26 (3.23) | 0.63 (2.22) | 1.06 (4.02) | 0.82 (2.83) |
| slab | plain | 3 | 0.84 (3.70) | 0.92 (3.75) | 0.79 (4.91) | 1.13 (6.84) | 0.73 (2.06) | 1.06 (5.72) | 0.41 (1.70) |

Share of draws in which the input beat depth-only on median pose error:

| object | albedo | (b) RGB | (c) grey | (d) IR amp raw | (d2) IR amp range-corrected | (e) proj. IR on | (f) proj. IR emitter-off |
|---|---|---|---|---|---|---|---|
| cylinder | patterned | 0/3 | 0/3 | 1/3 | 2/3 | 2/3 | 0/3 |
| cylinder | plain | 0/3 | 0/3 | 1/3 | 2/3 | 2/3 | 0/3 |
| sphere | patterned | 2/3 | 0/3 | 2/3 | 2/3 | 2/3 | 2/3 |
| sphere | plain | 0/3 | 0/3 | 2/3 | 2/3 | 2/3 | 2/3 |
| slab | patterned | 1/3 | 2/3 | 3/3 | 2/3 | 2/3 | 3/3 |
| slab | plain | 1/3 | 1/3 | 2/3 | 2/3 | 1/3 | 3/3 |

Room in, symmetric objects patterned (1 draw each):

| object (patterned) | (a) depth only | (b) RGB | (c) grey | (d) IR amp raw | (d2) IR amp range-corrected | (e) proj. IR on | (f) proj. IR emitter-off |
|---|---|---|---|---|---|---|---|
| cylinder | 0.03 (0.12) | 0.05 (0.12) | 0.05 (0.13) | 0.09 (0.72) | 1.22 (2.99) | 0.11 (0.20) | 0.02 (0.10) |
| sphere | 0.04 (0.08) | 0.06 (0.12) | 0.06 (0.13) | 0.04 (0.07) | 0.15 (0.41) | 0.04 (0.09) | 0.03 (0.07) |
| slab | 0.02 (0.07) | 0.01 (0.06) | 0.01 (0.04) | 0.05 (0.13) | 0.50 (1.27) | 0.04 (0.10) | 0.02 (0.07) |

Bad tracker, object-only, patterned (1 draw each):

| object (patterned) | (a) depth only | (b) RGB | (c) grey | (d2) IR amp range-corrected |
|---|---|---|---|---|
| cylinder | 4.33 (7.67) | 2.09 (3.51) | 2.36 (4.40) | 1.93 (3.87) |
| sphere | 1.68 (3.76) | 2.72 (7.69) | 4.25 (6.45) | 1.88 (3.62) |
| slab | 0.14 (2.76) | 1.66 (3.58) | 1.05 (3.01) | 0.64 (1.62) |

![registration by input](fig3_registration_by_input.png)
`results/fig3_registration_by_input.png` (all values are median degrees; symmetric objects are medians of 3 draws).

### Reading it

- **Room in, depth is already pinned by the room** (0.02-0.05 deg); colour inputs matched it (RGB/grey 0.05-0.09, busy room 0.043/0.044) but never beat it clearly, and cost 3.5x the time (19 s vs 5.5 s). A busy room (posters, wood grain) made no visible difference to registration; completeness in that table is lower for RGB (0.776) because of one object (a hull-cut/leak interaction I did not investigate).
- **Object-only piles: colour was worse than depth** (0.46 vs 0.15 deg, worst frame 2.3 vs 0.6 deg). Both colour inputs carry the exposure drift of Q3; matched they are 0.28 / 0.20 (Q3, 3 piles) - still not better than depth.
- **IR (d, d2) was the least stable object-only on piles** (1.1-1.5 deg, worst frame 11-17 deg). Raw IR changes with distance (1/z^2) and angle, so the same surface point has a different value in two frames, which is exactly what the colour term of coloured ICP assumes does not happen.
- **Projector IR: the dots are fixed to the camera**, so in two frames the same surface point carries different dot brightness. Emitter-on gave the largest worst-frame errors on piles (19 deg object-only). Emitter-off pictures behaved like a weak grey picture. Hypothesis confirmed on piles, not on symmetric objects.
- **Symmetric objects are a lottery in this simulator.** Medians of 3 draws with worst frames of 10-35 deg; the same input flips between better and worse than depth from draw to draw. The one hint of a real effect: IR / projector IR beat depth in 2 of 3 draws on the cylinder and sphere, but with unchanged magnitude (1.1-1.6 deg against 1.2-4.1 deg).
- **Failure on plain-albedo symmetric objects:** cylinder and sphere end 1-5 deg off with worst frames 14-35 deg whatever the input; after the final cut the cylinder keeps leak 0.27 and completeness 0.71, the sphere 0.30 / 0.70. Appearance carries no information on a uniform surface; geometry has none either (rotation about the cylinder axis, any rotation of the sphere). The slab is saved by its edges and the table plane (0.4-1.1 deg).
- **High drift:** only here did colour help on room-in piles (leak 0.44 -> 0.13). On object-only it did not.

### What this model cannot say (Q1)

- Real inks and their real IR reflectance, real exposure algorithms, rolling shutter, motion blur, specular surfaces, real colour-to-depth registration error (the colour stream is assumed already registered to depth), real Kinect v2 IR amplitude (saturation, multipath, the vendor's own tone mapping), real dot patterns (D415, Kinect v1, SR305 patterns are different; mine is random dots with a 55 mm offset), real dot-pattern interference between sensors.
- The tracker is a random walk; real trackers fail differently.
- ICP outcomes on symmetric objects are chaotic: 3 draws are not statistics. Differences below about a factor 2 between cells should be treated as noise (the IR row in Q3, which cannot depend on exposure, differs by x2 between two nominally identical conditions).
- Only Kinect v2 geometry and noise; the projector-IR modes were simulated on Kinect v2 geometry (no real projector sensor model: no stereo holes, no coded-light multipath).
- Piles are ellipsoids and boxes with synthetic textures; no hands, no shiny or black objects.

## 3. Question 2: edges and outlines (picture cube)

Five cube views (front, left, back, right at orbit height, top), window of +-26 cm round the object (the user's "look here"). Outline = edges (gradient above max(0.012, median + 4 robust sd of the window border) after 1 px blur), dilated 1 px, flood fill from the window border; regions touching the window border are dropped. 'depth' is target_lock's designation cluster. Chroma test: an edge pixel whose two sides (2.5 px along the gradient) both have the table's chromaticity (r/(r+g+b), g/(r+g+b), tolerance 0.018 + 0.01/brightness) is a shadow edge and dropped. Hull = 5 outlines, 0.45 m cube, 96^3, margin 1.5 cm, `_clean`, applied to 12 frames at **true** poses (isolates the outline effect), hull centre from the oracle object centre, not from the designation. Objects: 4 piles + the cylinder (n = 5; 'depth' is the same for every case because depth does not see colour); card and coin separately.

| case | outline from | n | recall (median) | precision (median) | hull leak med (worst) | hull completeness med (worst) | empty views (of 5 per object) |
|---|---|---|---|---|---|---|---|
| dark (blue-black on tan table) | depth | 5 | 0.71 | 1.00 | 0.044 (0.056) | 0.992 (0.841) | 0 |
|  | grey | 5 | 1.00 | 0.64 | 0.321 (0.366) | 0.995 (0.991) | 3 |
|  | colour | 5 | 1.00 | 0.62 | 0.343 (0.412) | 0.995 (0.991) | 4 |
|  | colour+chroma | 5 | 1.00 | 0.84 | 0.206 (0.239) | 0.995 (0.991) | 2 |
|  | ir | 5 | 0.48 | 0.78 | 0.097 (0.184) | 0.961 (0.445) | 2 |
| light | depth | 5 | 0.71 | 1.00 | 0.044 (0.056) | 0.992 (0.841) | 0 |
|  | grey | 5 | 0.87 | 0.65 | 0.326 (0.403) | 0.995 (0.991) | 4 |
|  | colour | 5 | 1.00 | 0.63 | 0.338 (0.407) | 0.995 (0.991) | 4 |
|  | colour+chroma | 5 | 1.00 | 0.84 | 0.204 (0.239) | 0.995 (0.991) | 2 |
|  | ir | 5 | 1.00 | 0.87 | 0.158 (0.252) | 0.995 (0.991) | 3 |
| same brightness, different hue | depth | 5 | 0.71 | 1.00 | 0.044 (0.056) | 0.992 (0.841) | 0 |
|  | grey | 5 | 0.65 | 0.58 | 0.327 (0.374) | 0.984 (0.769) | 3 |
|  | colour | 5 | 1.00 | 0.62 | 0.341 (0.411) | 0.995 (0.991) | 4 |
|  | colour+chroma | 5 | 1.00 | 0.84 | 0.205 (0.239) | 0.995 (0.991) | 2 |
|  | ir | 5 | 1.00 | 0.88 | 0.162 (0.248) | 0.995 (0.991) | 3 |
| darker, same hue (chroma-test trap) | depth | 5 | 0.71 | 1.00 | 0.044 (0.056) | 0.992 (0.841) | 0 |
|  | grey | 5 | 1.00 | 0.64 | 0.321 (0.366) | 0.995 (0.991) | 3 |
|  | colour | 5 | 1.00 | 0.62 | 0.341 (0.411) | 0.995 (0.991) | 4 |
|  | colour+chroma | 5 | 0.01 | 0.55 | 0.203 (0.400) | 0.282 (0.254) | 0 |
|  | ir | 5 | 0.57 | 0.79 | 0.159 (0.236) | 0.992 (0.446) | 3 |
| strong cast shadow (low light) | depth | 5 | 0.71 | 1.00 | 0.044 (0.056) | 0.992 (0.841) | 0 |
|  | grey | 5 | 0.18 | 0.22 | 0.526 (0.749) | 0.991 (0.076) | 14 |
|  | colour | 5 | 0.20 | 0.13 | 0.642 (0.734) | 0.996 (0.991) | 17 |
|  | colour+chroma | 5 | 1.00 | 0.83 | 0.270 (0.950) | 0.992 (0.007) | 0 |
|  | ir | 5 | 0.81 | 0.84 | 0.162 (0.241) | 0.995 (0.991) | 3 |

"Empty views" = views where the method produced no usable outline (the hull then has one view less).

Low objects (card 9 x 6 x 0.3 cm, coin R 2 cm x 0.4 cm; single object each; target_lock needs 15 mm height so 'depth' designates nothing and the hull is empty):

| object | outline from | recall | precision | hull leak | hull completeness | empty views |
|---|---|---|---|---|---|---|
| card (3 mm / 4 mm tall) | depth | 0.00 | 0.00 | 1.000 | 0.000 | 3 |
|  | grey | 1.00 | 0.74 | 0.384 | 1.000 | 0 |
|  | colour | 1.00 | 0.69 | 0.426 | 1.000 | 0 |
|  | colour+chroma | 1.00 | 0.74 | 0.380 | 1.000 | 0 |
|  | ir | 0.98 | 0.86 | 0.324 | 1.000 | 0 |
| coin (3 mm / 4 mm tall) | depth | 0.00 | 0.00 | 1.000 | 0.000 | 1 |
|  | grey | 1.00 | 0.61 | 0.537 | 1.000 | 0 |
|  | colour | 1.00 | 0.55 | 0.557 | 1.000 | 0 |
|  | colour+chroma | 1.00 | 0.58 | 0.552 | 1.000 | 0 |
|  | ir | 0.99 | 0.72 | 0.473 | 1.000 | 0 |

![outlines](fig2_outlines.png)
`results/fig2_outlines.png` (front view, rows: dark object, same-brightness hue-only object, strong shadow; green = outline hits the object, red = outline too big, blue = missed).

Reading it:
- **Depth misses the base and flat objects: confirmed.** Recall 0.71 (the lowest 1 cm is cut at the plane), nothing for coin/card. For ordinary objects it still gives the best hull (leak 0.044, completeness 0.992), because it is precise (precision 1.00) and the 1.5 cm margin gives the base back.
- **Grey edges include the shadow: confirmed** (precision 0.64, hull leak 0.32); **the chroma test removes it** (precision 0.84, leak 0.21) but the leak does not go below 0.2 (yesterday's truth-mask hull alone had 0.21 as well: the table around the base inside the hull is "leak" for m2).
- **Hue matters only for the same-brightness case: confirmed.** Grey recall 0.65 there against 1.00 for colour (and 0.87-1.00 for dark/light). Note the 0.65 comes from some views, not all.
- **The chroma test's failure mode** (not in the hypothesis): a darker object of the table's own hue looks exactly like a shadow (recall 0.01, completeness 0.28). Real objects are rarely that exact, but a dark brown object on a brown table is the real-life version.
- **IR edges (Kinect v2 IR has no cast shadow from the camera's own light)** give good precision (0.78-0.88) and no shadow problem, but they miss objects whose IR reflectance happens to equal the table's (dark paint here: recall 0.48-0.57). That depends entirely on my invented IR albedos.
- **A strong long shadow breaks grey/colour edges here** because object + shadow become one region that reaches the window border and my border rule drops it (recall 0.18-0.20, 14-17 of 25 views empty). A less strict rule would keep the shadow and give a big, leaky hull; either way these edges are unusable, and the chroma test (recall 1.0, precision 0.83) rescues it - but one object still produced a hull with completeness 0.007.
- **The ordering of the methods by hull leak is the ordering by precision**, as expected; completeness is about 0.99 for all but the failures.

### What this model cannot say (Q2)

Real shadows are soft (penumbra), real tables are textured and reflective, the chroma test on real JPEG pictures works with noise and a white-balance that varies (my chromaticity tolerance is an assumption), real objects touch and occlude, real hands appear. Outlines here use no user correction. The table colour is uniform (the busy-room wood grain was not used for Q2). Window position is exact (centre of the true object), which flatters all methods equally.

## 4. Question 3: exposure matching

Object piles 0-2, patterned, default drift, plain room, 3 objects per cell. Exposure/WB drift = per-frame gain U(0.7, 1.3) and a white-balance random walk (step 0.012, limit +-6%) on R and B. Gain match = before each ICP step, scale the source colours per channel so the median of overlapping point pairs equals the target's (grey and IR: one scalar).

**Object-only (hull cut)**

| exposure/WB drift | gain match | RGB deg (worst) / mm | grey deg (worst) / mm | IR range-corrected deg (worst) / mm |
|---|---|---|---|---|
| off | no | 0.165 (1.01) / 3.1 mm | 0.153 (1.11) / 3.3 mm | 0.380 (3.66) / 4.7 mm |
| off | yes | 0.253 (0.56) / 3.9 mm | 0.256 (0.76) / 3.1 mm | 0.370 (3.24) / 4.8 mm |
| on (0.7-1.3 gain, WB drift) | no | 0.319 (4.51) / 3.8 mm | 0.281 (2.11) / 3.7 mm | 0.744 (2.15) / 10.7 mm |
| on (0.7-1.3 gain, WB drift) | yes | 0.282 (1.08) / 3.3 mm | 0.204 (1.19) / 3.7 mm | 0.354 (3.78) / 4.6 mm |

**Room in**

| exposure/WB drift | gain match | RGB deg (worst) / mm | grey deg (worst) / mm | IR range-corrected deg (worst) / mm |
|---|---|---|---|---|
| off | no | 0.024 (0.07) / 2.4 mm | 0.023 (0.06) / 1.8 mm | 0.076 (1.82) / 28.8 mm |
| off | yes | 0.020 (0.06) / 2.4 mm | 0.023 (0.05) / 2.1 mm | 0.119 (1.75) / 24.8 mm |
| on (0.7-1.3 gain, WB drift) | no | 0.034 (0.06) / 2.3 mm | 0.033 (0.06) / 2.5 mm | 0.234 (0.54) / 30.3 mm |
| on (0.7-1.3 gain, WB drift) | yes | 0.025 (0.06) / 3.0 mm | 0.027 (0.08) / 2.8 mm | 0.069 (1.05) / 25.0 mm |

- **Drift hurts, a pair match helps part of it.** Object-only RGB 0.165 -> 0.319 deg median (worst frame 1.0 -> 4.5), matched 0.282 (worst 1.1); grey 0.153 -> 0.281, matched 0.204. Room in 0.024 -> 0.034, matched 0.025.
- **But matching is not an improvement everywhere:** with no drift at all it made object-only slightly worse (0.165 -> 0.253). With n = 3 and ICP noise, only the worst-frame reduction (4.5 -> 1.1 deg, and 2.1 -> 1.2 for grey) is convincing.
- **IR needs no match: consistent.** IR rows should be identical for 'drift off' and 'on' (nothing in the IR picture depends on exposure); they differ (0.38 vs 0.74 deg object-only) only because the noise draw changed. That difference is the run-to-run noise floor.
- Per-channel matching is a crude stand-in for Pasta Inspector's pair_diff, which I have not seen; the real algorithm may do better or worse.

### What this model cannot say (Q3)

Real auto-exposure responds to scene content (a dark object enters the frame and the gain goes up), is not independent per frame, and has its own non-linear tone curve and gamma; mine is random gain and gain-linear. Real white balance drift is slower and tied to the light. No flicker, no rolling shutter.

## 5. Question 4: where colour goes in the pipeline

Piles 0-3, patterned objects, plain room, default drift. Registration = the room-in poses of Q1. Pipelines differ in which picture drives registration and outlines; the final cut is hull AND cylinder with the pipeline's own outlines. Texture = fused model coloured by averaging each frame's RGB per 3 mm voxel, compared (mean abs RGB error, after one global gain) with the noise-free, gain-1 truth colour of the nearest GT point (points within 5 mm of a GT point only). One refinement step = one coloured-ICP polish (gain-matched) of every frame against the coloured model.

| pipeline | n | m1 deg median (worst) | m2 leak median (worst) | m3 completeness median (worst) | texture MAE | texture MAE after 1 colour refine step | m1 deg after refine |
|---|---|---|---|---|---|---|---|
| P_depth: depth only | 4 | 0.044 (1.21) | 0.000 (0.002) | 0.846 (0.781) | 0.0561 | - | - |
| P_grey: grey for registration + grey edges | 4 | 0.052 (0.47) | 0.000 (0.204) | 0.957 (0.779) | 0.0544 | 0.0545 | 0.351 |
| P_ir: IR (range-corrected) registration + IR edges | 4 | 0.363 (2.17) | 0.193 (0.448) | 0.792 (0.586) | 0.0707 | 0.0697 | 0.455 |
| P_rgb: RGB registration + colour edges + chroma test | 4 | 0.092 (0.65) | 0.000 (0.299) | 0.795 (0.034) | 0.0563 | 0.0562 | 0.299 |

Time per stage (ms, single thread, this machine):

| pipeline | registration (24 frames, room in) ms | 5 outlines ms | hull build ms | final cut + fuse + metrics (24 frames) ms | colour model (24 frames) ms | 1 refine step ms |
|---|---|---|---|---|---|---|
| P_depth | 5478 | 115 | 307 | 1050 | 992 | - |
| P_grey | 18533 | 20 | 253 | 934 | 969 | 1426 |
| P_ir | 20127 | 17 | 224 | 985 | 1132 | 1499 |
| P_rgb | 19074 | 84 | 266 | 1059 | 1077 | 1383 |

- **P_grey keeps all of P_depth's pose accuracy** (0.052 vs 0.044 deg) and better completeness (0.957 vs 0.846), because its colour outlines catch the base that the designation cut misses; P_rgb has the same registration class (0.092 deg) but one of its four hulls failed (worst completeness 0.034), P_ir was worst (its range-corrected IR registration, Q1).
- **Texture error is a property of the images, not of the poses**: 0.054-0.056 for P_depth/P_grey/P_rgb. Pose errors of 0.05-0.1 deg are far below what a 3 mm colour voxel can resolve. A bad-pose pipeline (P_ir 0.363 deg) shows it: 0.071.
- **Colour pose refinement did not pay:** texture 0.0544 -> 0.0545 (grey), 0.0563 -> 0.0562 (RGB), while pose error rose from 0.05-0.09 to 0.30-0.35 deg. In this model the room-in registration has already won and the refinement only adds noise from exposure and shading. (Open3D coloured-ICP polish, not a true colour-map optimisation; a real one optimises a photometric residual with per-frame exposure terms.)
- **Time:** registration is 5.5 s (depth) against 18.5-20 s (colour); outlines 20-115 ms; hull 0.25 s; final cut + fuse + metrics about 1 s for 24 frames; colour model 1 s; one refinement step 1.4 s. The colour part at the end (P_grey) adds about 1 s on top of the depth/grey pipeline.

### What this model cannot say (Q4)

Real texture error includes camera-to-depth registration error (assumed zero here), lens distortion, motion blur, specular highlights, and the texture seams that real colour-map optimisation fixes. The truth colour here includes shading and the cast shadow of the single light, so the proxy measures averaging error and misalignment only. TSDF fusion and mesh texturing were not simulated.

## 6. Question 5: sensitivity (cylinder, sphere, pile 0; 3 draws each = 9 runs per row; object-only; median deg (worst frame))

Depth-only baselines on the same runs (median deg): cylinder 1.17, sphere 4.12, pile0 0.14.

| pattern contrast | (b) RGB | (c) grey | (d2) IR amp range-corrected |
|---|---|---|---|
| 0.05 | 4.12 (24.0) | 3.65 (22.6) | 1.14 (16.1) |
| 0.15 | 2.93 (18.5) | 3.86 (31.7) | 1.14 (16.1) |
| 0.4 | 2.64 (27.2) | 2.80 (19.3) | 1.14 (16.1) |
| 1.0 | 2.02 (17.3) | 5.31 (20.7) | 1.14 (16.1) |

| exposure range +-x (no match) | (b) RGB | (c) grey |
|---|---|---|
| 0.0 | 3.94 (15.4) | 1.57 (13.2) |
| 0.15 | 4.27 (23.8) | 4.30 (21.4) |
| 0.3 | 3.75 (17.6) | 2.10 (16.6) |
| 0.5 | 2.26 (12.2) | 3.06 (18.4) |

| exposure range +-x (gain match on) | (b) RGB | (c) grey |
|---|---|---|
| 0.0 | 2.70 (17.8) | 3.24 (18.8) |
| 0.15 | 3.84 (16.1) | 1.43 (11.9) |
| 0.3 | 4.96 (22.5) | 2.19 (10.3) |
| 0.5 | 3.25 (21.2) | 2.76 (13.7) |

| share of patterns invisible in IR | (d) IR amp raw | (d2) IR amp range-corrected |
|---|---|---|
| 0.0 | 1.12 (12.6) | 1.00 (8.6) |
| 0.3 | 1.30 (14.2) | 1.40 (13.9) |
| 0.7 | 1.30 (14.2) | 1.40 (13.9) |
| 1.0 | 1.36 (14.2) | 1.40 (13.9) |

| shadow strength | (b) RGB | (c) grey |
|---|---|---|
| 0.0 | 2.86 (26.4) | 1.42 (12.9) |
| 0.5 | 3.39 (14.5) | 3.19 (14.3) |
| 1.0 | 3.75 (17.6) | 2.10 (16.6) |

- **These sweeps are mostly noise.** The registration of these three objects flips between 1 and 5 deg from draw to draw, and the sweep rows do not move monotonically (RGB 3.9 / 4.3 / 3.8 / 2.3 deg for exposure 0 / 0.15 / 0.3 / 0.5). I cannot state how faint a pattern still helps: for the contrast sweep RGB got *better* with more contrast (4.1 -> 2.0 deg from 0.05 to 1.0), grey did not.
- **The IR rows do not respond to contrast at all** (identical medians): at the default 30% invisible share, at least 5 of the 9 runs have no visible pattern in IR (the pattern share is drawn per object), so the median sits on a run where contrast cannot matter. The 'invisible share' rows 0.3 / 0.7 / 1.0 are equal for the same reason. The only visible step is 0 -> 0.3 (IR range-corrected 1.00 -> 1.40 deg, raw 1.12 -> 1.30).
- **Shadow strength:** no clear trend for RGB (2.9 / 3.4 / 3.8), grey improved with no shadows (1.4 against 2.1-3.2). A single sweep value with n = 9 is not enough to claim this.
- A proper sensitivity study needs 10+ draws per cell and a registration that is not chaotic on these objects; that was outside the budget.

### What this model cannot say (Q5)

Everything in Q1, plus: contrast values are fractions of my invented colour pairs; the exposure sweep is random gain only; the IR visibility share is a coin flip per object.

## 7. Question 6 (extra): appearance label map at capture time

Per frame, from the RGB picture at depth resolution, `appearance_lib.label_map`: uint8 code = class x 4 + brightness bucket (4 levels: <0.25, <0.5, <0.75, else of mean RGB). Classes N = 0 normal, S = 1 shadow (darker than 0.85 of the local reference, the brightest of a 51 x 51 neighbourhood of the 5 x 5 blurred brightness, **and** table chromaticity within tolerance), H = 2 highlight (max channel > 0.90, near-white, brighter than 1.15 x the window's lit reference), O = 3 exposure (a channel above 0.985 or mean below 0.035). Code table: N0-N3 = 0-3, S0-S3 = 4-7, H0-H3 = 8-11, O0-O3 = 12-15. Truth: S = the simulator's cast-shadow flag (table and object), H = a Blinn-Phong highlight term above 0.12 (ks 0.8, exponent 40, object only; this extra term exists only in the Q6 runs), O = the same threshold rule as the label (so the O columns are a self-test, not a measurement). The first version used one global reference and flagged 32,000 of 33,000 table pixels as shadow (precision 0.04); the local reference above is the fix, still poor.

(a) cost per frame and (b) accuracy vs simulator truth, raw frame and after JPEG q90 with 4:2:0 chroma subsampling (recall / precision, medians over 24 frames, evaluated inside the window round the object, hit pixels only):

| scene | label ms/frame | S raw rec/prec | H raw | O raw | S after JPEG q90 4:2:0 | H after JPEG | O after JPEG |
|---|---|---|---|---|---|---|---|
| pile0 (normal) | 26.6 | 0.98 / 0.13 | 0.10 / 0.00 | 1.00 / 1.00 | 0.85 / 0.12 | 0.05 / 0.00 | 0.95 / 0.84 |
| pile1 (normal) | 37.3 | 0.77 / 0.15 | 0.05 / 1.00 | 1.00 / 1.00 | 0.65 / 0.13 | 0.10 / 1.00 | 0.78 / 0.98 |
| pile3 (strong) | 28.2 | 0.96 / 0.31 | 0.03 / 0.06 | 1.00 / 1.00 | 0.91 / 0.29 | 0.08 / 0.41 | 0.81 / 0.89 |
| pile2 (normal) | 27.9 | 0.82 / 0.14 | 0.00 / 0.00 | 1.00 / 1.00 | 0.73 / 0.13 | 0.08 / 0.10 | 0.81 / 0.90 |
| cylinder (strong) | 37.7 | 0.97 / 0.14 | 0.05 / 0.00 | 1.00 / 1.00 | 0.88 / 0.13 | 0.12 / 0.00 | 0.87 / 0.85 |

(c) excluding S/H/O pixels (registration: those points removed from the coloured clouds; outline: the S pixels set to the lit-reference colour before edge finding; texture: those observations skipped in the average). Exposure drift on, gain match on:

| scene | RGB coloured ICP object-only deg med (worst), no exclusion | same, S/H/O excluded | outline precision: colour / colour+labels / colour+chroma | outline recall (same order) | texture MAE all pixels | texture MAE S/H/O excluded |
|---|---|---|---|---|---|---|
| pile0 (normal) | 0.18 (0.49) | 0.22 (0.47) | 0.70 / 0.16 / 0.90 | 1.00 / 0.20 / 1.00 | 0.0419 | 0.0446 |
| pile1 (normal) | 0.35 (0.52) | 0.45 (0.71) | 0.29 / 0.15 / 0.36 | 0.40 / 0.20 / 0.40 | 0.0409 | 0.0374 |
| pile3 (strong) | 0.37 (1.24) | 1.50 (3.55) | 0.13 / 0.14 / 0.72 | 0.20 / 0.20 / 0.80 | 0.0385 | 0.0344 |
| pile2 (normal) | 0.90 (1.50) | 0.51 (0.79) | 0.64 / 0.15 / 0.89 | 1.00 / 0.20 / 1.00 | 0.0428 | 0.0425 |
| cylinder (strong) | 2.17 (6.03) | 3.06 (7.07) | 0.31 / 0.05 / 0.84 | 0.80 / 0.20 / 1.00 | 0.0420 | 0.0390 |

(e) measured bytes of one frame (pile 0):

| file | bytes |
|---|---|
| jpeg_q90_420_depth_res | 28388 |
| jpeg_q90_420_1080p_SYNTHETIC_upscaled_plus_noise | 290290 |
| depth_png_uint16 | 126791 |
| label_png | 5257 |
| grey_png_8bit | 101561 |

The 1080p JPEG is **synthetic**: the 512 x 424 simulated frame resized to 1920 x 1080 with sensor noise added (0.9 x the depth-res noise), because I cannot render real 1080p colour. Real 1080p content with real detail will be bigger. Depth-res JPEG and the PNG sizes are measured on simulated content; a real noisy photo compresses less well than my smooth synthetic.

Cost of the registration step the colour needs: a 1920x1080 -> 512x424 `cv2.remap` (bilinear, 3 channels) takes **0.69 ms** on this machine; building the per-pixel colour map from the depth image (back-project, apply an extrinsic, project, NumPy) plus the remap takes **8.4 ms** per frame; luma conversion at 512x424 0.05 ms; JPEG q90 encode at 512x424 1.1 ms. libfreenect2's own `Registration::apply` does the same in C++ (also handling occlusion, which my numbers do not); on a 7th-gen i3 expect 2-3x of these. All are small against registration.

Verdict:
- **(a)** 25-38 ms per frame is affordable but not free on an i3 (about 60-100 ms estimated); most of it is the 51x51 dilation and the percentile; a cheaper reference would make it a few ms.
- **(b)** S: recall 0.77-0.98, precision 0.13-0.31 (it also marks dark faces of the object and the dark furniture as shadow: same chromaticity, lower brightness; chroma cannot tell cast shadow from Lambert shading). H: essentially not detected (recall <= 0.10; moderate highlights are not near-saturated). O: self-test only.
- **(c) Excluding S/H/O did not improve registration** (better in 1 of 5 objects; worse in 4: 0.18 -> 0.22, 0.35 -> 0.45, 0.37 -> 1.50, 2.17 -> 3.06; better 0.90 -> 0.51), because removing S pixels also removes the table points that carry the geometry. It **ruined the outline step when done by relabelling pixels** (recall 0.2; the false-S object faces were erased), while the chroma test inside the edge step (colour+chroma: precision 0.36-0.90) is the better form. It **helped texture a little** (4 of 5 objects, mean MAE 0.0412 -> 0.0396). To be useful the labels need to be more precise than this.
- **(d) Label before compression? Yes, but the effect is moderate:** after JPEG q90 4:2:0 the S recall fell by 5-13 points (0.98 -> 0.85, 0.77 -> 0.65, 0.96 -> 0.91, 0.82 -> 0.73, 0.97 -> 0.88), O recall by 5-22 points (1.0 -> 0.78-0.95), precision about unchanged. Chroma subsampling blurs the colour step at the shadow edge, which is where the chroma test lives. For the bytes: label PNG is about 5 kB against 28 kB JPEG at depth resolution.
- **(e)** Bytes per frame at depth resolution: colour JPEG q90 28 kB, depth PNG (uint16) 127 kB, grey PNG 102 kB, label PNG 5 kB; at 1080p the colour JPEG is about 290 kB (synthetic, see above).

### What this model cannot say (Q6)

Real specular highlights are broader and rarer than the simulated ones and the highlight class needs real saturation behaviour; real cameras clip per channel after a tone curve. The truth for O is self-referential. JPEG is the real OpenCV/libjpeg q90 4:2:0 codec on simulated pictures, but the pictures are smoother than a real camera's. No Pasta Inspector source was available; the labeller is my reading of the one-line description in the request.

## 8. Verdict per sensor (all on made-up data)

| sensor | pictures available (assumed) | what to use for registration | for the outlines | for texture | notes |
|---|---|---|---|---|---|
| **Kinect v2** | RGB 1920x1080 (separate lens, needs mapping, 8 ms/frame here) and IR amplitude at depth resolution | Keep depth. If a picture is used, grey with gain matching; IR raw/corrected was unstable object-only (1.1-1.5 deg on piles) and gave no gain on symmetric objects | IR edges for shadow-free outlines of IR-bright objects (precision 0.78-0.88); colour + chroma test for the rest; depth designation for ordinary objects | RGB at the end only | The IR picture is free of shadow and exposure (a real strength) but 1/z^2 and cos make the same surface differ between frames |
| **Kinect v1** | RGB 640x480 and IR with a dot pattern (IR and RGB cannot always be streamed together) | Like projector-IR here: do not feed the dotted IR to coloured ICP; grey from RGB | colour + chroma | RGB at the end | no Kinect-v1-specific simulation was done; treat as the projector-IR rows (e, f) |
| **RealSense SR305** | RGB 1920x1080 + IR with coded light | grey from RGB when exposure is matched; (e) emitter-on IR hurt on piles | colour + chroma; the coin/card case needs picture edges | RGB at the end | no SR305-specific noise was used in this study |
| **RealSense D415** | RGB + left IR (stereo, dots optional; the emitter can be switched per frame) | emitter-off pictures behaved like a weak grey (equal to depth on piles, worse on symmetric objects); emitter-on dots hurt (worst frame 19 deg) | colour + chroma | RGB at the end | the emitter on/off alternation halves the depth rate and the off picture is at another time instant (not modelled: assumed the same pose) |

Common verdict: **no appearance input gave a clear registration gain over yesterday's depth ICP with room in. Appearance is worth its cost for outlines** (the base, coins and cards that depth cannot see, shadow removal with the chroma test), for **texture at the end**, and possibly for high-drift room-in registration. Do not spend the 3.5x registration time on colour by default.

## 9. Assumptions, bugs and doubtful things

All assumed numbers are in `tools/appearance_params.py` (PARAMS + PALETTE, value and range in the comments). The main ones: light height 0.9 m, ambient 0.40 / diffuse 0.70, shadow strength 1.0, exposure 0.7-1.3, WB step 1.2% (limit 6%), RGB noise 0.012, 30% of patterns absent in IR, pattern IR contrast 0.5-1.0 of the visible one, IR material offset sd 0.06, IR sqrt-compressed, ambient IR for emitter-off 0.35 of the visible light level, projector baseline 55 mm, dot density 3.5%, dot background 0.35.

Found while doing this:
1. **The app's coloured ICP (`scantastic._colored_icp`) uses `TransformationEstimationForColoredICP()` with no robust kernel.** In my first test on a room-in orbit, coloured ICP without a kernel gave 0.16-0.22 deg median error against 0.03 deg for the point-to-plane ICP with a Tukey kernel; adding the same Tukey kernel made RGB 0.013 deg (no exposure drift). That is one scene and one drift draw, but it is a large effect in the simulator and is the reason my colour runs use a kernel. It deserves a check in the app.
2. **`tools/kinect_scene_sim.py` has no cylinder and does not return surface ids**, so a second renderer was needed (`appearance_lib.geom_pass`). It reproduces the simulator's clean depth within 1 mm and the truth mask exactly (checked on pile 0); its noise block (`kv2_depth_noise`) is a copy, checked statistically (residual sd 1.43 mm against 1.54 mm in the table-patch test; the difference is the 0.5 m minimum-range clipping that the wrapper adds).
3. **Yesterday's RESULTS_pipeline.md room-in registrations report 0.9 mm median camera-position error (Kinect v2, drift 0.3 deg + 3 mm).** On the same pile (seed 1000), with the same drift code and my drift seed, `L.register` gave 0.04 deg but **5.5 mm** median, and 3-4 mm across the four piles here. The rotation matches; the translation does not. It may depend on the drift draw (translation is weakly constrained when the far wall is cut by the 1.5 m range limit), so yesterday's mm cells may be optimistic. I did not investigate.
4. In `pipeline_lib.register`, ICP robustness comes from the Tukey kernel and the step gates I carried over (not from the app); unchanged.
5. My own bugs, fixed before the final tables: a picture lookup that built every picture eagerly (13 Q1 jobs and the Q3 chain failed, re-run as Q1b/Q3), an array truth-value test in the texture colour choice (2 Q2 cases, re-run), an outline step that let the horizon strip into the object region (fixed: regions touching the window border are dropped; Q2, Q4, Q6 re-run), and a global shadow reference in the label map (replaced by a local reference). The raw files `raw_Q2b.json` duplicates part of `raw_Q2.json`; the tables use `raw_Q2.json` only.
6. The 'range-corrected IR' picture still contains cos(incidence); a fully corrected variant was not tried.
7. **Not simulated and not claimed:** real IR reflectance of real inks, real auto-exposure algorithms, real rolling shutter and motion blur, real Kinect v2 colour-to-depth registration error (the colour stream is assumed registered), real specular behaviour, TSDF fusion, Pasta Inspector's actual algorithms (only the one-line ideas were used).

## 10. Files

- `tools/appearance_sim.py` (jobs Q1-Q6, driver), `tools/appearance_lib.py` (renderer, textures, pictures, coloured ICP, outlines, label map), `tools/appearance_params.py` (PARAMS), `tools/appearance_report.py` / `tools/appearance_compose.py` (tables, this file), `tools/appearance_figs.py` (figures).
- `results/appearance_results.json` (all tables as markdown strings, PARAMS, raw rows), `results/RESULTS_appearance.md`, `results/fig1_example_frames.png`, `results/fig2_outlines.png`, `results/fig3_registration_by_input.png`, `results/raw_*.json`, `results/run_*.log`, `results/run_all.sh`.
- Reproduce: `python tools/appearance_sim.py build`; `python tools/appearance_sim.py run Q1` (then Q1b, Q1r, Q3, Q4, Q2, Q5, Q5r, Q6, T); `python tools/appearance_report.py json`; `python tools/appearance_compose.py`. Q4 needs the Q1 pose pickles in `results/cache/`.
